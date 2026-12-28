"""Check real offline release receipts. No installation, new trials, or model requests."""

import os
from pathlib import Path

import pytest

from nivri import release_checks, release_cycle, release_edits, workshop


@pytest.fixture(scope="module")
def study():
    path = os.getenv("NIVRI_RELEASE_ROOT")
    if not path:
        pytest.skip("set NIVRI_RELEASE_ROOT to a real research folder with recorded proposals")
    root = Path(path)
    registered = release_cycle.audit(root)
    assert registered
    dossiers = [release_cycle.verified(p.parent) for p in sorted(root.glob("proposals/*/report.json"))]
    assert len(registered) == len(dossiers)
    return root, dossiers


def test_rebuild_matches_every_delivered_byte_without_running_packages(study):
    root, dossiers = study
    for report, offer, paths in dossiers:
        source = offer["source"]
        wheels = [release_checks.wheel(source, root / "objects", key)[1] for key in ("old", "new")]
        empty = dict(names=[], archives=[], small=[], shapes=[])
        program, (name, candidate), diff = release_edits.plan(source, *wheels, empty)
        assert name == paths["wheel"].name
        assert program["program"] == report["program"]
        assert paths["original"].read_bytes() == wheels[0]
        assert paths["patch"].read_bytes() == diff
        assert paths["wheel"].read_bytes() == candidate


def test_pass_counts_cannot_substitute_for_the_original_test_identities(study):
    _, dossiers = study
    for report, offer, paths in dossiers:
        record = workshop.load(paths["wheel"].parent / "new.json")
        if report["passed"]:
            reference = offer["checks"]["reference"]
            assert release_checks.same_result(record, reference)
            assert not release_checks.same_result(record, offer["checks"]["original"])
            altered = dict(record, run=dict(record["run"], selection=""))
            assert not release_checks.same_result(altered, reference)


def test_past_work_does_not_authorize_the_same_project_or_permit_excess_workers(study):
    _, dossiers = study
    for report, _, _ in dossiers:
        assert release_cycle.schedule([report], report, 2)["workers"] == 1
        assert release_cycle.schedule([report], report, 1)["workers"] == 1
        assert release_cycle.schedule([], report, 2)["workers"] == 1


def test_disabled_or_missing_release_budgets_never_start_work(tmp_path):
    with pytest.raises(ValueError):
        release_cycle.cycle(tmp_path, tmp_path, [], budget=0)
    with pytest.raises(ValueError):
        release_cycle.monitor(tmp_path, tmp_path, [], snapshot="watch.json", rounds=2)
    assert not list(tmp_path.iterdir())
