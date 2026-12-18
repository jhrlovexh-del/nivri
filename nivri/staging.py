"""Rehearse a private upgrade in a fresh home, without activating it."""

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from .service import state
from .store import database, require, restore_file
from .team import members


def stage(source, target):
    source, target = Path(source), Path(target)
    # Check the whole input before creating a destination. Treat even pre-binding
    # members as disconnected, without changing ordinary restore semantics.
    with database() as s:
        receipt = restore_file(s, source)
        require(s.last("start", "team"), "请使用已初始化工作区的备份")
        for key, member in members(s).items():
            if not s.last("binding", str(key)):
                s.put(
                    "binding", str(key), member_id=member["id"], mode="off", target={}, reason="stage"
                )
        s.put("preview", "upgrade", checksum=receipt["verified"])
        view = state(s)
        require(all(m["binding"]["mode"] == "off" for m in view["members"]), "请检查成员绑定")
        s.conn.commit()

        target.mkdir(mode=0o700)
        rollback = target / "rollback.jsonl"
        with source.open("rb") as src, rollback.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        with database() as check:
            require(restore_file(check, rollback) == receipt, "导出在复制期间发生变化，请重新导出")
        path = target / "personal.sqlite3"
        path.touch(exist_ok=False)
        with closing(sqlite3.connect(path)) as db:
            s.conn.backup(db)
            require(db.execute("pragma integrity_check").fetchall() == [("ok",)], "副本校验失败")
    return dict(**receipt, members=len(view["members"]), projects=len(view["projects"]), private=True)
