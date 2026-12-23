"""One local decision per upstream change, from source evidence to a reviewable wheel."""

import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from . import intake, project_pool, release_edits, team, upstream, work_records, workshop
from . import release_checks as checks
from .field_intake import save
from .service import execute
from .store import Store, database, integer, require, utc


def opportunities(snapshot, tools):
    source = workshop.load(snapshot)
    root = snapshot.parent
    folder = root / snapshot.stem.replace("watch-", "check-")
    proof = workshop.load(folder / "protocol.json")
    require(
        proof["snapshot"] == workshop.digest(source)
        and proof["validator"] == workshop.digest([checks.RUN, checks.RUNNER])
        and proof["toolchain"] == workshop.digest(tools)
        and proof["image"] == workshop.REFERENCE_IMAGE,
        "source or check environment changed",
    )
    reports = {x["project"]: x for x in workshop.load(folder / "summary.json")}
    offers = []
    for row in source["results"]:
        if row["status"] != "candidate":
            continue
        name = row["project"]
        require(re.fullmatch("[a-zA-Z][a-zA-Z0-9_.-]{1,62}", name), "project key")
        require(row["stamp"] == workshop.digest(row["files"]), "changed snapshot identity")
        a, b = row["versions"]
        if (
            reports[name]["status"] != "reproduced"
            or a.count(".") < 2
            or a.rsplit(".", 1)[0] != b.rsplit(".", 1)[0]
        ):
            continue
        files = folder / name
        record = {
            tag: workshop.load(files / (tag + ".json")) for tag in ("observed", "original", "reference")
        }
        objects = root / "objects"
        suites = {k: checks.suite(row, objects, k) for k in ("old", "new")}
        for tag, release, suite in (
            ("observed", "old", "new"),
            ("original", "old", "old"),
            ("reference", "new", "new"),
        ):
            result = record[tag]
            require(
                result["suite"] == workshop.digest(suites[suite])
                and result["image"] == proof["image"]
                and result["wheel"] == row["files"][release + "_wheel"]["sha256"],
                "unbound validation",
            )
        fail = record["observed"]["run"]
        reference = record["reference"]["run"]
        require(
            checks.passed(record["original"])
            and checks.passed(record["reference"])
            and fail["exit"] == 1
            and fail["failed"] > 0
            and fail["passed"] > 0
            and fail["errors"] == 0
            and fail["selection"] == reference["selection"]
            and fail["skipped"] == reference["skipped"]
            and any(x["node"].split("::")[0] in row["changed_tests"] for x in fail["failures"]),
            "inconclusive baseline",
        )
        offers.append(dict(source=row, checks=record, diagnosis=reports[name]["seconds"]))
    return offers


def schedule(prior, current, workers):
    """Transfer only a measured workflow decision. Do not transfer another project's code."""
    decision = dict(workers=1, reason="baseline")
    if workers < 2:
        return dict(decision, reason="serial budget")
    for other in reversed(prior):
        if not other.get("passed"):
            return dict(decision, reason="previous validation failed")
        if other["repo"] == current["repo"] or set(other["shapes"]) & set(current["shapes"]):
            continue
        costs = other["elapsed"]
        # Two fresh, independent offline installs. Estimate overlap from a prior accepted pair.
        possible = min(costs.values())
        if possible < 1 or other["wall"] > sum(costs.values()) + 1:
            return dict(decision, reason="insufficient independent work")
        return dict(
            workers=2,
            reason="independent installs",
            learned_from=other["project"],
            evidence=workshop.digest(other),
            possible_overlap=round(possible, 3),
        )
    return decision


def validate(package, trees, tools, previous, workers, folder):
    def check(key):
        reference = previous["original" if key == "old" else "reference"]
        result = checks.evaluate(package, trees[key], tools)
        save(folder / (key + ".json"), result)
        return key, dict(result, accepted=checks.same_result(result, reference))

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        verdicts = dict(pool.map(check, ("old", "new")))
    return verdicts, round(time.monotonic() - started, 4)


