"""Identify a specific repeated failure. No background work, learned grants, or automatic adoption."""

import re
from collections import defaultdict
from datetime import datetime, timedelta

from .replication import materials
from .store import digest, require

OPS = ("probe_report", "keep_report", "probe_feedback", "probe_missed")
TASKS = {
    "pilot": "调试链",
    "held": "留出版本",
    "integration": "相邻版本",
    "rollback": "回退起点",
    "imports": "测试依赖",
}
FAILURES = {
    "expired": ("同一项目反复超时", "分别核对等待和执行时间，先查是否同一轮排队。"),
    "format_error": (
        "同一项目的回件反复未通过格式检查",
        "在已有原件上找最小反例，用相邻正常样例反查。",
    ),
    "failed": ("同一项目多次未交付", "比较失败前最后成功的步骤，优先复用已有可核成果。"),
    "disputed": ("同一项目出现多次来源争议", "分别核对原件与撤回记录，争议解除前暂缓复用。"),
}


def _features(row):
    return {
        "role": str(row["role"]),
        "mode": row.get("mode", "legacy"),
        "stage": "review" if row.get("parent") else "author",
        "memory": "with" if row.get("memory_ids") else "without",
    }


def _predicate(rule, row):
    data = _features(row)
    return all(data[k] == v for k, v in rule)


def distinguish(failures, controls):
    """Keep all shortest explanations that exclude the known controls."""
    if len(failures) < 2 or len(controls) < 2:
        return []
    from itertools import combinations

    common = sorted(set.intersection(*(set(_features(r).items()) for r in failures)))
    for size in range(1, len(common) + 1):
        candidates = [
            c for c in combinations(common, size) if not any(_predicate(c, r) for r in controls)
        ]
        if candidates:
            return [[list(part) for part in group] for group in candidates]
    return []


def _context(row, sample):
    return digest([row["id"], row["project_id"], sample, _features(row), row["deadline"]])


def separate(hypotheses, jobs, samples):
    """Find an existing unopened outcome on which the surviving explanations disagree."""
    from collections import Counter

    if len(hypotheses) < 2:
        return None
    counts = Counter(samples[row["note"]] for row in jobs)
    best = None
    score = 0
    for row in jobs:
        sample = samples[row["note"]]
        if row["status"] not in ("ready", "claimed") or counts[sample] != 1:
            continue
        yes = [h for h in hypotheses if _predicate(h, row)]
        no = [h for h in hypotheses if h not in yes]
        # The smaller side is how many rules either comparable observation would eliminate.
        separation = min(len(yes), len(no))
        if separation > score:
            score = separation
            best = dict(job=row["id"], context=_context(row, sample), expected=yes, alternative=no)
    return best


def revisit(s, item, jobs, samples, expired):
    test = item["challenge"]
    row = next((j for j in jobs if j["id"] == test["job"]), None)
    outcome = "unavailable"
    if expired:
        outcome = "expired"
    elif row and _context(row, samples[row["note"]]) == test["context"]:
        status = row["status"]
        if status in ("ready", "claimed"):
            outcome = "pending"
        elif status == item["state"] == "expired" and (
            datetime.fromisoformat(item["at"]) < datetime.fromisoformat(row["deadline"]) <= s.now
        ):
            outcome = "observed"
        elif (row.get("reply") or {}).get("id", 0) > item["id"]:
            if status in CONTROLS:
                outcome = "other"
            elif status == item["state"]:
                outcome = "observed"
    return dict(
        project=item["project"], title=FAILURES[item["state"]][0], challenge=test, state=outcome
    )


