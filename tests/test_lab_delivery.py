"""One goal through the public local run boundary. All inference here is scripted."""

import json

import pytest
from test_missions import workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, encode

GOAL = "完成 BPSK 在加性高斯白噪声信道下的误码率仿真，交付可复跑代码、逐点计数、曲线和结论。"


def start(path, infer, goal=GOAL, limit=12):
    ref = workspace(path)
    runtime = Runtime(None)
    runtime.infer = infer
    board = Missions(runtime)
    info = board.command(path, dict(op="mission_status", **ref))
    reply = board.command(
        path,
        dict(op="mission_start", delivery="bpsk", goal=goal, stamp=info["stamp"], limit=limit, **ref),
    )
    board.thread.join(10)
    assert not board.thread.is_alive()
    return board, ref, board.command(path, dict(op="mission_status", **ref, **reply))["current"]


def test_project_boundary_rejects_unrelated_request(tmp_path):
    with pytest.raises(ValueError, match="BPSK"):
        start(
            tmp_path / "p.sqlite",
            lambda *_: pytest.fail("provider called"),
            goal="举例说明，不要运行代码",
        )


def models(log, expressions=("x>=0",), reviews=None, order="独立计算理论"):
    left = iter(expressions)
    checks = iter(reviews or [dict(direction="减少", at_zero="1", verdict="通过", target="结论")])

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        log.append((stage, body, control.config.port))
        if stage == "项目拆解":
            output = dict(
                algorithm="写接收判决", comparison="对照理论", writing="解释样本局限", order=order
            )
        elif stage == "编写算法":
            output = dict(expression=next(left))
        elif stage == "实验解读":
            output = dict(analysis="信噪比增加时误码率总体降低，有限样本仍有波动。")
        elif stage in ("实验复核", "独立验码", "独立核数"):
            assert "写接收判决" not in body["messages"][-1]["content"]
            output = next(checks)
        else:
            pytest.fail("unexpected inference")
        return dict(text=encode(output), finish="stop", reported_model=body["model"])

    return infer


@pytest.fixture
def simulated_container(monkeypatch):
    from nivri import workshop

    calls = []

    def run(source, values):
        calls.append(source)
        if "abs(x)" in source:
            return dict(actual=[int(abs(x) > 0.5) for x in values])
        return dict(actual=[int(x >= 0) for x in values])

    monkeypatch.setattr(workshop, "execute", run)
    return calls


def test_lab_dag_solver_repair_and_export(tmp_path, simulated_container):
    import base64
    import io
    import zipfile

    path = tmp_path / "p.sqlite"
    log = []
    board, ref, run = start(path, models(log, ("abs(x)>0", "abs(x)>0.5")))
    assert run["status"] == "delivered", run["reason"]
    assert run["reworks"] == 2 and len(simulated_container) == 3
    assert run["artifact"]["owners"].keys() == {"writing"}
    assert log[-1][2] not in {port for _, _, port in log[:-1]}
    assert len([e for e in run["events"] if e["kind"] == "reference"]) == 1
    assert any(e["kind"] == "synthesis" for e in run["events"])
    artifact = run["artifact"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(artifact["archive"]))) as z:
        assert set(z.namelist()) == {"report.md", "raw.csv", "simulate.py", "counts.csv", "curve.svg"}
        assert len(z.read("raw.csv").splitlines()) == 2049
        assert z.read("report.md").decode() == artifact["text"]
        assert z.read("curve.svg").decode() == artifact["curve"]
    with database(path) as s:
        row = next(
            e
            for e in s.get("mission_event", str(run["id"]))
            if e["action"] == "measurement" and "bits" in e
        )
        payload = json.loads(
            s.conn.execute("select payload from entries where id=?", (row["id"],)).fetchone()[0]
        )
        payload["bits"] = "0" * len(payload["bits"])
        s.conn.execute("update entries set payload=? where id=?", (encode(payload), row["id"]))
    after = board.command(path, dict(op="mission_status", **ref))["current"]
    assert after["artifact"] is None and after["code"] == "lab_mismatch"
    assert len(simulated_container) == 3 and len(log) == 5


def test_bad_or_echoing_approval_is_not_evidence(tmp_path, simulated_container):
    replies = [
        dict(reason="用中文解释该行的误码率或判决依据和结论是否相符。", verdict="通过"),
        dict(larger="5"),
        dict(at_zero="1"),
    ]
    _, _, r = start(tmp_path / "p.sqlite", models([], reviews=replies))
    assert r["code"] == "lab_review" and not r["artifact"]
    assert len(simulated_container) == 2


