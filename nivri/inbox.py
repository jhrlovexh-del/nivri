"""Project receipts determine the visible queue without mutating past notifications."""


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


def inbox(s):
    projects = {p["id"]: p for p in s.get("project")}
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
        p, r = _source(row, projects, reviews)
        reason = "已处理"
        receipt = resolved.get(row["id"])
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
