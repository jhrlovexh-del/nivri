"""An identity copy is data. A binding only limits future, separately confirmed work."""

import json
import re
import unicodedata

from . import channels, team, work_records
from .learning import text
from .roles import ROLES, role_for, template_id
from .store import clean, fields, integer, require

OPS = ("agent_copy", "profile_create", "profile_import", "profile_undo", "binding")
SKILLS = {"nivri-" + r.code for r in ROLES.values()}
COPY_FIELDS = {"version", "name", "lens", "mission", "question", "test", "boundary", "skills"}
DEFAULT_BOUNDARY = "只处理本次明确提供的材料，不代替本人决定。"


def public_template(s, role):
    """Build from the public preset. Never filter a copy of the private record."""
    lens = template_id(team.member(s, role)["lens"])
    preset = role_for(lens)
    return dict(
        version=1,
        name="示例 · " + preset.title,
        lens=lens,
        mission=preset.mission,
        question=preset.question,
        test=preset.test,
        boundary=DEFAULT_BOUNDARY,
        skills=["nivri-" + preset.code] if lens else [],
    )


def _unique(pairs):
    require(len(dict(pairs)) == len(pairs), "模板有重复字段")
    return dict(pairs)


def _template(raw):
    require(type(raw) is str and len(raw) <= 6000, "模板须为不超过 6000 字的 JSON 文本")
    try:
        obj = json.loads(raw, object_pairs_hook=_unique)
    except (RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("请检查模板 JSON 格式") from exc
    require(
        type(obj) is dict and set(obj) == COPY_FIELDS,
        "仅接受完整的通用档案，不接受路径、脚本、凭据或授权",
    )
    require(type(obj["version"]) is int and obj["version"] == 1, "不支持该模板版本")
    refs = obj["skills"]
    require(
        type(refs) is list
        and all(type(x) is str and x in SKILLS for x in refs)
        and len(set(refs)) == len(refs),
        "只允许不重复的内置技能名称",
    )
    clean(obj)
    return obj


def _check(value):
    value = unicodedata.normalize("NFKC", value)
    require(
        all(c.isprintable() for c in value)
        and not re.search(
            r"(?i)[/\\<>$\x60]|\.{2}|(?:api[_ -]?key|authorization|password|secret|token|密钥|密码|令牌)\s*[:=]|"
            r"(?:powershell|cmd\.exe|javascript:|data:)|[A-Za-z0-9_+=-]{32,}",
            value,
        ),
        "请移除路径、脚本、控制字符或敏感内容",
    )


def _copy(s, d):
    imported = d["op"] == "profile_import"
    if imported:
        require(
            set(d) == {"op", "template", "include_skills"} and type(d["include_skills"]) is bool,
            "请核对导入范围",
        )
        src = _template(d["template"])
    else:
        require(
            set(d) <= {"op", "name", "lens", "mission", "question", "test", "boundary"},
            "需单独选择执行方式",
        )
        src = d
    lens = template_id(src.get("lens", 0))
    role = role_for(lens)
    values = text(
        {
            "mission": role.mission,
            "question": role.question,
            "test": role.test,
            "boundary": DEFAULT_BOUNDARY,
            **src,
        },
        "name mission question test boundary",
    )
    require(len(values["name"]) <= 36, "名称太长")
    for key, value in values.items():
        if imported or key != "mission":
            _check(value)
        else:
            require(all(c.isprintable() or c == "\n" for c in value), "请移除不可见字符")
            clean(value)
        if imported:
            require(src[key] == value, "导入字段首尾不能含空白")
    refs = src.get("skills", [])
    actual = refs if imported and d["include_skills"] else []
    existing = next(
        (m for m in team.members(s).values() if m["name"].casefold() == values["name"].casefold()), None
    )
    candidate = dict(values, lens=lens, skills=actual)
    return dict(
        candidate=candidate,
        references=refs,
        number=team.next_number(s),
        conflict=existing and existing["number"],
        differences=[k for k in candidate if existing and existing.get(k) != candidate[k]],
        previous=existing and existing["id"],
        imported=imported,
    )


def same_scope(s, p, revision):
    # Only consecutive normal transitions in the original authorization scope.
    # A reset, a scope change and a later change back never revive an old grant.
    while p and p["id"] != revision:
        if not p.get("previous") or p["previous"] >= p["id"]:
            return False
        old = s.by_id("project", p["previous"])
        if (
            not old
            or old["stage"] + 1 != p["stage"]
            or any(
                old.get(k) != p.get(k)
                for k in ("key", "version", "owner", "goal", "mode", "contributors", "scope_revision")
            )
        ):
            return False
        p = old
    return bool(p)


def _latest(s, kind, key, before):
    """The last event in the same append-only stream, strictly before dispatch."""
    if before is None:
        return s.last(kind, key)
    number = s.conn.execute(
        "select max(id) from entries where kind=? and ref=? and id<?", (kind, key, before)
    ).fetchone()[0]
    return s.by_id(kind, number) if number else None


def route(s, person, *, before=None):
    role = str(person["number"])
    last = _latest(s, "binding", role, before)
    if not last:
        return dict(mode="off" if person.get("managed") else "legacy", id=0)
    if last["mode"] != "off":
        p = _latest(s, "project", last["project"], before)
        if before is not None:
            require(
                _latest(s, "member", role, before) == person
                and not _latest(s, "profile_undo", role, before),
                "成员版本已变化",
            )
        if last["member_id"] != person["id"] or not same_scope(s, p, last["project_id"]):
            return dict(mode="off", id=last["id"], outdated=True)
        return dict(last, scope_revision=last["project_id"], project_id=p["id"])
    return last


def bound_revision(s, binding, *, before=None):
    """Check registration at binding and activation at dispatch independently."""
    from .store import digest

    target = binding["target"]
    app = "provider" in target
    key = ("app-" if app else "") + digest(target)
    kind = "app_target" if app else "local_target"
    stale = "模型或绑定版本已变化，请重新核对"

    def revision(cutoff):
        row = _latest(s, kind, key, cutoff)
        if not row:
            require(not app, stale)  # A configured local default can have no catalog entry.
            return 0
        require(row.get("paused") is False and row.get("target") == target, stale)
        return row["id"]

    require(binding.get("model_revision") == revision(binding["id"]), stale)
    return revision(before)


def _unused(s, person):
    n = person["number"]
    if not person.get("origin") or len(list(s.get("member", str(n)))) != 1:
        return False
    if any(
        m["profile"] == person["id"] for task in s.get("work_order") for m in task.get("members", [])
    ):
        return False
    for (raw,) in s.conn.execute(
        "select payload from entries where id>? and kind!='binding'", (person["id"],)
    ):
        row = json.loads(raw)
        if any(row.get(k) == n for k in ("role", "owner", "reviewer", "author")) or any(
            n in row.get(k, []) for k in ("panel", "contributors")
        ):
            return False
    return True


def _affected(s, person):
    """Only versioned task IDs and states enter the replacement preview."""
    from .engine import runs
    from .handoff import rows

    items = rows(s)
    latest = {row["note"]: row["id"] for row in items}
    direct = {row["id"] for row in items if row["member_id"] == person["id"]}
    outstanding = [
        dict(id=row["id"], status=row["status"])
        for row in items
        if latest[row["note"]] == row["id"]
        and (row["id"] in direct or row["parent"] in direct)
        and row["status"] in ("ready", "claimed", "submitted", "pass", "unknown")
    ]
    return (
        outstanding
        + work_records.affected(s, profile=person["id"])
        + [
            dict(id=row["id"], status="running")
            for row in runs(s)
            if row["member_id"] == person["id"] and row["status"] == "running"
        ]
    )


def _agent_copy(s, d):
    require(set(d) - {"lens", "soul"} == {"op", "template"}, "仅导入名称和职责")
    raw = d["template"]
    require(type(raw) is str and len(raw) <= 6000, "请粘贴简短的公开 JSON")
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("请检查 JSON 格式") from exc
    orca = "soul" in d
    if orca:
        # Read only the display name. Never resolve project references or import launch settings.
        require(
            type(data) is dict
            and {"id", "name", "agent"} <= data.keys()
            and all(isinstance(data[k], str) and data[k].strip() for k in ("id", "name", "agent")),
            "请提供 Orca bot.json 的 id、name、agent",
        )
        data = dict(name=data["name"], instructions=d["soul"])
    require(
        type(data) is dict and set(data) == {"name", "instructions"},
        "只支持 name 和 instructions，请移除其他字段",
    )
    clean(data)
    require(isinstance(data["instructions"], str), "职责须为文字")
    if orca:
        for line in data["instructions"].split("\n"):
            _check(line)
    else:
        _check(data["instructions"])
    result = _copy(
        s,
        dict(
            op="profile_create", name=data["name"], mission=data["instructions"], lens=d.get("lens", 0)
        ),
    )
    result["imported"] = True
    result["candidate"]["source_format"] = "orca_home" if orca else "name_instructions"
    return result


def _selection(s, view, choice, config, directory, number):
    from .model_center import revision, selected

    require(type(choice) is dict, "请核对模型和范围")
    if set(choice) == {"model_key", "new_chat"} and choice["new_chat"] is True:
        key = "chat-" + str(number)
        suffix = 0
        while s.last("project", key):
            suffix += 1
            key = f"chat-{number}-{suffix}"
        view.update(project=key, new_chat=True, title="新对话", version="v1")
    else:
        require(set(choice) == {"model_key", "key", "project_id"}, "请选择一个项目或新对话")
        fields(choice, "key")
        p = s.last("project", choice["key"])
        require(p and p["id"] == integer(choice["project_id"], 1), "项目已更新")
        view.update(project=p["key"], project_id=p["id"], title=p["title"], version=p["version"])
    model, fresh = selected(s, config, choice["model_key"], directory)
    view.update(mode="model", target=model.info(), model_revision=revision(s, model))
    if fresh:
        view["register"] = choice["model_key"]


def preview(s, d, config, directory=None):
    if d["op"] in ("agent_copy", "profile_create", "profile_import"):
        identity = {k: v for k, v in d.items() if k != "use_model"}
        view = _agent_copy(s, identity) if d["op"] == "agent_copy" else _copy(s, identity)
        if "use_model" in d:
            _selection(s, view, d["use_model"], config, directory, view["number"])
        return view
    m = team.member(s, d["role"])
    require(m["id"] == integer(d["expected"], 1), "成员档案已变化")
    before = route(s, m)
    view = dict(name=m["name"], role=m["number"], member_id=m["id"], before=before)
    keys = {"op", "role", "expected"}
    if d["op"] == "profile_undo":
        require(
            set(d) == keys and before["mode"] == "off" and _unused(s, m),
            "仅能撤销未被引用、无绑定的新档案",
        )
        return view
    mode = d["mode"]
    require(mode in ("off", "model", "adapter", "orca", *channels.MODES), "请选择执行方式")
    keys.add("mode")
    if mode == "model" and "model_key" in d:
        _selection(
            s, view, {k: v for k, v in d.items() if k not in keys}, config, directory, m["number"]
        )
        require(
            view["target"] != before.get("target")
            or view.get("project_id") != before.get("project_id"),
            "执行方式未变",
        )
        view["affected"] = _affected(s, m)
        return view
    if mode != "off":
        keys.update(("key", "project_id"))
        fields(d, "key")
        p = s.last("project", d["key"])
        require(p and p["id"] == integer(d["project_id"], 1), "项目已更新")
        view.update(project=p["key"], project_id=p["id"], version=p["version"], title=p["title"])
    target = {}
    if mode == "model":
        from .model_center import resolve, revision
        from .store import digest

        require(config is not None, "工作台未配置本机模型")
        config = resolve(s, config, digest(config.info()))
        view["model_revision"] = revision(s, config)
        target = config.info()
    elif mode in channels.MODES:
        keys.add("recipient")
        fields(d, "recipient")
        target = channels.target(mode, d["recipient"])
        channels.check_known_chat(s, mode, d["recipient"])
    elif mode == "orca":
        keys.add("recipient")
        fields(d, "recipient")
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", d["recipient"]), "请核对 Bot 编号")
        target = dict(recipient=d["recipient"])
    require(set(d) == keys, "请核对此次绑定范围")
    require(
        mode != before["mode"]
        or target != before.get("target", {})
        or view.get("project_id") != before.get("project_id"),
        "执行方式未变",
    )
    # A replacement must reflect claims that arrived during preview. Stopping
    # the same binding remains possible even when the job has just been claimed.
    if mode != "off":
        view["affected"] = _affected(s, m)
    return dict(view, mode=mode, target=target)


def apply(s, op, view):
    if op in ("agent_copy", "profile_create", "profile_import"):
        require(not view["conflict"], "名称冲突，请改名创建副本")
        person = team.configure(s, view["candidate"], origin="import" if view["imported"] else "create")
        if "target" in view:
            binding = {
                k: v
                for k, v in view.items()
                if k
                in (
                    "mode",
                    "target",
                    "project",
                    "project_id",
                    "version",
                    "model_revision",
                    "register",
                    "new_chat",
                )
            }
            apply(
                s,
                "binding",
                dict(**binding, role=person["role"], member_id=person["id"], before={"id": 0}),
            )
            person["project"] = view["project"]
        return person
    if op == "profile_undo":
        return s.put(
            "profile_undo", str(view["role"]), number=view["role"], member_id=view["member_id"]
        )
    data = {k: v for k, v in view.items() if k not in ("name", "title", "before", "role", "affected")}
    if "register" in data:
        from .model_center import save

        data["model_revision"] = save(s, dict(model_key=data.pop("register"), target=data["target"]))[
            "id"
        ]
    if data.pop("new_chat", False):
        from .workflow import project

        name = team.member(s, view["role"])["name"]
        chat = project(
            s,
            view["role"],
            data["project"],
            "project",
            dict(title="与" + name + "对话", version="v1", goal="从当前问题开始，逐次核对回答。"),
        )
        data["project_id"] = chat["id"]
    return s.put("binding", str(view["role"]), previous=view["before"]["id"], **data)


def scoped(s, person, p, *, before=None):
    binding = route(s, person, before=before)
    mode = binding["mode"]
    if mode == "legacy":
        return binding
    require(mode != "off", "该档案尚未绑定，请在智能体详情选择执行方式")
    require(binding["project_id"] == p["id"] and binding["project"] == p["key"], "执行方式仅限已选项目")
    return binding


def review_route(s, binding):
    if binding["mode"] != "model":
        return False
    from .model_center import kind
    from .store import digest

    target = binding["target"]
    key = ("app-" if "provider" in target else "") + digest(target)
    row = s.last(kind(key), key)
    return (not row and binding.get("model_revision") == 0) or bool(
        row and not row.get("paused") and row["id"] == binding.get("model_revision")
    )


def authorize(s, person, p, *, config=None, review=False, local_review=False):
    binding = scoped(s, person, p)
    mode = binding["mode"]
    if mode == "legacy":
        return {}
    if review and mode == "model":
        require(
            local_review is True and review_route(s, binding), "请单独授权本次本机领取，或核对连接状态"
        )
        return dict(binding_id=binding["id"], mode="adapter", local_review=True)
    if config is not None:
        require(
            mode == "model" and binding["target"] == config.info(),
            "本机模型或配置与绑定不一致，请重新核对",
        )
    else:
        require(mode in ("adapter", "orca", *channels.MODES), "本机模型请使用「问成员」")
        require(not review or mode == "adapter", "外部转交暂不支持独立复核，请选其他成员")
    return dict(
        binding_id=binding["id"],
        mode=mode,
        **({"recipient": binding["target"]["recipient"]} if mode in ("orca", *channels.MODES) else {}),
    )


def current(s, job):
    person = team.member(s, job["role"])
    binding = route(s, person)
    return (
        binding["mode"] != "off"
        and binding["id"] == job.get("binding_id", 0)
        and (not job.get("local_review") or review_route(s, binding))
    )


def history_compatible(s, job):
    """Compare completed receipts only. Never use this path to claim or deliver."""
    person = team.member(s, job["role"])
    if person["id"] != job["member_id"]:
        return False
    p = s.last("project", job["project"])
    if not same_scope(s, p, job["project_id"]):
        return False
    route_now = route(s, person)
    if not job.get("binding_id"):
        return route_now["mode"] == "legacy"
    if route_now["mode"] not in ("adapter", "orca"):
        return False
    cursor = route_now
    while cursor:
        if any(
            cursor.get(k) != route_now.get(k)
            for k in ("member_id", "mode", "target", "model_revision", "key")
        ):
            return False
        if cursor["id"] == job["binding_id"]:
            original = s.by_id("binding", cursor["id"])
            return (
                original["project"] == job["project"]
                and original["id"] < job["id"]
                and same_scope(s, s.by_id("project", job["project_id"]), original["project_id"])
            )
        if not 0 < cursor.get("previous", 0) < cursor["id"]:
            return False
        cursor = s.by_id("binding", cursor["previous"])
    return False


def exam_stamp(s, role):
    m = team.member(s, role)
    binding = route(s, m)
    if binding["mode"] == "legacy":
        return {}
    stamp = dict(member_id=m["id"], binding_id=binding["id"])
    if binding["mode"] == "model":
        from .store import digest

        target = binding["target"]
        app = "provider" in target
        revision = s.last(
            "app_target" if app else "local_target", ("app-" if app else "") + digest(target)
        )
        if revision:
            stamp["connection_revision"] = revision["id"]
    return stamp


def same_exam(row, stamp):
    return all(row.get(k) == stamp.get(k) for k in ("member_id", "binding_id", "connection_revision"))


def on_restore(s):
    from .connections import connected
    from .model_center import catalog

    for key, model in connected(s).items():
        s.put("app_target", key, target=model.info(), paused=True, reason="restore")
    # A port can refer to a different service on the destination machine.
    for key, model in catalog(s, None).items():
        s.put("local_target", key, target=model.info(), paused=True, reason="restore")
    latest = {v["key"]: v for v in s.get("binding")}
    for key, v in latest.items():
        if v["mode"] != "off":
            s.put(
                "binding",
                key,
                member_id=v["member_id"],
                mode="off",
                target={},
                previous=v["id"],
                reason="restore",
            )
