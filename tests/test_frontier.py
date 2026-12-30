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


def test_public_read_stops_between_sources_on_revocation(tmp_path, monkeypatch):
    from nivri import frontier

    db, d = fixture(tmp_path)
    args = Namespace(
        project="demo",
        expected=d["expected"],
        repo="org/demo",
        package="sample",
        current="1.0.0",
        public=True,
        rounds=1,
        hours=24,
        keep=True,
        atom=None,
        rss=None,
    )
    requests = []

    def read(host, path):
        requests.append((host, path))
        with database(db) as s:
            s.put("frontier_stop", "demo")
        return b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="https://github.com/org/demo/releases/tag/v2.0.0"/></entry></feed>'

    monkeypatch.setattr(frontier, "_public", read)
    with pytest.raises(ValueError, match="撤销"):
        frontier.watch(db, args)
    assert requests == [("github.com", "/org/demo/releases.atom")]
    with database(db) as s:
        assert not list(s.get("frontier_sync"))
    args.repo = "org/../other"
    with pytest.raises(ValueError):
        frontier.watch(db, args)
    assert len(requests) == 1
