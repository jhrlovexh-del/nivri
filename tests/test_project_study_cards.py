"""Real delays and fresh problems apply only to the learner, never to model output."""

import csv
import json
from datetime import timedelta
from fractions import Fraction

import pytest
from test_lab_lessons import lab as lab
from test_source_revisions import revise, sample
from test_table_projects import launch

from nivri import service, store
from nivri.store import database, encode


def interface(path, board, ref, rid):
    def perform(op="", **data):
        return board.command(
            path, dict(op="mission_study" + ("_" + op if op else ""), **ref, run=rid, **data)
        )

    return perform


@pytest.fixture
def exercise(tmp_path, monkeypatch):
    path = tmp_path / "human.sqlite"
    report, log, board, ref, _ = sample(path)
    now = [store.utc()]
    monkeypatch.setattr(store, "utc", lambda: now[0])
    do = interface(path, board, ref, report["id"])
    yield do, path, now, board, ref, report
    assert len(log) == 6, "study must not request a model"


def solve(card):
    rows = list(csv.DictReader(card["data"].splitlines()))
    rates = {r["站点"]: Fraction(int(r["丢包数"]), int(r["发包数"])) for r in rows}
    v = max(rates.values())
    return dict(
        work=str(next(iter(rates.values()))),
        value=str(v),
        labels="、".join(reversed([k for k, n in rates.items() if n == v])),
    )


def submit(do, question, **kw):
    return do("answer", ticket=question["id"], assisted=False, answer=solve(question), **kw)


def test_delayed_fresh_work_never_promotes_user_or_opens_in_advance(exercise):
    do, path, now, board, ref, report = exercise
    assert do()["phase"] == "ready"
    assert do()["records"] == []
    original = now[0]
    card = do("begin")["card"]
    assert do("begin")["card"] == do()["card"] == card
    assert set(card) == {"id", "task", "data", "fields", "topic"}
    assert "北,100,5,20" not in card["data"]
    assert not any(
        k in encode(do()) for k in ('"solution"', '"grade"', '"answer"', '"expected"', '"hint"')
    )
    with database(path) as s:
        state = service.state(s)
        assert not state["practice"] and card["data"] not in str(state)
    for bad in (
        dict(actor="model"),
        dict(with_chatgpt=True),
        dict(now="2099-01-01"),
        dict(assisted=False),
    ):
        with pytest.raises(ValueError):
            do(
                "answer",
                ticket=card["id"],
                answer=solve(card),
                **{**dict(assisted=False), **bad, **({"extra": 1} if "assisted" in bad else {})},
            )
    first = submit(do, card)
    assert first["phase"] == "waiting" and first["independent"] == 1
    assert first["records"][0]["stage"] == 0 and first["feedback"]["correct"]
    assert first["next"] == (original + timedelta(days=7)).isoformat()
    with pytest.raises(ValueError):
        submit(do, card)
    now[0] = original + timedelta(days=7, seconds=-1)
    with pytest.raises(ValueError):
        do("begin")
    now[0] += timedelta(seconds=1)
    status = board.command(path, dict(op="mission_status", **ref))
    assert [v["run"] for v in status["study_due"]] == [report["id"]]
    second = do("begin")["card"]
    assert second["data"] != card["data"] and "feedback" not in do()
    assert submit(do, second)["next"] == (original + timedelta(days=30)).isoformat()
    now[0] = original + timedelta(days=30)
    third = do("begin")["card"]
    assert third["data"] not in (card["data"], second["data"])
    final = submit(do, third)
    assert final["phase"] == "complete" and final["independent"] == 3
    assert [r["stage"] for r in final["records"]] == [0, 7, 30]
    assert final["retention"] == "reported_30" and final["verified_gain"] is False
    with database(path) as s:
        state = service.state(s)
        assert not state["practice"]
        item = state["project_studies"][0]
        assert item["independent"] == 3 and item["run"] == report["id"]
        assert card["data"] not in encode(item) and "answer" not in encode(item)
    with pytest.raises(ValueError):
        do("begin")
    assert (
        board.command(path, dict(op="mission_status", **ref))["current"]["artifact"]
        == report["artifact"]
    )


