"""Start an isolated test app without releasing its port before Uvicorn owns it."""

import socket
import sys
import time
from pathlib import Path


def endpoint(app, marker, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if app.poll() is not None:
            raise RuntimeError("Browser test server stopped before startup")
        if marker.is_file():
            port = int(marker.read_text("ascii"))
            if not 1024 <= port <= 65535:
                raise ValueError("Invalid browser test port")
            return f"http://127.0.0.1:{port}/"
        time.sleep(0.05)
    raise TimeoutError("Browser test server did not signal readiness")


def main(home, dist, marker, deliveries=None):
    import uvicorn

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from nivri import delivery_sources
    from nivri.web import app_for

    class TestServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                pending = marker.with_suffix(".pending")
                pending.write_text(str(port), encoding="ascii")
                pending.replace(marker)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        app = app_for(home, port, dist, registered=delivery_sources.load(deliveries))
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        TestServer(config).run(sockets=[listener])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
