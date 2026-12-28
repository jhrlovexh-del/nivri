import pytest
from test_model import fixture

from nivri.engine import LocalModel, Runtime
from nivri.service import execute
from nivri.store import database, encode


def test_coaching_scoped_and_no_personal_content(tmp_path):
    db, d = fixture(tmp_path)
    rt = Runtime(LocalModel("test", 9001))
    record = dict(
        op="practice",
        key="algebra",
        project="demo",
        role=2,
        actor="human",
        exercise="PRIVATEA",
        proof="PRIVATEB",
        help="AI",
        method="PRIVATEC",
        bottleneck="PRIVATED",
        level=3,
    )
    with database(db) as s:
        first = execute(s, record)["id"]
    cmd = dict(d, practice_id=first)
    view = rt.action(db, "personal", cmd)
    assert "相邻小例子" in encode(view) and "PRIVATE" not in encode(view)
    assert "相邻小例子" not in encode(rt.action(db, "personal", d))
    with database(db) as s:
        second = execute(s, dict(record, level=2, help="none"))["id"]
    with pytest.raises(ValueError):
        rt.action(db, "personal", cmd)
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(d, role=1, practice_id=second))
    assert "推导依据" in encode(rt.action(db, "personal", dict(d, practice_id=second)))