def test_hint_is_irreversible_and_late_results_need_a_real_interval(exercise):
    do, path, now, *_ = exercise
    card = do("begin")["card"]
    assert do("hint", ticket=card["id"])["hint"]
    assert do()["hint"]
    result = submit(do, card)
    assert result["feedback"]["correct"] and result["records"][-1]["assisted"]
    assert not result["independent"] and result["retention"] == "unknown"
    now[0] += timedelta(days=1)
    card = do("begin")["card"]
    result = do("answer", ticket=card["id"], assisted=True, answer=solve(card))
    assert not result["independent"]
    now[0] += timedelta(days=1)
    submit(do, do("begin")["card"])
    now[0] += timedelta(days=40)
    result = submit(do, do("begin")["card"])
    assert result["next"] == (now[0] + timedelta(days=7)).isoformat()
    assert result["retention"] == "reported_7"
    with pytest.raises(ValueError):
        do("begin")
    now[0] += timedelta(days=7)
    question = do("begin")["card"]
    wrong = dict(solve(question), work="123456")
    fail = do("answer", ticket=question["id"], assisted=False, answer=wrong)
    assert not fail["feedback"]["correct"] and "work" in fail["feedback"]["missed"]
    assert fail["independent"] == 0 and fail["retention"] == "unknown"
    assert len(fail["records"]) == 5
    now[0] += timedelta(days=1)
    assert do("begin")["stage"] == 0


def test_scope_pause_reopen_and_stale_source(exercise):
    do, path, now, board, ref, report = exercise
    first = do("begin")["card"]
    for data in [
        dict(assisted=0, answer=solve(first)),
        dict(assisted=False, answer={}),
        dict(assisted=False, answer=dict(solve(first), value="1/0")),
        dict(answer=solve(first)),
    ]:
        with pytest.raises(ValueError):
            do("answer", ticket=first["id"], **data)
    assert do("pause", ticket=first["id"])["phase"] == "paused"
    with pytest.raises(ValueError):
        submit(do, first)
    assert do("continue", ticket=first["id"])["card"] == first
    revise(path, ref, report["citation"]["id"])
    assert do()["phase"] == "held" and not do().get("card")
    with pytest.raises(ValueError):
        submit(do, first)
    with database(path) as s:
        assert not service.state(s)["project_studies"]


def test_abandon_cannot_be_used_to_fish_for_fresh_questions(exercise):
    do, path, now, *_ = exercise
    first = do("begin")["card"]
    result = do("skip", ticket=first["id"])
    assert result["records"][0]["skipped"] and not result["independent"]
    with pytest.raises(ValueError):
        do("begin")
    with pytest.raises(ValueError):
        do("hint", ticket=first["id"])
    now[0] += timedelta(days=1)
    assert do("begin")["card"]["data"] != first["data"]


def test_tampering_or_clock_reversal_disables_growth_claims(exercise):
    do, path, now, *_ = exercise
    card = do("begin")["card"]
    now[0] += timedelta(minutes=6)
    submit(do, card)
    now[0] -= timedelta(seconds=1)
    assert do()["phase"] == "held"
    now[0] += timedelta(seconds=1)
    with database(path) as s:
        entry = s.last("study_event", str(exercise[-1]["id"]))
        data = json.loads(
            s.conn.execute("select payload from entries where id=?", (entry["id"],)).fetchone()[0]
        )
        data["data"]["answer"]["value"] = "900"
        s.conn.execute("update entries set payload=? where id=?", (encode(data), entry["id"]))
    assert do()["phase"] == "held" and not do().get("feedback")
    with database(path) as s:
        assert not service.state(s)["project_studies"]


def test_restored_open_card_requires_new_basis(exercise, tmp_path):
    do, path, _, board, ref, report = exercise
    card = do("begin")["card"]
    saved = tmp_path / "copy.jsonl"
    copy = tmp_path / "copy.db"
    with database(path) as s:
        store.export_file(s, saved)
    with database(copy) as s:
        store.restore_file(s, saved)
    read = interface(copy, board, ref, report["id"])
    assert read()["phase"] == "held"
    with pytest.raises(ValueError):
        submit(read, card)
    assert do()["card"] == card


def test_bpsk_exercise_requires_working_and_a_new_tie(lab):
    board, ref, path, report, calls = lab
    do = interface(path, board, ref, report["id"])
    card = do("begin")["card"]
    question = card["data"]
    assert 0 in question["received"]
    assert question["one"] == -question["zero"]
    bits = "".join(
        str(question["tie"] if x == 0 else int(x * question["one"] > 0)) for x in question["received"]
    )
    n = sum(a != b for a, b in zip(bits, question["sent"], strict=True))
    result = do("answer", ticket=card["id"], answer=dict(work=bits, value=str(n)), assisted=False)
    assert result["feedback"]["correct"] and not calls


def test_constant_table_is_not_a_transfer_test(tmp_path):
    path = tmp_path / "constant.db"
    report, _, board, ref = launch(path, goal="求时延-时延的最大值")
    assert report["artifact"]
    do = interface(path, board, ref, report["id"])
    with pytest.raises(ValueError, match="可区分"):
        do("begin")
    assert do()["phase"] == "ready"


