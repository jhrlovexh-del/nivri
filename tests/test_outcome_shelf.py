"""The delivery shelf can read one registered batch, never a hand-picked subset."""

import asyncio
from datetime import timedelta
from hashlib import sha256

import httpx
import pytest
from test_delivery_library import URL, app_for, ask
from test_document_trace import modify
from test_net_benefit import START, batch, execute, review
from test_outcome_review import preregister

from nivri.store import database, encode

LIST = "delivery_comparisons"
OPEN = "delivery_comparison"


def make(home, *, omit=None, **options):
    path = home / "personal.sqlite3"
    with database(path, now=START) as s:
        plan, requests = batch(s, **options)
        for k, cmd in requests.items():
            if k != omit:
                execute(s, cmd)
        expected = review(s, plan)
        now = s.now
    return path, now, requests, expected


def selection(home):
    (row,) = ask(home, command=LIST)["rows"]
    return dict(number=row["number"], check=row["check"])


def test_shelf_uses_verified_full_report_without_exposing_text_or_writing(tmp_path):
    assert ask(tmp_path, command=LIST) == {"rows": []}
    assert not list(tmp_path.iterdir())
    path, _, _, expected = make(tmp_path)
    before = sha256(path.read_bytes()).digest()
    listing = ask(tmp_path, command=LIST)
    (row,) = listing["rows"]
    assert row["registered"] == 2 and row["baseline"] == "常规" and row["candidate"] == "团队"
    assert row["hourly_cents"] == 3600 and row["family"] == "计算"
    result = ask(tmp_path, command=OPEN, **selection(tmp_path))
    assert result["plan"] == row
    assert result["report"]["pairs"] == expected["pairs"]
    assert result["report"]["accounting"] == expected["accounting"]
    assert result["report"]["net_savings"]["exact_cents"] == ["150", "1"]
    assert result["report"]["net_savings"]["net_cents"] == 150
    assert not result["report"]["adopted"] and not result["report"]["field_evidence"]
    for text in (
        "原题复算",
        "期初口径",
        "独立案例",
        "后果b",
        "工时a",
        "明细a",
        "票据b",
        "补实验报告",
        "personal.sqlite3",
        str(tmp_path),
    ):
        assert text not in encode([listing, result])
    assert sha256(path.read_bytes()).digest() == before


def test_refresh_changes_missing_to_positive_to_negative_and_keeps_old_version(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="a1")
    cmd = selection(tmp_path)

    def read():
        return ask(tmp_path, command=OPEN, **cmd)["report"]

    partial = read()
    assert partial["accounting"]["missing"] == 1 and partial["net_savings"] is None
    with database(path, now=now) as s:
        execute(s, requests["a1"])
    assert read()["net_savings"]["net_cents"] == 150
    with database(path, now=now) as s:
        prior = s.last("outcome_receipt", "b1")["id"]
        edit = requests["b1"]
        edit["impact"]["cents"] = 202
        updated = execute(s, dict(edit, replaces=prior, reason="更正依据一"))
    result = read()
    assert result["net_savings"]["net_cents"] == -50 and result["decision"] == "retain"
    current = result["accounting"]["receipts"][3]
    assert current["previous"] == prior and current["id"] == updated["id"]
    assert "更正依据" not in encode(result)
    modify(path, updated["id"], lambda body: body.update(seal="0" * 64))
    broken = read()
    assert broken["net_savings"] is None and broken["accounting"]["invalid"] == 1
    assert broken["candidate"]["completion"] == [2, 2]


@pytest.mark.parametrize(
    "last", [dict(quality=92), dict(severe=1), dict(assessed=False), dict(paid=201)]
)
def test_lower_wall_time_cannot_hide_a_quality_or_budget_failure(tmp_path, last):
    _, _, _, expected = make(tmp_path, last=last)
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"] is None
    assert report["pairs"] == expected["pairs"]
    assert report["decision"] == expected["decision"] != "owner_review"


def test_legacy_batch_remains_visible_without_inventing_a_time_price(tmp_path):
    with database(tmp_path / "personal.sqlite3", now=START) as s:
        execute(s, preregister(s))
    details = ask(tmp_path, command=OPEN, **selection(tmp_path))
    assert details["plan"]["hourly_cents"] is None
    assert details["report"]["net_savings"] is None and "accounting" not in details["report"]
    assert details["report"]["baseline"]["completion"] == [0, 2]


def test_rounding_to_zero_is_not_an_absent_amount(tmp_path):
    with database(tmp_path / "personal.sqlite3", now=START) as s:
        _, requests = batch(s, rate=18)
        for cmd in requests.values():
            cmd["ledger"]["payment"]["cents"] = 0
            cmd["lines"][0]["cents"] = 5
            cmd["impact"].update(consequence="unaffected", cents=0)
            execute(s, cmd)
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    net = report["net_savings"]
    assert net["net_cents"] == 0 and net["exact_cents"] == ["1", "2"]
    assert [r["exact_cents"] for r in net["pairs"]] == [["1", "4"]] * 2


def test_overlapping_owner_time_keeps_every_pair_and_hides_savings(tmp_path):
    with database(tmp_path / "personal.sqlite3", now=START) as s:
        _, requests = batch(s, gap=0)
        s.now += timedelta(seconds=20)
        for cmd in requests.values():
            execute(s, cmd)
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["accounting"]["owner_overlap"] and len(report["pairs"]) == 2
    assert report["net_savings"] is None and report["decision"] == "insufficient"


def test_list_and_open_never_accept_selected_projects_paths_or_replaced_plans(tmp_path):
    path, _, _, _ = make(tmp_path)
    selected = selection(tmp_path)
    for fields in [
        dict(key="compare"),
        dict(slot=0),
        dict(file="db"),
        dict(pairs=[0]),
        dict(ledgers={}),
        dict(number=True),
        dict(check="x"),
    ]:
        with pytest.raises(ValueError):
            ask(tmp_path, command=OPEN, **(selected | fields))
        with pytest.raises(ValueError):
            ask(tmp_path, command=LIST, **fields)
    modify(path, selected["number"], lambda plan: plan["controls"].update(family="错误类别"))
    with pytest.raises(ValueError):
        ask(tmp_path, command=OPEN, **selected)
    (item,) = ask(tmp_path, command=LIST)["rows"]
    assert item == dict(number=selected["number"], available=False)


def test_web_only_returns_the_requested_owner_projection(tmp_path):
    path, _, _, _ = make(tmp_path)
    fields = selection(tmp_path)

    async def check(release=False):
        app = app_for(tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
            auth = (await client.get("/api/personal")).json()["token"]
            request = dict(op=OPEN, **fields)
            assert (await client.post("/api/personal", json=request)).status_code == 403
            client.headers.update({"origin": URL, "x-nivri": auth})
            assert (await client.post("/api/demo", json=request)).status_code == 422
            response = await client.post("/api/personal", json=request)
            if release:
                assert response.status_code == 422
                raw = dict(op="outcome_review", key="compare", expected=fields["number"])
                assert (await client.post("/api/personal", json=raw)).status_code == 422
            else:
                assert response.status_code == 200 and set(response.json()) == {"result"}
                assert "no-store" in response.headers["cache-control"]
                assert response.json()["result"]["report"]["net_savings"]["net_cents"] == 150
                assert "独立案例" not in response.text

    asyncio.run(check())
    (tmp_path / "work").mkdir(exist_ok=True)
    (tmp_path / "work" / ".release-workspace").touch()
    asyncio.run(check(True))
    assert path.is_file()
