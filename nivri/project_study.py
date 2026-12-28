"""Attach bounded, reversible local investigations to live project evidence."""

from . import incident
from . import study_formula as checks
from .evidence import notes
from .learning import _current_release, releases
from .store import integer, require

OPS = {"study_run", "study_tool", "study_stop", "study_resume", "study_share", "study_unshare"}
USABLE = {"candidate", "reused", "revised"}


class Ledger:
    """Resolve dependencies in event order. Never revive an older check by deleting its successor."""

    def __init__(self, s):
        self.latest = {}
        self.history = {}
        studies = list(s.get("study"))
        if not studies:
            return
        materials = notes(s)
        scopes = releases(s.get("project"))
        controls = {x["study"]: x for x in s.get("study_control")}
        for row in studies:
            key = row["key"]
            note = materials.get(row["note"])
            version, start = scopes.get(key, (None, 0))
            if row["release"] != start:
                continue
            scope = key, row["schema"]
            self.latest[scope] = row
            control = controls.get(row["id"], {})
            row.update(
                revision=control.get("id", 0),
                shared=control.get("shared", False),
                stopped=control.get("stopped", False),
            )
            self.history[row["id"]] = row
            row["valid"] = False
            if (
                not note
                or note["key"] != key
                or note["version"] != version
                or note.get("withdrawn")
                or note.get("superseded_by")
            ):
                continue
            parsed = checks.parse(note["message"])
            if not parsed or checks.schema(parsed[0]) != row["schema"]:
                continue
            row["names"], row["rows"] = parsed
            if row.get("parent"):
                source = self.history.get(row["parent"])
                if not source or not source["valid"] or source["stopped"]:
                    continue
                if source["key"] != key and (
                    not source["shared"] or source["revision"] != row["permission"]
                ):
                    continue
            row["valid"] = True
        # A shared method superseded in its origin project no longer authorizes other projects.
        for row in self.history.values():
            if row["valid"] and row.get("parent"):
                source = self.history[row["parent"]]
                if not source["valid"] or (
                    source["key"] != row["key"]
                    and source is not self.latest[source["key"], source["schema"]]
                ):
                    row["valid"] = False

    def live(self):
        return [x for x in self.latest.values() if x["valid"]]

    def previous(self, key, schema, names):
        local = self.latest.get((key, schema))
        if local and local["status"] == "practice":
            local = next(
                (
                    item
                    for item in reversed(self.history.values())
                    if item["key"] == key and item["schema"] == schema and item["status"] != "practice"
                ),
                None,
            )
        if local and local["valid"]:
            return local
        if any(
            x["key"] == key and x["schema"] != schema and set(x["names"]) == set(names)
            for x in self.live()
        ):
            return None
        # Never choose arbitrarily between conflicting source projects.
        options = [
            x
            for x in self.live()
            if x["key"] != key
            and set(x["names"]) == set(names)
            and x["shared"]
            and not x["stopped"]
            and x["status"] in USABLE
        ]
        return options[0] if len(options) == 1 else None

    def overlaps(self, key, names, rows, prior):
        # Canonicalize by header before testing any ancestor, including a different permutation.
        def canonical(labels, values):
            order = sorted(range(len(labels)), key=labels.__getitem__)
            return {tuple(row[i] for i in order) for row in values}

        seen = canonical(names, rows)
        for past in self.history.values():
            if (
                past["key"] == key
                and past["valid"]
                and past["status"] != "practice"
                and set(past["names"]) == set(names)
                and seen & canonical(past["names"], past["rows"])
            ):
                return True
        while prior:
            if seen & canonical(prior["names"], prior["rows"]):
                return True
            prior = self.history.get(prior.get("parent"))
        return False


def adapt(formula, order):
    """Exact label bijection, including lag and indicator expressions."""
    checks.validate(formula, len(order))
    refs = {}
    for i, j in enumerate(order):
        for pattern in ("p[{}]", "r[{}]", "(r[{}]==0)"):
            refs[pattern.format(i)] = pattern.format(j)
    return dict(
        column=order[formula["column"]],
        offset=formula["offset"],
        terms=[[refs[ref], w] for ref, w in formula["terms"]],
    )


def shadow(formula, rows, split):
    """Compare the frozen method with a fit from scratch on exactly the same withheld rows."""
    fresh = checks.propose(rows[:split], formula["column"])
    old = checks.compare(formula, rows, split)
    return dict(
        size=old["checked"],
        prior=old["misses"],
        fresh=checks.compare(fresh, rows, split)["misses"] if fresh else None,
    )