def inspect_files(root, row):
    paths = {}
    for part, (name, expected) in row["files"].items():
        require(
            part in ("patch", "wheel", "original") and re.fullmatch(r"[\w.+-]+\.(?:whl|diff)", name),
            "artifact",
        )
        path = root / name
        require(
            path.resolve().is_relative_to(root.resolve()) and intake.sha(path.read_bytes()) == expected,
            "artifact changed",
        )
        paths[part] = path
    require(set(paths) == {"patch", "wheel", "original"}, "incomplete artifact")
    return paths


def deliver(offer, root, tools, history, prior, workers):
    row = offer["source"]
    objects = root / "objects"
    folder = root / "proposals" / row["stamp"]
    folder.mkdir(parents=True)
    save(folder / "evidence.json", offer)
    start = time.monotonic()
    original = checks.wheel(row, objects, "old")
    reference = checks.wheel(row, objects, "new")
    program, candidate, delta = release_edits.plan(row, original[1], reference[1], history)
    current = dict(project=row["project"], repo=row["repo"], shapes=program["shapes"])
    plan = schedule(prior, current, workers)
    save(folder / "program.json", program)
    save(folder / "decision.json", plan)
    files = {}
    for part, (name, data) in {
        "original": original,
        "wheel": candidate,
        "patch": ("change.diff", delta),
    }.items():
        with (folder / name).open("xb") as fp:
            fp.write(data)
        files[part] = [name, intake.sha(data)]
    require(not (root / "STOP").exists(), "stopped")
    trees = {key: checks.suite(row, objects, key) for key in ("old", "new")}
    results, wall = validate(candidate, trees, tools, offer["checks"], plan["workers"], folder)
    require(files["original"][1] == offer["checks"]["original"]["wheel"], "rollback changed")
    report = dict(
        **current,
        files=files,
        plan=plan,
        tests={k: v["run"] for k, v in results.items()},
        passed=all(x["accepted"] for x in results.values()),
        wall=wall,
        elapsed={k: v["seconds"] for k, v in results.items()},
        evidence=workshop.digest(offer),
        program=program["program"],
        edits=len(program["edits"]),
        modules=program["modules"],
        seconds=round(time.monotonic() - start, 4),
    )
    inspect_files(folder, report)
    save(folder / "report.json", report)
    return report


def verified(folder):
    report = workshop.load(folder / "report.json")
    offer = workshop.load(folder / "evidence.json")
    program = workshop.load(folder / "program.json")
    paths = inspect_files(folder, report)
    require(
        report["evidence"] == workshop.digest(offer)
        and report["program"] == workshop.digest(program["edits"])
        and report["shapes"] == program["shapes"]
        and report["modules"] == program["modules"]
        and report["edits"] == len(program["edits"])
        and report["repo"] == offer["source"]["repo"]
        and report["project"] == offer["source"]["project"]
        and report["plan"] == workshop.load(folder / "decision.json")
        and report["files"]["original"][1] == offer["source"]["files"]["old_wheel"]["sha256"],
        "detached evidence",
    )
    decisions = []
    for tag, reference in (("old", "original"), ("new", "reference")):
        result = workshop.load(folder / (tag + ".json"))
        require(
            result["wheel"] == report["files"]["wheel"][1]
            and result["run"] == report["tests"][tag]
            and result["image"] == offer["checks"][reference]["image"]
            and result["seconds"] == report["elapsed"][tag],
            "receipt mismatch",
        )
        decisions.append(checks.same_result(result, offer["checks"][reference]))
    require(report["passed"] == all(decisions), "changed verdict")
    return report, offer, paths


