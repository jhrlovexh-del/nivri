"""Identify a specific repeated failure. No background work, learned grants, or automatic adoption."""

import re
from collections import defaultdict
from datetime import datetime, timedelta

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
    """Find a minimal conjunction excluding all known controls. No claim of causation."""
    if len(failures) < 2 or len(controls) < 2:
        return []
    from itertools import combinations

    common = sorted(set.intersection(*(set(_features(r).items()) for r in failures)))
    for size in range(1, len(common) + 1):
        candidates = [
            c for c in combinations(common, size) if not any(_predicate(c, r) for r in controls)
        ]
        if candidates:
            return [list(part) for part in candidates[0]] if len(candidates) == 1 else []
    return []


def tracking(s, jobs):
    """Only later, distinct tasks from the same revision can challenge the frozen rule."""
    entries = {}
    for row in s.get("probe_feedback"):
        if row["decision"] == "review" and row.get("rule"):
            entries[row["key"]] = row
    results = []
    latest = {j["key"]: j for j in jobs}
    for item in list(entries.values())[-5:]:
        current = s.last("project", item["project"])
        expired = (
            not current
            or item["revision"] != current["id"]
            or s.now - datetime.fromisoformat(item["at"]) >= timedelta(days=7)
        )
        rows = [
            j
            for j in latest.values()
            if j["project_id"] == item["revision"]
            and j["id"] > item["id"]
            and j["note"] > item["id"]
            and j["status"] in (item["state"], *CONTROLS)
        ]
        wrong = [r["id"] for r in rows if _predicate(item["rule"], r) and r["status"] != item["state"]]
        missed = [
            r["id"] for r in rows if not _predicate(item["rule"], r) and r["status"] == item["state"]
        ]
        results.append(
            dict(
                project=item["project"],
                checked=len(rows),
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
        ids = sorted(row["id"] for row in group)
        expires = min(datetime.fromisoformat(r["at"]) for r in group) + timedelta(days=7)
        controls = [
            j
            for j in latest.values()
            if j["project_id"] == revision
            and j["status"] in CONTROLS
            and datetime.fromisoformat(j["at"]) >= cutoff
        ]
        rule = distinguish(group, controls)
        title, question = FAILURES[state]
        offers.append(
            dict(
                source=token,
                revision=revision,
                project=project,
                title=title,
                ids=ids[-5:],
                count=len(ids),
                until=expires.date().isoformat(),
                check=question,
                rule=rule,
                controls=len(controls),
                state=state,
                snapshot=digest([token, ids, rule, [c["id"] for c in controls]]),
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
        and report["version"] == 1
        and report["task"] in TASKS,
        fail,
    )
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
            if arm == "candidate":
                _hash(row["program"])
    summary = summarize(pairs)
    require(summary == report["summary"], "汇总与分项不符")
    require(summary["failed"] or len(answers) == 1, "不同方法或不同轮次的答案有冲突")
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
    return dict(report, pivots=pivots, decision="stop" if pivots else report["verdict"])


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
        require(not current or job["id"] not in current["ids"], "该项已有线索")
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
    )
