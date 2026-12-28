"""Frozen synthetic review pairs, separate from longitudinal field evidence."""

from datetime import UTC, datetime, timedelta
from itertools import combinations

import pytest

from nivri import learning, team
from nivri import memory_hygiene as hygiene
from nivri.store import database, export_file, restore_file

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


MON = datetime(2026, 1, 5, tzinfo=UTC)
WED = MON + timedelta(days=2)
FRI = MON + timedelta(days=4)


def remember(s, key, fact, **opts):
    data = dict(
        layer="project",
        scope="lab",
        source="signed note",
        confidence="high",
        days=120,
        recheck="term",
        fact=fact,
    )
    return learning.memory(s, 1, key, "remember", dict(data, **opts))["id"]


def test_friday_update_applies_to_monday_without_rewriting_wednesday():
    with database(now=MON) as s:
        old = remember(s, "cost", "预算上限为100元")
        before = list(s.conn.execute("select * from entries"))
        s.now = FRI
        new = remember(
            s, "cost", "预算上限为200元", replaces=old, why="corrected note", valid_at=MON.isoformat()
        )
        assert list(s.conn.execute("select * from entries order by id"))[:1] == before
        assert s.conn.execute("select count(*) from entries").fetchone()[0] == 3
        count = s.conn.total_changes
        then = hygiene.recall(s, 1, recorded_at=WED, valid_at=WED, history=True)
        now = hygiene.recall(s, 1, recorded_at=FRI, valid_at=WED, history=True)
        assert [r["id"] for r in then["usable"]] == [old]
        assert not then["archive"] and not then["usable"][0]["superseded_by"]
        assert then["usable"][0]["valid_at"] is None
        (revised,) = now["usable"]
        assert (revised["id"], revised["recorded_at"], revised["valid_at"]) == (
            new,
            FRI.isoformat(),
            MON.isoformat(),
        )
        (retired,) = now["archive"]
        assert retired["id"] == old and retired["superseded_by"] == new
        assert retired["invalid_at"] == MON.isoformat() and retired["inactive"] == "corrected note"
        assert not hygiene.recall(s, 1)["archive"]
        assert not hygiene.recall(s, 2, history=True)["archive"]
        assert s.conn.total_changes == count


def test_future_and_naive_times_are_not_authority():
    with database(now=WED) as s:
        old = remember(s, "cost", "预算上限为100元")
        for invalid in (FRI.isoformat(), "2026-01-05", "not-a-date"):
            with pytest.raises(ValueError):
                remember(s, "cost", "new", replaces=old, why="premature", valid_at=invalid)
        assert [r["id"] for r in learning.current(s, 1)] == [old]
        with pytest.raises(ValueError):
            hygiene.recall(s, 1, recorded_at=FRI)


def test_second_backdated_correction_cannot_reopen_the_original():
    with database(now=MON) as s:
        old = remember(s, "limit", "预算上限100元", shared=True, authority="owner")
        s.now = WED
        middle = remember(
            s, "limit", "预算上限200元", replaces=old, why="private first", valid_at=WED.isoformat()
        )
        s.now = FRI
        latest = remember(
            s, "limit", "预算上限300元", replaces=middle, why="private second", valid_at=MON.isoformat()
        )
        before = s.conn.total_changes
        past = hygiene.recall(s, 1, recorded_at=WED, valid_at=MON, history=True)
        assert [r["id"] for r in past["usable"]] == [old]
        revised = hygiene.recall(s, 1, recorded_at=FRI, valid_at=MON, history=True)
        assert [r["id"] for r in revised["usable"]] == [latest]
        assert revised["archive"][0]["id"] == old
        assert revised["archive"][0]["invalid_at"] == MON.isoformat()
        assert not revised["verify"] and s.conn.total_changes == before
        peer = hygiene.recall(s, 2, recorded_at=FRI, valid_at=MON, history=True)
        assert not peer["usable"] and "private" not in str(peer) and "300元" not in str(peer)
        assert all(
            r["invalid_at"] >= (r["valid_at"] or r["at"])
            for r in hygiene.recall(s, 1, history=True)["archive"]
        )


