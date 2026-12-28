"""Project feedback must not turn a consultation, pause or missing object into a grant."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from test_missions import workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, export_file, restore_file, utc


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "intent.sqlite3"
    ref = workspace(path)
    board = Missions(Runtime(None))

    def send(op, **kw):
        return board.command(path, dict(op="mission_" + op, **ref, **kw))

    def correct(goal, label="hold", days=30):
        view = send("judge", goal=goal)
        return send("label", goal=goal, ticket=view["ticket"], label=label, days=days)

    return send, correct, board, path, ref


def count(path):
    with database(path) as s:
        return s.conn.execute("select count(*) from entries").fetchone()[0]


def test_preview_is_readonly_and_receipt_is_single_use(project):
    send, _, _, path, _ = project
    before = count(path)
    text = "草稿备忘给社团拟一个新成员见面会的欢迎词"
    with patch("nivri.missions.roster", side_effect=AssertionError):
        prediction = send("judge", goal=text)
        assert prediction["decision"] == prediction["baseline"] == "specified"
        assert count(path) == before
        ticket = prediction["ticket"]
        with pytest.raises(ValueError):
            send("label", ticket=ticket, goal="另一个句子", days=7, label="consult")
        with pytest.raises(ValueError):
            send("label", ticket=ticket, goal=text, days=7, label="hold", with_chatgpt=True)
        ticket = send("judge", goal=text)["ticket"]
        receipt = send("label", ticket=ticket, goal=text, days=7, label="hold")
        assert receipt["outcomes"]["missed"] == 1
        with pytest.raises(ValueError):
            send("label", ticket=ticket, goal=text, days=7, label="specified")
    assert count(path) == before + 1
    with database(path) as s:
        raw = s.conn.execute("select payload from entries order by id desc limit 1").fetchone()[0]
        assert text not in raw and "社团" not in raw and ticket not in raw


def test_prequential_scope_and_actions(project, tmp_path):
    send, correct, _, path, _ = project
    a = "想法先收着给学弟写一封暑期活动说明"
    b = "想法先收着给学弟写一封暑期活动邀请"
    held = "想法先收着给学弟写一封暑期活动通知"
    correct(a)
    assert send("judge", goal=held)["decision"] == "specified"
    correct(b)
    prediction = send("judge", goal=held)
    assert prediction["decision"] == "hold" and not prediction["seen"]
    assert len(prediction["supports"]) >= 2
    stamp = send("status")["stamp"]
    with (
        patch("nivri.missions.connections.check_subscription", side_effect=AssertionError),
        patch("nivri.missions.roster", side_effect=AssertionError),
    ):
        for op, extra in (("start", {}), ("preview", {"with_chatgpt": True})):
            with pytest.raises(ValueError, match="本项目"):
                send(op, goal=held, stamp=stamp, limit=8, **extra)
    with database(path) as s:
        assert not list(s.get("mission"))
    assert correct(held)["outcomes"]["corrected"] == 1
    assert correct(held)["outcomes"]["corrected"] == 1
    alt = tmp_path / "next.sqlite3"
    other = workspace(alt)
    assert (
        Missions(Runtime(None)).command(alt, dict(op="mission_judge", goal=held, **other))["decision"]
        == "specified"
    )


def test_false_holds_and_duplicate_templates_are_not_hidden(project):
    send, correct, _, _, _ = project
    correct("留个念头给联谊会写一篇入场词")
    correct("留个念头给联谊会写一篇入场稿")
    text = "留个念头给联谊会写一篇入场信"
    before = send("judge", goal=text)
    assert before["decision"] == "hold"
    assert correct(text, "specified")["outcomes"]["regressed"] == 1
    assert send("judge", goal=text)["decision"] == "specified"
    case = "稍等再看下《候选文稿》今天的第1稿"
    correct(case)
    other = send("judge", goal="稍等再看下《材料》今天的第2稿")
    assert other["seen"]
    out = correct("稍等再看下《材料》今天的第2稿")
    assert out["outcomes"]["repeated"] >= 1
    assert send("judge", goal="留个念头给联谊会写一篇入场辞")["decision"] == "ambiguous"


@pytest.mark.parametrize("text", ["先别写社团通知", "请问如何安排志愿者", "继续按上次的来"])
def test_static_holds_outrank_labels(project, text):
    send, correct, _, _, _ = project
    baseline = send("judge", goal=text)["baseline"]
    assert baseline != "specified"
    correct(text, "specified")
    assert send("judge", goal=text)["decision"] == baseline
    with pytest.raises(ValueError):
        send("start", goal=text, limit=8, stamp=send("status")["stamp"])


def test_activation_expiry_restore_and_undo(project, tmp_path):
    send, correct, board, path, ref = project
    text = "搁置清单请做夏季的读书计划"
    correct(text, "consult")
    current = correct(text, "hold", 7)
    assert len(current["examples"]) == 1
    assert send("judge", goal=text)["decision"] == "hold"
    with database(path) as s:
        export_file(s, tmp_path / "old.jsonl")
    with patch("nivri.store.utc", return_value=utc() + timedelta(days=7, seconds=2)):
        assert not send("examples")["examples"]
        assert send("judge", goal=text)["decision"] == "specified"
    key = current["examples"][0]["id"]
    send("disable", receipt=key, revision=current["revision"])
    with pytest.raises(ValueError):
        send("disable", receipt=key, revision=current["revision"])
    assert send("judge", goal=text)["decision"] == "specified"
    other = tmp_path / "new.sqlite3"
    with database(other) as s:
        restore_file(s, tmp_path / "old.jsonl")
    assert board.command(other, dict(op="mission_judge", **ref, goal=text))["decision"] == "specified"


def test_conflicting_labels_same_template_cannot_enable_a_new_action(project):
    send, correct, _, _, _ = project
    correct("资料备忘整理《周记》第一篇", "hold")
    correct("资料备忘整理《月记》第一篇", "specified")
    trial = send("judge", goal="资料备忘整理《日记》第一篇")
    assert trial["decision"] == "ambiguous"
    assert trial["seen"] and len(trial["supports"]) == 2


def test_identical_project_name_on_another_installation_is_out_of_scope(project, tmp_path):
    send, _, board, _, _ = project
    path = tmp_path / "other.sqlite"
    ref = workspace(path)
    text = "留个问题给本次读书活动写一份通知"
    ticket = send("judge", goal=text)["ticket"]
    with pytest.raises(ValueError):
        board.command(
            path, dict(op="mission_label", goal=text, ticket=ticket, label="hold", days=30, **ref)
        )
    assert not board.command(path, dict(op="mission_examples", **ref))["examples"]


def test_stale_and_unverified_actions(project):
    send, correct, _, path, _ = project
    text = "研讨方向给实验室写一张招募海报"
    pending = send("judge", goal=text)
    correct("请写一篇新的课堂笔记", "specified")
    with pytest.raises(ValueError):
        send("label", goal=text, ticket=pending["ticket"], label="hold", days=30)
    before = count(path)
    for label, days in (("decide", 7), ("hold", 1), ("specified", True)):
        with pytest.raises(ValueError):
            send("label", goal=text, ticket=send("judge", goal=text)["ticket"], label=label, days=days)
    with patch("nivri.intent_memory.monotonic", return_value=0):
        token = send("judge", goal=text)["ticket"]
    with patch("nivri.intent_memory.monotonic", return_value=301):
        with pytest.raises(ValueError):
            send("label", goal=text, ticket=token, label="hold", days=7)
    assert count(path) == before
