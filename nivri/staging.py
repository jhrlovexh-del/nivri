"""Rehearse a private upgrade in a fresh home, without activating it."""

import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .service import state
from .store import database, require, restore_file
from .team import members


def stage(source, target, *, expected=None):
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
        if expected is not None:
            from .portable import snapshot, verify_store

            receipt["deliveries"] = verify_store(s, receipt["verified"], expected)
        s.conn.commit()

        # A sync client may replace the source between validation and copy.
        # Do not give a rejected copy the name of a usable rollback file.
        with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
            candidate = Path(scratch) / "candidate"
            with source.open("rb") as src, candidate.open("xb") as dest:
                shutil.copyfileobj(src, dest)
            # Counts of active grants can change while copying the same file.
            with database() as check:
                require(
                    restore_file(check, candidate)["verified"] == receipt["verified"],
                    "导出在复制期间发生变化，请重新导出",
                )
            target.mkdir(mode=0o700)
            rollback = target / "rollback.jsonl"
            try:
                rollback.hardlink_to(candidate)
            except OSError:
                # Volumes without hard links still support exclusive creation.
                dest = rollback.open("xb")
                try:
                    with dest, candidate.open("rb") as src:
                        shutil.copyfileobj(src, dest)
                    with database() as check:
                        require(
                            restore_file(check, rollback)["verified"] == receipt["verified"],
                            "回退副本核验失败",
                        )
                except BaseException:
                    rollback.unlink(missing_ok=True)
                    raise
        path = target / "personal.sqlite3"
        path.touch(exist_ok=False)
        with closing(sqlite3.connect(path)) as db:
            s.conn.backup(db)
            require(db.execute("pragma integrity_check").fetchall() == [("ok",)], "副本校验失败")
    if expected is not None:
        with snapshot(path) as installed:
            require(
                verify_store(installed, receipt["verified"], expected) == receipt["deliveries"],
                "试用目录交付核验失败",
            )
        with database() as check:
            original = restore_file(check, rollback)
            require(
                verify_store(check, original["verified"], expected) == receipt["deliveries"],
                "回退文件交付核验失败",
            )
    return dict(**receipt, members=len(view["members"]), projects=len(view["projects"]), private=True)
