"""An identity copy is data. A binding only limits future, separately confirmed work."""

import json
import re
import unicodedata

from . import channels, team, work_records
from .learning import text
from .roles import ROLES, template_id
from .store import clean, fields, integer, require

OPS = ("agent_copy", "profile_create", "profile_import", "profile_undo", "binding")
SKILLS = {"nivri-" + r.code for r in ROLES.values()}
COPY_FIELDS = {"version", "name", "lens", "mission", "question", "test", "boundary", "skills"}
DEFAULT_BOUNDARY = "只处理本次明确提供的材料，不代替本人决定。"


def public_template(s, role):
    """Build from the public preset. Never filter a copy of the private record."""
    lens = template_id(team.member(s, role)["lens"])
    preset = ROLES[lens]
    return dict(
        version=1,
        name="示例 · " + preset.title,
        lens=lens,
        mission=preset.mission,
        question=preset.question,
        test=preset.test,
        boundary=DEFAULT_BOUNDARY,
        skills=["nivri-" + preset.code],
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
    lens = template_id(src.get("lens"))
    role = ROLES[lens]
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
        _check(value)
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


def route(s, person):
    last = s.last("binding", str(person["number"]))
    if not last:
        return dict(mode="off" if person.get("managed") else "legacy", id=0)
    if last["mode"] != "off":
        p = s.last("project", last["project"])
        if last["member_id"] != person["id"] or not p or p["id"] != last["project_id"]:
            return dict(mode="off", id=last["id"], outdated=True)
    return last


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
    require(set(d) == {"op", "template", "lens"}, "仅导入名称、职责并指定视角")
    raw = d["template"]
    require(type(raw) is str and len(raw) <= 6000, "请粘贴简短的公开 JSON")
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("请检查 JSON 格式") from exc
    require(
        type(data) is dict and set(data) == {"name", "instructions"},
        "只支持 name 和 instructions，请移除其他字段",
    )
    clean(data)
    result = _copy(
        s, dict(op="profile_create", name=data["name"], mission=data["instructions"], lens=d["lens"])
    )
    result["imported"] = True
    result["candidate"]["source_format"] = "name_instructions"
    return result


def preview(s, d, config):
    if d["op"] == "agent_copy":
        return _agent_copy(s, d)
    if d["op"] in ("profile_create", "profile_import"):
        return _copy(s, d)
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
    if mode != "off":
        keys.update(("key", "project_id"))
        fields(d, "key")
        p = s.last("project", d["key"])
        require(p and p["id"] == integer(d["project_id"], 1), "项目已更新")
        view.update(project=p["key"], project_id=p["id"], version=p["version"], title=p["title"])
    target = {}
    if mode == "model":
        from .compatible import Endpoint
        from .model_center import interactive, resolve, revision
        from .store import digest

        if "model_key" in d:
            keys.add("model_key")
            config = interactive(s, config, d["model_key"])
        require(config is not None, "工作台未配置本机模型")
        if not isinstance(config, Endpoint):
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
        return team.configure(s, view["candidate"], origin="import" if view["imported"] else "create")
    if op == "profile_undo":
        return s.put(
            "profile_undo", str(view["role"]), number=view["role"], member_id=view["member_id"]
        )
    data = {k: v for k, v in view.items() if k not in ("name", "title", "before", "role", "affected")}
    return s.put("binding", str(view["role"]), previous=view["before"]["id"], **data)


def scoped(s, person, p):
    binding = route(s, person)
    mode = binding["mode"]
    if mode == "legacy":
        return binding
    require(mode != "off", "该档案尚未绑定，请在智能体详情选择执行方式")
    require(binding["project_id"] == p["id"] and binding["project"] == p["key"], "执行方式仅限已选项目")
    return binding


def authorize(s, person, p, *, config=None, review=False):
    binding = scoped(s, person, p)
    mode = binding["mode"]
    if mode == "legacy":
        return {}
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
    return binding["mode"] != "off" and binding["id"] == job.get("binding_id", 0)


def exam_stamp(s, role):
    m = team.member(s, role)
    binding = route(s, m)
    return dict(member_id=m["id"], binding_id=binding["id"]) if binding["mode"] != "legacy" else {}


def same_exam(row, stamp):
    return all(row.get(k) == stamp.get(k) for k in ("member_id", "binding_id"))


def on_restore(s):
    from .model_center import catalog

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
