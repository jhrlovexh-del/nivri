"""Project-owned manifest evidence, an ordinary zero-call brief and an independent local recheck."""

import tempfile
from pathlib import Path

from . import manifest_fields, portable, service, team
from . import manifest_source as git
from .engine import Runtime
from .missions import Missions
from .store import database, digest, encode, require

CONTRACT = "manifest-comparison/1"
BAD = "清单来源、交付物或核对值有变化。未覆盖任何结果。"
GOAL = "请根据项目证据写一份交接简报"
PROJECT = "release-records"
BRIEF = "brief.txt"
DETAIL = "declarations.txt"
CATALOG = "manifests.json"
BACKUP = "handover.jsonl"
CARD = "receipt.json"


def capture(read, commit):
    files = []
    for path, (details, blob) in git.snapshot(read, commit).items():
        fields = manifest_fields.extract(path, blob)
        files.append(dict(details, fields=fields))
    return dict(commit=commit, files=files)


def changes(pair):
    def flatten(original):
        return {
            (file["path"], key): value
            for file in original["files"]
            for key, value in file["fields"].items()
        }

    left, right = map(flatten, pair)
    return [
        dict(file=file, field=field, before=left.get((file, field)), after=right.get((file, field)))
        for file, field in sorted(set(left) | set(right))
        if left.get((file, field)) != right.get((file, field))
    ]


def compare(folder, older, newer):
    read = git.repository(folder)
    first = git.commit(read, older)
    last = git.commit(read, newer)
    require(first != last, "请指定两个不同的 Git 提交。")
    pair = [capture(read, x) for x in (first, last)]
    return dict(format=CONTRACT, versions=pair, changes=changes(pair))


def group(fields, prefix):
    entries = {k[len(prefix) :]: v for k, v in sorted(fields.items()) if k.startswith(prefix)}
    if not entries:
        return "未声明直接运行依赖"
    items = [v if prefix.startswith("project.") else k + " " + v for k, v in entries.items()]
    short = "、".join(items)
    return short if len(short) <= 124 else f"{len(entries)} 项，声明校验值 {digest(entries)}"


def observed(version):
    """Keep the summary short and repeatable. The full declared values remain in the catalog."""
    rows = []
    for file in version["files"]:
        fields = file["fields"]
        path = file["path"]
        if path == "pyproject.toml":
            rows.append(
                "程序版本：" + fields["project.name"] + " " + fields.get("project.version", "未声明")
            )
            rows.append("Python要求：" + fields.get("project.requires-python", "未声明"))
            rows.append("Python运行依赖：" + group(fields, "project.dependencies/"))
        else:
            prefix = "界面" if path.startswith("ui/") else "Node项目"
            rows.append(
                prefix
                + "版本："
                + (fields.get("name", "") + " " + fields.get("version", "未声明")).strip()
            )
            rows.append(prefix + "环境：" + fields.get("engines.node", "未声明"))
            rows.append(prefix + "运行依赖：" + group(fields, "dependencies/"))
    text = "\n".join(rows)
    require(len(text) <= 1000 and max(map(len, rows)) <= 240, "声明摘要过长，未删减字段或交付。")
    return text


def origin(version):
    return dict(
        commit=version["commit"], files=[f["path"] for f in version["files"]], snapshot=digest(version)
    )


def details(bundle):
    records = ["两个提交的清单声明", "只比较静态声明。未安装、运行或验证兼容性。"]
    for label, version in zip(("原提交", "新提交"), bundle["versions"], strict=True):
        records.extend(["", label + "　" + version["commit"]])
        records.extend(
            f"{file['path']}　Git 对象 {file['blob']}　{file['size']} 字节" for file in version["files"]
        )
    records.extend(["", f"逐字段变化　{len(bundle['changes'])} 项"])
    for item in bundle["changes"]:
        records.append(
            f"{item['file']} · {item['field']}　{item['before'] or '未声明'} → {item['after'] or '未声明'}"
        )
    records.extend(
        [
            "",
            "范围仅含包名、版本、Python 或 Node 运行环境和直接运行依赖。",
            "不包括开发组、可选项、锁文件、传递依赖、脚本或注册表。表达式变化不等于实际版本变化。",
        ]
    )
    return "\n".join(records) + "\n"