def tracking(s, jobs):
    """Old material cannot validate the rule. Even a repeat can still contradict it."""
    entries = {}
    for row in s.get("probe_feedback"):
        if row["decision"] != "missed":
            entries[row["key"]] = row
    watched = [
        r
        for r in entries.values()
        if r["decision"] == "review" and (r.get("rule") or r.get("challenge"))
    ][-5:]
    if not watched:
        return []
    results = []
    revisions = {item["revision"] for item in watched}
    relevant = [j for j in jobs if j["project_id"] in revisions]
    samples = materials(s, relevant)
    for item in watched:
        current = s.last("project", item["project"])
        scoped = [j for j in relevant if j["project_id"] == item["revision"]]
        expired = (
            not current
            or item["revision"] != current["id"]
            or s.now - datetime.fromisoformat(item["at"]) >= timedelta(days=7)
            or any(j["note"] not in samples for j in scoped)
        )
        if item.get("challenge"):
            results.append(revisit(s, item, scoped, samples, expired))
            continue
        known = {samples.get(j["note"]) for j in scoped if j["note"] <= item["id"]}
        rows = [j for j in scoped if j["id"] > item["id"] and j["status"] in (item["state"], *CONTROLS)]
        fresh = {samples.get(j["note"]) for j in rows} - known - {None}
        wrong = [r["id"] for r in rows if _predicate(item["rule"], r) and r["status"] != item["state"]]
        missed = [
            r["id"] for r in rows if not _predicate(item["rule"], r) and r["status"] == item["state"]
        ]
        results.append(
            dict(
                project=item["project"],
                checked=0 if expired else len(fresh),
                observations=len(rows),
                wrong=wrong,
                missed=missed,
                rule=item["rule"],
                state="expired" if expired else "stop" if wrong or missed else "pending",
            )
        )
    return results


CONTROLS = ("submitted", "accepted", "pass")


def scan(s, jobs):
    groups = defaultdict(list)
    latest = {job["key"]: job for job in jobs}
    if any(
        s.now - datetime.fromisoformat(r["at"]) < timedelta(hours=24) and r["decision"] != "missed"
        for r in s.get("probe_feedback")
    ):
        return None
    cutoff = s.now - timedelta(days=7)
    for job in latest.values():
        if job["status"] in FAILURES and datetime.fromisoformat(job["at"]) >= cutoff:
            groups[job["project"], job["project_id"], job["status"]].append(job)
    offers = []
    for (project, revision, state), group in groups.items():
        if len(group) < 2:
            continue
        token = digest([project, revision, state])
        prior = s.last("probe_feedback", token)
        if prior and datetime.fromisoformat(prior["at"]) >= cutoff:
            continue
        current = s.last("project", project)
        if not current or current["id"] != revision:
            continue
        relevant = [j for j in jobs if j["project_id"] == revision]
        samples = materials(s, relevant)
        if any(j["note"] not in samples for j in relevant):
            continue
        # Count each input once, but keep all rows in the search for contradictions.
        examples = {samples[j["note"]]: j["id"] for j in group}
        if len(examples) < 2:
            continue
        ids = sorted(row["id"] for row in group)
        expires = min(datetime.fromisoformat(r["at"]) for r in group) + timedelta(days=7)
        controls = [
            j
            for j in latest.values()
            if j["project_id"] == revision
            and j["status"] in CONTROLS
            and datetime.fromisoformat(j["at"]) >= cutoff
        ]
        other = {samples[j["note"]] for j in controls} - examples.keys()
        hypotheses = distinguish(group, controls) if len(other) >= 2 else []
        rule = hypotheses[0] if len(hypotheses) == 1 else []
        challenge = separate(hypotheses, relevant, samples)
        title, question = FAILURES[state]
        offers.append(
            dict(
                source=token,
                revision=revision,
                project=project,
                title=title,
                ids=sorted(examples.values())[-5:],
                count=len(examples),
                observations=len(ids),
                until=expires.date().isoformat(),
                check=question,
                rule=rule,
                controls=len(other),
                challenge=challenge,
                state=state,
                snapshot=digest(
                    [
                        token,
                        ids,
                        rule,
                        challenge,
                        sorted(examples),
                        sorted(other),
                        [c["id"] for c in controls],
                    ]
                ),
            )
        )
    # One visible opportunity, stable on refresh. No notifications or notes.
    return max(offers, key=lambda item: (item["count"], item["ids"][-1]), default=None)


