"""Compare owner-selected files or explicitly authorized public release feeds."""

import hashlib
import http.client
import re
import time
from xml.etree import ElementTree as ET

from .store import database, digest, integer, require
from .team import notify

VERSION = r"(0|[1-9]\d{0,6})\.(0|[1-9]\d{0,6})\.(0|[1-9]\d{0,6})"


def version(value):
    require(re.fullmatch(VERSION, value, re.ASCII), "只比较稳定版 x.y.z")
    return tuple(map(int, value.split(".")))


def index(raw, prefix, atom):
    require(
        len(raw) <= 2_000_000
        and b"\0" not in raw
        and b"<!DOCTYPE" not in raw.upper()
        and b"<!ENTITY" not in raw.upper(),
        "仅接受不含实体声明的 UTF-8 小型快照",
    )
    try:
        root = ET.fromstring(raw.decode("utf-8-sig"))
    except ET.ParseError as exc:
        raise ValueError("快照格式不完整") from exc
    urls = (
        [
            n.get("href", "")
            for n in root.findall(
                "{http://www.w3.org/2005/Atom}entry/{http://www.w3.org/2005/Atom}link"
            )
            if n.get("rel", "alternate") == "alternate"
        ]
        if atom
        else [n.text or "" for n in root.findall("channel/item/link")]
    )
    found = {}
    for url in urls:
        match = re.fullmatch(
            re.escape(prefix) + ("v?" if atom else "") + "(" + VERSION + ")" + ("" if atom else "/"),
            url,
            re.ASCII,
        )
        if match:
            found[version(match[1])] = url
    require(found, "快照没有匹配指定来源的稳定版")
    return found, hashlib.sha256(raw).hexdigest()


def scope(s, args):
    project = s.last("project", args.project)
    require(project and project["id"] == args.expected, "项目版本已变")
    name = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}"
    require(
        re.fullmatch(name + "/" + name, args.repo) and re.fullmatch(name, args.package),
        "请指定仓库与包名",
    )
    version(args.current)
    return project


def inspect(s, args):
    scope(s, args)
    with args.atom.open("rb") as atom, args.rss.open("rb") as rss:
        return compare(s, args, atom.read(2_000_001), rss.read(2_000_001))


def compare(s, args, atom, rss):
    project = scope(s, args)
    base = version(args.current)
    git, a = index(atom, f"https://github.com/{args.repo}/releases/tag/", True)
    registry, b = index(rss, f"https://pypi.org/project/{args.package}/", False)
    latest = max(git)
    if latest != max(registry):
        if args.keep:
            from .scrutiny import record
            from .scrutiny import scope as area

            record(
                s,
                area(s, args.project),
                "source_gap",
                [project["id"]],
                f"{args.package} 的两个发布索引未对齐。",
                "不能直接以最新标签建议升级。",
                "先核对同一发行渠道和上传时间。",
                "暂留现版。",
                identity=[args.repo, args.package, latest, max(registry)],
                snapshots=[a, b],
            )
        return dict(state="disputed", github=git[latest], pypi=registry[max(registry)])
    if latest <= base or latest[:2] == base[:2]:
        return dict(state="quiet")
    tag = ".".join(map(str, latest))
    key = digest([project["id"], args.repo.lower(), args.package.lower(), tag])
    last = s.last("frontier", key)
    if last:
        return dict(state="duplicate", id=last["id"])
    message = f"{args.package} {args.current} → {tag}。两份索引版本一致，兼容性和来源真实性待复核。请对照当前项目检查接口变更。"
    info = dict(
        project_id=project["id"],
        current=args.current,
        candidate=tag,
        github=git[latest],
        pypi=registry[latest],
        snapshots=[a, b],
        message=message,
    )
    if not args.keep:
        return dict(state="preview", **info)
    signal = notify(s, project["owner"], "release." + args.package, key, message, origin="frontier")
    return dict(state="saved", **s.put("frontier", key, signal=signal["id"], **info))


def _public(host, path):
    # Fixed origins, TLS, no proxy, no cookie store, no redirects, no account headers.
    conn = http.client.HTTPSConnection(host, timeout=12)
    try:
        conn.request(
            "GET", path, headers={"User-Agent": "Nivri-release-reader/1", "Accept-Encoding": "identity"}
        )
        response = conn.getresponse()
        require(response.status == 200, "公开来源未返回完整索引，已停止。")
        return response.read(2_000_001)
    except (OSError, http.client.HTTPException):
        raise ValueError("无法读取公开索引，已停止。") from None
    finally:
        conn.close()


def watch(path, args, *, guard=None):
    """A foreground invocation is the entire grant. Restart never resumes it."""
    require(args.public and not args.atom and not args.rss, "公开巡查与本地快照不能混用")
    rounds = integer(args.rounds, 1, 14)
    interval = integer(args.hours, 1, 168) * 3600
    require(rounds == 1 or args.keep, "多轮巡查需明确选择保留本地提醒")
    with database(path) as s:
        project = scope(s, args)
        origin = digest([project, s.last("member", str(project["owner"]))])
        stop = s.last("frontier_stop", args.project)

    def active(s):
        p = scope(s, args)
        if guard:
            stamp, initial_stop, cancel = guard
            require(
                not cancel.is_set()
                and stop == initial_stop
                and stamp == digest([vars(args), s.last("member", str(p["owner"]))]),
                "已撤销巡查",
            )
        require(
            stop == s.last("frontier_stop", args.project)
            and digest([p, s.last("member", str(p["owner"]))]) == origin,
            "已撤销巡查或项目负责人发生变化",
        )

    reports = []
    for i in range(rounds):
        if i:
            wake = time.monotonic() + interval
            while (remaining := wake - time.monotonic()) > 0:
                time.sleep(min(remaining, 30))
                with database(path) as s:
                    active(s)
        with database(path) as s:
            active(s)
        git = _public("github.com", f"/{args.repo}/releases.atom")
        index(git, f"https://github.com/{args.repo}/releases/tag/", True)
        with database(path) as s:
            active(s)
        rss = _public("pypi.org", f"/rss/project/{args.package}/releases.xml")
        with database(path) as s:
            active(s)
            result = compare(s, args, git, rss)
            reports.append(result)
            if args.keep:
                s.put(
                    "frontier_sync",
                    args.project,
                    project_id=args.expected,
                    repo=args.repo,
                    package=args.package,
                    hashes=[hashlib.sha256(data).hexdigest() for data in (git, rss)],
                    result=result,
                )
    return dict(rounds=reports)
