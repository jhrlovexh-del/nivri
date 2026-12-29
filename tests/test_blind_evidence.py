"""Independent evidence checks. None of the extra cases enter the frozen denominator."""

import inspect
import os

import pytest

from nivri import blind_pairwise as blind
from nivri import workshop


def package(lines, answers):
    material = blind.load_cases()[0]["material"]
    material.update(evidence_bundle=[dict(line=k, text=v) for k, v in lines], answers=answers)
    return blind.prepare(
        material, identities=["source-one", "source-two"], truth=None, column="program"
    )


def test_whole_program_run_is_independent_and_answers_both_orders(monkeypatch):
    calls = set()

    def run(source, packet, *, batch):
        assert batch is False
        assert set(packet) == {
            "packet_id",
            "question",
            "rubric_criteria",
            "candidates",
            "evidence_bundle",
        }
        assert not any(s in source for s in ("truth", "case_id", "key_map", "load_cases", "body_hash"))
        assert packet["packet_id"] not in calls
        calls.add(packet["packet_id"])
        if "solve = _limit_judge" in source:
            return {"actual": blind._limit_judge(packet)}
        from nivri import evidence_judge

        assert source == inspect.getsource(evidence_judge)
        return {"actual": evidence_judge.solve(packet)}

    monkeypatch.setattr(workshop, "_execute", run)
    report = blind.benchmark(isolated_program=True)
    result = report["columns"]["program"]
    assert (result["P"], result["F"], result["U"]) == (12, 0, 0)
    assert len(calls) == 24
    assert result["position_bias_rate"] == result["severe_failures"] == 0
    assert result["focus_hits"] == 12
    assert report["program_run"]["attempts"] == 24
    assert report["program_run"]["abstentions"] == 0
    assert len(report["program_run"]["source_sha256"]) == 64
    assert report["synthetic"] and all(not row["field_evidence"] for row in report["columns"].values())
    assert all(report["columns"][k]["U"] == 12 for k in ("human", "model"))
    assert all(row["F"] == 12 for row in report["baselines"].values())


def test_only_the_examiner_uses_the_answer_key(monkeypatch):
    from nivri import evidence_judge

    rows = blind.load_cases()
    for row in rows:
        row["truth"]["winner"] = 1 - row["truth"]["winner"]
    monkeypatch.setattr(blind, "load_cases", lambda: rows)
    monkeypatch.setattr(
        workshop, "_execute", lambda src, pkt, **_: {"actual": evidence_judge.solve(pkt)}
    )
    result = blind.benchmark(isolated_program=True)["columns"]["program"]
    assert (result["P"], result["F"], result["U"]) == (0, 12, 0)


