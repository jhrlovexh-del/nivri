"""Local-only paired member evaluation. Freeze before the first request. Never resume a send."""

import threading
import time

from . import blind_cases as bc
from . import blind_followup, check_trial, provider
from . import blind_report as report
from .store import clean, database, digest, integer, require

OPS = ("mission_bench_preview", "mission_bench_start", "mission_bench_status", "mission_bench_close")
ROUTE = "请在非核心项目绑定使用不同端口、不同权重的本机成员。"


def select(s, p, board):
    from .missions import choose, roster

    seats = roster(s, p, board.runtime.config)
    chosen = choose(p, seats)
    require(chosen, ROUTE)
    pair = list(chosen[:2])
    require(
        not any(v.get("provider") or "host" in v for v in pair)
        and pair[0]["port"] != pair[1]["port"]
        and pair[0]["model"].casefold() != pair[1]["model"].casefold(),
        ROUTE,
    )
    return pair


def archive(s, run, reason, wall):
    key = str(run["id"])
    require(not s.last("blind_end", key), "本轮已经封存。")
    requests, replies = report.data(s, run)
    seal = report.close_hash(run, requests, replies, reason, wall)
    s.put("blind_end", key, reason=reason, seconds=wall, seal=seal)


def current(s, run):
    p = s.last("project", run["key"])
    last = s.last("blind_plan", run["key"])
    return (
        p and p["id"] == run["project_id"] and last == run and not s.last("blind_end", str(run["id"]))
    )


class Trial:
    def __init__(self, path, board, p, plan):
        self.path, self.board, self.p, self.plan = path, board, p, plan
        self.number = plan["id"]
        self.key = str(self.number)
        self.control = None
        self.halt = threading.Event()
        self.reason = ""
        self.started = time.monotonic()
        self.lock = threading.Lock()

    def stop(self, reason="stopped"):
        with self.lock:
            if not self.halt.is_set():
                self.reason = reason
                self.halt.set()
            if self.control:
                self.control.stop()

    def still_bound(self, s):
        if not current(s, self.plan):
            return False
        try:
            return select(s, self.p, self.board) == self.plan["seats"]
        except ValueError:
            return False

    def one(self, index, side):
        seat = self.plan["seats"][side]
        case = self.plan["cases"][index]
        body = bc.body(case, seat)
        model = provider.LocalModel(**{k: seat[k] for k in ("model", "port", "timeout", "tokens")})
        control = provider.Control(model)
        with database(self.path) as s:
            if not self.still_bound(s):
                self.stop("stale")
                return
            if self.halt.is_set():
                return
            if time.monotonic() - self.started >= bc.SECONDS:
                self.stop("deadline")
                return
            ticket = s.put(
                "blind_request", self.key, side=side, item=index, role=seat["role"], hash=digest(body)
            )
        with self.lock:
            self.control = control
        payload = {}
        began = time.monotonic()
        try:
            if self.halt.is_set():
                payload["error"] = "cancelled"
            else:
                result = self.board.runtime.infer(body, control)
                if self.halt.is_set() or control.stopped.is_set():
                    payload["error"] = "cancelled"
                elif result.get("reported_model") != model.model:
                    payload["error"] = "wrong_model"
                else:
                    text = result.get("text")
                    require(type(text) is str and 0 < len(text) <= 2000, "invalid_reply")
                    clean(text)
                    payload["text"] = text
                    payload["model"] = model.model
                    for k in ("prompt_tokens", "completion_tokens"):
                        if k in result:
                            payload[k] = integer(result[k])
                    if result.get("finish") != "stop":
                        payload["error"] = "truncated"
                    else:
                        try:
                            bc.parse(case, text)
                        except ValueError:
                            payload["error"] = "invalid_format"
        except provider.ProviderError as exc:
            payload = dict(error=str(exc) if str(exc) in report.FAILURES else "unavailable")
        except (KeyError, TypeError, ValueError, AttributeError):
            payload = dict(error="invalid_reply")
        finally:
            with self.lock:
                self.control = None
        elapsed = round(time.monotonic() - began, 3)
        with database(self.path) as s:
            if not current(s, self.plan):
                self.stop("stale")
                return
            if not self.still_bound(s):
                self.stop("stale")
                payload = dict(error="stale")
            if self.halt.is_set() and self.reason != "stale":
                payload = dict(error="cancelled")
            s.put("blind_reply", self.key, request=ticket["id"], side=side, elapsed=elapsed, **payload)

    def execute(self):
        deadline = threading.Timer(bc.SECONDS, self.stop, ("deadline",))
        deadline.daemon = True
        deadline.start()
        reason = "error"
        try:
            for index, side in bc.order(self.plan["first"]):
                if self.halt.is_set():
                    break
                self.one(index, side)
            reason = "finished"
        except Exception:
            # Keep an unmatched request visible even if a local driver failed mid-call.
            reason = "error"
        finally:
            deadline.cancel()
            try:
                with database(self.path) as s:
                    if not s.last("blind_end", self.key):
                        archive(
                            s,
                            self.plan,
                            self.reason or reason,
                            round(time.monotonic() - self.started, 3),
                        )
                if not self.halt.is_set() and reason == "finished":
                    try:
                        check_trial.after_seal(self.path, self.board, self.p, self.number)
                    except check_trial.ERRORS as error:
                        check_trial.note_interruption(self.path, self.p, self.number, error)
            finally:
                self.board.finish(self)


