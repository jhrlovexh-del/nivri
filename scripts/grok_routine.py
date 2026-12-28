"""Operator-only adapter for a previously provisioned Grok Bot routine. No background polling."""

import argparse
import hashlib
import http.client
import json
import os
import re
import sqlite3
import sys
from urllib.parse import urlsplit

from nivri.cli import home
from nivri.handoff import _message, live
from nivri.store import database, digest, encode, require


def endpoint(url):
    require(
        type(url) is str
        and url.isascii()
        and url.isprintable()
        and not any(c in url for c in " \\?#@")
        and url.startswith("https://"),
        "需要来自例行任务设置的 HTTPS 地址",
    )
    parsed = urlsplit(url)
    require(
        re.fullmatch(r"(?:[a-z0-9-]+\.)*(?:grok\.com|grok\.bot|x\.ai)", parsed.netloc)
        and re.fullmatch(r"/[a-zA-Z0-9_./~-]+", parsed.path)
        and ".." not in parsed.path
        and not parsed.path.startswith("//"),
        "请先核对官方例行任务地址。其他主机或含参数的链接不可用",
    )
    return hashlib.sha256(url.encode()).hexdigest()


def post(url, token, body):
    # Never consult proxies, follow redirects, retry or print response bodies.
    endpoint(url)
    parsed = urlsplit(url)
    conn = http.client.HTTPSConnection(parsed.netloc, timeout=12)
    try:
        conn.request(
            "POST",
            parsed.path,
            body,
            {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        return conn.getresponse().status
    finally:
        conn.close()


def submit(
    path,
    job,
    url,
    token=None,
    *,
    confirm=None,
    no_extra_cost=False,
    public_source=False,
    transport=post,
):
    address = endpoint(url)
    require(path.is_file(), "请先初始化个人工作区")
    with database(path) as s:
        row = live(s, job)
        require(
            row.get("mode") == "grok_hook"
            and row.get("recipient") == address
            and not row.get("parent")
            and row.get("wire_sha256")
            and row["status"] == "ready"
            and row["channel"]["phase"] == "ready"
            and not row["channel"]["opened"],
            "仅可转交绑定相符、已核对原文且未取过的例行任务",
        )
        body = _message(s, s.by_id("note", row["note"]), row)
        require(digest(body) == row["request_hash"], "原文已变化")
        packet = encode(dict(reference=row["reference"], message=body)).encode()
        receipt = dict(id=job, reference=row["reference"], target=address, sha256=row["wire_sha256"])
        permit = digest(["routine", str(path.resolve()), receipt, row["binding_id"], row["deadline"]])
        if confirm is None:
            return dict(**receipt, confirm=permit, preview=body, attempted=False)
        require(
            confirm == permit and no_extra_cost is True and public_source is True,
            "需要确认同一任务、仅公开源码、现有私聊范围和零增费",
        )
        require(
            type(token) is str and re.fullmatch(r"[a-zA-Z0-9._~+/=-]{8,1024}", token),
            "例行任务密钥缺失或无效。不要把密钥发到聊天",
        )
        # Commit the reservation before I/O. A timeout, crash or redirect never releases it.
        s.put("channel_event", str(job), phase="draft", mode=row["mode"])
        s.put("channel_open", str(job), mode=row["mode"])
    try:
        status = transport(url, token, packet)
    except (OSError, http.client.HTTPException):
        status = None
    label = "unconfirmed" if status is None else "accepted" if status == 200 else "rejected"
    with database(path) as s:
        s.put("routine_result", str(job), outcome=label)
    return dict(**receipt, attempted=True, transport=label, run_verified=False, completed=False)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--job", type=int)
    cli.add_argument("--confirm")
    cli.add_argument("--public-source", action="store_true")
    cli.add_argument("--private-no-extra-cost", action="store_true")
    args = cli.parse_args()
    try:
        url = os.environ.get("NIVRI_ROUTINE_URL")
        if args.job is None:
            require(args.confirm is None, "缺少任务编号")
            result = dict(recipient=endpoint(url), attempted=False)
        else:
            result = submit(
                home() / "personal.sqlite3",
                args.job,
                url,
                os.environ.get("NIVRI_ROUTINE_TOKEN"),
                confirm=args.confirm,
                public_source=args.public_source,
                no_extra_cost=args.private_no_extra_cost,
            )
        print(json.dumps(result, ensure_ascii=True))
    except (ValueError, TypeError, OSError, KeyError, sqlite3.Error):
        sys.exit("无法核对例行任务。请检查本机配置与任务状态，已占用的请求只查原记录。")


if __name__ == "__main__":
    main()
