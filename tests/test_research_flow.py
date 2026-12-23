"""Synthetic integration controls. No external connections or model calls."""

from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from nivri import forge, profiles, research_flow, team
from nivri.service import execute, state
from nivri.store import database


def package(name):
    text = "# synthetic module\n" * 10 + 'expression="sample"\n'
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("sample.py", text)
    raw = data.getvalue()
    return dict(package=name, sha256=sha256(raw).hexdigest()), raw, {"sample.py": text}


def experiment(folder, files, prior, result, cases):
    result.update(
        changed=1,
        files=1,
        before=1,
        after=0,
        unsupported=0,
        upgrade=forge.save(folder, "candidate.py", "fixture"),
        review=forge.save(folder, "review.json", {}),
        patch=forge.save(folder, "changes.diff", "local patch"),
    )
    return [[1, "SyntaxWarning", [0, 0, "x"], 1]]


def test_project_to_delivery_has_no_learner_credit(tmp_path, monkeypatch):
    db = tmp_path / "personal.sqlite3"
    monkeypatch.setattr(forge.forge_sources, "acquire", lambda name, v: package(name))
    monkeypatch.setattr(forge, "experiment", experiment)
    with database(db) as s:
        team.setup(s, ["Writer", "Reader"])
        p = execute(
            s, dict(op="project", role=1, key="flow", title="Test", version="v1", goal="review changes")
        )
        s.put(
            "binding",
            "2",
            mode="adapter",
            member_id=team.member(s, 2)["id"],
            project="flow",
            project_id=p["id"],
        )
    result = research_flow.launch(
        db,
        dict(
            op="forge_launch",
            key="flow",
            expected=p["id"],
            package="example",
            release="",
            library=False,
            meeting="",
        ),
    )
    with database(db) as s:
        current = s.last("project", "flow")
        assert current["stage"] == 5 and current["id"] == result["round"]
        assert profiles.scoped(s, team.member(s, 2), current)["mode"] == "adapter"
        base = dict(key="flow", version="v1", expected=current["id"], proof="fixture")
        review = dict(base, op="review", result="pass", claim="test", counterexample="negative")
        with pytest.raises(ValueError):
            execute(s, dict(review, role=1))
        execute(s, dict(review, role=2))
        path = tmp_path / "forge" / result["run"] / "changes.diff"
        path.write_bytes(b"tampered")
        with pytest.raises(ValueError):
            execute(s, dict(base, role=1, op="advance"))
        path.write_bytes(b"local patch")
        delivery = execute(s, dict(base, role=1, op="advance"))
        execute(
            s,
            dict(
                base,
                role=1,
                op="advance",
                expected=delivery["id"],
                track="team",
                method="check",
                applies="current",
                stop="errors",
            ),
        )
        assert state(s)["projects"][0]["achievement"] == "team"
        assert not list(s.get("practice"))
        p = s.last("project", "flow")
        execute(s, dict(base, expected=p["id"], op="advance", role=1, stage=4, reason="revise"))
        assert profiles.route(s, team.member(s, 2))["mode"] == "off"


def test_synthetic_field_chain_and_dispute(tmp_path):
    """Fabricated transport for predicate testing only. No provider is contacted."""
    from test_bench import setup
    from test_dispatch import draft
    from test_handoff import confirm
    from test_model import fixture
    from test_pairs import review

    from nivri.connect import agent
    from nivri.store import digest

    db, d = fixture(tmp_path)
    with database(db) as s:
        plan = execute(s, setup(s, d))
        execute(s, dict(op="skill_trial", key="fields", role=1, plan=plan["id"]))
        for i, (project, question) in enumerate(
            [("radio", "Count the channels"), ("storage", "Count the volumes")]
        ):
            p = execute(
                s, dict(op="project", role=1, key=project, title=project, goal=question, version="v1")
            )
            cmd = dict(
                draft(d),
                key=project,
                expected=p["id"],
                message=question,
                json_object=True,
                json_fields="total:int",
                transfer_method=True,
            )
            job = confirm(s, cmd)["id"]
            row = s.by_id("handoff", job)
            assert row["method"]["skill"] and "case A" not in str(row["method"])
            claim = agent(s, 1, dict(op="handoff_claim", job=job))
            req = digest(question)
            s.put(
                "handoff_sent",
                str(job),
                request=req,
                request_hash=row["request_hash"],
                claim=s.last("handoff_claim", str(job))["id"],
                recipient=digest("recipient"),
                provider=digest("provider"),
                terminal=digest("terminal"),
                name=digest("name"),
            )
            answer = '{"total":%d}' % (i + 2)
            receipt = agent(
                s,
                1,
                dict(op="handoff_reply", job=job, claim=claim["claim"], text=answer, result="done"),
            )
            s.put(
                "handoff_transport",
                str(job),
                receipt=receipt["id"],
                recipient=digest("recipient"),
                request=req,
                session=digest(project),
                envelope=digest(answer),
                answer=digest(answer),
                assistant_match="same",
            )
            review(s, job)
            assert state(s)["skills"][-1]["verified_stage"] == 3 + i
        s.put(
            "handoff_transport", str(job), receipt=receipt["id"], request=req, session=digest(project)
        )
        assert state(s)["skills"][-1]["verified_stage"] == 3