def _duration(n):
    require(type(n) is int and 0 <= n <= 120_000_000_000, "计时超出实验范围")
    return n


def _hash(s, n=64):
    require(type(s) is str and len(s) == n and re.fullmatch("[a-f0-9]+", s), "缺少实验摘要")
    return s


def inspect(report):
    """A local report is untrusted. Recompute the comparison and store only an advisory."""
    from .relations import summarize

    fail = "需要完整的交叉顺序、独立判据和原始计时"
    require(
        type(report) is dict
        and type(report["version"]) is int
        and report["version"] in (1, 2)
        and report["task"] in TASKS,
        fail,
    )
    if report["version"] == 2:
        require(
            report["task"] == "imports"
            and type(report.get("extraction")) is dict
            and set(report["extraction"]) == {"edge_digest", "import_digest"}
            and "implementation" in report,
            fail,
        )
        for value in report["extraction"].values():
            _hash(value)
    else:
        require("extraction" not in report, fail)
    rev = _hash(report["revision"], 40)
    frozen = _hash(report["frozen"])
    count = report["questions"]
    require(
        type(count) is int
        and 1 <= count <= 4096
        and type(report["positives"]) is int
        and 0 <= report["positives"] <= count,
        fail,
    )
    pairs = report["pairs"]
    require(type(pairs) is list and len(pairs) == 4, fail)
    answers = set()
    scans = []
    for pair, first in zip(pairs, ("baseline", "candidate", "candidate", "baseline")):
        require(pair["first"] == first, fail)
        for arm in ("baseline", "candidate"):
            row = pair[arm]
            require(row["method"] == arm and _duration(row["total_ns"]) > 0, fail)
            if "error" in row:
                require("quality" not in row, fail)
                continue
            parts = sum(
                _duration(row[k])
                for k in ("start_io_ns", "load_ns", "prepare_ns", "execute_ns", "verify_ns")
            )
            require(parts == row["total_ns"], fail)
            q = row["quality"]
            require(q["checked"] == count and q["state"] in ("pending", "stop"), fail)
            require(type(q["false_positive"]) is list and type(q["missed"]) is list, fail)
            issues = q["false_positive"] + q["missed"]
            require(
                all(type(i) is int and 0 <= i < count for i in issues)
                and len(issues) == len(set(issues)),
                fail,
            )
            require((q["state"] == "pending") == (not q["false_positive"] and not q["missed"]), fail)
            answers.add(_hash(row["answer"]))
            if report["version"] == 2:
                require(
                    report["task"] == "imports"
                    and {"scan_mode", "import_digest", "edge_digest"} <= row.keys(),
                    fail,
                )
                require(
                    row["scan_mode"] == "walk" or arm == "candidate" and row["scan_mode"] == "derived",
                    fail,
                )
                require(
                    all(
                        _hash(row[k]) == _hash(report["extraction"][k])
                        for k in ("import_digest", "edge_digest")
                    ),
                    "导入位置或关系与参考不符",
                )
                if arm == "candidate":
                    scans.append(row["scan_mode"])
            else:
                require(not {"scan_mode", "import_digest", "edge_digest"}.intersection(row), fail)
            if arm == "candidate":
                _hash(row["program"])
    summary = summarize(pairs)
    require(summary == report["summary"], "汇总与分项不符")
    require(summary["failed"] or len(answers) == 1, "不同方法或不同轮次的答案有冲突")
    evidence = {}
    if report["version"] == 2 and not summary["failed"]:
        require(len(scans) == 4 and len(set(scans)) == 1, "各轮遍历方式不一致")
        evidence = dict(
            scan_mode=scans[0],
            import_digest=report["extraction"]["import_digest"],
            edge_digest=report["extraction"]["edge_digest"],
        )
    name = TASKS[report["task"]]
    identity = _hash(report["implementation"]) if "implementation" in report else None
    source = digest([report["task"], rev, frozen, identity])
    stages = {}
    for arm in ("baseline", "candidate"):
        completed = [p[arm] for p in pairs if "error" not in p[arm]]
        stages[arm] = [
            sum(r[k] for r in completed)
            for k in ("start_io_ns", "load_ns", "prepare_ns", "execute_ns", "verify_ns")
        ]
    return dict(
        source=source,
        implementation=identity,
        label=name,
        **evidence,
        revision=rev,
        questions=count,
        failed=summary["failed"],
        stages=stages,
        saved_ns=summary["saved_ns"],
        totals=summary["total_ns"],
        verdict=summary["verdict"],
        frozen=frozen,
    )