def example_proof(card):
    rows = list(csv.DictReader(card["data"].splitlines()))
    values = {r["站点"]: Fraction(int(r["丢包数"]), int(r["发包数"])) for r in rows}
    contrary = next(k for k in values if values[k] != values["甲"])
    return dict(
        rule="丢包数 / 发包数",
        index=contrary,
        witness=str(values[contrary]),
        derivation="先逐行取商再比较，分母各不相同，不能按丢包数量直接排名。",
    )


def test_rule_runs_on_a_second_sealed_set_and_explanation_is_never_auto_scored(exercise):
    do, path, now, board, ref, report = exercise
    card = do("begin")["card"]
    with database(path) as s:
        other = s.by_id("study_event", card["id"])["data"]["holdout"]["data"]
        assert other != card["data"] and other not in encode(do_in_memory(s, ref, report))
    proof = example_proof(card)
    result = submit(do, card, proof=proof)
    assert result["feedback"]["checks"] == dict(rule=True, witness=True, derivation="unreviewed")
    assert result["records"][0]["implementation"] and not result["verified_gain"]
    assert proof["derivation"] not in encode(result)
    assert do("record", ticket=card["id"])["proof"] == proof
    with database(path) as s:
        assert proof["derivation"] not in encode(service.state(s))
    now[0] += timedelta(days=7)
    later = do("begin")["card"]
    assert later["data"] != other
    with pytest.raises(ValueError):
        do("record", ticket=card["id"])
    assert submit(do, later, proof=example_proof(later))["records"][-1]["reused_explanation"]


def do_in_memory(s, ref, report):
    from nivri import study_cards

    return study_cards.Study(s, s.last("project", ref["key"]), report["id"]).view(s.now)


@pytest.mark.parametrize(
    "bad",
    [dict(rule="发包数/丢包数"), dict(index="甲"), dict(witness="987654"), dict(rule="total(丢包数)")],
)
def test_wrong_rule_or_non_example_cannot_support_independent_proof(exercise, bad):
    do, *_ = exercise
    card = do("begin")["card"]
    result = submit(do, card, proof=dict(example_proof(card), **bad))
    assert not result["independent"] and not result["feedback"]["correct"]
    assert result["records"][0]["attempted_rule"]
    assert not result["records"][0]["implementation"]


def test_bpsk_implementation_and_counterexample_include_tie(lab):
    board, ref, path, report, calls = lab
    do = interface(path, board, ref, report["id"])
    card = do("begin")["card"]
    d = card["data"]
    bits = "".join(str(d["tie"] if x == 0 else int(x * d["one"] > 0)) for x in d["received"])
    i = next(i for i, b in enumerate(bits) if b != bits[0])
    proof = dict(
        rule="x" + (">" if d["one"] == 1 else "<") + ("=" if d["tie"] else "") + "0",
        index=str(i + 1),
        witness=bits[i],
        derivation="根据两个已知电平的距离选择，等距时按题设处理。",
    )
    count = sum(a != b for a, b in zip(bits, d["sent"], strict=True))
    v = do(
        "answer",
        ticket=card["id"],
        answer=dict(work=bits, value=str(count)),
        assisted=False,
        proof=proof,
    )
    assert v["records"][0]["implementation"] and not calls


@pytest.mark.parametrize("one,tie", [(-1, 0), (-1, 1), (1, 0), (1, 1)])
def test_hidden_bpsk_data_cannot_change_the_calibration(one, tie):
    from nivri import study_proof, study_variants

    run = {"delivery": "bpsk"}
    sent = "001011"
    data = dict(one=one, zero=-one, tie=tie, sent=sent, received=[0, -3, 2, 6, -5, 1])
    public = dict(topic="bpsk", data=data)
    _, key = study_variants.solve(run, public)
    sealed = study_variants.generate(
        run, {store.digest(data), store.digest(key["expected"])}, "bpsk", like=public
    )
    hidden = sealed["data"]
    assert (hidden["one"], hidden["zero"], hidden["tie"]) == (one, -one, tie)
    assert hidden["received"] != data["received"] and hidden["sent"] != sent
    sign = ">" if one == 1 else "<"
    for exercise in (public, sealed):
        target = list(study_proof.outcomes(run, exercise).values())
        for rule in ("x>0", "x<0", "x<=0", "x>=0"):
            ok = rule == "x" + sign + ("=" if tie else "") + "0"
            assert (study_proof.apply(run, exercise, rule) == target) == ok
