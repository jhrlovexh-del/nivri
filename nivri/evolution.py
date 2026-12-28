"""Owner-side adaptation from live receipts. No source text leaves the project."""

from collections import defaultdict
from dataclasses import dataclass

from . import attempts, drills, handoff
from .store import digest, integer, require


@dataclass(frozen=True)
class Recipe:
    code: str
    title: str
    text: str
    review: bool = False
    version: int = 1


# The engine chooses a bounded change, never copies an untrusted reply into instructions.
RECIPES = {
    "fields": Recipe(
        "fields",
        "JSON 可读，但字段不符合约定",
        "按约定逐项核对键名和类型。数字和布尔值不用引号。允许空值的字段也必须保留键名。",
    ),
    "format_error": Recipe(
        "json",
        "回信未满足 JSON 要求",
        "提交前逐个检查键名和字符串的双引号。确认没有重复键、额外文字或换行。",
    ),
    "over_budget": Recipe(
        "sum",
        "同日分段漏算或超时",
        "按日期列出各段用时。同一天的分段相加，合计只算一次。超出上限就说明先做哪一步、其余移到哪天。",
    ),
    "wrong_limit": Recipe(
        "limit",
        "把计划当成可用时间",
        "分开写本人确认的每日上限和本次计划。上限只能从本次选入的资料读取，不能沿用旧值。",
    ),
    "withheld": Recipe(
        "basis", "缺少独立时间依据", "先核对本人单独提供的每日上限。不要从作者的自述推断上限。", True
    ),
    "unverified": Recipe(
        "label",
        "缺少可核对的标注",
        "分别标注作者声称的上限和实际计划用时。找不到的字段留空并说明原因。",
        True,
    ),
    "annotation_mismatch": Recipe(
        "match",
        "标注与原文不一致",
        "逐句核对原文，标出作废、举例和有效的值。按日计算最高用时，再分别标注上限和计划。",
        True,
    ),
    "ambiguous": Recipe(
        "clarify",
        "时间口径有歧义",
        "用明确日期和分钟数分项列出上限、各段与合计。把旧方案和示例分开写。",
    ),
    "fail": Recipe(
        "test",
        "结论没通过独立复核",
        "先写可复现的验证步骤和通过条件，再给一个能推翻结论的反例及实测结果。无法验证的部分请明确标出。",
    ),
    "unknown": Recipe(
        "evidence",
        "缺少判断所需的证据",
        "逐条说明结论依据、适用范围和未验证的假设，注明最省时的补证步骤。",
    ),
}


def _failure(row):
    if row["status"] == "format_error" and not row["parent"]:
        if row["format_check"]["syntax"]:
            return RECIPES["fields"]
        return RECIPES["format_error"]
    if not row["parent"] or not row["reply"] or row["status"] in ("stale", "disputed", "cancelled"):
        return None
    if row["budget_check"] in RECIPES:
        return RECIPES[row["budget_check"]]
    return RECIPES.get(row["reply"]["result"])


def _sample(s, row):
    msg = s.by_id("note", row["note"])["message"]
    return attempts.family(msg)


def _pairs(s, rows, reviews):
    """Pair once with a completed, unassisted execution of the exact same input."""
    controls, pairs = {}, {}
    for row in rows:
        if (
            row["parent"]
            or not row["reply"]
            or row["status"] in ("stale", "disputed", "cancelled", "failed")
        ):
            continue
        scope = digest(
            [
                row["project_id"],
                row["member_id"],
                row.get("binding_id"),
                s.by_id("note", row["note"])["message"],
                row["memory_ids"],
                row.get("json_object"),
                row.get("json_version"),
                row.get("json_fields"),
            ]
        )
        result, stamp = "pending", None
        if row["status"] == "format_error":
            result, stamp = "fail", row["reply"]["id"]
        elif reviews[row["id"]]:
            last = reviews[row["id"]][-1]
            if last["status"] == "accepted":
                result, stamp = "accepted", last["accepted"]
            elif last["status"] == "fail":
                result, stamp = "fail", last["reply"]["id"]
        if not row.get("lesson"):
            controls[scope] = (row["id"], result, stamp)
        elif scope in controls:
            control, before, at = controls.pop(scope)
            if at and at < row["id"]:
                pairs[row["id"]] = dict(control=control, trial=row["id"], before=before, after=result)
    return pairs