def present(home, folder):
    """Register a program candidate, never a human decision or an agent's contribution."""
    report, offer, paths = verified(folder)
    receipts = folder
    source = offer["source"]
    require(source["stamp"] == workshop.digest(source["files"]), "changed snapshot identity")
    job = source["stamp"][:32]
    key = "upstream." + job
    name = report["project"]
    old, new = source["versions"]
    mismatch = offer["checks"]["observed"]["run"]
    status = report["passed"]
    verdict = "两个版本的用例与参照一致" if status else "未通过双版本核对，禁止提交"
    folder = home / "work" / job / "tool"
    require(
        not (home / "personal.sqlite3").exists() or (home / "work" / ".release-workspace").is_file(),
        "请使用独立研究目录",
    )
    (home / "work").mkdir(parents=True, exist_ok=True)
    (home / "work" / ".release-workspace").touch(exist_ok=True)
    with database(home / "personal.sqlite3") as s:
        team.setup(s, ["本机维护程序"], "跟踪公开发行变化，生成可复核的兼容补丁。")
        # Keep the independent receipts with the deliverable even if the source cache moves.
        folder.mkdir(parents=True, exist_ok=True)
        for filename in (
            "evidence.json",
            "program.json",
            "decision.json",
            "old.json",
            "new.json",
            "report.json",
        ):
            part = folder / filename
            if not part.exists():
                with part.open("xb") as fp:
                    fp.write((receipts / filename).read_bytes())
            require(
                part.read_bytes() == (receipts / filename).read_bytes(), "changed workspace evidence"
            )
        if s.last("work_order", job):
            require(
                s.last("work_event", job)["report"] == workshop.digest(report),
                "changed registered result",
            )
            inspect_files(folder, report)
            return
        require(not s.last("project", key), "project already exists")
        for part, path in paths.items():
            target = folder / path.name
            if not target.exists():
                with target.open("xb") as fp:
                    fp.write(path.read_bytes())
        inspect_files(folder, report)

        def write(op, **params):
            return execute(s, dict(op=op, role=1, key=key, **params))

        p = write(
            "project",
            title=f"{name} · 兼容性维护",
            version=old,
            goal=f"在保留 {old} 原有测试结果的条件下，核对能否兼容 {new} 的维护者用例。",
        )
        failure = f"{old} 在 {new} 测试上有 {mismatch['failed']} 项失败。"
        for stage, proof in enumerate(
            (failure, source["index"], f"定位到 {len(report['modules'])} 个实现文件。", verdict), 1
        ):
            scope = (
                dict(
                    value="为无法直接升级的项目保留兼容候选",
                    alternative="优先直接升级上游版本",
                    displaced="暂缓其他兼容性任务",
                    why_now="维护者用例已变化",
                    stop="任一套用例未通过即停止",
                    salvage="上游来源与失败定位",
                    cost="两次隔离验证，不调用模型",
                    test="逐一核对用例集合及结果",
                    minutes=max(1, int((offer["diagnosis"] + report["seconds"]) / 60) + 1),
                )
                if stage == 1
                else {}
            )
            p = write("advance", expected=p["id"], stage=stage, version=old, proof=proof, **scope)
        write(
            "note",
            kind="evidence",
            expected=p["id"],
            message=f"{failure}{verdict}。来源 {source['index']}",
        )
        write(
            "note",
            kind="proposal",
            expected=p["id"],
            message="程序根据维护者公开改动生成兼容补丁。请独立核对实际使用场景、许可和回退范围。尚无成员复核或本人验收。",
        )
        scope = dict(project=name, version=old, sha256=report["files"]["original"][1])
        s.put(
            "work_order",
            job,
            project=key,
            version=p["id"],
            goal=s.last("project", key)["goal"],
            scope=scope,
            budget=1,
            lanes=["tool"],
            members=[],
            compare=False,
            requests=0,
            started=time.time(),
            upstream=dict(
                index=source["index"],
                repo=source["repo"],
                versions=source["versions"],
                failed=mismatch["failed"],
                plan=report["plan"],
                modules=report["modules"],
                edits=report["edits"],
                original=offer["checks"]["original"]["run"]["passed"],
                observed=mismatch["passed"],
                reference=offer["checks"]["reference"]["run"]["passed"],
                checks={
                    k: {
                        field: v.get(field)
                        for field in ("passed", "skipped", "failed", "errors", "blocked")
                    }
                    for k, v in report["tests"].items()
                },
            ),
        )
        s.put(
            "work_event",
            job,
            lane="tool",
            index=0,
            passed=status,
            files=report["files"],
            suite=("有跳过" if any(x.get("skipped") for x in report["tests"].values()) else "通过")
            if status
            else "未通过",
            seconds=report["seconds"],
            report=workshop.digest(report),
        )
        s.put("work_state", job, state="done", elapsed=round(report["seconds"] + offer["diagnosis"], 3))


