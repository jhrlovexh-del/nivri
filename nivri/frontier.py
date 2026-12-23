"""Offline comparison of two owner-selected public release indexes. No URL fetching."""

import hashlib
import re
from xml.etree import ElementTree as ET

from .store import digest, require
from .team import notify

VERSION = r"(0|[1-9]\d{0,6})\.(0|[1-9]\d{0,6})\.(0|[1-9]\d{0,6})"


def version(value):
    require(re.fullmatch(VERSION, value, re.ASCII), "只比较稳定版 x.y.z")
    return tuple(map(int, value.split(".")))


def index(path, prefix, atom):
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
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


def inspect(s, args):
    project = s.last("project", args.project)
    require(project and project["id"] == args.expected, "项目版本已变")
    name = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}"
    require(
        re.fullmatch(name + "/" + name, args.repo) and re.fullmatch(name, args.package),
        "请指定仓库与包名",
    )
    base = version(args.current)
    git, a = index(args.atom, f"https://github.com/{args.repo}/releases/tag/", True)
    registry, b = index(args.rss, f"https://pypi.org/project/{args.package}/", False)
    latest = max(git)
    if latest != max(registry):
        return dict(state="disputed", github=git[latest], pypi=registry[max(registry)])
    if latest <= base or latest[:2] == base[:2]:
        return dict(state="quiet")
    tag = ".".join(map(str, latest))
    key = digest([project["id"], args.repo.lower(), args.package.lower(), tag])
    last = s.last("frontier", key)
    if last:
        return dict(state="duplicate", id=last["id"])
    message = f"{args.package} {args.current} → {tag}。两份本地索引版本一致，兼容性和来源真实性待复核。请对照当前项目检查接口变更。"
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
