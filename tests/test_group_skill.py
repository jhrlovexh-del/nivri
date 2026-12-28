"""B6. A group program, its local replays, and field acceptance are different evidence."""

import pytest
from test_document_trace import modify
from test_goal_routing import propose
from test_group_reuse import CSV, USE, deliver
from test_group_trials import RAW, run
from test_source_revisions import revise

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database


def query(result):
    return dict(op="group_skill", run=result["id"], seal=result["artifact"]["seal"])


def declare(s, original, **changes):
    rid = original["id"]
    role = s.by_id("mission", rid)["lead"]
    args = dict(
        op="skill",
        key=f"group-tool-{rid}",
        role=role,
        version=original["group_result"]["proof"],
        proof="测试材料",
        method="依照约定计算",
        procedure="先读取原表再核验",
        limits="同一组表头",
        tool=f"group:{rid}",
        tests=original["artifact"]["seal"],
        rollback=f"mission_retract:{rid}",
        passed=True,
    )
    args.update(changes)
    for stage in range(4):
        execute(s, dict(args, stage=stage))
    return args


def claim(s, args, ids):
    receipts = [
        dict(task=f"reuse:{n}", evidence=f"review:{10000 + n}", real=True, passed=True) for n in ids
    ]
    return execute(s, dict(args, stage=4, receipts=receipts))


def test_two_team_examples_and_two_zero_call_deliveries_are_still_local(tmp_path):
    path, seen, original, call = run(tmp_path)
    with database(path) as s:
        args = declare(s, original)
    a = deliver(call, USE + "\n" + CSV)
    b = deliver(call, USE + "\n" + CSV.replace("9/2", "7").replace("10.6", "11"))
    with database(path) as s:
        declared = claim(s, args, [a["id"], b["id"]])
        before = s.conn.total_changes
        result = execute(s, query(original))
        assert result["reported_stage"] == 4 and result["declaration"] == declared["id"]
        assert result["verified_stage"] == 3 and result["active"]
        assert result["checks"] == 5 and result["reviewer"] != result["role"]
        assert not result["field_evidence"] and "independent_receipts" in result["missing"]
        assert [r["run"] for r in result["uses"]] == [a["id"], b["id"]]
        assert all(r["state"] == "local" for r in result["uses"])
        assert execute(s, query(original)) == result and before == s.conn.total_changes
    assert len(seen) == 3


@pytest.mark.parametrize(
    "changes,reason",
    [
        (dict(version="new"), "version"),
        (dict(tool="group:1"), "tool_or_tests"),
        (dict(tests="claimed"), "tool_or_tests"),
        (dict(rollback="manual"), "rollback"),
    ],
)
def test_edition_tests_and_rollback_are_bound_to_this_delivery(tmp_path, changes, reason):
    path, _, original, _ = run(tmp_path)
    with database(path) as s:
        declare(s, original, **changes)
        result = execute(s, query(original))
        assert result["reported_stage"] == 3 and result["verified_stage"] is None
        assert reason in result["missing"]


def test_new_version_restarts_and_preserves_older_declarations(tmp_path):
    path, _, original, _ = run(tmp_path)
    with database(path) as s:
        assert execute(s, query(original))["reported_stage"] is None
        args = declare(s, original)
        assert execute(s, query(original))["verified_stage"] == 3
        execute(s, dict(args, stage=0, version="new"))
        report = execute(s, query(original))
        assert report["reported_stage"] == 0 and report["verified_stage"] is None
        assert [row["stage"] for row in report["history"]] == [0, 1, 2, 3, 0]
        for bad in (
            dict(query(original), run=True),
            dict(query(original), seal="other"),
            dict(query(original), role=1),
        ):
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            agent(s, 1, query(original))


@pytest.mark.parametrize("change", ["retire", "correct"])
def test_pause_current_claim_without_erasing_history(tmp_path, change):
    path, _, original, call = run(tmp_path)
    with database(path) as s:
        declare(s, original)
        source = s.by_id("mission", original["id"])["citation"]["id"]
        project = s.last("project", "team")["id"]
    if change == "retire":
        _, cmd = propose(call, USE + "\n" + CSV)
        call("retract", run=original["id"], stamp=cmd["stamp"])
    else:
        revise(path, dict(key="team", expected=project), source, RAW.replace("917123", "117"))
    with database(path) as s:
        result = execute(s, query(original))
        assert not result["active"] and result["verified_stage"] is None
        assert result["history"][-1]["stage"] == 3 and result["missing"] == ["inactive"]


def test_renamed_permuted_data_and_identical_outputs_do_not_create_extra_uses(tmp_path):
    path, _, original, call = run(tmp_path)
    with database(path) as s:
        declare(s, original)
    for table in (
        CSV,
        "设备,时延\n乙,10.6\n乙,8\n甲,5\n甲,4.50",
        "设备,时延\n西,4\n西,5.5\n东,9\n东,9.6",
    ):
        deliver(call, USE + "\n" + table)
    with database(path) as s:
        result = execute(s, query(original))
        assert [row["state"] for row in result["uses"]] == ["local", "duplicate", "duplicate"]


def test_tampering_with_an_original_response_prevents_s3(tmp_path):
    path, _, original, _ = run(tmp_path)
    with database(path) as s:
        declare(s, original)
        reply = next(
            e for e in s.get("mission_event", str(original["id"])) if e["action"] == "response"
        )
    modify(path, reply["id"], lambda r: r.update(text="changed"))
    with database(path) as s:
        result = execute(s, query(original))
        assert result["verified_stage"] is None and not result["active"]


