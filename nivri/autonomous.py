"""One frozen public assignment: investigate, synthesize, independently install, verify and deliver."""

import argparse
import re
import secrets
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from pathlib import Path

from . import backport, checkpoint, delivery, engineering, intake, lineage, public_source, temporal
from . import isolated_release as isolated
from . import workshop as w
from .store import require


def correspond(team, release):
    if not team:
        return {}, {}
    plan = w.load(team / "plan.json")
    consent = w.load(team / "approval.json")
    require(w.digest(plan) == consent["pin"], "changed contact plan")
    rows = {}
    texts = {}
    for row in plan["rows"]:
        n = str(row["position"])
        require(release["asset"]["sha256"] in row["body"], "different assignment")
        slot = team / row["request"]
        rec = dict(position=int(n), subject=row["subject"], status="withheld")
        if (slot / "sent.json").exists():
            require(int(n) in consent["scope"], "unapproved receipt")
            req = w.load(slot / "sent.json")["messageId"]
            rec.update(status="pending", request=w.digest(req))
            if (slot / "missing.json").exists():
                missing = w.load(slot / "missing.json")
                require(missing["request"] == req, "changed missing receipt")
                rec["status"] = missing["status"]
            if (slot / "reply.json").exists():
                answer = w.load(slot / "reply.json")
                require(answer["request"] == req and len(answer["answer"]) == 3, "reply mismatch")
                rec.update(status="authenticated", receipt=w.digest(answer))
                texts[n] = answer["answer"][0]
        rows[n] = rec
    return rows, texts


def source(root, source_dir, history, project):
    if (root / "release.json").exists():
        return w.load(root / "release.json")
    if source_dir:
        release = w.load(source_dir / "release.json")
        require(
            release == dict(project=project, version=release["version"], asset=release["asset"]),
            "wrong intake",
        )
        raw = investigate_raw(source_dir, release)
        lineage.check(history, project, raw)
        root.mkdir()
        with (root / "current.whl").open("xb") as stream:
            stream.write(raw)
    else:
        release = public_source.release(project, root, history)
    engineering.record(root, "release.json", release)
    return release


def investigate_raw(root, release):
    raw = (root / "current.whl").read_bytes()
    require(
        len(raw) == release["asset"]["size"] and intake.sha(raw) == release["asset"]["sha256"],
        "changed upstream",
    )
    return raw


def freeze(root, release, history, prior, team):
    raw = investigate_raw(root, release)
    apis = temporal.discover(raw, release["project"], history)
    roster, texts = correspond(team, release)
    basis = dict(
        engine=checkpoint.engine(),
        release=release,
        history=w.digest(history),
        image=w.IMAGE,
        apis=apis,
        standards=temporal.REFERENCES,
        lesson=prior,
        roster=roster,
        budget=dict(max_edits=12, holdout_attempts=1, additional_messages=0, cost=0),
        acceptance="Reject a reproducible malformed family, preserve valid results and original rejections, installed suite clean, fresh examples improved, reverse patch byte-exact.",
    )
    if (root / "protocol.json").exists():
        plan = w.load(root / "protocol.json")
        require(
            all(plan[k] == v for k, v in basis.items() if k != "roster"), "changed execution inputs"
        )
        require(
            plan["roster"]
            == {
                k: roster[k] if item["status"] == "authenticated" else item
                for k, item in plan["roster"].items()
            },
            "changed original mail",
        )
        return plan
    seed = secrets.randbits(64)
    examples = {k: temporal.panels(k, seed, False) for k in apis}
    panel = {k: temporal.panels(k, seed ^ 0xFFFF, True) for k in apis}
    contributions = []
    for who, k, x, y in temporal.member_cases(texts):
        if k in apis:
            examples[k][x] = y
            contributions.append(dict(who=who, kind=k, input=x, expected=y))
    for row in contributions:
        kind = row["kind"]
        if row["expected"] is not None:
            continue
        for casebook in (examples, panel):
            casebook[kind].update(temporal.siblings(raw, apis[kind], casebook[kind], row["input"]))
    for k, values in panel.items():
        for x in list(values):
            if x in examples[k]:
                del values[x]
        require(len(values) >= 30, "insufficient unseen material")
    public = dict(examples=examples, observations=contributions)
    engineering.record(root, "public.json", public)
    engineering.record(root, "blind.json", panel)
    plan = dict(**basis, started=time.time(), public=w.digest(public), holdout=w.digest(panel))
    engineering.record(root, "protocol.json", plan)
    return w.load(root / "protocol.json")