@pytest.mark.parametrize("fault", ["missing", "extra", "flag", "sample", "order", "summary"])
def test_bad_serialization_never_reaches_review(tmp_path, simulated_container, monkeypatch, fault):
    from nivri import bpsk

    original = bpsk.verify

    def corrupted(spec, record):
        rows, files = original(spec, record)
        raw = files["raw.csv"].splitlines()
        if fault == "missing":
            raw.pop()
        if fault == "extra":
            raw.append(raw[-1])
        if fault == "flag":
            raw[1] = raw[1][:-1] + str(1 - int(raw[1][-1]))
        if fault == "sample":
            parts = raw[1].split(",")
            parts[3] = str(1.05 * float(parts[3]))
            raw[1] = ",".join(parts)
        if fault == "order":
            raw[1], raw[2] = raw[2], raw[1]
        if fault == "summary":
            files["counts.csv"] = files["counts.csv"].replace(",78,", ",77,", 1)
        files["raw.csv"] = "\n".join(raw) + "\n"
        return rows, files

    monkeypatch.setattr(bpsk, "verify", corrupted)
    log = []
    _, _, r = start(tmp_path / "p.sqlite", models(log))
    assert r["code"] == "lab_mismatch" and not r["artifact"]
    assert not any(stage == "实验复核" for stage, _, _ in log)


def test_reviewer_checks_recount_but_cannot_ignore_it(tmp_path, simulated_container):
    replies = [
        dict(direction="增加", at_zero="0", verdict="通过", target="结论"),
        dict(larger="10"),
        dict(at_zero="1"),
    ]
    log = []
    _, _, r = start(
        tmp_path / "p.sqlite",
        models(log, reviews=replies),
        goal="BPSK 仿真，-3,0,3 dB，每点 600 比特，种子 52。",
    )
    assert r["code"] == "lab_review" and not r["artifact"]
    assert any(e["kind"] == "recount" for e in r["events"])
    blind = next(body for stage, body, _ in log if stage == "独立核数")
    proof = blind["messages"][-1]["content"]
    assert "93 - 10 = 83" in proof and "10 - 93 = -83" in proof
    assert "上升" not in proof and "下降" not in proof


def test_disputed_veto_never_becomes_pass(tmp_path, simulated_container):
    replies = [
        dict(direction="增加", at_zero="0", verdict="返工", target="算法"),
        dict(larger="78"),
        dict(at_zero="1"),
        dict(verdict="通过", target="算法"),
    ]
    _, _, r = start(tmp_path / "p.sqlite", models([], reviews=replies))
    assert r["code"] == "lab_review" and not r["artifact"]


def test_review_second_form_and_budget(tmp_path, simulated_container):
    replies = [
        dict(direction="增加", at_zero="1", verdict="通过", target="算法"),
        dict(larger="78"),
        dict(at_zero="1"),
        dict(verdict="通过", target="算法"),
    ]
    _, _, r = start(tmp_path / "p.sqlite", models([], reviews=replies))
    assert r["status"] == "delivered"
    _, _, r = start(tmp_path / "p2.sqlite", models([], ("abs(x)>0", "abs(x)>0.5"), replies), limit=5)
    assert r["code"] == "budget" and r["calls"] == 5 and not r["artifact"]


def test_unresolved_never_replayed_and_prior_success_reused(tmp_path, simulated_container):
    path = tmp_path / "p.sqlite"
    log = []
    board, ref, r = start(
        path, models(log, reviews=[dict(direction="减少", at_zero="1", verdict="通过", target="结论")])
    )
    assert r["status"] == "delivered"
    req = next(e for e in r["events"] if e["kind"] == "request" and e["stage"] == "实验复核")
    with database(path) as s:
        # Recreate the exact two crash windows, starting on the far side of the send.
        s.conn.execute("delete from entries where id>?", (req["id"],))
    st = board.command(path, dict(op="mission_status", **ref))
    resume = dict(op="mission_resume", stamp=st["stamp"], run=r["id"], **ref)
    with pytest.raises(ValueError, match="禁止重发"):
        board.command(path, resume)
    with database(path) as s:
        s.conn.execute("delete from entries where id=?", (req["id"],))
    board.runtime.infer = models(log)
    board.command(path, resume)
    board.thread.join(10)
    recovered = board.command(path, dict(op="mission_status", **ref))["current"]
    assert recovered["status"] == "delivered" and recovered["id"] == r["id"]
    assert len(simulated_container) == 1 and len(log) == 5 and log[-1][0] == "实验复核"
    with pytest.raises(ValueError):
        board.command(path, resume)


