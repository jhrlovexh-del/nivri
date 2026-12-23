"""Explicit, revocable public release subscriptions for the current workbench process."""

from datetime import datetime, timedelta
from threading import Event, Lock, Thread
from types import SimpleNamespace

from . import frontier
from .store import database, digest, integer, require


class Watches:
    def __init__(self):
        self.lock = Lock()
        self.active = {}

    def command(self, path, d):
        project = d["key"]
        with database(path) as s, self.lock:
            p = s.last("project", project)
            require(p and p["id"] == integer(d["expected"], 1), "项目已变化")
            if d["op"] == "watch_stop":
                if project in self.active:
                    self.active[project].set()
                return s.put("frontier_stop", project)
            require(
                set(d) == {"op", "key", "expected", "repo", "package", "current", "hours"},
                "请确认追踪范围",
            )
            require(
                project not in self.active and len(self.active) < 8, "已有巡查运行，或已达到并发上限"
            )
            args = SimpleNamespace(
                project=project,
                repo=d["repo"],
                package=d["package"],
                expected=p["id"],
                current=d["current"],
                hours=integer(d["hours"], 1, 168),
                public=True,
                atom=None,
                rss=None,
                keep=True,
                rounds=1,
            )
            frontier.scope(s, args)
            stamp = digest([vars(args), s.last("member", str(p["owner"]))])
            stop = s.last("frontier_stop", project)
            cancel = Event()
            self.active[project] = cancel
            Thread(target=self.run, args=(path, args, stamp, stop, cancel), daemon=True).start()
            return dict(started=True)

    def run(self, path, args, stamp, stop, cancel):
        try:
            while not cancel.is_set():
                with database(path) as s:
                    project = frontier.scope(s, args)
                    if stop != s.last("frontier_stop", args.project) or stamp != digest(
                        [vars(args), s.last("member", str(project["owner"]))]
                    ):
                        return
                    last = s.last("frontier_cursor", stamp)
                    remaining = (
                        (datetime.fromisoformat(last["next_read"]) - s.now).total_seconds()
                        if last
                        else 0
                    )
                if remaining > 0:
                    cancel.wait(min(remaining, 30))
                    continue
                try:
                    report = frontier.watch(path, args, guard=(stamp, stop, cancel))
                    status = report["rounds"][0]["state"]
                except (ValueError, OSError):
                    status = "unavailable"
                with database(path) as s:
                    if cancel.is_set() or stop != s.last("frontier_stop", args.project):
                        return
                    frontier.scope(s, args)
                    s.put(
                        "frontier_cursor",
                        stamp,
                        status=status,
                        next_read=(s.now + timedelta(hours=args.hours)).isoformat(),
                    )
        except ValueError:
            return
        finally:
            with self.lock:
                self.active.pop(args.project, None)

    def keys(self):
        with self.lock:
            return list(self.active)

    def close(self):
        with self.lock:
            for cancel in self.active.values():
                cancel.set()
