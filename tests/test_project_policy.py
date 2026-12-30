"""Isolated graph and acceptance policy regressions. Synthetic cases only."""

import json
import unittest
from dataclasses import replace

from nivri.project_policy import (
    Evidence,
    Member,
    Rule,
    authorize,
    can_promote,
    choose_team,
    compile_plan,
    invalidate,
    manifest,
    ready,
    stalled,
)

RAW = '{\n  "steps": [\n    {"key":"spec","kind":"protocol","after":[],"instruction":"确定信噪比各点、样本数、随机种子和判定规则"},\n    {"key":"source","kind":"solver","after":["spec"],"instruction":"实现每个数据块的判决函数"},\n    {"key":"theory","kind":"reference","after":["spec"],"instruction":"独立计算理论参照值"},\n    {"key":"counts","kind":"measure","after":["spec","source"],"instruction":"运行、保留原始记录并逐点核对"},\n    {"key":"figure","kind":"plot","after":["counts","theory"],"instruction":"用已核对的数据绘图"},\n    {"key":"report","kind":"write","after":["counts","theory","figure"],"instruction":"解释偏差、假设和限制"}\n  ]\n}'
RULES = {
    "protocol": Rule((), "protocol", "design", ("scope",), "v1"),
    "solver": Rule(("protocol",), "py", "code", ("isolation",), "v1"),
    "reference": Rule(("protocol",), "ref", None, ("normalization",), "v1"),
    "measure": Rule(("protocol", "py"), "csv", None, ("raw", "rate"), "v1"),
    "plot": Rule(("csv", "ref"), "svg", None, ("series",), "v1"),
    "write": Rule(("csv", "ref", "svg"), "md", "writing", ("claims",), "v1"),
}
REQUIRED = {"code": "py", "csv": "csv", "curve": "svg", "notes": "md"}
TARGETS = {"code": "source", "csv": "counts", "curve": "figure", "notes": "report"}
SOLO = Member("A", "model-a", "local:1", frozenset({"code", "review"}))
LEAD = Member("B", "model-b", "local:2", frozenset({"writing", "design"}))
REVIEWER = Member("C", "model-c", "local:3", frozenset({"review"}))
SEATS = (SOLO, LEAD, REVIEWER)


def compile_case(raw=RAW, rules=RULES, targets=TARGETS):
    return compile_plan(raw, rules, REQUIRED, targets, limit=12)


