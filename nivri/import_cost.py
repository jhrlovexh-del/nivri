"""Find avoidable eager dependency loads. Candidate code never runs on the host."""

import ast
import base64
import difflib
import re
import sys
import warnings
from pathlib import PurePosixPath

from . import field_checks, isolated_release, lineage, workshop
from .store import require


# Only plain module imports. No wildcard, package-relative or optional dependency handling.
def analyze(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text)
    if any(
        isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in ("__getattr__", "__dir__")
        for n in tree.body
    ):
        return []
    if any(
        isinstance(n, ast.Name)
        and n.id in ("globals", "vars", "eval", "exec", "locals")
        or (
            isinstance(
                n,
                (
                    ast.FunctionDef,
                    ast.ClassDef,
                    ast.AsyncFunctionDef,
                    ast.ExceptHandler,
                    ast.MatchAs,
                    ast.MatchStar,
                ),
            )
            and n.name == "globals"
        )
        or (isinstance(n, ast.alias) and (n.asname or n.name) == "globals")
        or (isinstance(n, ast.MatchMapping) and n.rest == "globals")
        for n in ast.walk(tree)
    ):
        return []
    lines = text.splitlines(True)
    choices = []
    for stmt in tree.body:
        if (
            not isinstance(stmt, (ast.Import, ast.ImportFrom))
            or len(stmt.names) != 1
            or stmt.lineno != stmt.end_lineno
        ):
            continue
        if lines[stmt.lineno - 1].strip().split("#", 1)[0].strip() != ast.get_source_segment(
            text, stmt
        ):
            continue
        if isinstance(stmt, ast.ImportFrom) and (
            stmt.level or not stmt.module or stmt.module == "__future__" or stmt.names[0].name == "*"
        ):
            continue
        name = stmt.module if isinstance(stmt, ast.ImportFrom) else stmt.names[0].name
        alias = stmt.names[0].asname or stmt.names[0].name
        if alias in ("name", "__all__", "__getattr__", "__dir__", "globals", "sorted", "set"):
            continue
        if (
            not name.isidentifier()
            or name not in sys.stdlib_module_names
            or name in sys.builtin_module_names
        ):
            continue
        if lines[stmt.lineno - 1].strip() != ast.unparse(stmt):
            continue
        loads = {n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == alias}
        if not loads or any(not isinstance(n.ctx, ast.Load) for n in loads):
            continue
        if any(
            (isinstance(n, ast.arg) and n.arg in (alias, "globals"))
            or (isinstance(n, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and n.name == alias)
            or (isinstance(n, ast.MatchMapping) and n.rest == alias)
            or (isinstance(n, (ast.Global, ast.Nonlocal)) and alias in n.names)
            or (isinstance(n, ast.alias) and n is not stmt.names[0] and (n.asname or n.name) == alias)
            or (
                isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.name == alias
            )
            for n in ast.walk(tree)
        ):
            continue
        owners = []
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef) or fn.decorator_list:
                continue
            index = int(ast.get_docstring(fn) is not None)
            if index >= len(fn.body):
                continue
            first = fn.body[index]
            if first.lineno == fn.lineno or first.col_offset == 0:
                continue
            uses = {node for part in fn.body for node in ast.walk(part)} & loads
            if uses:
                owners.append((fn, first.lineno))
                loads -= uses
        if not loads and owners and len(owners) <= 6:
            choices.append((stmt, owners))
    return choices


