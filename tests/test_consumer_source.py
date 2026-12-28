import io
import zipfile

import pytest

from nivri import consumer_source as src
from nivri import investigate, published


def test_local_changes_and_no_execution(tmp_path):
    case = tmp_path / "test_spec.py"
    case.write_text("import pkg\nraise Exception()\ndef test_read():\n assert pkg.read(4)==7\n")
    snapshot = src.snapshot(tmp_path)
    assert published.collect(snapshot) == {"pkg.read": [[4, 7]]}
    (tmp_path / ".private").mkdir()
    (tmp_path / ".private" / "test_other.py").write_text("secret")
    (tmp_path / "config.py").write_text("secret")
    assert snapshot == src.snapshot(tmp_path)
    case.write_text(case.read_text().replace("==7", "==8"))
    assert snapshot != src.snapshot(tmp_path)
    case.write_text("import other")
    with pytest.raises(ValueError):
        src.snapshot(tmp_path)


def test_investigate_source():
    def wheel(value):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as out:
            out.writestr("pkg.py", f"def read(x):\n if x:\n  return {value}\n return 0\n")
        return b.getvalue()

    raws = [wheel(1), wheel(2)]
    results = src.evidence(raws, list(map(investigate.index, raws)), "pkg.read", "")
    assert [(r["line"], r["excerpt"]) for r in results] == [
        (3, "prior return 1"),
        (3, "updated return 2"),
    ]