def observe(raw, package, api, values, install=None):
    result = isolated.run(raw, package, {api: values}, install=install)
    require(api in result and len(result[api]) == len(values), "missing actual results")
    return result[api]


def classify(examples, actual):
    return [
        x
        for x, y in examples.items()
        if (y is None and actual[x][0] != "error") or (y is not None and actual[x] != y)
    ]


def evaluate(examples, before, after):
    failures = classify(examples, before)
    pending = classify(examples, after)
    regressions = [
        x
        for x in examples
        if x not in failures and before[x] != after[x] and not (before[x][0] == after[x][0] == "error")
    ]
    improved = [x for x in failures if x not in pending]
    return dict(before=len(failures), remaining=len(pending), fixed=improved, regressions=regressions)


def context(entry, raw, examples, lesson):

    _, _, node = lineage.target(raw, entry)
    args = node.args.args
    if not lesson or not lesson["enabled"] or len(args) < 2 or "delimiter" not in args[1].arg:
        return []
    # Transfer the relation, never an old input, proposed edit or answer.
    controls = []
    for x, y in examples.items():
        if not y or "T" not in x:
            continue
        for token in (" ", "_", "界"):
            controls.append([x.replace("T", token), token])
        break
    return controls


def search(root, plan, raw, public):
    package = plan["release"]["project"]
    journal = root / "research.jsonl"
    with checkpoint.study(journal, checkpoint.checksum(journal) if journal.exists() else None):
        data = {}
        jobs = []
        for kind, entry in plan["apis"].items():
            engineering.stop(root)
            examples = public["examples"][kind]
            api = entry["api"]
            results = dict(zip(examples, observe(raw, package, api, list(examples))))
            controls = context(entry, raw, examples, plan["lesson"])
            control_results = observe(raw, package, api, controls) if controls else []
            data[kind] = dict(
                observed=results,
                errors=classify(examples, results),
                context=controls,
                control_results=control_results,
            )
            proposals = list(temporal.proposals(raw, entry, examples, results))
            reports = [row["input"] for row in public["observations"] if row["kind"] == kind]
            semantic = list(temporal.extend(raw, entry, examples, results, reports, proposals))
            for proposal in semantic + proposals:
                jobs.append((kind, proposal))
        engineering.record(root, "observations.json", data)
        attempts = []
        for kind, job in sorted(
            jobs,
            key=lambda row: (
                not row[1].get("semantic"),
                -len(row[1]["covered"]),
                row[0],
                row[1]["flag"],
            ),
        )[: plan["budget"]["max_edits"]]:
            engineering.stop(root)
            path = job["path"]
            original = dict(lineage.sources(raw))[path]
            changed, diff = backport.rewrite(raw, path, original, job["updated"])
            api = plan["apis"][kind]["api"]
            examples = public["examples"][kind]
            observed = data[kind]
            baseline = observed["observed"]
            controls = observed["context"]
            actual = observe(changed, package, api, list(examples) + controls)
            evaluation = evaluate(examples, baseline, dict(zip(examples, actual)))
            same = actual[len(examples) :] == observed["control_results"]
            receipt = dict(
                kind=kind,
                rule=job["flag"],
                diff=diff,
                public=evaluation,
                preserves_context=same,
                formats=job.get("formats", []),
            )
            attempts.append(receipt)
            if (
                not same
                or evaluation["regressions"]
                or not set(job["covered"]) <= set(evaluation["fixed"])
            ):
                continue
            tests = isolated.run(changed, package)
            receipt["suite"] = tests
            if tests["ok"] and tests["count"] > 0:
                engineering.record(root, "attempts.json", attempts)
                return kind, job, diff
        engineering.record(root, "attempts.json", attempts)
    return None


def application(raw, job, diff):
    path = job["path"]
    require(re.fullmatch(r"([a-zA-Z_]\w*/)*[a-zA-Z_]\w*\.py", path), "unsafe path")
    original = isolated.archive(raw)[path]
    with tempfile.TemporaryDirectory() as folder:
        f = Path(folder) / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(original)
        for flags, expected in [([], job["updated"].encode()), (["-R"], original)]:
            subprocess.run(
                ["git", "-c", "core.autocrlf=false", "apply", *flags, "-"],
                cwd=folder,
                input=diff.encode(),
                check=True,
            )
            require(f.read_bytes() == expected, "patch does not reverse")
        return intake.sha(f.read_bytes())


