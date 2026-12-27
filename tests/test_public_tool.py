"""Public numeric examples have one narrowly scoped grant. All clients are fixtures."""

from types import SimpleNamespace

import pytest
from test_group_discovery import GOAL, TABLE, decide, design, other
from test_subscriptions import fake, team
from test_task_models import sample as sample

from nivri import connections
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, encode


@pytest.fixture
def room(tmp_path, monkeypatch):
    path = tmp_path / "public.sqlite3"
    ref, models = team(path)
    sent = []
    replies = [design, other, decide]

    def infer(body, control):
        control.before_send()
        sent.append(body)
        return dict(
            reported_model=control.config.model, finish="stop", text=encode(replies.pop(0)(body))
        )

    fake(monkeypatch, [])
    monkeypatch.setattr(connections, "infer", infer)
    board = Missions(Runtime(None))

    def cmd(op, **args):
        return board.command(path, dict(op="mission_" + op, **ref, **args))

    def status():
        return cmd("status", with_chatgpt=True)

    args = dict(with_chatgpt=True, stamp=status()["stamp"], goal=GOAL, limit=4, public_samples=TABLE)

    def confirm(**change):
        scope = {**args, **change}
        preview = cmd("preview", **scope)
        assert not sent
        return dict(scope, subscription_permit=preview["permit"])

    def finish(options=None):
        cmd("start", **(options or confirm()))
        board.thread.join(18)
        assert not board.thread.is_alive()
        return status()["current"]

    yield SimpleNamespace(**locals())
    board.close()


def test_public_proof_and_choices_never_contain_private_fields(room):
    w = room
    preview = w.cmd("preview", **w.args)
    assert preview["used"] == [20] and not w.sent
    assert preview["models"] == ["gpt-one", "gpt-two"]
    report = preview["public_scope"]
    assert report["reserved"] == 2 and report["pending"] == 1
    assert len(report["development"]) == 3 and report["development"][0]["target"] == "4"
    done = w.finish(dict(w.args, subscription_permit=preview["permit"]))
    assert done["status"] == "delivered" and done["calls"] == 3 and done["subscription"] is True
    assert [m["model"] for m in w.sent] == ["gpt-one", "gpt-two", "gpt-two"]
    for word in (
        GOAL,
        "设备",
        "时延",
        "耗时",
        "未开放",
        "7041",
        "7043",
        "917123",
        "待处理",
        "local-team",
    ):
        assert word not in encode([report, w.sent])
    assert all(m["max_tokens"] is None and m.get("response_format") for m in w.sent)
    assert w.sent[0]["messages"] == w.sent[1]["messages"]
    assert not done["resumable"] and done["artifact"]["source"]
    assert w.status()["current"]["artifact"] == done["artifact"] and len(w.sent) == 3
    with database(w.path) as s:
        run = s.last("mission", w.ref["key"])
        assert run["citation"] is None and "local_seats" not in run
        assert all(
            e["provider"] == "codex"
            for e in s.get("mission_event", str(run["id"]))
            if e["action"] == "request"
        )


def test_duplicate_reworks_one_member_and_a_bad_review_keeps_the_seal(room, monkeypatch):
    from nivri import group_lab

    def forbidden(*args):
        pytest.fail("Opened the holdout after a bad review")

    monkeypatch.setattr(group_lab, "judge", forbidden)
    room.replies[:] = [design, design, design, lambda m: decide(m, wrong=True)]
    result = room.finish()
    assert result["status"] == "blocked" and result["code"] == "group_trial_incorrect"
    assert result["calls"] == 4 and result["reworks"] == 1 and not result["artifact"]
    assert [m["model"] for m in room.sent] == ["gpt-one", "gpt-two", "gpt-one", "gpt-two"]


def test_text_and_public_tool_permissions_cannot_be_exchanged(room):
    w = room
    document = dict(w.args, limit=6)
    document.pop("public_samples")
    text = w.cmd("preview", **document)
    with pytest.raises(ValueError):
        w.cmd("start", **w.args, subscription_permit=text["permit"])
    tool = w.confirm()
    with pytest.raises(ValueError):
        w.cmd("start", **document, subscription_permit=tool["subscription_permit"])
    assert not w.sent and not w.status()["current"]


@pytest.mark.parametrize(
    "change",
    [
        dict(limit=5),
        dict(limit=3),
        dict(goal="本机团队找出计算规律，做成工具。"),
        dict(goal="只讨论计算方法"),
        dict(goal="把文件发给团队"),
        dict(public_samples=""),
        dict(public_samples=None),
        dict(public_samples={"source": 1}),
        dict(delivery="auto"),
        dict(delivery="group_tool"),
        dict(citation=1),
        dict(table=TABLE),
        dict(with_chatgpt=False),
    ],
)
def test_nothing_else_can_use_the_protocol_or_cause_a_quota_lookup(room, monkeypatch, change):
    monkeypatch.setattr(
        connections, "check_subscription", lambda *_: pytest.fail("unexpected metadata lookup")
    )
    with pytest.raises(ValueError):
        room.cmd("preview", **{**room.args, **change})
    assert not room.sent


def test_changing_even_a_withheld_number_cancels_the_permission(room):
    cmd = room.confirm()
    cmd["public_samples"] = TABLE.replace("917123", "917109")
    with pytest.raises(ValueError, match="重新核对"):
        room.cmd("start", **cmd)
    assert not room.sent and not room.status()["current"]