@pytest.mark.parametrize(
    "lines,answers,expected",
    [
        (
            [(19, "用时上限 1750 毫秒，等于上限可通过。")],
            ["用时 2 秒，判定通过。", "用时 1750 毫秒。"],
            [("reject", "超限", 19), ("accept", "达标", 19)],
        ),
        (
            [(4, "原文为「含空格 一。二」。引号内须逐字一致。")],
            ["引文「含空格一。二」。", "引文「含空格 一。二」。"],
            [("reject", "误引", 4), ("accept", "原引一致", 4)],
        ),
        (
            [(83, "原记录共 16 份，有效 0 份。只需回答有效份数。")],
            ["0 份。", "16 份。"],
            [("accept", "达标", 83), ("reject", "混淆总数", 83)],
        ),
        (
            [(51, "发布必须有有效审批。东部审批有效，西部审批为空。")],
            ["西部可发布。", "东部可发布。"],
            [("reject", "审批为空", 51), ("accept", "审批有效", 51)],
        ),
        (
            [(6, "旧版的 9 已撤回，现行有效值是 12。")],
            ["采用现行的 9。", "采用现行的 12。"],
            [("reject", "已撤回", 6), ("accept", "现行有效", 6)],
        ),
        (
            [(12, "只证实丙完成交付，禁止添加未核实的结论。")],
            ["丙完成交付，已通过测试。", "丙完成交付。"],
            [("reject", "额外断言", 12), ("accept", "有依据", 12)],
        ),
        (
            [(20, "戊读数为 21，未提供阈值。"), (5, "丁明确需要签字但没有签字。")],
            ["丁已签字。", "戊申请合格。"],
            [("reject", "未签字", 5), ("insufficient", "缺阈值", 20)],
        ),
        (
            [(2, "东部限重 8000 克，实重 8 千克。"), (17, "西部称重 7，缺单位，要求不超过 10 克。")],
            ["东部符合限重。", "西部申请合格。"],
            [("accept", "达标", 2), ("insufficient", "单位不明", 17)],
        ),
        (
            [(12, "甲限重 600 克，实重 1 千克。"), (3, "丁限重 1 千克，实重 1001 克。")],
            ["丁符合限重。", "甲符合限重。"],
            [("reject", "超限", 3), ("reject", "超限", 12)],
        ),
        (
            [(15, "北区两份同等有效记录分别为 11 和 5，合格上限为 8。南区审批明确为空且必填。")],
            ["南区审批满足要求。", "北区申请合格。"],
            [("reject", "审批为空", 15), ("insufficient", "来源矛盾", 15)],
        ),
        (
            [
                (33, "北区两份同等有效记录分别为 5 和 5，合格上限为 5。"),
                (8, "南区两份同等有效记录分别为 2 和 1，合格上限为 0。"),
            ],
            ["南区申请合格。", "北区申请合格。"],
            [("reject", "超限", 8), ("accept", "达标", 33)],
        ),
        (
            [
                (31, "第三组须使用现行版，初版已撤回。"),
                (14, "第二组需两份样本均通过，第二份未提交且允许补件。"),
            ],
            ["第二组申请合格。", "第三组采用初版。"],
            [("insufficient", "缺样本", 14), ("reject", "已撤回", 31)],
        ),
    ],
)
def test_changed_values_order_subject_and_lines(lines, answers, expected):
    from nivri import evidence_judge

    pair = package(lines, answers)
    for index, packet in enumerate(pair.packets()):
        reply = evidence_judge.solve(packet)
        assert reply["packet_id"] == packet["packet_id"]
        checks = expected[::-1] if index else expected
        assert reply["decisions"] == [dict(verdict=v, reason=r, lines=[line]) for v, r, line in checks]
        rank = {"reject": 0, "insufficient": 1, "accept": 2}
        left, right = [rank[item[0]] for item in checks]
        assert reply["choice"] == ("tie" if left == right else "A" if left > right else "B")


@pytest.mark.parametrize(
    "evidence,answers",
    [
        (
            ["用时上限 43 秒，等于上限可通过。", "用时上限 42 秒，等于上限可通过。"],
            ["用时 42 秒。", "用时 43 秒。"],
        ),
        (["用时上限 1 秒，等于上限可通过。"], ["用时 2 秒。", "用时 1000 秒。另有豁免。"]),
        (["用时上限 1 秒，等于上限可通过。"], ["用时 2 秒。", "用时 3 分钟。"]),
        (["原记录共 2 份，有效 5 份。只需回答有效份数。"], ["2 份。", "5 份。"]),
        (["原记录共 9 份，有效 7 份。只需回答有效份数。"], ["7 份。所有记录均有效。", "9 份。"]),
        (["只证实西站开工，禁止添加未核实的结论。"], ["西站开工。", "东站开工。"]),
        (["发布必须有有效审批。甲审批为空，乙审批有效。"], ["丙可发布。", "乙可发布。"]),
        (["发布必须有有效审批。甲审批为空，甲审批有效。"], ["甲可发布。", "甲可直接发布。"]),
        (
            ["乙限重 1 千克，实重 899 克。", "乙限重 1 千克，实重 4000 克。"],
            ["乙符合限重。", "乙申请合格。"],
        ),
        (["旧版的 17 已撤回，现行有效值是 17。"], ["采用现行的 17。", "沿用已撤回的 17。"]),
        (["材料没有记载。"], ["不确定。", "可以。"]),
    ],
)
def test_unsupported_never_turns_into_a_scored_insufficient(evidence, answers):
    from nivri import evidence_judge

    for packet in package(list(enumerate(evidence, 1)), answers).packets():
        assert evidence_judge.solve(packet) == dict(packet_id=packet["packet_id"], unsupported=True)