def previous_runs(root):
    """Read only previously committed evidence, never unverified proposals or pending tasks."""
    home = root / "workspace"
    db = home / "personal.sqlite3"
    if not db.exists():
        return []
    previous = []
    with database(db) as s:
        for item in s.get("work_order"):
            if (
                not item.get("upstream")
                or not re.fullmatch("[a-f0-9]{32}", item["key"])
                or s.last("work_source_change", item["key"])
            ):
                continue
            event = s.last("work_event", item["key"])
            if not event:
                continue
            # Match the recorded report digest, not directory recency or the package's name.
            dirs = list((root / "proposals").glob(item["key"] + "*"))
            if len(dirs) != 1:
                continue
            try:
                report, _, _ = verified(dirs[0])
                if workshop.digest(report) == event["report"] and event["passed"] == report["passed"]:
                    previous.append(report)
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return previous


def reassess(root, snapshot):
    """A changed source is a reason to review, never permission to rewrite a past result."""
    db = root / "workspace" / "personal.sqlite3"
    if not db.exists():
        return []
    manifest = workshop.load(snapshot)
    rows = {x["project"]: x for x in manifest["results"] if x.get("current") and x.get("index_sha256")}
    changed = []
    with database(db) as s:
        for order in s.get("work_order"):
            past = order.get("upstream")
            row = rows.get(order["scope"]["project"])
            if not past or not row or s.last("work_source_change", order["key"]):
                continue
            if row["current"] == past["versions"][-1] and (
                not row.get("stamp") or row["stamp"][:32] == order["key"]
            ):
                continue
            change = s.put(
                "work_source_change",
                order["key"],
                upstream=row["current"],
                source=row["index_sha256"],
                observed=manifest["at"],
            )
            changed.append(change["id"])
            p = s.last("project", order["project"])
            if p:
                team.notify(
                    s,
                    p["owner"],
                    p["key"],
                    str(change["id"]),
                    "维护者的发行文件或版本已变化，请核对原候选。",
                    origin="release_change",
                )
    return changed


def process(root, snapshot, assets, exclusions, budget=2, workers=1):
    integer(budget, 1, 4)
    integer(workers, 1, 2)
    tools = checks.harness(assets)
    index = (
        project_pool.merge(exclusions)
        if exclusions
        else dict(names=[], archives=[], shapes=[], small=[], unresolved=[])
    )
    require(workshop.digest(index) == workshop.load(snapshot)["history"], "exclusion history changed")
    offers = opportunities(snapshot, tools)
    prior = previous_runs(root)
    output = []
    for offer in offers[:budget]:
        row = offer["source"]
        target = root / "proposals" / row["stamp"]
        require(not (root / "STOP").exists(), "stopped")
        if not target.exists():
            try:
                deliver(offer, root, tools, index, prior, workers)
            except (ValueError, SyntaxError, RecursionError) as error:
                save(target / "blocked.json", dict(reason=str(error)[:180]))
        if not (target / "report.json").exists():
            output.append(dict(project=row["project"], status="incomplete", folder=target.name))
            continue
        report, source, _ = verified(target)
        require(source == offer, "prior diagnosis changed")
        present(root / "workspace", target)
        if report not in prior:
            prior.append(report)
        output.append(
            dict(
                project=row["project"], passed=report["passed"], folder=target.name, plan=report["plan"]
            )
        )
    return output


def cycle(root, assets, exclusions, *, limit=25, budget=2, workers=1, snapshot=None):
    root = root.resolve()
    integer(budget, 1, 4)
    integer(workers, 1, 2)
    lock = work_records.reserve(root)
    require(lock is not None, "another release check is running")
    with closing(lock):
        require(not (root / "STOP").exists(), "stopped")
        if snapshot is None:
            checks.harness(assets)
            snapshot = upstream.watch(root, exclusions, limit)
            reassess(root, snapshot)
        else:
            require(re.fullmatch(r"watch-\d+T\d+Z\.json", snapshot), "watch filename")
            snapshot = root / snapshot
        if not any(x["status"] == "candidate" for x in workshop.load(snapshot)["results"]):
            return []
        checks_folder = root / snapshot.stem.replace("watch-", "check-")
        if not checks_folder.exists():
            checks.discover(snapshot, assets, budget=budget)
        require((checks_folder / "summary.json").is_file(), "incomplete diagnosis, no automatic replay")
        return process(root, snapshot, assets, exclusions, budget, workers)