def relocate(text, stmt, owners):
    lines = text.splitlines(True)
    command = ast.unparse(stmt)
    name = stmt.names[0].asname or stmt.names[0].name
    lines[stmt.lineno - 1] = "\n"
    for _, at in owners:
        line = lines[at - 1]
        indent = line[: len(line) - len(line.lstrip())]
        # Resolve once, keeping later overrides visible to every caller of this module.
        lines[at - 1] = (
            f"{indent}global {name}\n"
            f"{indent}if {name!r} not in globals():\n"
            f"{indent}    {command}\n" + line
        )
    # Keep explicit module.attribute access and public enumeration available.
    if "__all__" not in text and not name.startswith("_"):
        lines.append(f"\n__all__ = [k for k in globals() if not k.startswith('_')] + [{name!r}]\n")
    return (
        "".join(lines)
        + f"""

def __getattr__(name):
    if name == {name!r}:
        {command}
        globals()[name] = {name}
        return {name}
    raise AttributeError(name)


def __dir__():
    return sorted(set(globals()) | {{{name!r}}})
"""
    )


def plans(raw, row, history):
    files = isolated_release.archive(raw)
    lineage.check(history, row["project"], raw=raw, relatives=[row["repo"]])
    for path, data in sorted(files.items(), key=lambda v: (v[0].count("/"), len(v[1]))):
        if (
            PurePosixPath(path).name == "tests.py"
            or not path.endswith(".py")
            or not field_checks.implementation(path)
            or len(data) > 130000
        ):
            continue
        module = path[:-3].replace("/", ".").removesuffix(".__init__")
        if not all(part.isidentifier() and not part.startswith("__") for part in module.split(".")):
            continue
        text = data.decode("utf8")
        for stmt, owners in analyze(text):
            try:
                for fn, _ in owners:
                    lineage.check(history, row["project"], node=fn)
            except ValueError:
                continue
            yield dict(
                path=path,
                module=module,
                dependency=getattr(stmt, "module", None) or stmt.names[0].name,
                attribute=stmt.names[0].name if isinstance(stmt, ast.ImportFrom) else None,
                symbol=stmt.names[0].asname or stmt.names[0].name,
                fingerprints=[lineage.fingerprints(fn) for fn, _ in owners],
                functions=[fn.name for fn, _ in owners],
                line=stmt.lineno,
                source=relocate(text, stmt, owners),
            )


def build(raw, row, plan):
    name = plan["path"]
    old = isolated_release.archive(raw)[name].decode()
    new = plan["source"]
    patch = "".join(
        difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/" + name, "b/" + name)
    )
    filename, wheel = isolated_release.build(raw, {name: new.encode()}, row["version"])
    return filename, wheel, patch


MEASURE = r"""import sys,time
sys.path.insert(0,'/tmp/lib')
before=set(sys.modules)
start=time.perf_counter_ns()
mod=__import__(cfg["module"],fromlist=['_probe_'])
elapsed=time.perf_counter_ns()-start
added=set(sys.modules)-before
import json,inspect,hashlib,contextlib,io
assert mod.__file__.startswith('/tmp/lib/')
exports=sorted(s for s in dir(mod) if not s.startswith('_'))
out=[]
normal=0
for key in cfg['functions']:
    fn=getattr(mod,key)
    params=list(inspect.signature(fn).parameters.values())
    if len(params)>10:continue
    num=sum(p.default==p.empty and p.kind in (p.POSITIONAL_ONLY,p.POSITIONAL_OR_KEYWORD) for p in params)
    values=["a",0,[],{},True,None,""] if not cfg['blind'] else ["Ž中文",12,["x"],{"key":2},False,"a b\tc", -3,"z"*128]
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        for val in values:
            args=[val for _ in range(num or int(bool(params)))]
            try:
                inspect.signature(fn).bind(*args)
            except TypeError:continue
            try:
                result=fn(*args)
                if not isinstance(result,(str,int,float,bool,list,tuple,dict)):continue
                answer=[type(result).__name__,hashlib.sha256(json.dumps(result,sort_keys=True,allow_nan=False).encode()).hexdigest()]
                normal+=1
            except Exception as exc:
                answer=["exception",type(exc).__name__]
            out.append([key,answer])
attr=getattr(mod,cfg["symbol"])
dep=__import__(cfg["dependency"])
assert attr is (getattr(dep,cfg["attribute"]) if cfg["attribute"] else dep)
print(json.dumps(dict(modules=len(added),elapsed_ns=elapsed,loaded=cfg["dependency"] in added,
    api=hashlib.sha256(json.dumps(exports).encode()).hexdigest(),normal=normal,
    samples=len(out),digest=hashlib.sha256(json.dumps(out).encode()).hexdigest())))
"""