def simulated_use(path, call, args, table, values):
    """Only in the test database. No network, credentials, delivery client or model."""
    from test_handoff import confirm
    from test_pairs import review

    from nivri.handoff import agent_action
    from nivri.store import digest, encode

    with database(path) as s:
        message = f"分组复用 {args['version']}\n{USE}\n{table}"
        p = s.last("project", "team")
        note = execute(
            s,
            dict(
                op="note",
                kind="request",
                key="team",
                role=args["role"],
                expected=p["id"],
                message=message,
            ),
        )
        key = confirm(
            s, dict(op="handoff", key="team", expected=p["id"], note=note["id"], memory_ids=[])
        )["id"]
        job = s.by_id("handoff", key)
        token = agent_action(
            s, args["role"], dict(op="handoff_claim", job=key), relay_bot="test-recipient"
        )
        req = digest(message)
        s.put(
            "handoff_sent",
            str(key),
            request=req,
            request_hash=job["request_hash"],
            claim=s.last("handoff_claim", str(key))["id"],
            recipient=digest("test-recipient"),
            provider=digest("offline"),
            terminal=digest("synthetic"),
            name=digest("test"),
        )
        answer = encode(dict(tool=args["version"], results=values))
        reply = agent_action(
            s,
            args["role"],
            dict(op="handoff_reply", job=key, claim=token["claim"], text=answer, result="done"),
        )
        s.put(
            "handoff_transport",
            str(key),
            receipt=reply["id"],
            recipient=digest("test-recipient"),
            request=req,
            session=digest(key),
            envelope=digest(answer),
            answer=digest(answer),
            assistant_match="same",
            environment=digest("synthetic"),
        )
    use = deliver(call, USE + "\n" + table)
    with database(path) as s:
        check = review(s, key)
    return dict(task=f"reuse:{use['id']}", evidence=f"review:{check}", real=True, passed=True)


def paired_receipts(tmp_path):
    from test_missions import bind

    path, _, original, call = run(tmp_path)
    with database(path) as s:
        args = declare(s, original)
        for role, mode in [(args["role"], "orca"), (2, "adapter")]:
            change = dict(
                op="binding",
                role=role,
                mode=mode,
                key="team",
                project_id=s.last("project", "team")["id"],
                expected=s.last("member", str(role))["id"],
            )
            if mode == "orca":
                change["recipient"] = "test-recipient"
            bind(s, change)
    one = simulated_use(path, call, args, CSV, {"北": "19/4", "南": "93/10"})
    two = simulated_use(
        path, call, args, CSV.replace("9/2", "7").replace("10.6", "11"), {"北": "6", "南": "19/2"}
    )
    with database(path) as s:
        execute(s, dict(args, stage=4, receipts=[one, two]))
        result = execute(s, query(original))
        assert [r["state"] for r in result["uses"]] == ["matched", "matched"]
        assert result["field_ready"] and result["verified_stage"] == 3 and not result["field_evidence"]
        assert result["missing"] == ["field_originals"]
        first = result["uses"][0]["review"]
    return path, original, args, first


def test_even_two_structurally_matching_synthetic_transports_cannot_certify_real_performance(tmp_path):
    path, original, args, first = paired_receipts(tmp_path)
    modify(path, first, lambda r: r.update(role=args["role"]))
    with database(path) as s:
        changed = execute(s, query(original))
        assert not changed["field_ready"] and changed["verified_stage"] == 3


@pytest.mark.parametrize(
    "stage,patch",
    [
        (0, dict(version="older")),
        (1, dict(version="older")),
        (2, dict(version="older")),
        (1, dict(role=2)),
        (3, dict(passed="false")),
    ],
)
def test_same_edition_must_be_declared_without_holes(tmp_path, stage, patch):
    path, _, original, _ = run(tmp_path)
    with database(path) as s:
        args = declare(s, original)
        row = list(s.get("skill", args["key"]))[stage]
    modify(path, row["id"], lambda r: r.update(patch))
    with database(path) as s:
        assert execute(s, query(original))["verified_stage"] is None


@pytest.mark.parametrize(
    "change",
    ["job_deadline", "review_deadline", "late_reply", "late_review", "early_accept", "missing_claim"],
)
def test_broken_transport_timeline_keeps_local_s3_only(tmp_path, change):
    path, original, _, first = paired_receipts(tmp_path)
    past = "2000-01-01T00:00:00+00:00"
    future = "2099-01-01T00:00:00+00:00"
    with database(path) as s:
        job = s.by_id("handoff", first)["parent"]
        if change.endswith("deadline"):
            target = job if change == "job_deadline" else first
            s.conn.execute(
                "update entries set payload=json_set(payload,'$.deadline',?) where id=?", (past, target)
            )
        elif change == "missing_claim":
            s.conn.execute(
                "update entries set ref=? where kind='handoff_claim' and ref=?",
                ("unrelated", str(first)),
            )
        else:
            kind = "handoff_accept" if change == "early_accept" else "handoff_reply"
            target = job if change == "late_reply" else first
            s.conn.execute(
                "update entries set stamp=? where kind=? and ref=?",
                (past if change == "early_accept" else future, kind, str(target)),
            )
        result = execute(s, query(original))
        assert not result["field_ready"] and result["verified_stage"] == 3
        assert [r["state"] for r in result["uses"]] == ["local", "matched"]