def influence(report):
    """Check if a single observed pair accounts for an otherwise favorable result."""
    values = report["saved_ns"]
    require(
        type(values) is list and len(values) == 4 and all(type(x) is int for x in values),
        "缺少四组原始差值",
    )
    pivots = []
    if report["verdict"] == "recheck":
        for i in range(len(values)):
            rest = values[:i] + values[i + 1 :]
            if sum(rest) <= 0 or sorted(rest)[1] <= 0:
                pivots.append(i + 1)
    return dict(
        report,
        pivots=pivots,
        decision="stop" if pivots or report.get("scan_mode") == "walk" else report["verdict"],
    )


def history(s):
    from .forecast import feedback

    archive = list(s.get("probe_report"))
    rows = []
    newer = set()
    for r in reversed(archive[-8:]):
        label = r["label"]
        expired = s.now - datetime.fromisoformat(r["at"]) >= timedelta(days=7)
        earlier = label in newer
        view = dict(influence(r), expired=expired or earlier, earlier=earlier and not expired)
        if not earlier and not expired:
            group = [x for x in archive if x["label"] == label]
            if len(group) > 1 and group[-2].get("implementation") != r.get("implementation"):
                view["new_method"] = True
            if hint := feedback(group, s.now):
                view["forecast"] = hint
        rows.append(view)
        newer.add(label)
    return rows


def action(s, d):
    op = d["op"]
    if op in ("probe_report", "keep_report"):
        require(set(d) == {"op", "report"}, "仅接受本地实验报告")
        review = inspect(d["report"])
        if op == "probe_report":
            return influence(review)
        old = s.last("probe_report", review["source"])
        if old:
            require(all(old[k] == v for k, v in review.items()), "同一来源已有不同结果，请复查原报告")
            return dict(duplicate=True, id=old["id"])
        return s.put("probe_report", review["source"], **review)
    if op == "probe_missed":
        from .handoff import live, rows

        job = live(s, d["job"])
        require(job["status"] in FAILURES and set(d) == {"op", "job"}, "需定位到已有的失败派工")
        key = digest([job["id"], "missed"])
        require(not s.last("probe_feedback", key), "已登记此例")
        current = scan(s, rows(s))
        require(
            not current
            or current["revision"] != job["project_id"]
            or current["state"] != job["status"]
            or s.now - datetime.fromisoformat(job["at"]) > timedelta(days=7),
            "该项已有线索",
        )
        return s.put("probe_feedback", key, decision="missed", ids=[job["id"]])
    from .handoff import rows

    jobs = rows(s)
    current = scan(s, jobs)
    require(current and d["snapshot"] == current["snapshot"], "线索已失效，请刷新")
    require(
        set(d) == {"op", "snapshot", "decision"}
        and d["decision"] in ("review", "decline", "false_positive"),
        "仅可登记复查意向或驳回",
    )
    return s.put(
        "probe_feedback",
        current["source"],
        decision=d["decision"],
        ids=current["ids"],
        state=current["state"],
        project=current["project"],
        revision=current["revision"],
        rule=current["rule"],
        challenge=current["challenge"] if d["decision"] == "review" else None,
    )
