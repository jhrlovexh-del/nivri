import hashlib
import io
import zipfile

import pytest

from nivri import consumer, intake, published


def bundle(name, data):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as out:
        out.writestr(name, data)
    return stream.getvalue()


def test_table_and_documentation_evidence_separate():
    archive = bundle(
        "test_api.py",
        """from lib import convert
def test_many():
    for x, y in [(5, 5), (6, 6)]:
        assert convert(x)==y
def test_conditional():
    for x, y in [(7, 7)]:
        if False:
            assert convert(x)==y
""",
    )
    assert published.collect(archive) == {"lib.convert": [[5, 5], [6, 6]]}
    raw = bundle(
        "lib.py",
        'def convert(value):\n    """Examples\n    >>> convert(1)\n    1\n    >>> convert(2)\n    2\n    """\n    return value\n',
    )
    assert not list(consumer.partitions(raw, archive))
    assert len(next(consumer.partitions(raw, archive, historical=True))[2]) == 4
    with pytest.raises(ValueError, match="source"):
        consumer.judge([raw, raw], dict(historical=True), (), archive)


def test_historical_freeze(tmp_path, monkeypatch):
    blobs = {
        "prior.whl": b"a",
        "current.whl": b"b",
        "source": bundle("test_current.py", "pass"),
        "prior.source": bundle("test_previous.py", "pass"),
    }
    monkeypatch.setattr(intake, "download", blobs.__getitem__)
    plan = dict(
        versions=["1", "2"],
        files={
            k: dict(url=k, size=len(v), sha256=hashlib.sha256(v).hexdigest()) for k, v in blobs.items()
        },
    )
    receipt = intake.materialize(plan, tmp_path)
    assert receipt["evidence"] == "historical"
    assert (tmp_path / "historical.zip").read_bytes() == blobs["prior.source"]
    with pytest.raises(ValueError, match="replaced"):
        intake.run(tmp_path, receipt["digest"], preserve=tmp_path / "tests.zip")
    (tmp_path / "historical.zip").write_bytes(blobs["source"])
    with pytest.raises(ValueError, match="changed"):
        intake.run(tmp_path, receipt["digest"])


def test_sparse_study_keeps_all_expectations_private(monkeypatch):
    archive = bundle(
        "test_case.py",
        """from unittest import TestCase
from sample import count
class Tests(TestCase):
 def test_numbers(self):
    self.assertEqual(count(1),2)
    self.assertEqual(3,count(2))
    self.assertEqual(count(3),4)
    self.assertEqual(count(4),5)
class Other:
 def test_unrelated(self):
    self.assertEqual(count(5),6)
""",
    )
    assert len(published.collect(archive)["sample.count"]) == 4
    raw = bundle("sample.py", "def count(x):\n return x+1\n")
    change, visible, blind = next(consumer.partitions(raw, archive))
    assert not visible and len(blind) == 4
    monkeypatch.setattr(
        consumer.inv,
        "plan",
        lambda *args: dict(inputs=[1, 2, 8, 9], hypothesis="candidate", query="estimate", prediction=2),
    )

    def invoke(change, raw, key, inputs, dependencies):
        assert inputs == [8, 9]
        return dict(results=[dict(value=x + 1) for x in inputs])

    monkeypatch.setattr(consumer.inv, "invoke", invoke)
    report = consumer.study([raw, raw], None, (), archive)
    log = report["investigations"][0]
    assert log["stop"] == "no observed consumer impact"
    assert log["exploration"]["observations"] == [[8, 9], [9, 10]]
    assert "prediction_matched" not in log["exploration"]
