"""Three signed decisions, one subsequent opportunity. No live inference."""

from dataclasses import replace

import pytest
from test_document_trace import modify
from test_selection_data import GOAL, TABLE
from test_selection_memory import PAIR, experiment

from nivri import delivery_library, delivery_sources
from nivri import selection_data as data
from nivri import selection_panel as panel
from nivri import selection_remedies as remedies
from nivri.store import encode

cases = [TABLE.replace("260,88", f"{n},88").replace("账单A", f"资料{n}") for n in range(260, 266)]


def series(tmp_path, *, miss=(0, 1), wrong_again=True, intervention="退回", prompted=True):
    w = experiment(tmp_path)
    before = w.board.runtime.infer
    current = [0]

    def inference(body, control):
        result = before(body, control)
        stage = w.log[-1][0]
        failure = current[0] in miss or (current[0] == 3 and wrong_again)
        if failure:
            if stage == panel.REWORK:
                result["text"] = encode(dict(proposal="丙｜R3C3=88"))
            elif stage == panel.REVIEW:
                choice = intervention if current[0] == 3 else "通过"
                text = "乙｜R2C3=95" if choice == "退回" else "丙｜R3C3=88"
                result["text"] = encode(dict(ruling=choice + "｜" + text))
        return result

    w.board.runtime.infer = inference
    w.settings["change"] = False
    results = []
    for i in range(3):
        current[0] = i
        _, result, _ = w.run(cases[i], "both" if prompted or i != 2 else "pass")
        results.append(result)
    current[0] = 3
    return w, results


@pytest.mark.parametrize("choice", ["退回", "通过", "暂缓"])
def test_product_selects_a_new_reviewer_check_and_retires_after_one_use(tmp_path, choice):
    w, history = series(tmp_path, intervention=choice)
    note = history[-1]["selection"]["remedy"]
    assert note["title"] == "对照合格选项" and [x["count"] for x in note["methods"]] == [0, 0, 2]
    offer, now, log = w.run(cases[3])
    assert offer["crosscheck"]["phase"] == "contrast" and offer["crosscheck"]["method"] == note["title"]
    assert len(log) == 8
    for stage, body in log:
        assert ("复核前的原件对照" in encode(body)) == (stage == panel.REVIEW)
        assert "程序核对本次原件" not in encode(body)
        assert "资料260" not in encode(body) and "资料261" not in encode(body)
    team = now["artifact"]["team"]
    proof = team["trial"]
    assert proof["given"] and proof["caught"] == (choice == "退回")
    assert not team["approved"] and proof["verdict"] == choice
    assert proof["draft"] == team["revision"]["id"] < proof["receipt"] < team["review"]["id"]
    assert proof["method"] == note["proof"] and proof == now["pairing"]["trial"]
    assert "95% >" in proof["evidence"][0]["text"] and "88%" in proof["evidence"][0]["text"]
    assert "复核前的原件对照" in now["artifact"]["text"]
    assert w.cmd()["current"]["artifact"] == now["artifact"]
    assert "crosscheck" not in w.preview(cases[4])[0] and len(w.log) == 32


def test_no_counterexample_if_the_new_draft_is_supported(tmp_path):
    w, _ = series(tmp_path, wrong_again=False)
    _, now, log = w.run(cases[3])
    trial = now["pairing"]["trial"]
    assert not trial["given"] and not trial["caught"] and not trial["evidence"]
    assert now["artifact"]["team"]["approved"]
    assert all("复核前的原件对照" not in encode(body) for _, body in log)


@pytest.mark.parametrize(
    "miss,prompted", [((0,), True), ((0, 1, 2), True), ((0, 1), False), ((), True)]
)
def test_incomplete_controls_or_no_recurrence_never_offer_a_trial(tmp_path, miss, prompted):
    w, results = series(tmp_path, miss=miss, prompted=prompted)
    assert not results[-1]["selection"]["remedy"]
    assert "crosscheck" not in w.preview(cases[3])[0]