@pytest.mark.parametrize("interrupt", [False, True])
def test_wire_scope_and_current_quota_for_each_temporary_role(sample, monkeypatch, interrupt):
    from nivri import codex_bridge

    w = sample
    view = w.cmd("status", **w.source)
    spec = dict(**w.source, stamp=view["stamp"], goal=GOAL, limit=4, public_samples=TABLE)
    opened = []
    checks = []
    with database(w.path) as db:
        before = list(db.get("binding"))

    class Wire(codex_bridge.Client):
        def call(self, method, params):
            if method == "account/rateLimits/read":
                checks.append(1)
                if interrupt and len(checks) > 2:
                    return {}
            if method == "thread/start":
                assert (
                    params["ephemeral"]
                    and not params["dynamicTools"]
                    and params["approvalPolicy"] == "never"
                )
                opened.append(params)
            result = super().call(method, params)
            if method == "turn/start":
                request = dict(
                    messages=[{}, dict(content=params["input"][0]["text"])],
                    response_format=dict(schema=params["outputSchema"]),
                )
                response = [design, other, decide][len(w.log) - 1](request)
                events = list(self.inbox)
                events[0]["params"]["item"]["text"] = encode(response)
                self.inbox = iter(events)
            return result

    monkeypatch.setattr(codex_bridge, "Client", Wire)
    permit = w.cmd("preview", **spec)
    assert len(checks) == 1 and not opened and not w.log
    consent = dict(spec, subscription_permit=permit["permit"])
    w.cmd("start", **consent)
    w.board.thread.join(18)
    assert not w.board.thread.is_alive()
    w.directory.entries.clear()
    result = w.cmd("status")["current"]
    assert not result["resumable"]
    if interrupt:
        assert result["status"] == "blocked" and not result["artifact"]
        assert len(w.log) == 1 and len(checks) == 3 and result["calls"] == 2
    else:
        assert len(w.log) == 3 and result["status"] == "delivered" and len(checks) == 4
        assert [p["model"] for p in opened] == ["gpt-one", "gpt-two", "gpt-two"]
    with database(w.path) as db:
        assert before == list(db.get("binding"))
    assert all("outputSchema" in p for p in w.log)
    wire = encode([w.log, opened])
    for token in ("do not silently send", "设备", "时延", "耗时", "7041", "917123", GOAL):
        assert token not in wire
    with pytest.raises(ValueError):
        w.cmd("start", **consent)
    assert len(w.log) == (1 if interrupt else 3)


@pytest.mark.parametrize("field", ["provider", "seat", "table", "scope", "subscription"])
def test_historical_edits_withdraw_the_artifact_without_resending(room, field):
    from test_document_trace import modify

    w = room
    done = w.finish()
    assert done["status"] == "delivered"
    with database(w.path) as db:
        run = db.last("mission", w.ref["key"])
        event = next(e for e in db.get("mission_event", str(run["id"])) if e["action"] == "request")
    if field == "provider":
        modify(w.path, event["id"], lambda x: x.update(provider="local"))
    elif field == "seat":
        modify(w.path, run["id"], lambda x: x["team_seats"][0].update(model="gpt-two"))
    elif field == "scope":
        modify(w.path, run["id"], lambda x: x.update(public_digest="f" * 64))
    elif field == "table":
        modify(w.path, run["id"], lambda x: x.update(table=TABLE.replace("917123", "991")))
    else:
        modify(w.path, run["id"], lambda x: x.update(subscription=False))
    after = w.status()["current"]
    assert not after["artifact"] and after["status"] == "blocked"
    assert len(w.sent) == 3


def test_pending_identical_to_development_is_rejected_before_account_access(room, monkeypatch):
    monkeypatch.setattr(
        connections, "check_subscription", lambda *_: pytest.fail("unexpected metadata lookup")
    )
    with pytest.raises(ValueError, match="重合"):
        room.confirm(public_samples=TABLE + "重复,6,\n重复,2,\n")


def test_two_column_headers_are_local_and_derived_options_are_neutral(room):
    from test_group_rules import UNIQUE

    w = room
    table = UNIQUE.replace("流量", "私有流量").replace("时长", "私有时长")
    result = w.finish(w.confirm(public_samples=table))
    assert result["status"] == "delivered"
    for name in table.splitlines()[0].split(","):
        assert name not in encode(w.sent)
    assert "数值1" in encode(w.sent) and "数值2" in encode(w.sent)
    assert "私有流量" in result["artifact"]["source"]


def test_an_earlier_success_cannot_replace_a_failed_refresh(room, monkeypatch):
    w = room
    old = w.confirm()

    def fail(models):
        raise ValueError("未核实")

    monkeypatch.setattr(connections, "check_subscription", fail)
    with pytest.raises(ValueError, match="未核实"):
        w.cmd("preview", **w.args)
    with pytest.raises(ValueError, match="重新核对"):
        w.cmd("start", **old)
    assert not w.sent


def test_same_project_use_retains_both_member_tests_without_subscription_calls(room):
    from nivri import group_reuse

    w = room
    done = w.finish()
    delivered = done["artifact"]
    with database(w.path) as s:
        run = s.by_id("mission", done["id"])
        program, details = group_reuse.recover(s, run, s.last("mission_end", str(done["id"])))
    assert program.source == delivered["source"] and len(program.checks) == 5
    assert details["tests"] == 5 and details["member_tests"] == 2
    assert len(w.sent) == 3