def observe(s, key, receipt, *, requested=False):
    """Only called on explicit evidence writes, or an owner's direct-delivery request."""
    note = s.by_id("note", receipt["id"])
    parsed = checks.parse(note["message"])
    if not parsed:
        return receipt
    names, rows = parsed
    p = s.last("project", key)
    schema = checks.schema(names)
    ledger = Ledger(s)
    prior = ledger.previous(key, schema, names)
    if prior and prior["stopped"]:
        return receipt
    data = dict(note=note["id"], schema=schema, release=_current_release(s, key)[1], role=note["role"])
    if p["mode"] == "core" and not requested:
        s.put("study", key, **data, status="practice")
        return receipt
    if ledger.overlaps(key, names, rows, prior):
        return dict(receipt, study_notice="部分记录已用过，未计作新验证。")
    usable = prior and prior["status"] in USABLE
    if len(rows) < 22 and not usable:
        return dict(receipt, study_notice="发现数值表。首次推导需要至少 22 行不同的观测。")
    split = len(rows) - max(6, len(rows) // 4)
    if usable:
        formula = prior["formula"]
        if prior["names"] != names:
            order = [names.index(name) for name in prior["names"]]
            data["permutation"] = order
            formula = adapt(formula, order)
        if len(rows) >= 22:
            data["shadow"] = shadow(formula, rows, split)
        old = checks.compare(formula, rows, 0)
        data.update(
            parent=prior["id"],
            permission=prior["revision"],
            origin=prior.get("origin", prior["key"]),
            parent_note=prior["note"],
        )
        if not old["misses"]:
            incident.study(s, key, data, "reused", formula, names, rows, 0, old)
            return receipt
        # If the contradiction first appeared in the holdout, never fit against it.
        data.update(previous=old["first"])
        if len(rows) < 22 or old["first"]["row"] >= split + 2:
            incident.study(s, key, data, "refuted", formula, names, rows, 0, old)
            return receipt
    if usable:
        data["alternatives"] = incident.explain_drift(formula, rows, split)
    # Counterexamples are never training rows. A fresh fit cannot revive a
    # refuted relation in this scope merely by seeing a clean later batch.
    blockers = [
        x
        for x in ledger.history.values()
        if x["key"] == key
        and x["valid"]
        and x["schema"] == schema
        and x["status"] == "refuted"
        and x.get("first")
    ]
    candidate = checks.propose(rows[:split], formula["column"] if usable else None)
    if candidate:
        result = checks.compare(candidate, rows, split)
        status = "revised" if usable else "candidate"
        if usable:
            data["prior_misses"] = checks.compare(formula, rows, split)["misses"]
        if result["misses"] or not result["baseline"] or data.get("prior_misses") == 0:
            status = "refuted" if result["misses"] else "inconclusive"
        if status in USABLE:
            for old_case in blockers:
                if old_case["formula"]["column"] != candidate["column"]:
                    continue
                i = old_case["first"]["row"] - 2
                if checks.compare(candidate, old_case["rows"][: i + 1], i)["misses"]:
                    status = "inconclusive"
                    data["blocked_by"] = old_case["id"]
                    break
        incident.study(s, key, dict(data, holdout=True), status, candidate, names, rows, split, result)
    elif usable:
        incident.study(s, key, data, "refuted", formula, names, rows, 0, old)
    else:
        return dict(receipt, study_notice="未找到稳定的一至两项线性关系。证据已保留。")
    return receipt


def views(s):
    items = []
    ledger = Ledger(s)
    for x in ledger.live():
        item = {
            k: v for k, v in x.items() if k not in {"formula", "rows", "names", "valid", "permission"}
        }
        item.update(size=len(x["rows"]), usable=x["status"] in USABLE and not x["stopped"])
        if "formula" in x:
            item["explanation"] = checks.explain(x["formula"], x["names"])
        chain = []
        step = x
        while step and step["key"] == x["key"] and step["valid"] and len(chain) < 12:
            chain.append(
                {
                    k: step[k]
                    for k in (
                        "id",
                        "status",
                        "note",
                        "previous",
                        "first",
                        "audit",
                        "prior_misses",
                        "verification_ns",
                    )
                    if k in step
                }
            )
            step = ledger.history.get(step.get("parent"))
        if x.get("audit") or len(chain) > 1:
            item["chain"] = chain[::-1]
        items.append(item)
    return items


def action(s, d):
    require(set(d) == {"op", "key", "study", "expected", "revision"}, "请确认当前研究记录")
    op, key = d["op"], d["key"]
    p = s.last("project", key)
    require(p and p["id"] == integer(d["expected"], 1), "项目已更新，请刷新")
    study = integer(d["study"], 1)
    row = next((x for x in Ledger(s).live() if x["id"] == study and x["key"] == key), None)
    require(row and row["revision"] == integer(d["revision"], 0), "证据或方法已变更，请刷新")
    if op == "study_run":
        require(row["status"] == "practice", "请先选择亲手练的证据")
        return observe(s, key, dict(id=row["note"]), requested=True)
    if op == "study_resume":
        require(row["stopped"], "该方法没有停用")
    else:
        require(not row["stopped"] and row["status"] in USABLE, "该方法暂不可用")
        if op == "study_tool":
            return dict(source=checks.program(row["formula"], row["names"]))
        if op in ("study_share", "study_unshare"):
            require(not row.get("parent") or row["origin"] == key, "跨项目试算不允许再次转发")
            require(row["shared"] == (op == "study_unshare"), "共享范围已变更")
    return s.put(
        "study_control", key, study=study, stopped=op == "study_stop", shared=op == "study_share"
    )