def test_subscription_is_not_a_lab_grant(tmp_path):
    path = tmp_path / "p.sqlite"
    ref = workspace(path)
    board = Missions(Runtime(None))
    with pytest.raises(ValueError):
        board.command(
            path,
            dict(
                op="mission_start",
                delivery="bpsk",
                with_chatgpt=True,
                goal=GOAL,
                stamp="",
                limit=8,
                **ref,
            ),
        )
    with database(path) as s:
        assert not s.last("mission", "team")


@pytest.mark.parametrize(
    "expr",
    ["open('x')", "x.__class__", "lambda x:x", "x**3", "[x]", "abs(x,x)", "int('1')", "x;print(x)"],
)
def test_reject_undeclared_expressions(expr):
    from nivri import bpsk

    with pytest.raises(ValueError):
        bpsk.solver(expr)


def test_parameter_scope_and_calibration():
    from nivri import bpsk

    assert bpsk.protocol("BPSK 误码仿真，-3,0,4 dB，每点 100 比特，种子 52") == dict(
        n=100, seed=52, db=[-3, 0, 4]
    )
    for setting in ["瑞利衰落", "每点 3000 比特", "只解释", "先不要执行", "100000位", "6.5 dB"]:
        with pytest.raises(ValueError):
            bpsk.protocol(GOAL + setting)
    assert bpsk.infer_threshold({-1: 0, 1: 1}, 1) == "x >= 0.0"
    assert bpsk.infer_threshold({-3: 1, 1: 0}, 0) == "x < -1.0"

    assert bpsk.protocol("BPSK 误码仿真，−2、0、2 dB")["db"] == [-2, 0, 2]
    for question in ("比如做一个 BPSK 仿真实验", "BPSK 误码率如何仿真？"):
        with pytest.raises(ValueError):
            bpsk.protocol(question)


def test_reviewer_wrong_zero_is_a_veto(tmp_path, simulated_container):
    reviews = [
        dict(direction="增加", at_zero="1", verdict="通过", target="算法"),
        dict(larger="78"),
        dict(at_zero="0"),
    ]
    _, _, r = start(tmp_path / "p.sqlite", models([], reviews=reviews))
    assert r["code"] == "lab_review" and not r["artifact"] and len(simulated_container) == 2


def test_fresh_sandbox_must_agree_with_first(tmp_path, simulated_container, monkeypatch):
    from nivri import workshop

    original = workshop.execute
    monkeypatch.setattr(
        workshop,
        "execute",
        lambda code, values: {"actual": [0, 0, 1]} if len(values) == 3 else original(code, values),
    )
    checks = [dict(direction="增加", at_zero="1", verdict="通过", target="结论"), dict(larger="78")]
    _, _, r = start(tmp_path / "p.sqlite", models([], reviews=checks))
    assert r["code"] == "lab_mismatch" and r["artifact"] is None


def test_no_fallback_when_sandbox_unavailable(tmp_path, monkeypatch):
    from nivri import workshop

    def failed(*args):
        raise workshop.RuntimeInterrupted("unavailable", "fixture")

    monkeypatch.setattr(workshop, "execute", failed)
    _, _, r = start(tmp_path / "p.sqlite", models([]))
    assert not r["artifact"] and r["code"] == "lab_offline" and r["calls"] == 2


def test_review_veto_keeps_checked_siblings(tmp_path, simulated_container):
    log = []
    checks = [dict(direction="减少", at_zero="1", verdict="返工", target="结论")] * 2
    _, _, r = start(tmp_path / "p.sqlite", models(log, reviews=checks))
    assert r["code"] == "stalled" and not r["artifact"]
    assert len(simulated_container) == 1
    assert [stage for stage, *_ in log].count("实验解读") == 2


def test_only_verified_ability_carried_forward(tmp_path, simulated_container):
    from nivri import lab_flow

    path = tmp_path / "p.sqlite"
    _, _, run = start(path, models([], ("abs(x)>0", "abs(x)>0.5")))
    with database(path) as s:
        p = s.last("project", "team")
        seats = s.last("mission", "team")["local_seats"]
        history = lab_flow.prior(s, p, seats)
        assert history == {str(run["artifact"]["owners"]["writing"]): ["writing"]}
        assert not lab_flow.prior(s, dict(p, id=999), seats)
        assert not lab_flow.prior(s, p, [dict(m, binding=-1) for m in seats])
