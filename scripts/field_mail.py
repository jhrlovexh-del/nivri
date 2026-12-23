"""Use a previously cleared Gmail or Grok routine route on the frozen field ledger."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from nivri.store import require
from scripts import grok_routine
from scripts import muse_mail as mail
from scripts.official_channels import ledger, load


def note(db, key, phase, data):
    db.execute(
        "INSERT INTO log(id,phase,at,detail) VALUES(?,?,?,?)",
        (key, phase, datetime.now(timezone.utc).isoformat(), json.dumps(data)),
    )


def binding(route, row):
    channel = route.get("channel", "gmail")
    require(channel in ("gmail", "grok_hook"), "未知渠道")
    if channel == "grok_hook":
        require(re.fullmatch("[a-zA-Z0-9_-]{1,128}", route["bot_id"]), "需要独立身份")
        target = [route["bot_id"], grok_routine.endpoint(route["url"])]
    else:
        target = [route["sender"], route["recipient"]]
    return dict(
        channel=channel,
        who=row["who"],
        wave=row["wave"],
        ref=row["ref"],
        sha256=hashlib.sha256(row["wire"].encode()).hexdigest(),
        target=hashlib.sha256(json.dumps(target).encode()).hexdigest(),
    )


def transact(root, key, route, request, *, send=False, transport=grok_routine.post):
    row = ledger(root)[key]
    pin = binding(route, row)
    path = (root / "field.sqlite").resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:

        def events():
            return dict(db.execute("SELECT phase,detail FROM log WHERE id=? ORDER BY seq", (key,)))

        if not send:
            require(pin["channel"] == "gmail", "例行任务需另核原件")
            phases = events()
            sent = json.loads(phases["sent"])
            require(sent["binding"] == pin and json.loads(phases["reserved"]) == pin, "需原投递记录")
            return mail.recover(route, sent, request)

        def validate():
            phases = events()
            require(
                {"cleared", "frozen"} <= phases.keys()
                and list(phases)[-1] == "cleared"
                and not {"reserved", "sent", "original", "revoked"} & phases.keys(),
                "未放行或名额已使用",
            )
            approval = json.loads(phases["cleared"])
            if pin["channel"] == "grok_hook":
                require(
                    approval.get("independent_bot_verified") is True
                    and approval.get("routine_verified") is True,
                    "未确认独立身份和专属任务",
                )
            require(
                approval["binding"] == pin
                and all(
                    approval[k] is True
                    for k in (
                        "independent",
                        "no_extra_cost",
                        "verified_sender",
                        "return_path",
                        "scope_complete",
                    )
                )
                and approval["expires"] > datetime.now(timezone.utc).timestamp(),
                "需有效的原渠道放行依据",
            )
            if row["wave"] != 1:
                require(
                    row["wave"] == 2
                    and db.execute(
                        "SELECT 1 FROM slots JOIN log USING(id) WHERE who=? AND wave=1 AND phase='original'",
                        (row["who"],),
                    ).fetchone(),
                    "前序原件未确认",
                )

        def reserve():
            with db:
                db.execute("BEGIN IMMEDIATE")
                require(ledger(root)[key] == row, "冻结资料变化")
                validate()
                note(db, key, "reserved", pin)

        validate()
        if pin["channel"] == "grok_hook":
            require(re.fullmatch(r"[a-zA-Z0-9._~+/=-]{8,1024}", request), "无效授权")
            packet = json.dumps(dict(reference=row["ref"], message=row["wire"])).encode()
            reserve()
            status = transport(route["url"], request, packet)
            with db:
                note(db, key, "routine_result", dict(binding=pin, http=status))
            require(status == 200, "请求未确认")
            return
        sent = mail.deliver(route, row["ref"], row["wire"], request, reserve)
        with db:
            note(db, key, "sent", dict(**sent, binding=pin))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("refresh", "send", "recover"))
    parser.add_argument("route", type=Path)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--slot")
    args = parser.parse_args()
    if sys.stdin.isatty():
        parser.error("仅支持从本机凭据管理器通过管道输入现有授权")
    try:
        route = load(args.route)
        token = sys.stdin.readline(8192).strip()
        hook = route.get("channel") == "grok_hook"
        require(not hook or args.action == "send", "例行任务只支持一次投递")
        request = token if hook else mail.gmail(token)
        if args.action == "refresh":
            print(json.dumps(mail.refresh(route, request)))
            return
        data = transact(args.directory, args.slot, route, request, send=args.action == "send")
        if data is not None:
            with (args.directory / (args.slot + "-review.txt")).open("xb") as out:
                out.write(data)
            print("回件待独立审查")
        else:
            print("接口已受理，执行未确认")
    except Exception:
        parser.error("未能确认结果，请核对原台账和原线程，勿重发")


if __name__ == "__main__":
    main()
