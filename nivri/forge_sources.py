"""Explicit, credential-free public source acquisition. No installation or extraction."""

import json
import re
import tokenize
from hashlib import sha256
from http.client import HTTPSConnection
from io import BytesIO
from urllib.parse import urlsplit
from zipfile import ZipFile

from .store import require


def project_name(name):
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name), "无效公开包名")
    return re.sub(r"[-_.]+", "-", name.lower())


def fetch(host, path, limit):
    conn = HTTPSConnection(host, timeout=15)
    try:
        conn.request("GET", path, headers={"User-Agent": "Nivri-Public-Research"})
        reply = conn.getresponse()
        require(reply.status == 200, "公开源不可用")
        data = reply.read(limit + 1)
        require(len(data) <= limit, "超过读取上限")
        return data
    finally:
        conn.close()


def sources(data):
    files = {}
    size = 0
    with ZipFile(BytesIO(data)) as archive:
        require(len(archive.infolist()) <= 2000, "文件过多")
        for item in archive.infolist():
            path = item.filename
            if not path.endswith(".py"):
                continue
            require(
                re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", path)
                and not set(path.split("/")) & {".", ".."}
                and path not in files
                and path == item.orig_filename,
                "异常源码路径",
            )
            size += item.file_size
            require(
                item.file_size <= 500000 and size <= 2500000 and len(files) < 400, "源码超过研究预算"
            )
            raw = archive.read(item)
            encoding = tokenize.detect_encoding(BytesIO(raw).readline)[0]
            require(
                encoding in ("utf-8", "utf-8-sig", "ascii", "iso-8859-1", "latin-1"), "暂不支持源码编码"
            )
            files[path] = raw.decode(encoding)
    require(files, "没有 Python 源码")
    return dict(sorted(files.items()))


def acquire(name, release=None):
    require(release is None or re.fullmatch(r"[0-9][A-Za-z0-9.]{0,39}", release), "无效发布版本")
    suffix = "/" + release if release else ""
    meta = json.loads(fetch("pypi.org", f"/pypi/{project_name(name)}{suffix}/json", 5000000))
    require(project_name(meta["info"]["name"]) == name, "项目不符")
    require(not release or meta["info"]["version"] == release, "版本不符")
    wheel = next(
        (
            u
            for u in meta["urls"]
            if not u["yanked"] and u["filename"].endswith("-none-any.whl") and u["size"] <= 5000000
        ),
        None,
    )
    require(wheel, "无符合范围的纯 Python wheel")
    url = urlsplit(wheel["url"])
    require(
        url.scheme == "https"
        and url.netloc == "files.pythonhosted.org"
        and re.fullmatch(r"/packages/[a-f0-9/]+/[\w.+-]+\.whl", url.path)
        and url.path.endswith("/" + wheel["filename"]),
        "拒绝外部来源",
    )
    data = fetch(url.hostname, url.path, 5000000)
    fingerprint = sha256(data).hexdigest()
    require(len(data) == wheel["size"] and fingerprint == wheel["digests"]["sha256"], "源码摘要不符")
    return (
        dict(package=name, version=meta["info"]["version"], url=wheel["url"], sha256=fingerprint),
        data,
        sources(data),
    )
