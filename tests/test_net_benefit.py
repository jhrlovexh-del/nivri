"""Preregistered synthetic projects. No provider, invoice or real participant."""

from datetime import timedelta

import pytest
from test_outcome_review import START, preregister, run

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, encode

ORDER = ("a0", "b0", "b1", "a1")


def register(s, rate=3600, **changes):
    config = preregister(s, observe_seconds=20, valuation=dict(hourly_cents=rate, source="期初口径01"))
    return execute(s, dict(config, **changes))


def receipt(s, plan, project, **options):
    base = project.startswith("a")
    paid = options.pop("paid", 80 if base else 60)
    duration = options.pop("seconds", 1000 if base else 800)
    ledger = run(s, project, seconds=duration, paid=paid, **options)
    ledger.update(
        human=[[0, 100], [20, 45]] if base else [[0, 60]],
        wait=[[0, 80]],
        rework=[[0, 30]],
        maintenance=[[duration, duration + (20 if base else 10)]],
    )
    return dict(
        op="outcome_receipt",
        key=plan["key"],
        expected=plan["id"],
        project=project,
        ledger=ledger,
        lines=[
            dict(
                source=f"明细{project}行{i}",
                delivery=ledger["delivery"],
                currency="CNY",
                start=0,
                end=duration,
                cents=amount,
            )
            for i, amount in enumerate([paid + 5, -5])
        ],
        impact=dict(
            work="补实验报告",
            consequence="delayed",
            currency="CNY",
            cents=7 if base else 2,
            source="后果" + project,
        ),
    )


def batch(s, *, order=ORDER, rate=3600, gap=20, last=None):
    plan = register(s, rate)
    requests = {}
    for key in order:
        requests[key] = receipt(s, plan, key, **(last if key == "b1" and last else {}))
        s.now += timedelta(seconds=gap)
    return plan, requests


def review(s, plan, **extra):
    return execute(s, dict(op="outcome_review", key=plan["key"], expected=plan["id"], **extra))


def test_net_replays_only_settled_receipts_after_quality_without_double_charging():
    with database(now=START) as s:
        plan, requests = batch(s)
        assert review(s, plan)["net_savings"] is None
        ids = [execute(s, request)["id"] for request in requests.values()]
        before = s.conn.total_changes
        result = review(s, plan)
        assert result == review(s, plan) and s.conn.total_changes == before
        net = result["net_savings"]
        audit = result["accounting"]["receipts"][0]
        assert audit["owner_seconds"] == 120 and audit["paid_cents"] == 80 and audit["loss_cents"] == 7
        assert audit["line_count"] == 2 and audit["delivery"] == requests["a0"]["ledger"]["delivery"]
        assert net["currency"] == "CNY" and net["net_cents"] == 150
        assert net["paid_saved_cents"] == 40 and net["loss_avoided_cents"] == 10
        assert net["owner_seconds_saved"] == 100  # (100 + 20) - (60 + 10) on each pair
        assert net["hourly_cents"] == 3600 and net["basis"] == "owner_receipts"
        assert [row["net_cents"] for row in net["pairs"]] == [75, 75]
        assert sorted(x for pair in net["pairs"] for x in pair["receipts"]) == ids
        assert result["decision"] == "owner_review" and not result["adopted"]
        assert result["field_evidence"] is False
        assert not any(
            word in encode(result) for word in ("明细", "票据", "后果", "期初口径", "补实验报告")
        )
        with pytest.raises(ValueError):
            review(s, plan, ledgers={})


