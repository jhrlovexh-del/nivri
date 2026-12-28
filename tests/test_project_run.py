import pytest

from nivri import import_cost, project_run
from nivri.store import database


def test_only_delays_function_local_uses():
    for text in (
        "import json\nvalue=json.dumps(1)",
        "import json; enabled=True\ndef read(text):\n    return json.loads(text)",
        "import json\ndef read(globals):\n    return json.loads(globals)",
        "import json\nfrom sys import path as globals\ndef read(x):\n    return json.loads(x)",
        "import json\ndef read(x):\n    match x:\n        case {'key': json}: return json",
        "from __future__ import annotations\ndef read():\n    return annotations",
        "import json\ndef read(json):\n    return json\n",
        "import json\nclass Parser:\n    load=json.loads\n",
        "import json\ndef convert(x=json.loads):\n    return x(1)\n",
    ):
        assert not import_cost.analyze(text)
    text = 'from json import loads as parse\ndef value(x):\n    "retain"\n    return parse(x)\n'
    (change,) = import_cost.analyze(text)
    edited = import_cost.relocate(text, *change)
    assert edited.index('"retain"') < edited.index("from json import loads")
    compile(edited, "candidate", "exec")


def test_lazy_import_respects_a_replaced_module_binding():
    import json

    text = "from json import loads as parse\ndef read(text):\n    return parse(text)\n"
    (change,) = import_cost.analyze(text)
    namespace = {}
    exec(import_cost.relocate(text, *change), namespace)
    assert "parse" not in namespace
    namespace["parse"] = lambda value: "custom"
    assert namespace["read"]("123") == "custom"
    del namespace["parse"]
    assert namespace["read"]("123") == 123
    assert namespace["parse"] is json.loads


def test_work_list_suppresses_superseded_actions_and_checks_completion(tmp_path):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    key = "b" * 32
    request = dict(op="work_list", key="case")
    with database(jobs.db) as s:
        s.put("work_order", key, project="case", scope={"sha256": "abc"}, lanes=["team"], budget=2)
        s.put("work_state", key, state="failed")
        s.put("work_event", key, lane="team", replies=[], votes={})
        s.put("work_event", key, lane="team", index=0, passed=False)
        s.put("work_method", "1", job=key, enabled=True)
        s.put("work_method", "1", job=key, enabled=False)
    (failed,) = jobs.action(request)
    assert not failed["can_finalize"]
    assert [m["enabled"] for m in failed["methods"]] == [False]
    with database(jobs.db) as s:
        s.put("work_event", key, lane="team", index=1, passed=True)
        s.put("work_method", "1", job="other", enabled=True)
    (complete,) = jobs.action(request)
    assert complete["can_finalize"]
    assert not any(m["enabled"] for m in complete["methods"])
    assert len(complete["events"]) == 3
    assert jobs.action(dict(op="work_list", key="other")) == []


def test_no_credit_for_unexercised_or_changed_behavior():
    def sample(n):
        return dict(api="a", digest="result", normal=1, loaded=n > 1, samples=3, modules=n)

    suite = dict(count=4, errors=0, failures=0, skips=0)
    a = dict(public=sample(7), holdout=sample(7), suite=suite)
    b = dict(public=sample(1), holdout=sample(1), suite=suite)
    assert import_cost.compare(a, b, a)
    assert not import_cost.compare(a, dict(b, holdout=dict(sample(1), digest="wrong")), a)
    assert not import_cost.compare(a, b, b)
    assert not import_cost.compare(a, dict(b, suite=dict(suite, errors=1)), a)
    assert not import_cost.compare(a, dict(b, public={"blocked": "missing"}), a)
    assert project_run.suite_status(dict(suite=dict(suite, count=0))) == "无可用用例"


def test_member_history_is_separate_and_format_change_is_not_skill_credit(tmp_path):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    with database() as s:
        s.put("work_event", "a", lane="team", votes={}, replies=[dict(number=3, model="old")])
        s.put("work_event", "a", lane="team", index=0, passed=True, suite="通过", dependency="json")
        person = dict(number=3, seat="3", key="old", role="lead", prior=None, profile=4)
        jobs.learn(s, "a", dict(members=[person], count=1))
        prior = project_run.method(s, 3)
        assert prior["model"] == "old" and project_run.method(s, 1) is None
        s.put("work_event", "b", lane="team", votes={"3": 0})
        s.put("work_event", "b", lane="team", index=0, passed=False, suite="未能执行")
        jobs.learn(s, "b", dict(members=[dict(person, prior=prior, key="new")], count=2))
        assert project_run.method(s, 3)["strategy"] == "short_vote"
        assert not s.last("work_credit", "3")["accepted"]
        assert project_run.method(s, 3)["model"] == "new"


