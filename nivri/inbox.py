"""Project receipts determine the visible queue without mutating past notifications."""

from .growth import deadline, moment
from .learning import PROMPTS, current_practice, independent, releases

PRACTICE_MESSAGE = "本人练习待复测，换一个输入验证"


def practice_candidate(row):
    return (
        row.get("origin") in (None, "notice")
        and not row.get("urgent")
        and row["subject"].startswith("practice.")
        and row["message"] == PRACTICE_MESSAGE
    )


def inspected(s):
    return {i for check in s.get("inspection", "team") for i in check.get("signals", [])}


def legacy_practice(s, row, inspection_ids=None):
    return practice_candidate(row) and row["id"] in (
        inspection_ids() if inspection_ids else inspected(s)
    )


def linked_retests(items):
    links = {}
    for child in items.values():
        parent = items.get(child.get("retest_of"))
        if not parent or not independent(parent) or not independent(child):
            continue
        if any(
            parent.get(k) != child.get(k)
            for k in ("role", "key", "project", "project_version", "level")
        ):
            continue
        if parent["id"] < child["id"] and moment(child) >= deadline(parent):
            links.setdefault((parent["role"], "practice." + parent["key"], str(parent["id"])), child)
    return links


def legacy_reflection(s, row):
    """A prior cycle is identified by a reflect event, never a project or note ID."""
    if row.get("origin") not in (None, "notice") or row.get("urgent"):
        return False
    period = row["subject"].removeprefix("review.")
    if (
        not row["subject"].startswith("review.")
        or period not in PROMPTS
        or row["message"] != PROMPTS[period]
    ):
        return False
    ref = row["revision"]
    if ref == "0":
        return True
    if not (
        ref.isascii()
        and ref.isdecimal()
        and len(ref) <= 10
        and not ref.startswith("0")
        and int(ref) < row["id"]
    ):
        return False
    prev = next(s.get("reflect", f"{row['role']}.{period}", entry_id=int(ref)), None)
    return bool(prev and prev["role"] == row["role"])


def external_message(ref):
    return f"协作记录 #{ref} 有变化。由负责人回原收件箱核对，处理后在来源处登记。"


def legacy_external(s, row):
    """Old mirrors used the same notice key as local requests and urgent discoveries."""
    ref = row["revision"]
    if (
        row.get("origin") not in (None, "notice")
        or row.get("urgent")
        or not (0 < len(ref) <= 20 and ref.isascii() and ref.isdecimal())
        or ref.startswith("0")
        or row["subject"] != "external." + ref
        or row["message"] != external_message(ref)
    ):
        return False
    # A request quoting the fixed text is still local. It immediately precedes its signal.
    if int(ref) == row["id"] - 1 and int(ref) <= 10**9:
        note = s.by_id("note", int(ref))
        if (
            note
            and note["key"] == row["subject"]
            and note.get("note_type") == "request"
            and note.get("role") == row["role"]
            and note.get("message") == row["message"]
        ):
            return False
    return True


def _source(row, projects, reviews):
    # Version 0.1 inserted a notice immediately after its project/review, in one transaction.
    # Require the complete legacy signature. A shared subject alone never implies closure.
    ref = row["revision"]
    if not ref.isascii() or not ref.isdecimal() or len(ref) > 19:
        return None, None
    key = row["subject"]
    origin = row.get("origin")
    idx = int(ref)
    if origin is None and row["id"] != idx + 1:
        return None, None
    if origin in (None, "review_request"):
        p = projects.get(idx)
        if (
            p
            and p["key"] == key
            and p["stage"] == 5
            and (origin or row["message"] == p["title"] + " · 待独立复核")
        ):
            return p, None
    if origin in (None, "review_result"):
        review = reviews.get(idx)
        if review and review["key"] == key and review["owner"] == row["role"]:
            p = projects.get(review["round"])
            if (
                p
                and p["key"] == key
                and p["stage"] == 5
                and (origin or row["message"] == p["title"] + " · 复核结果 " + review["result"])
            ):
                return p, review
    return None, None


def inbox(s, practice=None):
    checked = links = None
    projects = {p["id"]: p for p in s.get("project")}
    scopes = releases(projects.values())
    advances = {p["previous"]: p for p in projects.values() if p.get("previous")}
    reviews = {r["id"]: r for r in s.get("review")}
    first = {}
    following = {}
    previous = {}
    for r in reviews.values():
        stage = r["round"]
        first.setdefault(stage, r)
        if stage in previous:
            following[previous[stage]["id"]] = r
        previous[stage] = r
    resolved = {r["ticket"]: r for r in s.get("resolved")}
    retired = {(r["role"], f"memory.{r['target']}"): r for r in s.get("retire")}
    active = []
    archive = []
    for row in s.get("signal"):
        if legacy_external(s, row):
            row["origin"] = "external"
        elif legacy_reflection(s, row):
            row["origin"] = "reflection"
        elif practice_candidate(row):
            if checked is None:
                checked = inspected(s)
            if row["id"] in checked:
                row["origin"] = "practice"
        p, r = _source(row, projects, reviews)
        reason = "已处理"
        # Old reflect commands could emit an unrelated closure for a project.
        # Keep that history but derive the visible status from project receipts.
        receipt = None if p else resolved.get(row["id"])
        if not receipt and row.get("origin") == "practice":
            if links is None:
                if practice is None:
                    practice = {x["id"]: x for x in s.get("practice")}
                links = linked_retests(practice)
            follow = links.get((row["role"], row["subject"], row["revision"]))
            if follow and row["id"] < follow["id"] and moment(follow) <= s.now:
                reason = "已登记复测"
                receipt = dict(
                    id=follow["id"], at=follow["at"], proof="已关联本人登记的延迟变式，未判定能力提升"
                )
            elif row["revision"].isdecimal() and len(row["revision"]) <= 18:
                old = practice.get(int(row["revision"]))
                if (
                    old
                    and old["role"] == row["role"]
                    and row["subject"] == "practice." + old["key"]
                    and old.get("project") in scopes
                    and not current_practice(old, scopes)
                ):
                    # The owner still owns this notice. A version change is not a receipt.
                    row["prior_release"] = True
        if not receipt and row["revision"] in ("recheck", "conflict"):
            match = retired.get((row["role"], row["subject"]))
            if match and match["id"] > row["id"]:
                reason = "原记忆已停用"
                receipt = dict(match, proof="对应记录已停用，需复查的旧值不再生效")
        if p:
            row.update(
                origin="review_result" if r else "review_request", version=p["version"], round=p["id"]
            )
            if not receipt:
                if r:
                    receipt = following.get(r["id"])
                    reason = "已有更新的复核"
                else:
                    receipt = first.get(p["id"])
                    reason = "已登记复核"
                if not receipt:
                    receipt = advances.get(p["id"])
                    if receipt:
                        reason = "已交付" if receipt["stage"] == 6 else "已退回修改"
        if receipt:
            archive.append(
                dict(
                    row,
                    closed_by=receipt["id"],
                    closed_at=receipt["at"],
                    reason=reason,
                    proof=receipt.get("proof", "原记录未附依据"),
                )
            )
        else:
            active.append(row)
    archive.sort(key=lambda r: (r["closed_by"], r["id"]), reverse=True)
    return active, archive
