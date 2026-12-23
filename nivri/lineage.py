"""Static provenance for explicitly scoped local study archives. Never import code."""

import argparse
import ast
import email.parser
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from . import workshop as w


def aliases(name):
    name = name.lower().split("@")[0].removesuffix(".git")
    return {name, re.sub("[-_.]+", "-", name.split("/")[-1])}


def fingerprints(node):
    body = node.body[int(ast.get_docstring(node) is not None) :]
    tree = ast.Module(body=body, type_ignores=[])
    exact = w.digest(ast.dump(tree))
    names = {}

    class Rename(ast.NodeTransformer):
        def visit_Name(self, item):
            item.id = names.setdefault(item.id, f"v{len(names)}")
            return item

        def visit_arg(self, item):
            item.arg = names.setdefault(item.arg, f"v{len(names)}")
            return item

    normalized = Rename().visit(ast.parse(ast.unparse(tree)))
    return exact, w.digest(ast.dump(normalized)), sum(1 for _ in ast.walk(tree))


def sources(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > 32_000_000:
            raise ValueError("archive too large")
        for f in z.infolist():
            if f.filename.endswith((".py", ".dist-info/METADATA")):
                yield f.filename, z.read(f).decode("utf-8-sig")


def identities(raw):
    names = set()
    for path, text in sources(raw):
        if path.endswith("/METADATA"):
            meta = email.parser.Parser().parsestr(text)
            if meta["Name"]:
                names.update(aliases(meta["Name"]))
            for line in meta.get_all("Project-URL", []) + meta.get_all("Home-page", []):
                for repo in re.findall(r"(?:github|gitlab)\.com/([\w.-]+/[\w.-]+)", line, re.I):
                    names.update(aliases(repo))
    return names


def build(root, relations=()):
    seen, names, shapes, small, unknown = set(), set(), set(), set(), []
    for file in sorted(root.rglob("protocol.json")):
        try:
            for name in w.load(file).get("projects", []):
                names.update(aliases(name))
        except (TypeError, ValueError, AttributeError):
            unknown.append(str(file.relative_to(root)))
    for file in sorted(root.rglob("*.whl")):
        raw = file.read_bytes()
        key = hashlib.sha256(raw).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        try:
            names.update(identities(raw))
            for path, text in sources(raw):
                if not path.endswith(".py"):
                    continue
                try:
                    tree = ast.parse(text)
                except (SyntaxError, RecursionError):
                    unknown.append(key + "/" + path)
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        exact, shape, size = fingerprints(node)
                        (shapes if size >= 18 else small).update((exact, shape))
        except (ValueError, RecursionError, zipfile.BadZipFile):
            unknown.append(key)
    # Expand explicit repository renames and fork families transitively.
    groups = [set().union(*(aliases(n) for n in group)) for group in relations]
    previous = -1
    while len(names) != previous:
        previous = len(names)
        for group in groups:
            if group & names:
                names.update(group)
    return dict(
        names=sorted(names),
        archives=sorted(seen),
        shapes=sorted(shapes),
        small=sorted(small),
        unresolved=unknown,
    )


def check(history, project, raw=None, node=None, relatives=()):
    names = aliases(project)
    for name in relatives:
        names.update(aliases(name))
    if raw is not None:
        metadata = identities(raw)
        if not metadata and "@" not in project:
            raise ValueError("unknown origin")
        names.update(metadata)
        if hashlib.sha256(raw).hexdigest() in history["archives"]:
            raise ValueError("known archive")
    if names.intersection(history["names"]):
        raise ValueError("known project or relative")
    if node is not None:
        exact, shape, size = fingerprints(node)
        if {exact, shape}.intersection(history["shapes" if size >= 18 else "small"]):
            raise ValueError("known implementation" if size >= 18 else "short match needs attribution")


def load(path):
    if path.stat().st_size > 128_000_000:
        raise ValueError("index exceeds budget")
    return json.loads(path.read_bytes())


def pinned(root, protocol):
    history = load(root / "history.json")
    if w.digest(history) != protocol["history"]:
        raise ValueError("changed history")
    return history


def target(raw, entry):
    path = entry["path"]
    text = dict(sources(raw))[path]
    node = next(
        n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.lineno == entry["line"]
    )
    return path, text, node


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--relations", type=Path, help="JSON array of known alias and fork families")
    args = parser.parse_args()
    data = build(args.root, load(args.relations) if args.relations else ())
    with args.output.open("xb") as out:
        out.write(w.pack(data).encode())
    print(w.digest(data), {k: len(v) for k, v in data.items()})