def independent(root, plan, raw, public, candidate):
    kind, job, diff = candidate
    release = plan["release"]
    package = release["project"]
    original_name = release["asset"]["url"].split("/")[-1]
    filename, wheel = isolated.build(
        raw,
        {job["path"]: job["updated"].encode()},
        release["version"],
        modern=bool(job.get("semantic")),
    )
    reverse = application(raw, job, diff)
    engineering.record(
        root,
        "selection.json",
        dict(policy=w.digest(plan), diff=intake.sha(diff.encode()), wheel=intake.sha(wheel), kind=kind),
    )
    panel = w.load(root / "blind.json")
    require(w.digest(panel) == plan["holdout"], "changed holdout")
    suites = [
        isolated.run(blob, package, install=name)
        for blob, name in [(raw, original_name), (wheel, filename)]
    ]
    require(
        suites[0] == suites[1]
        and suites[0]["count"] > 0
        and suites[0]["ok"]
        and suites[0]["skipped"] == 0,
        "installed tests failed",
    )
    checks = {}
    for k, entry in plan["apis"].items():
        examples = panel[k]
        require(not set(examples) & set(public["examples"][k]), "holdout leaked")
        values = list(examples)
        before, after = [
            dict(zip(values, observe(blob, package, entry["api"], values))) for blob in (raw, wheel)
        ]
        controls = context(entry, raw, public["examples"][k], plan["lesson"])
        extra = (
            [observe(blob, package, entry["api"], controls) for blob in (raw, wheel)]
            if controls
            else [[], []]
        )
        checks[k] = dict(
            before=before, after=after, assessment=evaluate(examples, before, after), context=extra
        )
    api = plan["apis"][kind]["api"]
    selected = job["covered"][0]
    sample = [selected] + [x for x, y in public["examples"][kind].items() if y is not None][:4]
    replay = [
        observe(blob, package, api, sample, name)
        for blob, name in [(raw, original_name), (wheel, filename), (raw, original_name)]
    ]
    if job.get("semantic"):
        for fmt in job["formats"]:
            valid = [x for x, y in panel[kind].items() if temporal.shape(x) == fmt and y is not None]
            invalid = [x for x, y in panel[kind].items() if temporal.shape(x) == fmt and y is None]
            require(
                valid
                and invalid
                and all(checks[kind]["after"][x] == panel[kind][x] for x in valid)
                and all(checks[kind]["after"][x][0] == "error" for x in invalid),
                "family review failed",
            )
        require(
            any(
                temporal.shape(x) == temporal.shape(selected)
                for x in checks[kind]["assessment"]["fixed"]
            ),
            "unseen semantic contrast missing",
        )
    passed = (
        all(
            not c["assessment"]["regressions"] and c["context"][0] == c["context"][1]
            for c in checks.values()
        )
        and len(checks[kind]["assessment"]["fixed"]) >= 2
        and replay[0] == replay[2]
        and replay[0][0][0] != "error"
        and replay[1][0][0] == "error"
        and replay[1][1:] == replay[0][1:]
    )
    verdict = dict(
        passed=passed,
        suites=suites,
        blind=checks,
        operation=dict(api=api, inputs=sample, results=replay),
        original_file=reverse,
        artifact=intake.sha(wheel),
        patch=intake.sha(diff.encode()),
        filename=filename,
    )
    engineering.record(root, "acceptance.json", verdict)
    if not passed:
        return dict(state="rejected", reason="independent check failed")
    out = root / "delivery"
    out.mkdir(exist_ok=True)
    for name, data in [
        (filename, wheel),
        (original_name, raw),
        ("implementation.patch", diff.encode()),
        (job["path"], job["updated"].encode()),
    ]:
        p = out / name
        p.parent.mkdir(exist_ok=True, parents=True)
        if not p.exists():
            with p.open("xb") as f:
                f.write(data)
        require(checkpoint.checksum(p) == intake.sha(data), "changed deliverable")
    result = dict(
        state="delivered",
        artifact=filename,
        sha256=intake.sha(wheel),
        original=original_name,
        api=api,
        decision=job["flag"],
        acceptance=w.digest(verdict),
        engine=plan["engine"],
        finished=time.time(),
    )
    engineering.record(out, "manifest.json", result)
    return result