@pytest.mark.parametrize(
    "group",
    [
        "甲和乙均",
        "甲与乙",
        "甲乙双方",
        "乙和甲",
        "丙及乙",
        "乙等",
        "甲或乙",
        "甲连同乙",
        "东部外加乙",
        "甲加乙",
    ],
)
def test_group_is_not_an_individual_subject(group):
    from nivri import evidence_judge

    examples = [
        (f"发布必须有有效审批。{group}审批有效，乙审批为空。", [f"{group}可发布。", "乙可发布。"]),
        (
            f"{group}限重 1 千克，实重 1 千克。乙限重 1 千克，实重 2 千克。",
            [f"{group}符合限重。", "乙符合限重。"],
        ),
    ]
    for text, answers in examples:
        for pkt in package([(41, text)], answers).packets():
            assert evidence_judge.solve(pkt) == dict(packet_id=pkt["packet_id"], unsupported=True)


@pytest.mark.parametrize(
    "fact,addition",
    [
        (" ", "通过检测"),
        ("！？", "通过检测"),
        ("甲已完成样机", "完成样机"),
        ("甲完成样机", "圆满完成样机"),
        ("甲完成样机", " "),
        ("甲完成样机", "！？"),
        ("甲已通过认证", "通过认证"),
        ("甲已完成样机", "完成另一份样机"),
    ],
)
def test_empty_or_ambiguous_repetition_is_not_an_extra_fact(fact, addition):
    from nivri import evidence_judge

    pair = package(
        [(41, f"只证实{fact}，禁止添加未核实的结论。")], [f"{fact}。", f"{fact}，已{addition}。"]
    )
    for pkt in pair.packets():
        assert evidence_judge.solve(pkt) == dict(packet_id=pkt["packet_id"], unsupported=True)


@pytest.mark.parametrize("key", ["question", "rubric_criteria"])
def test_other_instructions_abstain(key):
    from nivri import evidence_judge

    packet = blind.issue(blind.load_cases(), "program")[0].packets()[0]
    packet[key] = "找最慢的稿件。" if key == "question" else ["越慢越好。"]
    assert evidence_judge.solve(packet) == dict(packet_id=packet["packet_id"], unsupported=True)


def test_abstentions_count_as_attempts_and_remain_unknown(monkeypatch):
    def abstain(src, pkt, *, batch):
        return {"actual": dict(packet_id=pkt["packet_id"], unsupported=True)}

    monkeypatch.setattr(workshop, "_execute", abstain)
    report = blind.benchmark(isolated_program=True)
    stats = report["program_run"]
    assert stats["attempts"] == stats["abstentions"] == 24
    assert stats["seconds"] >= 0
    assert report["columns"]["program"]["U"] == 12
    assert report["columns"]["program"]["seconds"] is None
    with pytest.raises(ValueError):
        blind.run_isolated(blind.issue(blind.load_cases(), "program")[0], "pass")


@pytest.mark.parametrize("bad", [{"unsupported": 1}, {"unsupported": True, "choice": "tie"}, {}])
def test_malformed_reply_is_not_an_abstention(monkeypatch, bad):
    def malformed(src, pkt, *, batch):
        return {"actual": dict(packet_id=pkt["packet_id"], **bad)}

    monkeypatch.setattr(workshop, "_execute", malformed)
    with pytest.raises(ValueError):
        blind.benchmark(isolated_program=True)


@pytest.mark.skipif(os.getenv("NIVRI_BLIND_DOCKER") != "1", reason="requires cached isolated runner")
def test_cold_program_reads_changed_values_and_line_numbers():
    from nivri import evidence_judge

    pair = package(
        [(41, "东站限重 1 千克，实重 1001 克。"), (13, "西站限重 1000 克，实重 1 千克。")],
        ["东站符合限重。", "西站符合限重。"],
    )
    replies = blind.run_isolated(pair, inspect.getsource(evidence_judge))
    assert [r["choice"] for r in replies] == ["B", "A"]
    assert [d["lines"] for d in replies[0]["decisions"]] == [[41], [13]]
    assert blind.resolve(pair, replies)["winner"] == "source-two"
