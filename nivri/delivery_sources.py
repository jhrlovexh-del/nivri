"""Local launcher configuration. No browser operation can add or edit a source."""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from . import portable
from .store import digest, encode, require

VERSION = "nivri/delivery-sources/1"
BAD = "请核对本机交付来源、任务编号与登记摘要。"


@dataclass(frozen=True)
class Source:
    database: str
    project: str
    number: int
    title: str
    original: str


def local_path(name):
    require(
        type(name) is str and name and not name.startswith(("//", "\\\\")) and "\0" not in name, BAD
    )
    p = Path(name)
    require(
        p.is_absolute()
        and p.suffix.lower() in (".sqlite3", ".sqlite", ".db")
        and not p.drive.startswith("\\\\"),
        BAD,
    )
    return p


def selected(s, number, project=None):
    run = s.by_id("mission", number)
    require(run and (project is None or run["key"] == project), BAD)
    events = list(s.get("mission_event", str(number)))
    endings = list(s.get("mission_end", str(number)))
    require(len(endings) <= 1, BAD)
    return run, events, endings[0] if endings else None


def reference(file, project, number, title):
    """Choose a single original at enrollment. Merely copying its name is insufficient."""
    path = local_path(str(Path(file).absolute()))
    require(type(number) is int and number > 0, BAD)
    with portable.snapshot(path) as s:
        run, events, end = selected(s, number, project)
        item, _ = portable.inspect_item(s, run, events, end)
    return checked(
        dict(database=str(path), project=project, number=number, title=title, original=item["source"])
    )


def checked(obj):
    require(isinstance(obj, dict) and set(obj) == set(Source.__annotations__), BAD)
    row = Source(**obj)
    local_path(row.database)
    require(
        type(row.project) is str
        and 0 < len(row.project) <= 160
        and type(row.number) is int
        and row.number > 0
        and type(row.title) is str
        and 0 < len(row.title.strip()) <= 72
        and row.title.isprintable()
        and type(row.original) is str
        and re.fullmatch("[a-f0-9]{64}", row.original),
        BAD,
    )
    return row


def records(rows):
    require(0 < len(rows) <= 100 and len({r.original for r in rows}) == len(rows), BAD)
    return tuple(rows)


def save(path, sources):
    """Create a new private local file only. Keep raw chats and permissions out of it."""
    rows = [asdict(v) for v in records(sources)]
    data = dict(version=VERSION, entries=rows, check=digest(rows))
    with Path(path).open("x", encoding="utf8", newline="\n") as handle:
        handle.write(encode(data) + "\n")


def load(path):
    if path is None:
        return ()
    name = Path(path)
    require(not str(name).startswith(("//", "\\\\")) and name.stat().st_size <= 256 * 1024, BAD)
    data = json.loads(name.read_text(encoding="utf8"))
    require(
        isinstance(data, dict)
        and set(data) == {"version", "entries", "check"}
        and data["version"] == VERSION
        and isinstance(data["entries"], list)
        and digest(data["entries"]) == data["check"],
        BAD,
    )
    return records([checked(entry) for entry in data["entries"]])
