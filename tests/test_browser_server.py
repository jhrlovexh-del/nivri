from types import SimpleNamespace

import pytest

from scripts.browser_server import endpoint


def test_wait_for_server_signal_before_visiting_a_port(tmp_path):
    marker = tmp_path / "port"
    with pytest.raises(RuntimeError):
        endpoint(SimpleNamespace(poll=lambda: 1), marker)
    app = SimpleNamespace(poll=lambda: None)
    with pytest.raises(TimeoutError):
        endpoint(app, marker, timeout=0)
    marker.write_text("0", encoding="ascii")
    with pytest.raises(ValueError):
        endpoint(app, marker)
    marker.write_text("58123", encoding="ascii")
    assert endpoint(app, marker) == "http://127.0.0.1:58123/"