def test_unknown_partial_and_negative_are_distinct_and_rate_cannot_be_chosen_afterward():
    with database(now=START) as s:
        plan, requests = batch(s)
        for name in ORDER[:-1]:
            execute(s, requests[name])
        partial = review(s, plan)
        assert partial["net_savings"] is None and partial["decision"] == "insufficient"
        assert partial["baseline"]["completion"] == [2, 2]
        assert partial["accounting"]["missing"] == 1
        with pytest.raises(ValueError):
            review(s, plan, valuation={"hourly_cents": 10**6})
        execute(s, requests["a1"])
        replacement = requests["b1"]
        prior = s.last("outcome_receipt", "b1")["id"]
        replacement["impact"]["cents"] = 202
        with pytest.raises(ValueError):
            execute(s, replacement)
        cmd = dict(replacement, replaces=prior, reason="更正记录05")
        execute(s, cmd)
        with pytest.raises(ValueError):
            execute(s, cmd)
        negative = review(s, plan)
        assert negative["net_savings"]["net_cents"] == -50
        assert negative["decision"] == "retain" and len(list(s.get("outcome_receipt", "b1"))) == 2


def test_round_once_across_batch_and_allow_proven_zero():
    with database(now=START) as s:
        plan, requests = batch(s, rate=36)
        for cmd in requests.values():
            cmd["ledger"]["payment"]["cents"] = 0
            cmd["lines"][0]["cents"] = 5
            cmd["impact"].update(cents=0, consequence="unaffected")
            execute(s, cmd)
        net = review(s, plan)["net_savings"]
        assert net["paid_saved_cents"] == 0 and net["loss_avoided_cents"] == 0
        assert net["net_cents"] == 1 and all(p["net_cents"] == 0 for p in net["pairs"])


@pytest.mark.parametrize(
    "bad",
    [
        lambda d: d["lines"].clear(),
        lambda d: d["lines"][0].update(currency="USD"),
        lambda d: d["lines"][0].update(cents=True),
        lambda d: d["lines"][0].update(start=-1),
        lambda d: d["lines"][0].update(end=1021),
        lambda d: d["lines"][0].update(delivery=d["ledger"]["delivery"] + 1),
        lambda d: d["lines"][0].update(cents=800),
        lambda d: d["lines"][1].update(source=d["lines"][0]["source"]),
        lambda d: d["impact"].update(work="另一个项目"),
        lambda d: d["impact"].update(currency="USD"),
        lambda d: d["impact"].update(source="未提供"),
        lambda d: d["impact"].update(consequence="unaffected"),
        lambda d: d["ledger"].update(payment=None),
        lambda d: d["ledger"].update(human=None),
        lambda d: d["ledger"].update(maintenance=[[900, 1000]]),
        lambda d: d.update(project="b0"),
    ],
)
def test_reject_mixed_or_unreconciled_evidence_before_writing(bad):
    with database(now=START) as s:
        plan, requests = batch(s)
        cmd = requests["a0"]
        bad(cmd)
        before = s.conn.total_changes
        with pytest.raises(ValueError):
            execute(s, cmd)
        assert s.conn.total_changes == before
        assert review(s, plan)["net_savings"] is None


def test_receipts_require_owner_mature_window_and_original_lines():
    with database(now=START) as s:
        plan = register(s)
        first = receipt(s, plan, "a0")
        with pytest.raises(ValueError):
            execute(s, first)
        s.now += timedelta(seconds=20)
        with pytest.raises(ValueError):
            agent(s, 1, first)
        execute(s, first)
        second = receipt(s, plan, "b0")
        s.now += timedelta(seconds=20)
        second["lines"][0]["source"] = "明细Ａ０ 行0"
        with pytest.raises(ValueError):
            execute(s, second)
        with pytest.raises(ValueError):
            execute(s, dict(second, expected=False))


@pytest.mark.parametrize(
    "change",
    [dict(quality=92), dict(severe=1), dict(seconds=3601), dict(paid=201), dict(assessed=False)],
)
def test_earlier_or_cheaper_does_not_erase_quality_controls(change):
    with database(now=START) as s:
        plan, requests = batch(s, last=change)
        for req in requests.values():
            execute(s, req)
        r = review(s, plan)
        assert r["net_savings"] is None and r["decision"] != "owner_review"
        assert r["registered"] == 2 and r["candidate"]["observed_severe"] == change.get("severe", 0)