def action(s, path, p, cmd, base, board):
    op = cmd["op"]
    active = board.active and board.active.number
    all_runs = [r for r in s.get("blind_plan", p["key"]) if r["project_id"] == p["id"]]
    latest = all_runs[-1] if all_runs else None
    if op == "mission_bench_status":
        require(set(cmd) in (base, base | {"run"}), "请选择本项目的考试。")
        chosen = latest
        if "run" in cmd:
            number = integer(cmd["run"], 1)
            chosen = next((r for r in all_runs if r["id"] == number), None)
            require(chosen, "没有本项目当前版本的考试。")
        result = report.view(s, chosen, active)
        return dict(
            current=result,
            diagnosis=blind_followup.diagnose(s, all_runs, chosen, result),
            check=check_trial.state(s, p, board) if chosen == latest else None,
            busy=bool(active or board.runtime.active),
            history=[dict(run=r["id"], at=r["at"]) for r in reversed(all_runs)],
        )
    require(
        not active and not board.runtime.active and not board.runtime.mission_busy,
        "请等待当前模型任务结束。",
    )
    if op == "mission_bench_close":
        require(
            set(cmd) == base | {"run"}
            and latest
            and integer(cmd["run"], 1) == latest["id"]
            and report.fingerprint(latest) == latest["seal"],
            "请核对中断的轮次。",
        )
        archive(s, latest, "interrupted", None)
        return dict(run=latest["id"])
    require(not latest or s.last("blind_end", str(latest["id"])), "上轮未封存，禁止补发。")
    seats = select(s, p, board)
    previous = s.last("mission", p["key"])
    release = latest and latest["id"]
    stamp = digest(
        [
            str(path),
            p["id"],
            bc.VERSION,
            seats,
            bc.CALLS,
            bc.TOKENS,
            bc.SECONDS,
            previous and previous["id"],
            release,
        ]
    )
    preview = dict(proof=stamp, calls=bc.CALLS, seconds=bc.SECONDS, max_tokens=bc.TOKENS, seats=seats)
    if op == "mission_bench_preview":
        require(set(cmd) == base, "预览不接受附加输入。")
        return preview
    require(
        op == "mission_bench_start"
        and set(cmd) == base | {"proof", "limit"}
        and integer(cmd["limit"]) == bc.CALLS
        and cmd["proof"] == stamp,
        "请核对当前成员和调用上限。",
    )
    seen = {bc.identity(c) for row in s.get("blind_plan") for c in row["cases"]}
    trials = bc.generate(seen)
    item = dict(
        project_id=p["id"],
        proof=stamp,
        version=bc.VERSION,
        seats=seats,
        first=bc.rng.randrange(2),
        cases=trials,
        calls=bc.CALLS,
        seconds=bc.SECONDS,
        prior=release,
    )
    record = s.put("blind_plan", p["key"], **item, seal=report.fingerprint(dict(key=p["key"], **item)))
    run = Trial(path, board, p, s.by_id("blind_plan", record["id"]))
    board.grant = None
    board.active = run
    board.runtime.mission_busy = True
    board.thread = threading.Thread(target=run.execute, daemon=True)
    board.thread.start()
    return dict(run=run.number)
