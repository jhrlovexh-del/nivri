"""Validate one loopback launch target. Only an explicit TCP refusal means idle."""

import http.client
import json
import webbrowser

MISMATCH = "端口未提供当前版本和工作区的可用页面，请核对已有服务或另选端口。"


def _unique(fields):
    values = dict(fields)
    if len(values) != len(fields):
        raise ValueError(MISMATCH)
    return values


def ready(port, folder, *, verify_page=True, connection=None, registered=()):
    from nivri import __version__, web

    if not 1024 <= port <= 65535:
        raise ValueError("端口范围 1024–65535")
    # A closed Windows loopback port can take two seconds to refuse a connection.
    conn = (connection or http.client.HTTPConnection)("127.0.0.1", port, timeout=4)
    try:
        try:
            conn.request("GET", "/api/health")
        except ConnectionRefusedError:
            return False
        reply = conn.getresponse()
        if reply.status != 200:
            raise RuntimeError(MISMATCH)
        raw = reply.read(1025)
        if len(raw) > 1024:
            raise RuntimeError(MISMATCH)
        data = json.loads(raw, object_pairs_hook=_unique)
        expected = dict(
            app="nivri",
            ready=True,
            version=__version__,
            instance=web.instance_id(folder, web.DIST, registered=registered),
        )
        if data != expected or data["ready"] is not True:
            raise RuntimeError(MISMATCH)
        if verify_page:
            # Serve the same UI used for instance_id, even if the API reports ready.
            html = (web.DIST / "index.html").read_bytes()
            conn.request("GET", "/")
            page = conn.getresponse()
            if (
                page.status != 200
                or page.getheader("Content-Type", "").partition(";")[0].strip().lower() != "text/html"
                or not html.strip()
                or page.read(len(html) + 1) != html
            ):
                raise RuntimeError(MISMATCH)
        return True
    except TimeoutError as exc:
        raise RuntimeError("端口检查超时，请核对已有工作区或选择其他端口") from exc
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        raise RuntimeError(MISMATCH) from exc
    finally:
        conn.close()


def open_page(port, *, personal=True):
    webbrowser.open(f"http://127.0.0.1:{port}/" + ("?space=personal" if personal else ""))
