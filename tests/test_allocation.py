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


def test_one_source_keeps_different_observations_without_extra_credit(tmp_path):
    import pytest

    from nivri.connect import agent
    from nivri.service import state

    db = tmp_path / "team"
    with database(db) as s:
        setup(s, ["A", "B"])
        data = dict(
            op="explore",
            key="runtime",
            lane="core",
            source="catalog",
            version="1",
            observation="tool 2.0",
            impact="verify",
            check="system path",
        )
        original = agent(s, 1, data)
        other = dict(data, observation="tool 2.1", check="default path")
        note = agent(s, 2, other)
        assert note["stored"] == "explore_note"
        assert agent(s, 2, other) == dict(id=note["id"], duplicate=True)
        assert agent(s, 1, data) == dict(id=original["id"], duplicate=True)
        assert agent(s, 2, dict(other, check="explicit path"))["id"] != note["id"]
        with pytest.raises(ValueError):
            execute(
                s,
                dict(
                    op="outcome",
                    key="runtime",
                    role=2,
                    entry=note["id"],
                    used=True,
                    spent=1,
                    proof="same source",
                ),
            )
    with database(db) as s:
        [source] = state(s)["signals"]
        assert source["id"] == original["id"]
        assert [x["check"] for x in source["notes"]] == ["default path", "explicit path"]
        history = dict(op="history", key="runtime")
        assert agent(s, 2, history)["explore_note"] == source["notes"]
        assert not agent(s, 1, history)["explore_note"]
        assert not list(s.get("outcome"))
        assert agent(s, 2, dict(other, version="2"))["stored"] == "explore"


def test_late_observation_invalidates_old_review_without_erasing_use(tmp_path):
    import pytest

    db = tmp_path / "observations"
    with database(db) as s:
        rows = batch(s, ["a", "b", "c"])
        assert balance(s)["changed"]
        result = rows[-1]
        item = result["entry"]
        check = dict(
            op="explore",
            key=result["key"],
            source="public release",
            version="1",
            lane="open",
            role=2,
            observation="later date",
            impact="review",
            check="compare",
        )
        execute(s, dict(check, version="another"))
        assert balance(s)["changed"]
        first = execute(s, check)["id"]
        pending = balance(s)
        assert not pending["changed"] and pending["recheck"] == [item]
        assert pending["counts"][2] == dict(used=2, total=2, minutes=20)
        with pytest.raises(ValueError, match="补充"):
            execute(s, result)
        execute(s, dict(result, reviewed_note=first))
        assert balance(s)["changed"]
        assert execute(s, check)["duplicate"]
        assert not balance(s)["recheck"]
        second = execute(s, dict(check, check="new condition"))["id"]
    with database(db) as s:
        assert balance(s)["recheck"] == [item]
        for stale in (first, True, str(second)):
            with pytest.raises(ValueError):
                execute(s, dict(result, reviewed_note=stale))
        assert len(list(s.get("outcome", result["key"]))) == 2
        execute(s, dict(result, reviewed_note=second, used=False))
        assert balance(s)["counts"][2] == dict(used=2, total=3, minutes=30)
        assert not balance(s)["recheck"]
        assert not s.last("weights", "team")


def test_pending_observation_does_not_free_a_duplicate_receipt():
    with database() as s:
        rows = batch(s, ["a", "b", "b"])
        target = rows[-1]
        execute(
            s,
            dict(
                op="explore",
                key=target["key"],
                role=2,
                lane="open",
                version="1",
                source="public release",
                observation="other date",
                impact="verify",
                check="time",
            ),
        )
        assert balance(s)["held"] == [row["entry"] for row in rows[-2:]]
        assert balance(s)["recheck"] == [target["entry"]]
        assert balance(s)["counts"][2]["total"] == 1