def monitor(root, assets, exclusions, *, rounds=1, interval=24, **options):
    """An explicit foreground watch. No OS schedule, no model calls and no implicit replay."""
    integer(rounds, 1, 31)
    integer(interval, 1, 168)
    require(
        rounds == 1 or options.get("snapshot") is None,
        "a frozen snapshot is a single offline operation",
    )
    results = []
    for i in range(rounds):
        if i:
            until = time.monotonic() + 3600 * interval
            while time.monotonic() < until:
                if (root / "STOP").exists():
                    return results
                time.sleep(min(10, max(0, until - time.monotonic())))
        results.extend(cycle(root, assets, exclusions, **options))
    return results


def audit(root):
    """Verify actual deliveries without executing a wheel, fetching data or changing a decision."""
    home = root / "workspace"
    db = home / "personal.sqlite3"
    require(db.is_file(), "no workspace")
    origins = {}
    for snap in sorted(root.glob("watch-*.json")):
        source = workshop.load(snap)
        folder = root / snap.stem.replace("watch-", "check-")
        if not (folder / "protocol.json").exists():
            continue
        protocol = workshop.load(folder / "protocol.json")
        require(protocol["snapshot"] == workshop.digest(source), "changed source selection")
        for row in source["results"]:
            if row["status"] == "candidate":
                require(row["stamp"] == workshop.digest(row["files"]), "source manifest changed")
                origins[row["stamp"]] = (row, folder)
    registrations = {}
    results = []
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        s = Store(conn, utc())
        for order in s.get("work_order"):
            if not order.get("upstream"):
                continue
            job = order["key"]
            require(re.fullmatch("[a-f0-9]{32}", job), "job id")
            dirs = list((root / "proposals").glob(job + "*"))
            require(len(dirs) == 1 and dirs[0].name in origins, "missing study")
            report, offer, _ = verified(dirs[0])
            row, folder = origins[dirs[0].name]
            require(
                row == offer["source"]
                and row["stamp"][:32] == job
                and row["project"] == report["project"],
                "wrong origin",
            )
            require(re.fullmatch("[a-zA-Z][a-zA-Z0-9._-]{1,62}", row["project"]), "project key")
            for asset in row["files"].values():
                upstream.read_asset(root / "objects", asset)
            for key, value in offer["checks"].items():
                require(key in ("original", "reference", "observed"), "unknown check")
                require(
                    workshop.load(folder / row["project"] / (key + ".json")) == value,
                    "changed baseline receipt",
                )
            event = s.last("work_event", job)
            require(
                event["report"] == workshop.digest(report)
                and event["files"] == report["files"]
                and event["passed"] == report["passed"]
                and order["scope"]["sha256"] == event["files"]["original"][1],
                "workspace receipt changed",
            )
            stored, _, _ = verified(home / "work" / job / "tool")
            require(stored == report, "workspace study changed")
            plan = report["plan"]
            if plan["workers"] > 1:
                previous = registrations.get(plan["evidence"])
                require(
                    previous
                    and previous["passed"]
                    and previous["project"] == plan["learned_from"]
                    and schedule([previous], report, 2) == plan,
                    "unverified transfer",
                )
            registrations[workshop.digest(report)] = report
            results.append(
                dict(
                    project=row["project"],
                    versions=row["versions"],
                    candidate=event["id"],
                    passed=event["passed"],
                    stale=bool(s.last("work_source_change", job)),
                    reference_failures=offer["checks"]["observed"]["run"]["failed"],
                    validation=report["wall"],
                    workers=plan["workers"],
                    learned_from=plan.get("learned_from"),
                    model_requests=sum(
                        1 for seat in s.get("work_dispatch") if seat["key"].startswith(job + ":")
                    ),
                )
            )
    return results