def alter(index, **values):
    obj = json.loads(RAW)
    obj["steps"][index].update(values)
    return json.dumps(obj)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.plan = compile_case()
        self.team = choose_team(self.plan, SEATS, {"B"})
        owners = dict(self.team.owners)
        self.data = {}
        for s in self.plan.steps:
            actor = owners[s.key].key if s.key in owners else "tool:" + s.kind
            self.data[s.key] = Evidence(
                "r-" + s.key,
                ("fixture " + s.key).encode(),
                actor,
                tuple(self.data[p].receipt for p in s.after),
                tuple((k, "pass") for k in s.rule.checks),
            )
        self.approval = dict(
            reviewer="C", stamp=manifest(self.plan, self.team, "v1", self.data), verdict="pass"
        )

    def test_d1_graph_refuses_malformed_plans_before_dispatch(self):
        extra = json.loads(RAW)
        extra["steps"].append(dict(extra["steps"][2], key="unused"))
        for bad in [
            alter(1, after=["oops"]),
            alter(0, after=["report"]),
            alter(0, key="source"),
            alter(1, kind="shell"),
            alter(0, command="go"),
            alter(3, after=["source"]),
            json.dumps(extra),
            RAW.replace('"steps":', '"steps": [],"steps":'),
            alter(1, after=["spec", "spec"]),
        ]:
            with self.subTest(case=bad[:75]), self.assertRaises(ValueError):
                compile_case(bad)
        with self.assertRaises(ValueError):
            compile_case(targets={"notes": "report"})
        with self.assertRaises(ValueError):
            compile_case(rules=dict(RULES, solver=replace(RULES["solver"], checks=())))

    def test_d1_multi_parent(self):
        with self.assertRaisesRegex(ValueError, "前置回执"):
            ready(self.plan, self.team, {"counts"})
        with self.assertRaisesRegex(ValueError, "状态不一致"):
            ready(self.plan, self.team, {"spec"}, inflight={"spec"})
        self.assertEqual(ready(self.plan, self.team, set()), ("spec",))
        self.assertEqual(set(ready(self.plan, self.team, {"spec"})), {"source", "theory"})
        got = {"spec", "source", "counts"}
        self.assertNotIn("figure", ready(self.plan, self.team, got))
        self.assertEqual(ready(self.plan, self.team, got | {"theory"}), ("figure",))
        self.assertEqual(ready(self.plan, self.team, {"spec"}, busy={"local:1"}), ("theory",))

    def test_d2_preserve_only_coder(self):
        self.assertEqual(self.team.reviewer, REVIEWER)
        self.assertEqual(dict(self.team.owners)["source"], SOLO)
        for candidate in [
            replace(REVIEWER, model=SOLO.model),
            replace(REVIEWER, lane=LEAD.lane),
            replace(REVIEWER, key=SOLO.key),
        ]:
            with self.assertRaises(ValueError):
                choose_team(self.plan, (SOLO, LEAD, candidate), {"B"})
        with self.assertRaises(ValueError):
            choose_team(self.plan, SEATS, {"C", "B"})

    def test_d2_proven_competence_then_load(self):
        coder = Member("D", "model-d", "local:4", frozenset({"code"}), frozenset({"code"}), 1)
        team = choose_team(self.plan, (*SEATS, coder), {"A", "B"})
        self.assertEqual(dict(team.owners)["source"].key, "D")
        both = (*SEATS, replace(coder, proven=frozenset()))
        self.assertEqual(dict(choose_team(self.plan, both, {"A", "B"}).owners)["source"].key, "A")

    def test_d3_input_change_keeps_independent_branch(self):
        self.assertEqual(
            invalidate(self.plan, self.plan, {"source"}), {"source", "counts", "figure", "report"}
        )
        update = compile_case(alter(1, instruction="引入独立的判决阈值"))
        self.assertEqual(invalidate(self.plan, update), {"source", "counts", "figure", "report"})
        self.assertEqual(invalidate(self.plan, self.plan, {"report"}), {"report"})

    def test_d3_rewiring(self):
        change = compile_case(
            alter(5, after=["counts", "figure"]),
            rules=dict(RULES, write=replace(RULES["write"], inputs=("csv", "svg"))),
        )
        self.assertEqual(invalidate(self.plan, change), {"report"})

    def deliver(self, scope="v1", **changes):
        return authorize(self.plan, self.team, scope, self.data, **(self.approval | changes))

    def test_d4_valid_frozen_set(self):
        self.assertEqual(set(self.deliver()), set(REQUIRED))

    def test_d4_requires_independent_approval_for_current_version(self):
        for change in [
            dict(reviewer="A"),
            dict(verdict="reject"),
            dict(verdict=""),
            dict(scope="v2"),
            dict(stamp=""),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.deliver(**change)
        self.data["report"] = replace(self.data["report"], output=b"modified")
        with self.assertRaisesRegex(ValueError, "独立批准"):
            self.deliver()

    def test_d4_no_missing_skipped_failed_or_self_reported_checks(self):
        e = self.data["counts"]
        for checks in [
            (),
            (("raw", "pass"),),
            (("raw", "pass"), ("rate", "skip")),
            (("raw", "pass"), ("rate", "fail")),
            (("raw", "pass"), ("raw", "pass")),
        ]:
            self.data["counts"] = replace(e, checks=checks)
            with self.assertRaisesRegex(ValueError, "必检"):
                self.deliver()
        self.data["counts"] = replace(e, actor="A")
        with self.assertRaisesRegex(ValueError, "责任人"):
            self.deliver()

    def test_d4_new_raw_receipt_invalidates_children(self):
        self.data["source"] = replace(self.data["source"], receipt="different")
        with self.assertRaisesRegex(ValueError, "依据"):
            self.deliver()

    def test_d6_loops(self):
        a = ("a", "v1", "rate")
        b = ("b", "v1", "units")
        self.assertTrue(stalled([a, a]))
        self.assertTrue(stalled([a, b, a, b]))
        self.assertFalse(stalled([a, b, a, ("b", "v2", "units")]))

    def test_d7_promote_only_if_better_and_no_regression(self):
        good = {"x": True, "y": True, "z": True}
        base = {"x": True, "y": False, "z": False}

        def accept(new=good, seen=(), cap=2, veto=False):
            return can_promote(set(base), seen, base, new, cost=2, cap=cap, veto=veto)

        self.assertTrue(accept())
        self.assertFalse(accept(base))
        self.assertFalse(accept(dict(good, x=False)))  # 总分提高仍有关键项退化
        self.assertFalse(accept({"x": True, "y": True}))
        self.assertFalse(accept(dict(good, y=None)))
        self.assertFalse(accept(seen={"x"}))
        self.assertFalse(accept(cap=1))
        self.assertFalse(accept(veto=True))


if __name__ == "__main__":
    unittest.main()
