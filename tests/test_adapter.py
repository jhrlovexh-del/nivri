import pytest

from nivri.store import database
from nivri.team import setup
from scripts.orca import apply, identity, propose, reverse


def test_orca(tmp_path):
    base = tmp_path.resolve()
    folder = base / "alice"
    folder.mkdir()
    (folder / "bot.json").write_text('{"name":"Alice","id":"unique"}')
    f = folder / "SOUL.md"
    f.write_bytes(b"keep this note")
    mapping = {"1": "alice"}
    with database() as s:
        setup(s, ["Alice"])
        with pytest.raises(ValueError):
            propose(base, s, {"1": ".."})
        a = propose(base, s, mapping)
        assert f.read_bytes() == b"keep this note"
        with pytest.raises(ValueError):
            apply(base, a, base / "copy", "wrong")
        apply(base, a, base / "copy", identity(a))
        assert b"agent 1" in f.read_bytes() and b"nivri run" not in f.read_bytes()
        assert f.read_bytes().endswith(b"keep this note") and propose(base, s, mapping) == {}
        r = reverse(base, base / "copy")
        apply(base, r, base / "another", identity(r))
        assert f.read_bytes() == b"keep this note"
        with pytest.raises(ValueError):
            reverse(base, base / "copy")
