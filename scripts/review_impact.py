"""Opt-in observer for this repository's trusted, synthetic pytest suite. Never imports old code."""

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import pytest

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.impact import changed, evidence, other_changes  # noqa: E402
from scripts.inspect_relations import ROOT, git, revisions  # noqa: E402


class Observer:
    def __init__(self):
        self.lines = {}
        self.hits = defaultdict(set)
        self.removed = []
        self.other = []
        self.groups = set()
        self.passed = 0
        self.incomplete = 0
        self.active = None

    def prepare(self):
        ids = revisions()
        self.before, self.current = ids[-2:]
        if git("merge-base", self.before, self.current)[0] == ids[0]:
            self.before = ids[0]
        git("merge-base", "--is-ancestor", self.before, self.current)
        paths = git(
            "diff",
            "--no-ext-diff",
            "--no-renames",
            "--name-only",
            self.before,
            self.current,
            "--",
            "nivri",
        )[0]
        for name in paths.splitlines():
            if not re.fullmatch(r"nivri/[a-zA-Z_]\w*\.py", name):
                self.other.append("outside-python")
                continue
            path = ROOT / name
            old = git("ls-tree", self.before, "--", name)[0]
            # Git trims trailing lines, which do not affect AST comparisons.
            prior = git("show", self.before + ":" + name)[0] if old else ""
            if path.is_symlink():
                raise ValueError("不跟随链接")
            source = path.read_text("utf-8-sig") if path.is_file() else ""
            new, deleted = changed(prior, source)
            if other_changes(prior, source) or not new and not deleted:
                self.other.append(path.stem)
            self.removed.extend(path.stem + ":" + n for n in deleted)
            for symbol, line in new.items():
                self.lines[str(path), line, symbol] = path.stem + ":" + symbol

    def event(self, code):
        key = self.lines.get((code.co_filename, code.co_firstlineno, code.co_qualname))
        if key is not None and self.active is not None:
            self.hits[self.active].add(key)

    def profile(self, frame, event, arg):
        if event == "call":
            self.event(frame.f_code)

    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_runtest_call(self, item):
        name = (
            item.path.stem + "::" + (item.cls.__name__ + "::" if item.cls else "") + item.originalname
        )
        if not re.fullmatch(r"test_\w+(?:::\w+){1,2}", name):
            raise ValueError("用例名称需人工核查")
        self.active = name
        self.groups.add(name)
        if sys.getprofile() is not None:
            raise ValueError("已有分析器，保留原设置")
        sys.setprofile(self.profile)
        try:
            yield
        finally:
            sys.setprofile(None)
            self.active = None

    def pytest_runtest_logreport(self, report):
        if report.when == "call" and report.passed:
            self.passed += 1
        if report.failed or report.skipped:
            self.incomplete += 1

    def summary(self, code):
        complete = code == 0 and not self.incomplete and self.passed > 0
        return dict(
            before=self.before,
            current=self.current,
            complete=complete,
            passed=self.passed,
            failed_or_skipped=self.incomplete,
            groups=len(self.groups),
            removed=sorted(self.removed),
            unclassified=sorted(set(self.other)),
            report=evidence(sorted(self.lines.values()), self.hits) if complete else None,
        )


def main():
    if ROOT != Path.cwd().resolve() or git("status", "--porcelain")[0]:
        raise SystemExit("请在完整、干净且可信的本项目副本上运行")
    if not sys.flags.isolated:
        raise SystemExit("请使用隔离模式运行")
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    for var in list(os.environ):
        if var in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"} or var.startswith("NIVRI_"):
            del os.environ[var]
    observer = Observer()
    observer.prepare()
    code = pytest.main(
        ["-q", "-p", "no:cacheprovider", "--tb=no", "--disable-warnings", "tests"], plugins=[observer]
    )
    if git("rev-parse", "HEAD")[0] != observer.current or git("status", "--porcelain")[0]:
        raise SystemExit("源码发生变化，结果作废")
    out = observer.summary(code)
    print("NIVRI_IMPACT " + json.dumps(out, ensure_ascii=True, sort_keys=True))
    return code if code else (0 if out["complete"] else 1)


if __name__ == "__main__":
    sys.exit(main())