def test_never_reissue_on_lost_approval_or_partial_finalization(tmp_path, monkeypatch):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    with pytest.raises(ValueError):
        jobs.action(dict(op="work_start", ticket="unknown"))
    key = "0" * 32
    with database(jobs.db) as s:
        s.put("work_order", key, lanes=["team"], budget=2)
        s.put("work_state", key, state="failed")
    monkeypatch.setattr(jobs, "check", lambda *args: None)
    with pytest.raises(ValueError, match="步骤未完成"):
        jobs.action(dict(op="work_finalize", job=key))


def test_dependency_boundaries(tmp_path, monkeypatch):
    from nivri import project_pool

    raw = "Requires-Dist: runtime>=1\nRequires-Dist: doc; extra == 'docs'\nRequires-Dist: other @ https://invalid.invalid/"
    monkeypatch.setattr(project_pool.lineage, "sources", lambda _: [("pkg.dist-info/METADATA", raw)])
    assert list(project_pool.requirements(b"")) == ["runtime"]
    (tmp_path / "dependencies").mkdir()
    (tmp_path / "dependencies" / "safe.whl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed dependency"):
        project_pool.bundle(tmp_path, [dict(filename="safe.whl", sha256="0" * 64)])
    with pytest.raises(ValueError, match="unsafe"):
        project_pool.bundle(tmp_path, [dict(filename="../safe.whl")])


def test_unassigned_source_can_exclude_the_only_target(tmp_path, monkeypatch):
    from nivri import project_pool

    rows = [dict(sha256="a"), dict(sha256="b", requires=True)]
    monkeypatch.setattr(project_pool.workshop, "load", lambda _: rows)
    monkeypatch.setattr(project_pool, "wheel", lambda _, r: r["sha256"])
    monkeypatch.setattr(
        project_pool.lineage, "sources", lambda k: [(k + ".py", f"def {k}(x): return x + 1")]
    )
    choices = [(rows[0], [dict(path="a.py", functions=["a"])])]
    assert project_pool.sibling_conflicts(tmp_path, choices)["blocked"] == ["a"]
    rows.pop()
    assert not project_pool.sibling_conflicts(tmp_path, choices)["blocked"]


@pytest.mark.parametrize(
    "result, reason",
    [
        ({"blocked": "missing dependency"}, "缺少依赖"),
        ({"blocked": "install"}, "安装失败"),
        ({"blocked": "sandbox"}, "无法执行"),
        ({"blocked": "interrupted"}, "断网容器"),
        ({"suite": {"count": 2, "errors": 0, "failures": 1, "skips": 0}}, "原版测试失败"),
        ({"suite": {"blocked": "private-path"}}, "无法执行"),
        ({"suite": {"count": 3, "errors": 0, "failures": 0, "skips": 0}}, None),
        ({"suite": {"count": 0, "errors": 0, "failures": 0, "skips": 0}}, None),
    ],
)
def test_preflight_precedes_every_lane_and_never_credits_a_block(tmp_path, monkeypatch, result, reason):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    row = dict(filename="tiny.whl", sha256="a")
    job = "a" * 32
    raw = b'[[{"filename":"tiny.whl","sha256":"a"},[{}]]]'
    (tmp_path / "plans.json").write_bytes(raw)
    order = dict(
        scope=row,
        manifest=project_run.sha(raw),
        lanes=["tool", "bare", "team"],
        preflight=True,
        started=0,
        members=[],
    )
    with database(jobs.db) as s:
        s.put("work_order", job, **order)
        s.put("work_state", job, state="running")
    seen = []
    monkeypatch.setattr(jobs, "check", lambda *_: None)
    monkeypatch.setattr(project_run.project_pool, "wheel", lambda *_: b"sample")

    def measure(wheel, name, plan, deps):
        assert (wheel, name, plan, deps) == (b"sample", "tiny.whl", None, {})
        seen.append("baseline")
        if result.get("blocked") == "interrupted":
            raise project_run.workshop.RuntimeInterrupted("container timeout", "synthetic", "removed")
        return result

    monkeypatch.setattr(import_cost, "measure", measure)
    monkeypatch.setattr(jobs, "lane", lambda *args: seen.append(args[-1]))
    jobs.run(job)
    with database(jobs.db) as s:
        state = s.last("work_state", job)
        if reason:
            assert state["state"] == "failed" and reason in state["reason"]
            assert "未派工" in state["reason"]
            assert seen == ["baseline"]
        else:
            assert state["state"] == "done"
            assert seen == ["baseline", "tool", "bare", "team"]
        assert not list(s.get("work_credit")) and not list(s.get("work_method"))
        report = s.last("work_preflight", job)
        assert "private-path" not in str(report)
        if result.get("blocked") == "interrupted":
            assert report["runtime"]["cleanup"] == "removed"
        assert report["seconds"] >= 0 and report["suite"] == project_run.suite_status(result)
    if not reason:
        jobs.preflight(job, order, b"sample")
        assert seen.count("baseline") == 1
