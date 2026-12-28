"""Owner-only academic term report. No model calls, file reads or learning credits."""

import re
from collections import Counter

from .evidence import locator as normalize
from .growth import USES
from .opportunity_review import label, locator
from .receipt_chain import ordered, stamp
from .store import digest, fields, integer, require

PLAN = "term_plan"
POSITION = re.compile(r"[A-Z][1-9][0-9]*#[1-9][0-9]*")
BAD = "请核对学期、期初目标、原始成果及各用途的独立依据。"


def _window(d):
    fields(d, "start end")
    a, b = stamp(d["start"]), stamp(d["end"])
    require(a < b, BAD)
    return a, b


def _register(s, d):
    require(set(d) == {"op", "key", "start", "end", "goals"} and not s.last(PLAN, d["key"]), BAD)
    a, b = _window(d)
    require(s.now < a, BAD)
    for existing in s.get(PLAN):
        start, end = _window(existing)
        require(b <= start or end <= a, BAD)
    goals = d["goals"]
    require(type(goals) is list and 1 <= len(goals) <= 50, BAD)
    prior = set()
    for g in goals:
        require(type(g) is dict and set(g) == {"project", "use", "target"} and g["use"] in USES, BAD)
        fields(g, "project target")
        key = (label(g["project"]), g["use"])
        require(key not in prior, BAD)
        prior.add(key)
    return s.put(
        PLAN,
        d["key"],
        start=d["start"],
        end=d["end"],
        goals=goals,
        seal=digest([d["key"], d["start"], d["end"], goals]),
    )


def _signed(s, project):
    delivery = project if project["stage"] == 6 else s.by_id("project", project["previous"])
    require(project["stage"] in (6, 7) and delivery and delivery["stage"] == 6, BAD)
    probe = s.by_id("project", delivery["previous"])
    review = s.by_id("review", delivery["review_id"])
    require(
        probe
        and review
        and probe["stage"] == 5
        and review["round"] == probe["id"]
        and project["review_id"] == review["id"]
        and review["result"] == "pass"
        and review["role"] not in (probe["owner"], *probe["contributors"])
        and project["key"] == probe["key"] == review["key"] == delivery["key"]
        and project["version"] == probe["version"] == review["version"] == delivery["version"]
        and project["artifact"] == probe["artifact"] == delivery["artifact"],
        BAD,
    )
    fields(delivery, "proof artifact")
    ordered(probe, review, delivery)
    if project != delivery:
        ordered(delivery, project)
    return [probe, review, delivery]


def _identity(value):
    require(type(value) is str and "://" not in value, "请用稳定的出处编号与证据位置，网址可能改变")
    position = normalize(value).upper()
    if POSITION.fullmatch(position):
        return digest(["position", position])
    return locator(value)


def _roles(w, data):
    material = {_identity(w["source"]), _identity(w["location"])}
    for k in USES:
        basis = data[k + "_basis"]
        if "://" not in basis:
            try:
                material.add(_identity(basis))
            except ValueError:
                # A long explanation or missing placeholder cannot be a register position.
                require(data[k] != "used", BAD)
    time = {_identity(w["log"])} if w["log"] else set()
    receipts = {_identity(v) for v in w["adopted"].values()}
    return material, time, receipts


def _separate(left, right):
    require(
        all(not a.intersection(b) for i, a in enumerate(left) for j, b in enumerate(right) if i != j),
        BAD,
    )


def _work(w, data):
    require(
        type(w) is dict
        and set(w) == {"source", "location", "sha256", "prior", "change", "minutes", "log", "adopted"},
        BAD,
    )
    require(type(w["sha256"]) is str and re.fullmatch("[0-9a-f]{64}", w["sha256"]), BAD)
    if integer(w["prior"]):
        locator(w["change"])
    else:
        require(w["change"] == "", BAD)
    if w["minutes"] is not None:
        integer(w["minutes"])
        _identity(w["log"])
    else:
        require(w["log"] is None, BAD)
    adopted = w["adopted"]
    require(type(adopted) is dict and set(adopted) <= {k for k in USES if data[k] == "used"}, BAD)
    roles = _roles(w, data)
    _separate(roles, roles)
    require(
        len(roles[2]) == len(adopted)
        and len({normalize(data[k + "_basis"]) for k in adopted}) == len(adopted),
        BAD,
    )
    for value in adopted.values():
        require(
            len(value) <= 100 and POSITION.fullmatch(value),
            "请给出采用登记的册号和行号，例如 C1#21",
        )