def test_keyed_recall_signals_conflict_without_copying_another_key():
    with database(now=MON) as s:
        remember(s, "budget", "实验室预算上限为100元")
        remember(s, "other", "实验室经费封顶为200元", source="other document")
        remember(s, "secret", "实验室经费封顶为500元", scope="unrelated")
        response = hygiene.recall(s, 1, key="budget")
        assert len(response["conflict_candidates"]) == 1
        alert = response["conflict_candidates"][0]
        assert alert["needs_approval"]
        assert [r["key"] for r in alert["members"]] == ["budget"]
        assert "other document" not in str(response) and "500元" not in str(response)
        assert not hygiene.recall(s, 1, key="not present")["conflict_candidates"]


def test_latest_project_events_dont_rewrite_old_effective_version():
    with database(now=MON) as s:
        s.put("project", "lab", version="one")
        number = s.put(
            "remember",
            "rule",
            layer="user",
            role=1,
            project="lab",
            shared=False,
            scope="time",
            fact="1 hour",
            version="one",
            confidence="high",
            source="owner",
            until=(MON + timedelta(days=9)).isoformat(),
        )["id"]
        s.now = FRI
        s.put("project", "lab", version="two")
        assert not hygiene.recall(s, 1, project="lab")["usable"]
        then = hygiene.recall(s, 1, project="lab", valid_at=WED)
        assert [r["id"] for r in then["usable"]] == [number]
        assert then["historical"] and not then["grants_authority"]


def test_failed_replacement_does_not_retire_the_previous_fact():
    with database(now=MON) as s:
        old = remember(s, "a", "original")
        body = "x" + "\x01" * 980
        with pytest.raises(ValueError, match="record too long"):
            remember(s, "a", body, source=body, recheck=body, replaces=old, why="failed write")
        assert not list(s.get("retire"))
        assert [r["id"] for r in hygiene.recall(s, 1)["usable"]] == [old]


def test_private_replacement_reasons_are_not_shared():
    with database(now=MON) as s:
        old = remember(s, "a", "original", shared=True, authority="owner")
        s.now = WED
        remember(s, "a", "updated", replaces=old, why="private correction")
        for opts in ({}, {"hygiene": True}):
            view = learning.memory(s, 2, "a", "recall", {"history": True, **opts})
            assert "private correction" not in str(view) and "updated" not in str(view)


def test_soft_order_conflicts_visibility_expiry_and_legacy_snapshot(tmp_path):
    path = tmp_path / "legacy.jsonl"
    with database(now=MON) as s:
        old = remember(s, "budget", "实验室预算上限为100元")
        remember(s, "unrelated", "工期上限为9天", days=1)
        remember(s, "other", "实验室经费封顶为2美元")
        remember(s, "author", "实验室经费封顶为2元", scope="other")
        remember(s, "identity", "do not decay", layer="identity", authority="owner")
        s.now = FRI
        newest = remember(s, "cost", "实验室经费封顶为200元")
        remember(s, "permission", "实验室允许外发")
        remember(s, "rule", "实验室禁止外发")
        original = learning.memory(s, 1, "", "recall", {})
        export_file(s, path)
    with database(now=FRI) as s:
        restore_file(s, path)
        assert s.conn.execute("pragma user_version").fetchone()[0] == 1
        count = s.conn.total_changes
        assert learning.memory(s, 1, "", "recall", {}) == original
        result = learning.memory(s, 1, "", "recall", {"hygiene": True})
        assert {r["id"] for r in result["usable"]} == {r["id"] for r in original["usable"]}
        assert result["verify"][0]["key"] == "unrelated"
        scores = {r["id"]: r["decay_score"] for r in result["usable"]}
        assert 0 < scores[old] < scores[newest] == 1
        assert next(r for r in result["usable"] if r["layer"] == "identity")["half_life_days"] is None
        conflicts = result["conflict_candidates"]
        assert len(conflicts) == 2
        assert [old, newest] in [c["member_ids"] for c in conflicts]
        assert not hygiene.recall(s, 2)["usable"]
        assert s.conn.total_changes == count
        learning.memory(s, 1, "budget", "retire", dict(replaces=old, why="owner chose current version"))
        assert old not in [r["id"] for r in hygiene.recall(s, 1)["usable"]]
        assert len(hygiene.recall(s, 1)["conflict_candidates"]) == 1