def test_offer_bound_to_owner_and_eligible_direction(tmp_path):
    w, history = series(tmp_path)
    assert "crosscheck" not in w.preview(cases[3], PAIR.replace("最高", "最低"))[0]
    plan, request = w.preview(cases[3])
    w.cmd("selection_memory", **request, previous=plan["crosscheck"]["previous"], enabled=False)
    with pytest.raises(ValueError):
        w.cmd("start", **request, delivery="auto")
    offer, now, log = w.run(cases[3])
    assert not offer["crosscheck"]["enabled"] and "trial" not in now["artifact"]["team"]
    assert w.cmd("status", run=history[-1]["id"])["current"]["selection"]["remedy"] and len(log) == 8


@pytest.mark.parametrize("where", ["policy", "earlier", "comparison", "receipt"])
def test_forged_choice_or_evidence_stops_replay(tmp_path, where):
    w, series_rows = series(tmp_path)
    _, now, _ = w.run(cases[3])
    trial = now["pairing"]["trial"]
    if where == "earlier":
        modify(w.db, series_rows[0]["artifact"]["team"]["review"]["id"], lambda r: r.update(text="{}"))
    elif where == "policy":
        modify(w.db, now["id"], lambda r: r["crosscheck"]["policy"].update(methods=["gate"]))
    elif where == "comparison":
        modify(w.db, trial["receipt"], lambda r: r["challenge"]["evidence"][0].update(text="别的依据"))
    else:
        modify(w.db, trial["receipt"], lambda r: r.update(parents=[]))
    failed = w.cmd()["current"]
    assert failed["status"] == "blocked" and not failed["artifact"] and not failed.get("selection")
    assert len(w.log) == 32


def test_ties_missing_priorities_unknown_gates_and_foreign_rows():
    for raw in [
        TABLE.replace("260,88", "260,95"),
        TABLE.replace("5,300", "?,300"),
        TABLE.replace("5,300,95", "5,300,?"),
    ]:
        task = data.prepare(GOAL, raw)
        value = task.facts["R3C3"]["raw"]
        record = dict(answer=dict(pick="丙", cell="R3C3", value=value))
        assert "better" not in remedies.probes(task, data.certified(task), record)
    task = data.prepare(GOAL, TABLE)
    fact = dict(answer=dict(pick="甲", cell="R1C2", value="300"))
    assert set(remedies.probes(task, data.certified(task), fact)) == {"quote", "gate"}
    role = dict(answer=dict(pick="乙", cell="R2C3", value="95"))
    assert not remedies.probes(task, data.certified(task), role)


def test_short_sufficient_challenger_is_not_always_the_winner():
    raw = TABLE + "\n远端,跨站点复核结果,5,299,99"
    task = data.prepare(GOAL, raw)
    proof = remedies.probes(
        task, data.certified(task), dict(answer=dict(pick="丙", cell="R3C3", value="88"))
    )
    assert "R2C3" in proof["better"]["cells"] and "远端" not in proof["better"]["text"]


def test_any_false_objection_excludes_a_method():
    def case(n, wrong, names):
        return dict(
            run=n, wrong=wrong, direction=1, probes={name: dict(cells=[name]) for name in names}
        )

    test = [
        case(1, True, ["quote", "gate"]),
        case(2, True, ["quote", "better"]),
        case(3, False, ["quote"]),
    ]
    selected = remedies.select(test)
    assert selected["methods"] == ["gate", "better"]
    assert remedies.select([*test[:2], case(3, False, ["quote", "gate"])]) is None
    assert remedies.select([*test[:2], test[1]]) is None


def test_cross_workspace_analysis_requires_a_separate_matching_pin_for_every_record(tmp_path):
    w, results = series(tmp_path)
    refs = [
        delivery_sources.reference(w.db, "team", r["id"], "案例" + str(i))
        for i, r in enumerate(results, 1)
    ]

    def open_last(registered):
        kw = dict(registered=registered)
        items = delivery_library.action(tmp_path / "other", dict(op="delivery_list"), **kw)
        entries = items["rows"] if isinstance(items, dict) else items
        row = next(x for x in entries if x["number"] == results[-1]["id"])
        return delivery_library.action(
            tmp_path / "other",
            dict(op="delivery_open", slot=row["slot"], number=row["number"], check=row["check"]),
            **kw,
        )

    assert open_last(refs)["remedy"]["title"] == "对照合格选项"
    assert "remedy" not in open_last(refs[1:])
    assert "remedy" not in open_last([replace(refs[0], original="0" * 64), *refs[1:]])
    assert len(w.log) == 24