def handover(path, bundle):
    with database(path) as s:
        team.setup(s, ["记录"])
        p = service.execute(
            s,
            dict(
                op="project",
                key=PROJECT,
                title="版本交接",
                role=1,
                goal="按指定的两个提交核对静态清单变化，标明未验证项。",
                version="v1",
            ),
        )
        for version in bundle["versions"]:
            s.put(
                "note",
                PROJECT,
                project_id=p["id"],
                version="v1",
                role=1,
                note_type="evidence",
                source="Git " + version["commit"],
                message=observed(version),
                release_origin=origin(version),
            )

    board = Missions(Runtime(None))
    try:
        ref = dict(key=PROJECT, expected=p["id"])

        def send(op, **kw):
            return board.command(path, dict(op="mission_" + op, **ref, **kw))

        options = dict(goal=GOAL, limit=5, source_ref=None, stamp=send("status")["stamp"])
        plan = send("route", **options)
        require(plan["kind"] == "brief" and plan["limit"] == 0 and plan["ready"], BAD)
        ticket = send("start", delivery="auto", proof=plan["proof"], **options)
        current = send("status", **ticket)["current"]
        require(current["status"] == "delivered" and current["limit"] == current["calls"] == 0, BAD)
        return current
    finally:
        board.close()


def write(folder, name, text):
    with (folder / name).open("xb") as stream:
        stream.write(text.encode("utf8"))


def card(bundle, run, brief, backup):
    record = dict(
        format=CONTRACT,
        commits=[v["commit"] for v in bundle["versions"]],
        source=digest(bundle),
        changes=len(bundle["changes"]),
        run=run,
        delivered=digest(brief),
        report=digest(details(bundle)),
        transfer=backup,
    )
    return dict(record, proof=digest(record))


def build(repository, older, newer, target):
    target = git.local_path(target).absolute()
    require(
        target.parent.is_dir() and not target.exists() and not target.is_symlink(),
        "请选择已有目录下尚不存在的新目录，禁止覆盖。",
    )
    bundle = compare(repository, older, newer)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "draft"
        folder.mkdir()
        path = folder / "personal.sqlite3"
        run = handover(path, bundle)
        text = run["artifact"]["text"]
        receipt = portable.export_checked(path, folder / BACKUP)["deliveries"]
        require(receipt["states"] == {"delivered": 1} and receipt["files"] == 1, BAD)
        meta = card(bundle, run["id"], text, receipt["proof"])
        for name, value in (
            (BRIEF, text),
            (DETAIL, details(bundle)),
            (CATALOG, encode(bundle)),
            (CARD, encode(meta)),
        ):
            write(folder, name, value)
        verify(repository, folder, meta["proof"])
        require(not target.exists() and not target.is_symlink(), BAD)
        folder.rename(target)
    return meta


def verify(repository, folder, expected):
    import json

    folder = git.local_path(folder)
    require(
        folder.is_dir() and not folder.is_symlink() and type(expected) is str and len(expected) == 64,
        BAD,
    )

    def read(name, cap):
        p = folder / name
        require(p.is_file() and not p.is_symlink() and p.stat().st_size <= cap, BAD)
        with p.open("rb") as stream:
            value = stream.read(cap + 1)
        require(len(value) <= cap, BAD)
        return value.decode("utf8")

    try:
        raw = read(CARD, 8192)
        saved = json.loads(raw)
        require(saved.pop("proof") == expected == digest(saved), BAD)
        bundle = compare(repository, *saved["commits"])
        require(
            read(CATALOG, 4_000_000) == encode(bundle) and read(DETAIL, 4_000_000) == details(bundle),
            BAD,
        )
        brief = read(BRIEF, 100000)
        require(encode(card(bundle, saved["run"], brief, saved["transfer"])) == raw, BAD)
        transfer = folder / BACKUP
        require(
            transfer.is_file() and not transfer.is_symlink() and transfer.stat().st_size < 1000000, BAD
        )
        restored = portable.inspect(transfer, saved["transfer"])
        report = restored["deliveries"]
        require(
            report["states"] == {"delivered": 1} and report["missions"][0]["id"] == saved["run"], BAD
        )
        # Users may have added other work after delivery. Recheck this original run in place.
        path = folder / "personal.sqlite3"
        require(not path.is_symlink() and path.is_file(), BAD)
        with portable.snapshot(path) as s:
            from .brief_flow import verified

            run = s.by_id("mission", saved["run"])
            end = s.last("mission_end", str(saved["run"]))
            require(run["key"] == PROJECT and run["goal"] == GOAL and run["limit"] == 0, BAD)
            require(end and end["id"] > run["id"], BAD)
            # Match the entire original project prefix, including metadata outside the brief.
            chain = "nivri/1"
            for row in s.conn.execute("select * from entries where id<=? order by id", (end["id"],)):
                chain = digest([chain, row])
            require(chain == restored["verified"], BAD)
            body = verified(s, run, end)
            require(
                body["text"] == brief and body["origins"] == list(map(origin, bundle["versions"])), BAD
            )
            for i, version in zip(body["sources"], bundle["versions"], strict=True):
                require(s.by_id("note", i)["message"] == observed(version), BAD)
        return dict(verified=True, proof=expected, commits=saved["commits"], changes=saved["changes"])
    except (TypeError, ValueError, IndexError, KeyError, AttributeError, RecursionError):
        raise ValueError(BAD) from None