def close_run(root, plan, public, outcome):
    from . import service, team
    from .store import database

    records = w.load(root / "observations.json")
    checks = []
    for c in public["observations"]:
        actual = records[c["kind"]]["observed"][c["input"]]
        agrees = actual[0] == "error" if c["expected"] is None else actual == c["expected"]
        checks.append(dict(**c, actual=actual, disposition="control" if agrees else "counterexample"))
    contexts = {k: v["context"] for k, v in records.items() if v["context"]}
    attempts = w.load(root / "attempts.json")
    audit = dict(
        members=plan["roster"],
        evidence=checks,
        transfer=dict(
            origin=(plan["lesson"] or {}).get("proof"),
            additional_contexts=contexts,
            rejected_edits=sum(not a["preserves_context"] for a in attempts),
            gain=None,
            stage=0,
        ),
        state=outcome["state"],
    )
    if outcome["state"] == "delivered":
        for row in checks:
            if row["disposition"] == "counterexample":
                row["resolved"] = row["input"] in attempts[-1]["public"]["fixed"]
    engineering.record(root, "audit.json", audit)
    if outcome["state"] != "delivered":
        return
    out = root / "delivery"
    verdict = w.load(root / "acceptance.json")
    op = verdict["operation"]
    changed = next(kind for kind, v in plan["apis"].items() if v["api"] == outcome["api"])
    public_fixed = len(attempts[-1]["public"]["fixed"])
    blind_fixed = len(verdict["blind"][changed]["assessment"]["fixed"])
    text = (
        f"{plan['release']['project']} {plan['release']['version']} · {outcome['api']}。"
        f"原版 {w.pack(op['inputs'][0])} 得到 {w.pack(op['results'][0][0])}，安装修订后 {w.pack(op['results'][1][0])}。"
        f"公开修正 {public_fixed} 项，留出修正 {blind_fixed} 项。上游测试 {verdict['suites'][1]['count']} 项，原版已独立复装还原。"
        f"本机交付 {outcome['artifact']} · {outcome['sha256']}。不自动覆盖已有安装。"
    )
    workspace = root / "workspace"
    workspace.mkdir(exist_ok=True)
    with database(workspace / "personal.sqlite3") as s:
        team.setup(s, ["本地工程引擎"], "公开包离线交付")
        key = "public-release"
        project = s.last("project", key) or service.execute(
            s,
            dict(
                op="project",
                role=1,
                key=key,
                title=plan["release"]["project"] + " · 本地修订",
                goal="复核用户可见行为与回退",
                version=plan["release"]["version"],
            ),
        )
        if not any(n["message"] == text for n in s.get("note", key)):
            service.execute(
                s,
                dict(op="note", key=key, expected=project["id"], role=1, kind="evidence", message=text),
            )
    if not (out / "README.md").exists():
        with (out / "README.md").open("x", encoding="utf8") as f:
            f.write(
                "# 本地修订包\n\n"
                + text
                + "\n\n[验收原件](../acceptance.json) · [团队及经验记录](../audit.json) · [源码差异](implementation.patch)\n\n"
            )
            f.write(
                "在独立虚拟环境内，从本目录安装。仅对已核验的输入家族作保证，其他格式仍可能存在差异。\n\n"
            )
            for title, filename in [
                ("安装修订", outcome["artifact"]),
                ("回退原版", outcome["original"]),
            ]:
                f.write(
                    f"## {title}\n\n~~~powershell\npython -m pip install --no-index --no-deps --force-reinstall ./{filename}\n~~~\n\n"
                )


def run(root, project, source_dir, history_path, prior, team):
    history = lineage.load(history_path)
    release = source(root, source_dir, history, project)
    require(release["project"] == project, "wrong scope")
    with closing(sqlite3.connect(root / "run.sqlite", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        plan = freeze(root, release, history, prior, team)
        if (root / "outcome.json").exists():
            return w.load(root / "outcome.json")
        public = w.load(root / "public.json")
        require(w.digest(public) == plan["public"], "changed public data")
        raw = investigate_raw(root, release)
        candidate = search(root, plan, raw, public)
        engineering.stop(root)
        outcome = (
            independent(root, plan, raw, public, candidate)
            if candidate
            else dict(state="unverified", reason="no supported edit")
        )
        close_run(root, plan, public, outcome)
        engineering.record(root, "outcome.json", outcome)
        return outcome


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("project", type=intake.normalize)
    p.add_argument("--source", type=Path)
    p.add_argument("--history", type=Path, required=True)
    p.add_argument("--team", type=Path)
    p.add_argument("--prior", type=Path)
    p.add_argument("--old-history", type=Path)
    p.add_argument("--seal")
    p.add_argument("--patch")
    args = p.parse_args()
    lesson = None
    if args.prior:
        report = delivery.engineering_review(args.prior, args.seal, args.patch, args.old_history)
        require(
            report["lesson"]["rollback"] in lineage.load(args.history)["archives"], "prior not indexed"
        )
        lesson = report["lesson"]
    outcome = run(args.root, args.project, args.source, args.history, lesson, args.team)
    print(w.pack(outcome))
    raise SystemExit(0 if outcome["state"] == "delivered" else 1)


if __name__ == "__main__":
    main()