def _parent(s, prior, row):
    # Same-project revisions must go back through implementation. For other
    # projects, use the version that was active when the link was made.
    if prior["key"] != row["key"]:
        previous = s.by_id("project", prior["project_id"])
        at_link = next(
            (
                p
                for p in reversed(list(s.get("project", prior["key"])))
                if p["id"] < row.get("id", float("inf"))
            ),
            None,
        )
        require(
            at_link
            and at_link["stage"] >= 6
            and at_link["review_id"] == previous["review_id"]
            and stamp(at_link["at"]) <= stamp(row["at"]),
            BAD,
        )


def _links(s, p, row, w):
    """One source/version cannot acquire a different body by moving its URL."""
    predecessor = None
    same = False
    related = False
    roles = _roles(w, row)
    for old in s.get("route_review"):
        if old["id"] >= row.get("id", float("inf")):
            break
        last = old.get("term_work")
        if not last:
            continue
        _separate(roles, _roles(last, old))
        related_source = (
            _identity(w["source"]) == _identity(last["source"])
            or _identity(w["location"]) == _identity(last["location"])
            or old["key"] == p["key"]
        )
        identical = last["sha256"] == w["sha256"]
        if identical:
            same = True
            require(w["prior"] == last["prior"] and w["change"] == last["change"], BAD)
        elif related_source:
            require(old["version"] != p["version"], BAD)
            related = True
            predecessor = old
        if w["log"] and last["log"] and _identity(last["log"]) == _identity(w["log"]):
            require(identical and w["minutes"] == last["minutes"], BAD)
        for use, receipt in w["adopted"].items():
            for other, value in last["adopted"].items():
                if _identity(value) == _identity(receipt):
                    require(identical and other == use, BAD)
    if w["prior"]:
        parent = s.by_id("route_review", w["prior"])
        require(parent, BAD)
        _verified(s, parent)
        _parent(s, parent, row)
    if not same:
        if related:
            require(
                predecessor["id"] == w["prior"]
                and _identity(predecessor["term_work"]["source"]) == _identity(w["source"]),
                BAD,
            )
        else:
            require(not w["prior"], BAD)


def _seal(s, project, row, work):
    probe, review, delivery = _signed(s, project)
    person = s.by_id("member", row["member_id"])
    require(person and person["number"] == row["role"] and person["lens"] == 5, BAD)
    require(
        project["key"] == row["key"]
        and project["version"] == row["version"]
        and stamp(project["at"]) <= stamp(row["at"]),
        BAD,
    )
    body = {k: v for k, v in row.items() if k not in ("id", "term_work", "term_seal")}
    return digest([probe, review, delivery, project, person, body, work])


def prepare(s, project, record, work):
    _work(work, record)
    row = dict(record, key=project["key"], at=s.now.isoformat())
    _links(s, project, row, work)
    return dict(term_work=work, term_seal=_seal(s, project, row, work))


def _verified(s, row):
    project = s.by_id("project", row["project_id"])
    require(project and row.get("term_work"), BAD)
    w = row["term_work"]
    _work(w, row)
    ordered(project, row)
    require(row["term_seal"] == _seal(s, project, row, w), BAD)
    return w, _signed(s, project)[-1]


def _goals(goals, items):
    entries = {r["project"]: r for r in items}
    results = []
    for g in goals:
        item = entries.get(g["project"])
        use = g["use"]
        achieved = bool(item and use in item["adopted"])
        decision = "pending"
        reason = "未核到本学期的独立采用凭据"
        if achieved:
            decision, reason = "keep", "本期采用可核对"
        elif item and use in item.get("unmet", {}):
            missing = item["unmet"][use]
            decision = "stop" if missing["status"] == "unsuitable" else "reduce"
            reason = missing["reason"]
        results.append(dict(g, achieved=achieved, suggestion=decision, reason=reason))
    return results


