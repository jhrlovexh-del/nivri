import pytest

from nivri.demo import seed
from nivri.exams import make
from nivri.service import execute, state
from nivri.store import database
from nivri.team import setup


def test_demo_and_gates():
    with database() as s:
        seed(s)
        seed(s)
        p = s.last("project", "field")

        def go(role=4, **d):
            return execute(s, dict(key="field", role=role, **d))

        def advance(obj, **d):
            return go(op="advance", version="v1", proof="receipt", expected=obj["id"], **d)

        def review(role, result, round=p):
            return go(
                role,
                op="review",
                version="v1",
                claim="x",
                counterexample="y",
                expected=round["id"],
                proof="z",
                result=result,
            )

        with pytest.raises(ValueError):
            review(4, "pass")
        review(2, "fail")
        with pytest.raises(ValueError):
            advance(p)
        back = advance(p, stage=4, reason="fix")
        with pytest.raises(ValueError):
            advance(back)
        new = advance(
            back, selfcheck="x", failure_case="y", assumption="a", unknowns="b", artifact="v1"
        )
        with pytest.raises(ValueError):
            advance(new)
        review(2, "pass", new)
        sent = advance(new)
        with pytest.raises(ValueError):
            advance(new)
        with pytest.raises(ValueError):
            advance(sent, ability=1)
        receipt = go(
            op="practice",
            level=2,
            project="field",
            actor="human",
            method="sketch",
            proof="test",
            bottleneck="time",
            exercise="draw",
            help="none",
        )
        assert advance(sent, ability=receipt["id"])
        assert s.last("project", "field")["stage"] == 7


def test_meeting():
    with database() as s:
        seed(s)

        def go(op, **d):
            return execute(s, dict(key="transfer", op=op, **d))

        assert "opinions" not in state(s)["meetings"][0]
        with pytest.raises(ValueError):
            go("reveal", chair=True)
        for i in [3, 4]:
            go("opinion", role=i, position="x", evidence="y", falsifier="f", unknowns="z")
        with pytest.raises(ValueError):
            go("opinion", role=4)
        assert len(go("reveal", chair=True)["opinions"]) == 3
        go("challenge", role=4, target=3, reason="contradiction", evidence="data")
        go("decide", chair=True, decision="hold", dissent="test size", reopen="after validation")
        assert go("meeting")["decision"]["dissent"] == "test size"


@pytest.mark.parametrize("lens", range(1, 7))
def test_grade(lens):
    with database() as s:
        setup(s, list("abcdef"))
        assert len(make(lens)[1]) == 2
        for v in ("a", "b"):
            q = execute(s, dict(op="exam", role=lens, version=v))
            assert "expected" not in q and not state(s)["grades"] if v == "a" else "expected" not in q
            answers = s.last("exam", q["key"])["expected"] if v == "a" else ["?"]
            d = dict(
                op="grade",
                role=lens,
                key=q["key"],
                answers=answers,
                seconds=1,
                fit=2,
                cost_milli=0,
                repeats=0,
                receipt="fixture",
            )
            r = execute(s, d)
            if v == "b":
                assert "正确率" in r["worse"] and r["values"][1] == 0.5
            with pytest.raises(ValueError):
                execute(s, d)


def test_knowledge_and_reuse():
    with database() as s:
        seed(s)
        fact = state(s)["memories"][0]
        a = dict(
            op="reuse", role=5, entry=fact["id"], key=fact["key"], proof="checked", target="course"
        )
        with pytest.raises(ValueError):
            execute(s, dict(a, version="v0"))
        assert execute(s, dict(a, version="v1"))
        with pytest.raises(ValueError):
            execute(s, dict(op="remember", key="a", role=2, intent="example"))
        e = dict(
            op="explore",
            key="abc",
            lane="open",
            role=2,
            version="1",
            source="ref",
            observation="s",
            impact="i",
            check="x",
        )
        execute(s, e)
        assert execute(s, e)["duplicate"]