def test_explicit_valid_interval_and_epoch_cannot_be_revived_by_rank():
    with database(now=MON) as s:
        s.put("project", "lab", version="v1")
        fields = dict(
            role=1,
            shared=False,
            layer="user",
            scope="hours",
            confidence="high",
            source="owner",
            until=(MON + timedelta(days=15)).isoformat(),
            version="v1",
            project="lab",
            fact="1 hour",
        )
        s.put("remember", "epoch", **fields)
        s.put("remember", "short", invalid_at=WED.isoformat(), **fields)
        s.now = WED
        assert [r["key"] for r in hygiene.recall(s, 1, project="lab")["usable"]] == ["epoch"]
        assert not hygiene.recall(s, 1)["usable"]
        s.put("project", "lab", version="v2")
        s.put("project", "lab", version="v1")
        assert not hygiene.recall(s, 1, project="lab")["usable"]


def test_withdrawn_source_and_future_events_do_not_change_past_knowledge(tmp_path):
    from test_handoff import confirm
    from test_model import fixture
    from test_project_knowledge import claim, recall, stop

    from nivri.service import execute

    path, d = fixture(tmp_path)
    with database(path) as s:
        old = execute(s, claim(d))["id"]
        stamp = s.now
        s.now += timedelta(hours=1)
        confirm(s, stop(d))
        view = recall(s, project="demo", hygiene=True)
        assert not view["usable"] and view["verify"][0]["id"] == old
        assert not recall(s, project="unknown", hygiene=True, history=True)["verify"]
        past = recall(s, project="demo", hygiene=True, recorded_at=stamp.isoformat())
        assert [r["id"] for r in past["usable"]] == [old]


def test_rank_is_monotone_and_cannot_revive_same_key_conflict():
    with database(now=MON) as s:
        old = remember(s, "lab", "预算上限为100元")
        scores = []
        for day in (1, 30, 60, 119):
            s.now = MON + timedelta(days=day)
            scores.append(hygiene.recall(s, 1)["usable"][0]["decay_score"])
        assert scores == sorted(scores, reverse=True) and scores[2] == 0.5
        remember(s, "lab", "预算上限为180元")
        assert not hygiene.recall(s, 1)["usable"]
        assert len(hygiene.recall(s, 1)["verify"]) == 2
        assert s.by_id("remember", old)["fact"] == "预算上限为100元"


def test_restricted_agent_cannot_request_owner_history_or_backdate_a_record(tmp_path):
    from test_model import fixture
    from test_project_knowledge import claim

    from nivri.connect import agent
    from nivri.service import execute

    path, d = fixture(tmp_path)
    with database(path) as s:
        for key, amount in (("limit", 100), ("other", 200)):
            execute(s, claim(d, key=key, fact=f"实验室预算上限为{amount}元"))
        cmd = dict(op="recall", project="demo", hygiene=True)
        assert execute(s, dict(cmd, role=1))["conflict_candidates"]
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="本人"):
            agent(s, 1, cmd)
        with pytest.raises(ValueError, match="本人"):
            agent(
                s,
                1,
                dict(
                    op="remember",
                    key="k",
                    layer="project",
                    scope="local",
                    fact="test",
                    confidence="high",
                    days=1,
                    recheck="term",
                    source="fixture",
                    valid_at=(s.now - timedelta(days=1)).isoformat(),
                ),
            )
        assert before == s.conn.total_changes


def test_member_cannot_privately_replace_a_shared_fact(tmp_path):
    from test_model import fixture

    from nivri.connect import agent

    path, _ = fixture(tmp_path)
    with database(path) as s:
        old = remember(s, "note", "visible", shared=True, authority="owner")
        data = dict(
            op="remember",
            key="note",
            layer="project",
            scope="lab",
            fact="new private value",
            source="fixture",
            days=7,
            confidence="high",
            recheck="daily",
            replaces=old,
            why="replace",
        )
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="本人"):
            agent(s, 1, data)
        assert not list(s.get("retire")) and s.conn.total_changes == before
        private = remember(s, "private", "visible to me")
        assert agent(s, 1, dict(data, key="private", replaces=private))["id"] > private