RUN = r"""def solve(data):
    import sys,base64,subprocess,pathlib,json
    root=pathlib.Path('/tmp')
    filename=root/data['filename']
    filename.write_bytes(base64.b64decode(data['wheel']))
    dest=root/'lib'
    assets=root/'wheels'
    assets.mkdir()
    for name,value in data["assets"].items():
        assert pathlib.Path(name).name==name
        (assets/name).write_bytes(base64.b64decode(value))
    p=subprocess.run([sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--find-links',str(assets),'--only-binary=:all:','--ignore-installed','--no-cache-dir','--no-compile','--target',str(dest),str(filename)],capture_output=True,timeout=11)
    if p.returncode:return dict(blocked='missing dependency' if b'No matching distribution' in p.stderr else 'install')
    def invoke(script):
        p=subprocess.run([sys.executable,'-I','-S','-B','-c',script],stdin=subprocess.DEVNULL,capture_output=True,cwd=root,timeout=3)
        if p.returncode:return dict(blocked=p.stderr.decode(errors='replace')[-180:])
        return json.loads(p.stdout.decode().splitlines()[-1])
    result={}
    config=data['cfg']
    if config is not None:
        for blind in [False,True]:
            result['holdout' if blind else 'public']=invoke('cfg='+repr(dict(config,blind=blind))+'\n'+data['measure'])
    module=config['module'] if config is not None else None
    result['suite']=invoke("modules="+repr(data['tests'])+"\nmodule="+repr(module)+"\n"+data['suite'])
    return result
"""

SUITE = r"""import sys,unittest,doctest,importlib,json,io
sys.path.insert(0,'/tmp/lib')
target=importlib.import_module(module) if module is not None else None
suite=unittest.defaultTestLoader.loadTestsFromNames(modules) if modules else unittest.TestSuite()
if target is not None:suite.addTests(doctest.DocTestSuite(target))
result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
print(json.dumps(dict(count=result.testsRun,errors=len(result.errors),failures=len(result.failures),skips=len(result.skipped))))
"""


def measure(raw, filename, plan, dependencies=None):
    """With no plan, check only offline installation and the shared bundled tests."""
    require(re.fullmatch(r"[\w.+-]+\.whl", filename), "unsafe filename")
    tests = [
        p[:-3].replace("/", ".")
        for p in isolated_release.archive(raw)
        if (PurePosixPath(p).name.startswith("test_") or p.endswith("/tests.py")) and p.endswith(".py")
    ]
    data = dict(
        filename=filename,
        wheel=base64.b64encode(raw).decode(),
        assets={k: base64.b64encode(v).decode() for k, v in (dependencies or {}).items()},
        cfg=None
        if plan is None
        else {k: plan[k] for k in ("module", "functions", "symbol", "dependency", "attribute")},
        tests=tests,
        measure=MEASURE,
        suite=SUITE,
    )
    result = workshop._execute(RUN, data, batch=False, install=True)
    return result.get("actual", dict(blocked="sandbox"))


def compare(a, b, restore):
    for k in ("public", "holdout"):
        x, y, z = (r.get(k, {}) for r in (a, b, restore))
        if not x.get("normal") or not x.get("loaded") or y.get("loaded") is not False:
            return False
        if x["modules"] <= y["modules"]:
            return False
        if any(x[t] != y.get(t) or x[t] != z.get(t) for t in ("api", "digest", "normal", "samples")):
            return False
        if z.get("loaded") != x["loaded"] or z.get("modules") != x["modules"]:
            return False
    suite = a.get("suite", {})
    if "count" not in suite or suite["errors"] or suite["failures"]:
        return False
    return a.get("suite") == b.get("suite") == restore.get("suite")
