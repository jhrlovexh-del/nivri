"""A receipt is not a repeatable resource. Distinct work and old observations remain visible."""

from datetime import timedelta

from nivri.learning import balance
from nivri.service import execute
from nivri.store import database
from nivri.team import setup


def batch(s, keys, adjacent=(True, True, True), opened=(True, True, True)):
    setup(s, ["A", "B"])
    commands = []
    for lane, flags in [("core", (False, False, False)), ("adjacent", adjacent), ("open", opened)]:
        for i, flag in enumerate(flags):
            role = i % 2 + 1
            key = lane + str(i)
            event = execute(
                s,
                dict(
                    op="explore",
                    role=role,
                    lane=lane,
                    key=key,
                    source="public release",
                    version="1",
                    observation="check duration",
                    impact="review",
                    check="compare",
                ),
            )
            d = dict(
                op="outcome",
                role=role,
                key=key,
                entry=event["id"],
                used=flag,
                spent=10 if lane == "open" else 20,
                proof=keys[i] if lane == "open" else "proof-" + key,
            )
            execute(s, d)
            commands.append(d)
    return commands


def test_one_adoption_under_other_keys_is_not_three():
    with database() as s:
        rows = batch(s, ["R-21", "Ｒ-２１", "R-21"])
        before = s.conn.total_changes
        view = balance(s)
        assert view["held"] == [r["entry"] for r in rows[-3:]]
        assert view["counts"][2]["total"] == 0 and not view["changed"]
        assert s.conn.total_changes == before and len(list(s.get("outcome"))) == 9
        for i, d in enumerate(rows[-2:]):
            execute(s, dict(d, proof="other-" + str(i)))
        corrected = balance(s)
        assert corrected["suggestion"] == [55, 25, 20] and corrected["checked"] == 9
        assert not corrected["sensitivity"] and not corrected["held"]
        execute(s, dict(op="weights", values=corrected["suggestion"], evidence="decision"))
        for d in rows[:-2]:
            execute(s, d)
        assert len(balance(s)["held"]) == 7 and not balance(s)["changed"]


def test_newest_claim_cannot_refresh_expired_evidence_across_lanes():
    with database() as s:
        rows = batch(s, ["case-1", "case-2", "Case-1"])
        assert not balance(s)["held"]
        execute(s, dict(rows[-1], proof=rows[0]["proof"]))
        assert balance(s)["held"] == [rows[0]["entry"], rows[-1]["entry"]]
        s.now += timedelta(days=181)
        assert not balance(s)["held"]
        execute(s, rows[0])
        assert balance(s)["held"] == [rows[0]["entry"]]


def test_single_pivotal_observation_stops_the_reallocation():
    with database() as s:
        cmds = batch(s, ["case-1", "case-2", "case-3"], opened=(True, True, False))
        view = balance(s)
        # 2/30 is better than 3/60. Dropping either success gives a tie.
        assert not view["changed"] and view["sensitivity"] == [d["entry"] for d in cmds[-3:-1]]
        assert not s.last("weights", "team")
        execute(s, dict(cmds[-1], used=True))
        assert balance(s)["suggestion"] == [55, 25, 20]


def test_owner_can_remove_one_disputed_observation_without_deleting_it():
    import pytest

    with database() as s:
        rows = batch(s, ["repeat", "repeat", "unique"])
        a, b = rows[-3:-1]
        command = dict(
            op="outcome_exclude",
            key=a["key"],
            role=a["role"],
            entry=a["entry"],
            result_id=balance(s)["current"][str(a["entry"])],
            reason="same proof",
        )
        with pytest.raises(ValueError):
            execute(s, dict(command, role=b["role"]))
        execute(s, command)
        assert balance(s)["excluded"] == [a["entry"]] and balance(s)["held"] == []
        assert len(list(s.get("outcome"))) == 9
        with pytest.raises(ValueError):
            execute(s, command)
        execute(s, dict(a, proof="corrected"))
        assert not balance(s)["excluded"] and balance(s)["changed"]


def test_extreme_pair_does_not_warrant_a_followup_on_its_own():
    from nivri.opportunities import influence

    # All observations remain in the original. Only the sensitivity check drops one.
    item = dict(verdict="recheck", saved_ns=[5, -30, 15, 100])
    report = influence(item)
    assert report["pivots"] == [4] and report["decision"] == "stop"
    assert item["verdict"] == "recheck" and len(item["saved_ns"]) == 4
    assert influence(dict(item, saved_ns=[5, -3, 15, 100]))["decision"] == "recheck"
    assert influence(dict(item, verdict="stop"))["decision"] == "stop"
