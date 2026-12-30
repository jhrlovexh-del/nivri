"""Audit every team selection in a project, including jobs without a usable result."""

import json
from collections import Counter
from pathlib import Path

from . import missions, portable, selection_data
from .store import digest, integer, require

BAD = "本机记录与这份选型对照不一致。"


def _unique(items):
    values = dict(items)
    require(len(items) == len(values), BAD)
    return values


def project(path, key, download=None):
    items = []
    with portable.snapshot(path) as s:
        p = s.last("project", key)
        require(p and key and p["key"] == key, "请指定已有项目。")
        for run in s.get("mission", key):
            if run.get("delivery") != "selection" or run.get("flow") != selection_data.VERSION:
                continue
            view = missions._view(s, run, None, p)
            row = view.get("pairing")
            require(row is not None, BAD)
            # An offline view cannot distinguish a stopped process from another
            # process that is still collecting answers.
            if not view["closed"] and row["status"] != "unverified":
                row = dict(row, status="unclosed")
            items.append(row)
    if download is not None:
        source = Path(download)
        require(source.is_file() and source.stat().st_size <= 131072, BAD)
        record = json.loads(source.read_bytes().decode("utf8"), object_pairs_hook=_unique)
        require(type(record) is dict, BAD)
        number = integer(record.get("run"), 1)
        original = next((r for r in items if r["run"] == number), None)
        require(original and original.get("proof") and digest(original) == digest(record), BAD)
    results = dict(
        rows=items,
        attempts=len(items),
        statuses=dict(Counter(i["status"] for i in items)),
        planned_pairs=sum(bool(i.get("commitment") and i.get("comparison")) for i in items),
        retrospective_pairs=sum(bool(not i.get("commitment") and i.get("comparison")) for i in items),
        unmeasured=sum("effort" not in i for i in items),
        known_requests=sum(i["effort"]["requests"] for i in items if "effort" in i),
        unanswered=sum(len(i["effort"]["missing"]) for i in items if "effort" in i),
        new_requests=0,
        download_matches=True if download is not None else None,
    )
    return dict(results, proof=digest(results))
