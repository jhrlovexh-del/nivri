"""Owner-only drafts and synthetic participants. No providers or network."""

import hashlib

import pytest
from test_channels import TARGET, event, run
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_owner import preview, projects
from test_profiles import binding, profile

from nivri.connect import agent
from nivri.handoff import live
from nivri.incident import coverage_report, requirements
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database


def task(d, name, **kw):
    return dict(draft(d, **kw), message=name + "区测绘。必须包含：地貌、湿度")


def test_direct_draft_after_omission_has_exact_executable_preview(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        first = confirm(s, task(d, "甲"))
        complete(s, first["id"], text="地貌为丘陵。")
        owner = OwnerChanges()
        change = task(d, "乙")
        before = s.conn.total_changes
        commit, view = preview(owner, s, change)
        assert before == s.conn.total_changes
        job = owner.action(s, "demo", commit)
        parcel = agent(s, 1, dict(op="handoff_claim", job=job["id"]))
        assert parcel["message"] == view["message"]
        assert "逐项自查" in parcel["message"] and "湿度" in parcel["message"].split("逐项自查")[-1]
        reply = dict(
            op="handoff_reply",
            job=job["id"],
            claim=parcel["claim"],
            result="done",
            text="地貌是平原。湿度：待补。",
        )
        agent(s, 1, reply)
        assert agent(s, 1, reply)["duplicate"]
        checks = list(s.get("requirement_check"))
        assert len(checks) == 2 and checks[-1]["suspended"]
        assert "逐项自查" not in preview(owner, s, task(d, "丙"))[1]["message"]


def test_omission_cannot_be_accepted_by_a_blanket_pass(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        author = confirm(s, task(d, "甲"))
        complete(s, author["id"], text="地貌、湿度。\n地貌：丘陵。\n湿度：")
        review = confirm(s, dict(op="handoff_review", job=author["id"], reviewer=2))
        complete(s, review["id"], 2, "pass", "都齐全。湿度「凭空写的读数」", counterexample="下雨")
        row = live(s, review["id"])
        assert row["status"] == "unknown"
        assert row["coverage"]["missing"] == ["湿度"]
        assert row["reply"]["result"] == "pass"
        for op in ("handoff_accept", "handoff_reuse"):
            with pytest.raises(ValueError):
                run(s, dict(op=op, job=review["id"]))
        assert not list(s.get("handoff_accept"))


@pytest.mark.parametrize("mode", ["muse", "grok"])
def test_channel_receipts_are_checked_once_and_pins_remain_exact(tmp_path, mode):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        confirm(s, binding(s, p, mode, recipient=TARGET[mode]))
        for i in (1, 2):
            msg = f"READONLY0{i} 甲区测绘。必须包含：地貌、湿度"
            req = dict(
                draft(d),
                role=p["role"],
                message=msg,
                wire_sha256=hashlib.sha256(msg.encode()).hexdigest(),
            )
            job = confirm(s, req)
            packet = run(s, dict(op="channel_draft", job=job["id"]))
            assert packet["message"] == msg
            for phase in ("ack", "running", "done"):
                data = {"text": "地貌为平原。"} if phase == "done" else {}
                cmd = dict(event(packet, phase, **data), proof=f"synthetic-{phase}-{i}")
                run(s, cmd)
                assert run(s, cmd)["duplicate"]
            observations = list(s.get("requirement_check"))
            assert len(observations) == i and observations[-1]["missing"] == ["湿度"]
            assert not observations[-1]["intervention"] and not observations[-1]["suspended"]


@pytest.mark.parametrize(
    "source",
    [
        "只是举例，每天投入 60 分钟。",
        "每天能投入30分钟吗？",
        "不要保存，我每天有30分钟。",
        "假设每天只有半小时",
    ],
)
def test_discussion_cannot_be_committed_as_an_allowance(source):
    with database() as s:
        change = dict(projects(s), source=source)
        owner = OwnerChanges()
        grant, _ = preview(owner, s, change)
        with pytest.raises(ValueError, match="原句"):
            owner.action(s, "demo", grant)
        assert not list(s.get("remember"))


@pytest.mark.parametrize(
    "source,minutes",
    [
        ("这个项目每天安排半小时", 30),
        ("我每天可以投入 1 小时 15 分钟。", 75),
        ("每天能投入一个半小时", 90),
        ("这个项目每天只能用二十五分钟", 25),
        ("每天最多８分钟", 8),
        ("每天 24 小时", 1440),
        ("昨天用 25 分钟", None),
        ("每天 20 到 30 分钟", None),
        ("每天 25 小时", None),
        ("每天有 3 0 分钟", None),
        ("每天 0 分钟", None),
        ("我每天大概能投 30 分钟，周三 60 分钟", None),
        ("同事说「每天30分钟」", None),
        ("每天 1.2 分钟", None),
    ],
)
def test_suggestion_is_local_read_only_and_is_never_a_grant(source, minutes):
    with database() as s:
        change = projects(s)
        gate = OwnerChanges()
        read = dict(
            op="budget_suggest", key="x", expected=change["expected"], previous=0, source=source
        )
        before = s.conn.total_changes
        hint = gate.action(s, "demo", read)
        assert hint.get("minutes") == minutes and not gate.pending
        assert "source" not in hint
        for wrong in (dict(previous=42), dict(expected=1), dict(minutes=12), dict(key="y")):
            with pytest.raises(ValueError):
                gate.action(s, "demo", read | wrong)
        with pytest.raises(ValueError):
            execute(s, read)
        with pytest.raises(ValueError):
            agent(s, 1, read)
        assert before == s.conn.total_changes


def test_real_quote_can_resolve_a_different_wording_but_cannot_self_approve(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        job = confirm(s, task(d, "乙"))["id"]
        answer = "地貌为平原。空气相对含水量为72%。"
        complete(s, job, text=answer)
        change = dict(op="handoff_review", job=job, reviewer=2)
        owner = OwnerChanges()
        grant, view = preview(owner, s, change)
        assert "条目名「答复中的连续原文」" in view["message"]
        reviewer = owner.action(s, "demo", grant)["id"]
        complete(s, reviewer, 2, "pass", "湿度「空气相对含水量为72%」", counterexample="缺测时不推断")
        row = live(s, reviewer)
        assert row["status"] == "pass" and not row["coverage"]["unresolved"]
        assert row["coverage"]["located"] == {"湿度": "空气相对含水量为72%"}
        with pytest.raises(ValueError):
            run(s, dict(op="handoff_reuse", job=reviewer))
        run(s, dict(op="handoff_accept", job=reviewer))
        assert run(s, dict(op="handoff_reuse", job=reviewer))["text"] == answer
        assert "逐项自查" not in preview(owner, s, task(d, "丙"))[1]["message"]


def test_explicit_sections_are_distinct_and_quotes_cannot_overlap():
    parts = requirements("测量。\n必须包含：地貌、湿度；必填项：温度")
    assert set(parts) == {"地貌", "湿度", "温度"}
    assert not requirements("举例：必须包含：地貌、湿度")
    assert not requirements("必须包含：地貌、地貌")
    assert not coverage_report(parts, "地貌是丘陵。湿度为70%，温度为30度。")["missing"]
    check = coverage_report(
        parts,
        "必须包含：地貌、温度、湿度。\n气象站未联网。",
        "湿度「气象站未联网」\n温度「气象站未联网」\n地貌「温度、湿度」",
    )
    assert set(check["unresolved"]) == {"温度", "地貌"}
    assert coverage_report(["温度", "温度计"], "温度计完好")["missing"] == ["温度"]
    assert coverage_report(["湿度", "温度"], "## 温度\n30 度\n## 湿度\n待补")["missing"] == ["湿度"]


def test_pending_draft_is_invalidated_by_new_omission_without_creating_a_note(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        owner = OwnerChanges()
        first = confirm(s, task(d, "甲"))
        grant, _ = preview(owner, s, task(d, "乙"))
        complete(s, first["id"], text="地貌为丘陵。")
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="重新核对"):
            owner.action(s, "demo", grant)
        assert before == s.conn.total_changes


def test_owner_decisions_survive_new_activity_but_never_duplicate_or_revive(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        first = confirm(s, task(d, "甲"))["id"]
        complete(s, first, text="地貌是平原，湿度为80%。")
        assert [x["job"] for x in state(s)["attention"]] == [first]
        reviewer = confirm(s, dict(op="handoff_review", job=first, reviewer=2))["id"]
        assert not state(s)["attention"]
        complete(s, reviewer, 2, "pass", "有两项记录。", counterexample="当日降雨")
        second = confirm(s, task(d, "乙"))["id"]
        complete(s, second, text="地貌为山地，湿度为65%。")
        confirm(s, task(d, "丙"))
        before = s.conn.total_changes
        act = state(s)["attention"]
        assert [x["job"] for x in act] == [reviewer, second]
        assert act[0]["ticket"] == s.by_id("handoff", first)["ticket"]
        assert execute(s, dict(op="next_step", key="demo", expected=d["expected"]))["job"] == reviewer
        assert state(s)["attention"] == act and before == s.conn.total_changes
        run(s, dict(op="handoff_accept", job=reviewer))
        assert [x["job"] for x in state(s)["attention"]] == [second]
        run(s, dict(op="handoff_stop", job=second))
        assert not state(s)["attention"]
    with database(db) as s:
        assert not state(s)["attention"]
