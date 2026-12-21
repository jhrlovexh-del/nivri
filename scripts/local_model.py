"""Launch a trusted local llama-server and Nivri together. No download or global setup."""

import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def available(port):
    if not 1024 <= port <= 65535:
        raise ValueError("请选择 1024 到 65535 的本机端口")
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))


def launch(server, weights, port, model, threads, *, low_memory=False):
    server = server.resolve(strict=True)
    weights = weights.resolve(strict=True)
    if not server.is_file() or not weights.is_file():
        raise ValueError("请选择本机的模型服务程序与 GGUF 文件")
    available(port)
    cmd = [
        str(server),
        "-m",
        str(weights),
        "--offline",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--alias",
        model,
        "-c",
        "6144" if low_memory else "4096",
        "-t",
        str(threads),
        "--parallel",
        "1",
        "--no-webui",
        "--no-cache-prompt",
        "--cache-ram",
        "0",
        "--no-context-shift",
        "--no-mmproj",
    ]
    if low_memory:
        # Map the existing weights instead of reserving another packed copy.
        cmd.extend(
            [
                "--device",
                "none",
                "-ngl",
                "0",
                "--no-repack",
                "--no-warmup",
                "-b",
                "128",
                "-ub",
                "64",
                "-ctk",
                "q8_0",
                "-ctv",
                "q8_0",
                "-fa",
                "on",
            ]
        )
    env = {
        key: val
        for key, val in os.environ.items()
        if key.upper()
        in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "HOME"}
    }
    proc = subprocess.Popen(
        cmd,
        cwd=server.parent,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        until = time.monotonic() + 90
        while time.monotonic() < until and proc.poll() is None:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            try:
                conn.request("GET", "/v1/models")
                r = conn.getresponse()
                if r.status == 200:
                    data = json.loads(r.read(65536))
                    if any(x["id"] == model for x in data["data"]):
                        # Check readiness as well. Some builds list the model during startup.
                        conn.close()
                        conn.request("GET", "/health")
                        if conn.getresponse().status == 200 and proc.poll() is None:
                            return proc
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(0.2)
        raise RuntimeError("本机模型未就绪。请核实 llama-server 版本、可用内存与模型文件。")
    except BaseException:
        stop(proc)
        raise


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    from nivri.cli import home
    from nivri.provider import LocalModel
    from nivri.web import serve_local

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--alias", default="nivri-local")
    parser.add_argument("--port", type=int, default=7317)
    parser.add_argument("--model-port", type=int, default=17317)
    parser.add_argument("--threads", type=int, default=4, choices=range(1, 33))
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--low-memory", action="store_true", help="CPU 映射权重，禁用额外重排副本")
    parser.add_argument("--observe", type=Path, help="仅观察一次公开 CSV 目录，随后关闭模型")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--portfolio", type=Path, help="从封存的公开包中分配研究预算")
    parser.add_argument("--seal")
    a = parser.parse_args()
    if bool(a.portfolio) != bool(a.seal) or (a.portfolio and (a.observe or a.open)):
        parser.error("项目比较需要 --portfolio 与 --seal，单独使用")
    if (
        bool(a.observe) != bool(a.work)
        or ((a.reference or a.prior) and not a.observe)
        or (a.observe and a.open)
    ):
        parser.error("观察时同时指定 --observe 和 --work，可加 --reference，不启动网页")
    if not a.observe and not a.portfolio:
        available(a.port)
    if a.port == a.model_port:
        raise ValueError("工作台和模型需要不同端口")
    os.environ.update(NIVRI_MODEL=a.alias, NIVRI_MODEL_PORT=str(a.model_port))
    if a.observe or a.portfolio:
        os.environ.setdefault("NIVRI_MAX_TOKENS", "950")
        os.environ.setdefault("NIVRI_TIMEOUT", "160")
    LocalModel.configured()
    with ExitStack() as stack:

        def start():
            proc = launch(
                a.server, a.weights, a.model_port, a.alias, a.threads, low_memory=a.low_memory
            )
            stack.callback(stop, proc)

        if a.portfolio:
            from nivri.portfolio import run

            failed = False
            for outcome in run(a.portfolio, a.seal, prepare=start):
                print(json.dumps(outcome), flush=True)
                failed |= outcome["state"] != "verified"
            raise SystemExit(int(failed))
        if a.observe:
            from nivri.table_watch import observe

            failed = False
            for result in observe(a.observe, a.work, a.reference, prepare=start, prior=a.prior):
                print(json.dumps(result), flush=True)
                failed |= result["state"] not in ("verified", "no new opportunity", "reconciled")
            raise SystemExit(int(failed))
        start()
        print(f"Local model ready. http://127.0.0.1:{a.port}/", flush=True)
        serve_local(home(), a.port, a.open)


if __name__ == "__main__":
    main()
