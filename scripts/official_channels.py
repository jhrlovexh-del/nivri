"""Read-only checks against the original field ledger and the installed Orca runtime."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from nivri.store import require
from scripts.inspect_roster import inspect
from scripts.muse_mail import verify
from scripts.orca_handoff import orca


def load(path):
    return json.loads(path.read_text("utf-8-sig"))


def ledger(root):
    plan = (root / "plan.json").read_bytes()
    pin = load(root / "freeze.json")
    require(hashlib.sha256(plan).hexdigest() == pin["sha256"], "冻结资料变化")
    wires = json.loads(plan)["inputs"]
    path = (root / "field.sqlite").resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT cap FROM batch").fetchall() == [(0,)], "不是唯一零增费批次")
        rows = db.execute("SELECT id,who,wave,ref FROM slots ORDER BY id").fetchall()
        require(set(wires) == set(pin["wire"]) == {x[0] for x in rows}, "名额清单变化")
        result = {}
        for key, who, wave, ref in rows:
            require(
                re.fullmatch("[a-zA-Z0-9_-]{1,32}", key)
                and wires[key].startswith(ref + " ")
                and hashlib.sha256(wires[key].encode()).hexdigest() == pin["wire"][key],
                "任务原文或引用变化",
            )
            phases = {x[0] for x in db.execute("SELECT phase FROM log WHERE id=?", (key,))}
            result[key] = dict(who=who, wave=wave, ref=ref, phases=phases, wire=wires[key])
    return result


def history(root, key, row, bot, chats, call):
    """Require the original request and exact frozen body in one unique non-home chat."""
    if "sent" not in row["phases"]:
        return "not_sent"
    sent = load(root / (key + "-sent.json"))["record"]["messageId"]
    require(isinstance(sent, str) and len(sent) >= 8, "缺少原请求编号")
    matching = [
        c
        for c in chats
        if not c["home"]
        and any(
            needle in str(c.get(field, ""))
            for field in ("title", "lastAsked", "lastSaid")
            for needle in (sent, row["ref"])
        )
    ]
    if len(matching) != 1:
        return "no_unique_chat"
    sid = matching[0]["id"]
    require(re.fullmatch("[a-fA-F0-9-]{36}", sid), "无法定位原会话")
    record = call("agent", "read", "orca_session_id:" + sid)
    prompts = [e["text"] for e in record["entries"] if e.get("role") == "user"]
    if not (
        record["kind"] == "chat"
        and record["orcaSessionId"] == sid
        and not record["limited"]
        and len(prompts) == 1
        and sent in prompts[0].replace(row["wire"], "")
        and "\n" + row["wire"] + "\n" in "\n" + prompts[0] + "\n"
    ):
        return "unconfirmed"
    if record["agent"] != bot["agent"]:
        return "provider_changed"
    if record.get("state") != "done":
        return "not_finished"
    return "original_recorded" if "original" in row["phases"] else "no_verified_original"


def monitor(root, *, call=orca, inventory=inspect):
    slots = ledger(root)
    targets = [{k: t[k] for k in ("id", "name", "agent")} for t in load(root / "targets.json")]
    status = inventory(targets, usage=True)
    errors = (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError)
    for member in status["members"]:
        expected = targets[member["position"] - 1]
        member["history"] = {}
        try:
            res = call("bot", "chats", "--bot", expected["id"], "--all")
            require(res["bot"] == expected["name"] and type(res["chats"]) is list, "目录绑定变化")
            member["chat_directory"] = True
            for key, row in slots.items():
                if row["who"] != expected["name"]:
                    continue
                try:
                    member["history"][key] = history(root, key, row, expected, res["chats"], call)
                except errors:
                    member["history"][key] = "unavailable"
        except errors:
            member["chat_directory"] = False
    try:
        status["sender"] = (
            "busy" if call("orchestration", "check", "--peek")["messages"] else "mailbox_available"
        )
    except errors:
        status["sender"] = "unavailable"
    status["ledger"] = {
        phase: sum(phase in row["phases"] for row in slots.values())
        for phase in ("reserved", "sent", "original", "unscorable", "withheld")
    }
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Original field directory, read-only")
    parser.add_argument("--mail", type=Path, help="Directory of local account metadata only")
    args = parser.parse_args()
    try:
        result = monitor(args.directory)
        if args.mail:
            result["muse"] = verify(load(args.mail / "muse.json"), load(args.mail / "evidence.json"))
            if (args.mail / "grok.json").is_file():
                address = load(args.mail / "grok.json")["recipient"]
                result["grok_bot"] = dict(
                    candidate_mailbox=bool(
                        re.fullmatch(r"[a-zA-Z0-9._+-]+@mail\.grokbot\.com", address)
                    ),
                    identity_verified=False,
                    delivery_authorized=False,
                )
        print(json.dumps(result))
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.SubprocessError):
        parser.error("核查失败，请检查唯一台账与本机接口，未投递")


if __name__ == "__main__":
    main()