def lessons(s, rows):
    """Project live history into one method per cause, with distinct trials and rollback."""
    registry = {}
    reviews = defaultdict(list)
    trials = defaultdict(list)
    for row in rows:
        if row["parent"]:
            reviews[row["parent"]].append(row)
        if row.get("lesson"):
            trials[row["lesson"]["source"]].append(row)
        method = _failure(row)
        if not method:
            continue
        budget = row["source_budget"] if row["budget_check"] else None
        if row["budget_check"] and not budget:
            # No usable time authority. There is nothing the next task may inherit.
            continue
        key = row["project_id"], method.code, budget
        group = registry.setdefault(key, (method, []))
        group[1].append(row)
    pairs = _pairs(s, rows, reviews) if trials else {}
    result = []
    for (project, code, budget), (method, failures) in registry.items():
        first = failures[0]
        source = first["id"]
        switch = s.last("lesson_switch", str(source))
        original = s.by_id("note", first["note"])["message"]
        initial = attempts.family(original)
        ledger = []
        wins, repairs, repeats, used = set(), set(), set(), set()
        evidence = []
        setbacks = {}
        for trial in trials[source]:
            if trial["lesson"]["version"] != method.version or trial["lesson"]["text"] != method.text:
                continue
            outcomes = (
                [trial]
                if trial["parent"] or trial["status"] == "format_error"
                else reviews[trial["id"]]
            )
            ledger.append(attempts.record(s, original, trial, outcomes))
            if not trial["reply"] or trial["status"] in ("stale", "disputed", "cancelled"):
                continue
            used.add(trial["id"])
            if trial["reply"]["result"] == "failed":
                continue
            sample = _sample(s, trial)
            for check in outcomes:
                if check["status"] in ("stale", "disputed", "cancelled") or not check["reply"]:
                    continue
                evidence.append(check["id"])
                if _failure(check) == method:
                    repeats.add(check["reply"]["id"])
                elif check["status"] in ("fail", "format_error"):
                    setbacks[check["id"]] = check["reply"]["id"]
                if check["status"] == "accepted":
                    # A retry of the same prompt, even on a fresh ticket, isn't transfer.
                    (repairs if sample == initial else wins).add(sample)
        comparisons = [pairs[key] for key in sorted(used) if key in pairs]
        last_bad = max(repeats.union(setbacks.values()), default=0)
        enabled = (not switch or switch["enabled"]) and last_bad < (switch["id"] if switch else 1)
        revision = digest(
            [
                source,
                method.version,
                method.text,
                switch and switch["id"],
                sorted(used),
                ledger,
                evidence,
                comparisons,
                sorted(setbacks),
                [x["id"] for x in failures],
                len(wins),
                len(repairs),
            ]
        )
        result.append(
            dict(
                source=source,
                drill=drills.public(s, source) if budget else None,
                project_id=project,
                note=first["note"],
                budget=budget,
                code=code,
                title=method.title,
                text=method.text,
                review=method.review,
                version=method.version,
                failures=[x["id"] for x in failures],
                used=len(used),
                counts=attempts.totals(ledger),
                attempts=ledger,
                transfer=None,  # Ordinary handoffs are never a sealed transfer test.
                wins=len(wins),
                repairs=len(repairs),
                recurrences=len(repeats),
                setbacks=sorted(setbacks),
                pairs=comparisons,
                evidence=evidence,
                enabled=enabled,
                revision=revision,
            )
        )
    return result


def _find(s, source):
    key = integer(source, 1)
    row = next((v for v in lessons(s, handoff.rows(s)) if v["source"] == key), None)
    require(row, "提示依据已变化，请重新选择")
    return row


def attach_lesson(s, item, source, review, ids, budget, job):
    v = _find(s, source)
    require(
        v["enabled"] and v["project_id"] == item["project_id"] and v["review"] == review,
        "提示已暂停或不适合当前任务",
    )
    require(v["code"] != "json" or job.get("json_object"), "请先选择单行 JSON 对象格式")
    require(v["code"] != "fields" or job.get("json_fields"), "请先约定 JSON 字段")
    if v["budget"]:
        require(
            (budget == v["budget"] if review else v["budget"] in ids), "请单独选择同一份有效时间依据"
        )
    return {k: v[k] for k in ("source", "code", "version", "text")}


def switch_lesson(s, d):
    require(
        set(d) == {"op", "source", "enabled", "expected"} and type(d["enabled"]) is bool, "请核对操作"
    )
    v = _find(s, d["source"])
    require(v["revision"] == d["expected"] and v["enabled"] != d["enabled"], "提示状态已变化，请刷新")
    return s.put("lesson_switch", str(v["source"]), enabled=d["enabled"], revision=d["expected"])
