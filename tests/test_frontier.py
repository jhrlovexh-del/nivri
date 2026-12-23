from argparse import Namespace

import pytest
from test_model import fixture

from nivri.frontier import inspect
from nivri.store import database
from nivri.team import context


def test_disagreement_quiet_and_scoped_notice(tmp_path):
    db, d = fixture(tmp_path)
    a = Namespace(
        project="demo",
        expected=d["expected"],
        repo="sample/repo",
        package="lib",
        current="1.0.0",
        atom=tmp_path / "a",
        rss=tmp_path / "r",
        keep=True,
    )
    a.atom.write_text(
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="https://github.com/sample/repo/releases/tag/v1.1.0"/></entry></feed>'
    )
    with database(db) as s:
        for tag in ("1.2.0", "1.1.0"):
            a.rss.write_text(
                f"<rss><channel><item><link>https://pypi.org/project/lib/{tag}/</link></item></channel></rss>"
            )
            assert inspect(s, a)["state"] == ("saved" if tag == "1.1.0" else "disputed")
        assert inspect(s, a)["state"] == "duplicate"
        assert len(context(s, 1, "demo")["release_candidates"]) == 1
        assert not context(s, 2, "demo")["release_candidates"]
        a.current = "1.1.0"
        assert inspect(s, a)["state"] == "quiet"
        a.rss.write_text("<!DOCTYPE a><a/>")
        with pytest.raises(ValueError):
            inspect(s, a)