def test_replay_detects_mutated_evidence_without_erasing_failure_or_signed_delivery():
    with database(now=START) as s:
        plan, requests = batch(s)
        for req in requests.values():
            execute(s, req)
        item = s.last("outcome_receipt", "a1")
        item["evidence"]["impact"]["cents"] = 200000
        body = {k: v for k, v in item.items() if k not in ("id", "key", "at")}
        s.conn.execute("update entries set payload=? where id=?", (encode(body), item["id"]))
        r = review(s, plan)
        assert r["accounting"]["invalid"] == 1 and r["net_savings"] is None
        assert r["baseline"]["completion"] == [2, 2] and r["decision"] == "insufficient"


def test_cross_project_maintenance_cannot_charge_the_same_owner_second_twice():
    with database(now=START) as s:
        plan, requests = batch(s, gap=0)
        s.now += timedelta(seconds=20)
        for req in requests.values():
            execute(s, req)
        r = review(s, plan)
        assert r["net_savings"] is None and r["decision"] == "insufficient"
        assert r["accounting"]["owner_overlap"]


@pytest.mark.parametrize("value", [True, -1, 0.1, None, 10**9 + 1])
def test_reject_non_integer_or_out_of_range_rates(value):
    with database(now=START) as s, pytest.raises(ValueError):
        register(s, value)


def test_old_batches_cannot_gain_a_retrospective_rate_or_claim_savings():
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        one = receipt(s, plan, "a0")
        with pytest.raises(ValueError):
            execute(s, one)
        assert review(s, plan)["net_savings"] is None


@pytest.mark.parametrize("order", [("a0", "b0"), ("a0", "b0", "a1", "b1")])
def test_no_favorable_subset_or_same_order(order):
    with database(now=START) as s:
        plan, requests = batch(s, order=order)
        for cmd in requests.values():
            execute(s, cmd)
        report = review(s, plan)
        assert len(report["pairs"]) == 2
        assert report["net_savings"] is None and report["decision"] != "owner_review"


def test_correction_cannot_launder_an_altered_prior_or_a_reused_reference():
    with database(now=START) as s:
        plan, requests = batch(s)
        old = execute(s, requests["a0"])
        changed = dict(requests["a0"], replaces=old["id"], reason="修正行7")
        old_line = changed["lines"][0]["source"]
        changed["lines"][0]["source"] = "更正行201"
        execute(s, changed)
        other = requests["a1"]
        other["impact"]["source"] = old_line
        with pytest.raises(ValueError):
            execute(s, other)
        other["impact"]["source"] = "其他损失82"
        for key in ORDER[1:]:
            execute(s, requests[key])
        assert review(s, plan)["net_savings"]
        s.conn.execute("update entries set stamp=? where id=?", (START.isoformat(), old["id"]))
        assert review(s, plan)["net_savings"] is None


def test_persisted_cli_reads_the_same_totals_without_private_text(tmp_path, monkeypatch):
    from nivri.cli import home
    from nivri.cli import run as cli

    monkeypatch.setenv("NIVRI_HOME", str(tmp_path))
    monkeypatch.setattr("nivri.store.utc", lambda: START + timedelta(days=1))
    state = home() / "personal.sqlite3"
    with database(state, now=START) as s:
        plan, requests = batch(s)
        for k in ORDER[:-1]:
            execute(s, requests[k])
    path = tmp_path / "request.json"
    path.write_text(encode(requests["a1"]), encoding="utf8")
    assert cli(["run", str(path)])["stored"] == "outcome_receipt"
    path.write_text(
        encode(dict(op="outcome_review", key=plan["key"], expected=plan["id"])), encoding="utf8"
    )
    result = cli(["run", str(path)])
    assert result["net_savings"]["net_cents"] == 150 and "票据" not in encode(result)
    with database(state) as s:
        assert s.conn.execute("pragma user_version").fetchone()[0] == 1
