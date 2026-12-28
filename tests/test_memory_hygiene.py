"""Frozen synthetic review pairs, separate from longitudinal field evidence."""

from itertools import combinations

from nivri import memory_hygiene as hygiene
from nivri import team
from nivri.store import database

MATCHES = [
    ("遗漏预算上限", "没检查经费封顶"),
    ("漏写截止时间", "缺少截稿日期"),
    ("超预算未拦截", "经费超限仍放行"),
    ("遗漏审批签字", "没检查批准签名"),
    ("漏检预算上限１６０元", "未核对经费封顶160元"),
    ("漏检工期上限3天", "忘记检查工期上限３天"),
    ("漏写截止日期", "未填写截稿时间"),
    ("遗漏预算上限300元", "漏查经费上限300元"),
    ("超过160元限制仍通过", "预算超过１６０元依然放行"),
    ("漏查来源版本", "未检查证据版本"),
    ("复核漏写截止日期", "验收缺截稿时间"),
]
DISTINCT = [
    ("漏检预算上限", "没有漏检预算上限"),
    ("遗漏预算上限", "遗漏工期上限"),
    ("漏检经费上限100元", "漏检经费上限101元"),
    ("遗漏工期上限3天", "遗漏工期上限3小时"),
    ("预算超限仍通过", "预算超限未通过"),
    ("没有遗漏审批签字", "遗漏审批签字"),
    ("漏写上线日期", "漏写截止日期"),
    ("漏查预算上限", "漏查预算下限"),
    ("漏查经费上限10元", "漏查经费上限10美元"),
    ("审批缺失", "审批未缺失"),
    ("遗漏预算上限", "遗漏预算上限并误报工期"),
    ("漏写截止时间", "没有漏写截止时间"),
    ("截止时间写早 1 天", "截止时间缺失"),
    ("预算上限为 1 60 元", "预算上限为 160 元"),
]


def row(n, text, **fields):
    return dict(
        dict(
            id=n,
            key="demo",
            version="v1",
            epoch=1,
            owner=2,
            task="review",
            result="fail",
            counterexample=text,
            proof="proof-" + str(n),
        ),
        **fields,
    )


def test_frozen_semantic_pairs():
    rows = []
    for i, (a, b) in enumerate(MATCHES + DISTINCT):
        rows.extend([row(2 * i + 1, a, key=str(i)), row(2 * i + 2, b, key=str(i))])
    result = hygiene.failure_clusters(rows)
    pairs = {pair for c in result["repeated_clusters"] for pair in combinations(c["member_ids"], 2)}
    assert pairs == {(2 * i + 1, 2 * i + 2) for i in range(len(MATCHES))}
    assert result == hygiene.failure_clusters(rows[::-1])


def test_no_cross_scope_or_chained_merge():
    rows = [row(1, "遗漏预算上限"), row(2, "没检查经费封顶")]
    for n, change in enumerate(
        [
            dict(key="else"),
            dict(owner=3),
            dict(epoch=20),
            dict(task="draft"),
            dict(version="v2"),
            dict(result="pass"),
            dict(result="unknown"),
        ],
        3,
    ):
        rows.append(row(n, "遗漏预算上限", **change))
    result = hygiene.failure_clusters(rows)
    (cluster,) = result["repeated_clusters"]
    assert cluster["member_ids"] == [1, 2] and not cluster["owner_confirmed"]
    assert [m["proof"] for m in cluster["members"]] == ["proof-1", "proof-2"]
    assert cluster["members"][1]["counterexample"] == rows[1]["counterexample"]
    other = hygiene.failure_clusters([row(1, "未核对预算上限备注"), row(2, "未核对预算上限描述")])
    assert other["candidates"] and not other["repeated_clusters"]


def test_read_only_optional_metrics_and_version_return():
    with database() as s:
        s.put("member", "2", number=2)
        for i, (v, text) in enumerate(
            [
                ("a", "遗漏预算上限"),
                ("a", "没检查经费封顶"),
                ("b", "遗漏预算上限"),
                ("a", "遗漏预算上限"),
            ]
        ):
            p = s.put("project", "demo", version=v, owner=2, stage=5, goal="fixed")
            s.put(
                "review",
                "demo",
                round=p["id"],
                owner=2,
                role=1,
                result="fail",
                version=v,
                counterexample=text,
                proof=str(i),
            )
        before = s.conn.total_changes
        plain = team.metrics(s)
        report = team.metrics(s, include_clusters=True)[2]
        assert plain[2]["repeated_failures"] == report["repeated_failures"] == ["遗漏预算上限"]
        assert "repeated_clusters" not in plain[2]
        assert len(report["repeated_clusters"]) == 1
        assert len(report["repeated_clusters"][0]["members"]) == 2
        assert s.conn.total_changes == before


def test_unrecognized_text_and_units_keep_their_boundaries():
    for a, b in [
        ("漏检 1 m s", "漏检 1 ms"),
        ("未检查字段 A B", "未检查字段 AB"),
        ("字段“甲 乙”缺失", "字段“甲乙”缺失"),
        ("漏检经费上限 1² 元", "漏检经费上限12元"),
        ("漏检经费上限 1 2 元", "漏检经费上限12元"),
    ]:
        assert not hygiene.failure_clusters([row(1, a), row(2, b)])["repeated_clusters"]
    pair = [row(1, "遗漏经费上限 １２ 元"), row(2, "没检查预算上限12元")]
    assert len(hygiene.failure_clusters(pair)["repeated_clusters"]) == 1


def test_incomplete_proof_or_invalid_identity_cannot_support_a_cluster():
    first = row(1, "遗漏预算上限", other="not a review field")
    for change in (dict(proof=""), dict(proof=None), dict(proof="  "), dict(epoch=True), dict(id=2.0)):
        assert not hygiene.failure_clusters([first, row(2, "没检查经费上限", **change)])[
            "repeated_clusters"
        ]
    second = row(2, "遗漏预算上限")
    assert (
        "other" not in hygiene.failure_clusters([first, second])["repeated_clusters"][0]["members"][0]
    )
    del second["proof"]
    assert not hygiene.failure_clusters([first, second])["repeated_clusters"]


def test_multiple_reviewers_are_not_multiple_failed_rounds():
    with database() as s:
        s.put("member", "2", number=2)

        def new_round(owner=2):
            return s.put(
                "project", "demo", version="v1", owner=owner, stage=5, goal="fixed", contributors=[4]
            )["id"]

        def reject(number, role):
            return s.put(
                "review",
                "demo",
                owner=2,
                role=role,
                result="fail",
                version="v1",
                round=number,
                counterexample="遗漏预算上限",
                proof="checked",
            )["id"]

        def alerts():
            return team.metrics(s, include_clusters=True)[2]["repeated_clusters"]

        one = new_round()
        a, b = reject(one, 1), reject(one, 3)
        assert not alerts()
        two = new_round()
        reject(one, 1)  # no longer the current round
        reject(two, 2)  # self
        reject(two, 4)  # contributor
        assert not alerts()
        c = reject(two, 1)
        assert alerts()[0]["member_ids"] == [a, b, c]
        new_round(owner=1)
        reject(new_round(), 1)
        assert alerts()[0]["member_ids"] == [a, b, c]