def _read(s, start, end, goals):
    def before(row):
        at = stamp(row["at"])
        return at < end and at <= s.now

    projects = {p["key"]: p for p in s.get("project") if before(p)}
    latest = {}
    past = set()
    past_uses = set()
    logs = {}
    accepted = {}
    pointers = {}
    unknown_hours = set()
    invalid = []
    for row in s.get("route_review"):
        if not before(row):
            continue
        current = stamp(row["at"]) >= start
        if current:
            latest[row["key"]] = (row, None, None)
        try:
            w, signed = _verified(s, row)
            if w["prior"]:
                _parent(s, accepted[w["prior"]], row)
            accepted[row["id"]] = row
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            if current:
                invalid.append(row["id"])
                pointers.pop(row["key"], None)
            continue
        sha = w["sha256"]
        if stamp(signed["at"]) < start:
            past.add(sha)
        if not current:
            past_uses.update((sha, use) for use in w["adopted"])
        if w["log"]:
            logs.setdefault(_identity(w["log"]), (current, w["minutes"], row["key"]))
        elif current:
            unknown_hours.add(row["key"])
        if current:
            latest[row["key"]] = (row, w, signed)
            uses = pointers.setdefault(row["key"], {})
            for use in USES:
                if row[use] != "used":
                    uses.pop(use, None)
                    continue
                old = uses.get(use)
                basis = row[use + "_basis"]
                if use in w["adopted"]:
                    uses[use] = (signed["id"], basis, row["id"])
                elif old and old[:2] != (signed["id"], basis):
                    uses.pop(use)

    artifacts = set()
    items = []
    added = changes = 0
    # Give a specifically planned use precedence over a duplicate record.
    wanted = {(g["project"], g["use"]) for g in goals}
    candidates = {}
    minutes = Counter()
    for current, value, project_key in logs.values():
        if current:
            minutes[project_key] += value
    for row, w, signed in latest.values():
        key = row["key"]
        item = dict(
            project=key,
            record=row["id"],
            version=row["version"],
            kind="unverified",
            adopted=[],
            evidence={},
            minutes=minutes[key] if w and key not in unknown_hours else None,
        )
        items.append(item)
        if not w:
            continue
        project = projects.get(key)
        if not project or project.get("review_id") != signed["review_id"] or project["stage"] < 6:
            item["kind"] = "withdrawn"
            continue
        sha = w["sha256"]
        if sha in artifacts:
            kind = "alias"
        elif sha in past:
            kind = "carryover"
        elif w["prior"]:
            kind = "revision"
            changes += 1
        else:
            kind = "new"
            added += 1
        artifacts.add(sha)
        item.update(
            kind=kind,
            displaced=row["displaced"],
            next_check=row["next_check"],
            prior=w["prior"],
            change=w["change"],
            delivery=signed["id"],
            unmet={},
        )
        for use in USES:
            identity = (sha, use)
            if use in pointers[key] and identity not in past_uses:
                previous = candidates.get(identity)
                if not previous or (key, use) in wanted and (previous["project"], use) not in wanted:
                    candidates[identity] = item
            elif row[use] != "used":
                item["unmet"][use] = dict(status=row[use], reason=row[use + "_basis"])
    for (_, use), item in candidates.items():
        item["adopted"].append(use)
        item["evidence"][use] = dict(
            record=pointers[item["project"]][use][2],
            basis=use + "_basis",
            receipt="term_work.adopted." + use,
        )
    known = sum(minutes.values())
    timed = (
        bool(latest)
        and not invalid
        and not unknown_hours
        and all(g["project"] in latest for g in goals)
    )
    results = _goals(goals, items)
    complete = [sum(g["achieved"] for g in results), len(results)] if goals and s.now >= end else None
    return dict(
        new_artifacts=added,
        revisions=changes,
        adopted_uses=len(candidates),
        items=items,
        goals=results,
        completion=complete,
        known_minutes=known,
        human_minutes=known if timed else None,
        unverified=invalid,
        closed=s.now >= end,
        applied=False,
        field_evidence=False,
    )


def report(s, d):
    fields(d, "key")
    if d["op"] == PLAN:
        return _register(s, d)
    p = s.last(PLAN, d["key"])
    if p:
        require(
            set(d) == {"op", "key", "expected"}
            and integer(d["expected"], 1) == p["id"]
            and p["seal"] == digest([p["key"], p["start"], p["end"], p["goals"]]),
            BAD,
        )
        a, b = _window(p)
        require(stamp(p["at"]) < a, BAD)
        return _read(s, a, b, p["goals"])
    require(set(d) == {"op", "key", "start", "end"}, BAD)
    return _read(s, *_window(d), [])