def test_unbound_legacy_review_is_not_current_even_when_recorded_after_note():
    with database() as s:
        rows = batch(s, ["a", "b", "c"])
        extra = dict(
            op="explore",
            key="extra",
            role=1,
            lane="open",
            version="1",
            source="catalog",
            observation="one",
            impact="verify",
            check="time",
        )
        parent = execute(s, extra)["id"]
        latest = execute(s, dict(extra, observation="two"))["id"]
        s.put(
            "outcome", "extra", role=1, entry=parent, lane="open", used=True, minutes=3, proof="legacy"
        )
        assert balance(s)["recheck"] == [parent]
        assert balance(s)["counts"][2]["total"] == 3
        assert not balance(s)["changed"]
        execute(
            s, dict(rows[-1], role=1, key="extra", entry=parent, reviewed_note=latest, proof="legacy")
        )
        assert balance(s)["changed"]
        assert balance(s)["counts"][2]["total"] == 4
        s.now += timedelta(days=181)
        assert not balance(s)["recheck"] and not balance(s)["changed"]


def test_source_is_not_a_receipt_but_distinct_uses_can_share_it(tmp_path):
    db = tmp_path / "team"
    with database(db) as s:
        rows = batch(s, ["case-a", "case-b", "case-c"])
        assert balance(s)["changed"]
        source = "public release"
        last = rows[-1]
        execute(s, dict(last, proof=source))
        before = s.conn.total_changes
        view = balance(s)
        assert not view["changed"]
        assert view["source_only"] == [last["entry"]]
        assert view["counts"][2] == dict(used=2, total=2, minutes=20)
        assert s.conn.total_changes == before
    with database(db) as s:
        assert balance(s)["source_only"] == [last["entry"]]
        assert s.last("outcome", last["key"])["proof"] == source
        execute(s, dict(last, proof="case-a"))
        assert balance(s)["held"] == [rows[-3]["entry"], last["entry"]]
        assert not balance(s)["source_only"]
        execute(s, last)
        assert balance(s)["changed"] and balance(s)["counts"][2]["used"] == 3
        execute(s, dict(last, used=False, proof=source))
        assert not balance(s)["source_only"]
        assert balance(s)["counts"][2] == dict(used=2, total=3, minutes=30)


def test_source_only_does_not_allow_another_key_to_reuse_its_receipt():
    with database() as s:
        rows = batch(s, ["one", "two", "three"])
        execute(s, dict(rows[-1], proof="public release"))
        execute(s, dict(rows[-2], proof="public release"))
        assert balance(s)["held"] == [r["entry"] for r in rows[-2:]]
        assert balance(s)["source_only"] == [r["entry"] for r in rows[-2:]]


def test_correcting_source_only_does_not_overwrite_an_intervening_review():
    import pytest

    with database() as s:
        rows = batch(s, ["a", "b", "public release"])
        target = rows[-1]
        old = s.last("outcome", target["key"])
        revised = dict(target, previous=old["id"], proof="field log row 1")
        execute(s, revised)
        for stale in [old["id"], 0, True]:
            with pytest.raises(ValueError):
                execute(s, dict(revised, previous=stale, proof="other use"))
        assert s.last("outcome", target["key"])["proof"] == "field log row 1"
        assert balance(s)["changed"]


def test_version_context_is_stable_until_a_related_observation_changes():
    import pytest

    with database() as s:
        setup(s, ["A", "B"])
        common = dict(
            op="explore",
            key="windows-paths",
            source="CPython ntpath.isabs",
            role=1,
            version="3.12.14",
            lane="core",
            observation="/records → True",
            impact="check root",
            check="ntpath.isabs('/records')",
        )
        first = execute(s, common)
        change = dict(
            op="outcome",
            key=common["key"],
            role=1,
            entry=first["id"],
            used=False,
            spent=1,
            proof="pending",
            previous=0,
            source_revision=first["id"],
        )
        second = execute(s, dict(common, version="3.13.5", role=2, observation="/records → False"))
        with pytest.raises(ValueError, match="来源"):
            execute(s, change)
        assert not list(s.get("outcome"))
        change.update(source_revision=second["id"])
        extra = execute(s, dict(common, version="3.13.5", role=2, observation="C:/records → True"))
        with pytest.raises(ValueError, match="来源"):
            execute(s, change)
        change.update(source_revision=extra["id"])
        execute(s, dict(common, key="another-topic"))
        execute(s, dict(common, source="CPython ntpath.ISABS"))
        assert execute(s, common)["duplicate"]
        execute(s, change)
        result = s.last("outcome", common["key"])
        assert result["entry"] == first["id"] and not result["used"]
        assert len(list(s.get("outcome"))) == 1
