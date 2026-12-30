"""Verify public integration ancestry and exercise historical CLIs on synthetic data only."""

import argparse
import io
import json
import os
import subprocess as sp
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

work = Path(__file__).resolve().parents[1]
py = sys.executable
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def git(*args):
    return sp.check_output(["git", *args], cwd=work, text=True).strip()


def verify(dest, handover_python=None, jobs=1):
    sys.path.insert(0, str(work))
    from scripts.migration_plan import (
        ACCOUNTS_BASE,
        ARCHIVE_TIP,
        BRIEF_BASE,
        BRIEFING_BASE,
        CALCULATED_BASE,
        CALCULATED_FIRST_BASE,
        COMPLETE_BASE,
        CONDITIONS_BASE,
        CONSTRAINTS_BASE,
        CONTRAST_BASE,
        CORRECTIONS_BASE,
        COUNTERCHECK_BASE,
        DESKTOP_BASE,
        DIAGNOSIS_BASE,
        DISCOVERY_BASE,
        EDITOR_BASE,
        ENTRY_BASE,
        EVIDENCE_BASE,
        EXPERIMENT_BASE,
        GROUP_TEAM_BASE,
        GROUP_TOOLS_BASE,
        HANDOFF_BASE,
        LEARNING_BASE,
        LIBRARY_BASE,
        MANIFESTS_BASE,
        MEMORY_BASE,
        MISSION_BASE,
        OFFLINE_BASE,
        PAIRED_BASE,
        PAIRING_BASE,
        PARALLEL_BASE,
        PORTABLE_BASE,
        PRACTICE_BASE,
        PUBLIC_BASE,
        PUBLIC_RELEASE_BASE,
        PURPOSE_BASE,
        RECALL_BASE,
        RECEIPT_BASE,
        REMEDIES_BASE,
        REUSE_BASE,
        REVIEWED_BASE,
        ROUTING_BASE,
        RULING_BASE,
        SCOPE_BASE,
        SELECTION_BASE,
        STRATEGY_BASE,
        SUBSCRIPTIONS_BASE,
        SWITCH_BASE,
        SYNTHESIS_BASE,
        TABLE_BASE,
        TEAM_BASE,
        TRANSFER_BASE,
        TRIALS_BASE,
        WITNESS_BASE,
        WORKBENCH_BASE,
        WORKFLOW_BASE,
        discover,
    )

    report = discover()
    if report["missing"]:
        raise ValueError(f"Review untested releases before execution: {report['missing']}")
    history = report["cases"]
    assert len(history) == len(set(history)) == 166
    handover_tip = "2be14fae3a31f0e04eda74bb77b1f9f6e5bf7708"
    assert handover_tip in history
    assert history[-56:] == [
        ARCHIVE_TIP,
        TEAM_BASE,
        WORKFLOW_BASE,
        HANDOFF_BASE,
        MEMORY_BASE,
        MISSION_BASE,
        SUBSCRIPTIONS_BASE,
        EXPERIMENT_BASE,
        TABLE_BASE,
        LEARNING_BASE,
        EVIDENCE_BASE,
        PRACTICE_BASE,
        PAIRED_BASE,
        SYNTHESIS_BASE,
        SELECTION_BASE,
        ROUTING_BASE,
        ENTRY_BASE,
        BRIEF_BASE,
        EDITOR_BASE,
        PORTABLE_BASE,
        DIAGNOSIS_BASE,
        CORRECTIONS_BASE,
        BRIEFING_BASE,
        MANIFESTS_BASE,
        COMPLETE_BASE,
        STRATEGY_BASE,
        RECEIPT_BASE,
        RECALL_BASE,
        CONDITIONS_BASE,
        PAIRING_BASE,
        RULING_BASE,
        SCOPE_BASE,
        CONSTRAINTS_BASE,
        LIBRARY_BASE,
        SWITCH_BASE,
        WITNESS_BASE,
        COUNTERCHECK_BASE,
        REMEDIES_BASE,
        GROUP_TOOLS_BASE,
        PURPOSE_BASE,
        GROUP_TEAM_BASE,
        CALCULATED_FIRST_BASE,
        CALCULATED_BASE,
        TRIALS_BASE,
        REUSE_BASE,
        TRANSFER_BASE,
        CONTRAST_BASE,
        DISCOVERY_BASE,
        ACCOUNTS_BASE,
        PUBLIC_RELEASE_BASE,
        PUBLIC_BASE,
        DESKTOP_BASE,
        WORKBENCH_BASE,
        PARALLEL_BASE,
        OFFLINE_BASE,
        REVIEWED_BASE,
    ]
    # The archive and the single-commit release both descend from the same pinned main.
    assert git("merge-base", ARCHIVE_TIP, "HEAD") in (history[0], ARCHIVE_TIP)
    for older, newer in zip(history, history[1:]):
        if (older, newer) == (ARCHIVE_TIP, TEAM_BASE):
            assert git("merge-base", older, newer) == history[0]
            assert git("rev-parse", TEAM_BASE + "^") == history[0]
            continue
        assert git("merge-base", older, newer) == older, (
            "Use a full clone containing the integration chain"
        )

    def check_one(item):
        index, tip = item
        handover = tip == handover_tip

        def cmd(at, home, *args, body={}):
            interpreter = handover_python if handover_python and handover and at != work else py
            command = ["nivri.py", *args]
            if tip == "0e9a61148c034b7b426a0f48eb5f967ddfe617f0" and at == old and args == ("run",):
                # The 0.91 CLI silently skipped run. Use its unchanged transaction and service.
                command = [
                    "-c",
                    """
import sys,json
sys.path.insert(0,sys.argv[1])
from nivri.cli import database,home,encode,execute
with database(home() / 'personal.sqlite3') as s:
    print(encode(execute(s,json.load(sys.stdin))))
""",
                    str(old),
                ]
            p = sp.run(
                [interpreter, "-I", "-B", "-X", "utf8", *command],
                cwd=at,
                env={**env, "NIVRI_HOME": str(home)},
                input=json.dumps(body),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            if p.returncode:
                raise Exception(str(at) + str(args) + p.stderr[-1800:])
            return json.loads(p.stdout)

        sub = dest / f"{index}-{tip[:8]}"
        sub.mkdir(parents=True)
        old = sub / "old"
        with zipfile.ZipFile(
            io.BytesIO(
                sp.check_output(["git", "archive", "--format=zip", tip, "nivri", "nivri.py"], cwd=work)
            )
        ) as z:
            z.extractall(old)
        before = sub / "initial"
        after = sub / "preview"
        back = sub / "back"
        saved = sub / "export.jsonl"
        cmd(old, before, "init", "--names", "One", "Two")
        cmd(
            old,
            before,
            "run",
            body=dict(op="project", key="case", role=1, title="Case", goal="Check", version="v1"),
        )
        # The 0.45 handover already stored project versions on practices.
        if handover:
            practice = dict(
                op="practice",
                key="term",
                role=1,
                project="case",
                actor="human",
                level=1,
                exercise="scope",
                method="check",
                proof="spring",
                bottleneck="date",
                help="fixture",
            )
            spring = cmd(old, before, "run", body=practice)
            previous = cmd(old, before, "status")["projects"][0]
            cmd(
                old,
                before,
                "run",
                body=dict(
                    op="advance",
                    role=1,
                    key="case",
                    expected=previous["id"],
                    stage=0,
                    version="v2",
                    reason="new term",
                    proof="schedule",
                ),
            )
            fall = cmd(old, before, "run", body=dict(practice, proof="fall"))
            for item in (spring, fall):
                cmd(
                    old,
                    before,
                    "run",
                    body=dict(
                        op="signal",
                        role=1,
                        key="practice.term",
                        revision=str(item["id"]),
                        message="fixture reminder",
                    ),
                )
        original = cmd(old, before, "status")
        first = cmd(old, before, "export", str(saved))
        result = cmd(work, before, "stage", str(saved), str(after))
        assert (
            result["verified"] == first["checksum"]
            and result["projects"] == 1
            and result["members"] == 2
        )
        preview = cmd(work, after, "status")
        assert [m["binding"]["mode"] for m in preview["members"]] == ["off", "off"]
        if handover:
            assert preview["practice"] == original["practice"]
            assert preview["pending"] == original["pending"]
            view = cmd(work, after, "context", "1", "--project", "case")
            assert view["profile"]["term"]["id"] == fall["id"]
            assert [r["revision"] for r in view["inbox"] if r["subject"] == "practice.term"] == [
                str(fall["id"])
            ]
            assert (after / "rollback.jsonl").read_bytes() == saved.read_bytes()
        cmd(work, after, "run", body=dict(op="member", name="Trial", lens=1))
        assert len(cmd(work, after, "status")["members"]) == 3
        assert cmd(old, back, "restore", str(after / "rollback.jsonl"))["verified"] == first["checksum"]
        assert (
            cmd(old, back, "status") == original
            and cmd(old, back, "export", str(sub / "back.jsonl")) == first
        )
        assert cmd(old, before, "export", str(sub / "unchanged.jsonl")) == first
        print(f"migration {index} {tip} PASS", flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(check_one, enumerate(history)))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--handover-python", type=Path, help="Trusted interpreter for the 0.45 CLI")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=1)
    options = parser.parse_args()
    legacy = options.handover_python
    with tempfile.TemporaryDirectory() as root:
        verify(Path(root), legacy.absolute() if legacy else None, options.jobs)
