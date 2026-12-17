"""A narrow owner-selected format, without guessing or repairing payloads."""

import json
import re
from decimal import Decimal

from .store import require

INSTRUCTION = "只回复一个单行 JSON 对象。键和字符串请用英文双引号，不加代码围栏和说明。"
DELIVERY = (
    "先构造对象，用标准 JSON 序列化器生成紧凑单行，解析回读检查键名和值类型。"
    "如用 Orca 回信，只对本次消息回复一次。用 orca orchestration reply --id 本次消息编号 --body-file - --json，"
    "通过标准输入写入 UTF-8 原文，不带换行或 BOM。不要把 JSON 拼进 --body 命令行参数。"
)
TYPES = {"bool": bool, "int": int, "text": str}


def _schema(spec):
    require(
        isinstance(spec, str) and len(spec) <= 480 and "\n" not in spec and "\r" not in spec,
        "请用一行列出需要的字段",
    )
    result = {}
    for pair in spec.split(","):
        part = re.fullmatch(r"([a-zA-Z][a-zA-Z0-9_]{0,31})\s*:\s*(int|bool|text)(\??)", pair.strip())
        require(
            part and part[1] not in result and len(result) < 12,
            "最多 12 个不重复的字段，例如 total:int, ok:bool, why:text",
        )
        result[part[1]] = part[2] + part[3]
    return result


def instruction(job):
    # Rebuilding a pre-upgrade claim must reproduce the exact approved bytes.
    if not job.get("json_version"):
        return INSTRUCTION
    spec = job.get("json_fields")
    detail = (
        f"\n只含以下全部字段（int 整数，bool 布尔值，text 非空字符串，? 也可为 null）\n{spec}"
        if spec
        else ""
    )
    return INSTRUCTION + detail + "\n" + DELIVERY


def contract(d, job):
    require("json_fields" not in d or d.get("json_object") is True, "请先选择单行 JSON 对象")
    if "json_object" in d:
        require(d["json_object"] is True, "请重新选择答复格式")
        job.update(json_object=True, json_version=2)
        if "json_fields" in d:
            schema = _schema(d["json_fields"])
            job["json_fields"] = ", ".join(f"{name}:{kind}" for name, kind in schema.items())


def _reject(_):
    raise ValueError("不是有效的 JSON 数字")


def _unique(pairs):
    require(len(dict(pairs)) == len(pairs), "对象中出现了重复字段")
    return dict(pairs)


def _parse(text):
    require("\n" not in text and "\r" not in text, "答复有换行，需要一个单行 JSON 对象。")
    try:
        value = json.loads(text, object_pairs_hook=_unique, parse_constant=_reject, parse_float=Decimal)
    except json.JSONDecodeError as err:
        raise ValueError(f"第 {err.colno} 列无法解析。请检查双引号、逗号或额外说明。") from err
    except (ValueError, RecursionError, ArithmeticError) as err:
        raise ValueError("请检查重复字段、无效数字或嵌套深度。") from err
    require(isinstance(value, dict), "最外层应为 JSON 对象。")
    return value


def _mismatch(value, schema):
    for key, kind in schema.items():
        if key not in value:
            return f"缺少字段 {key}。"
        v = value[key]
        if v is None and kind.endswith("?"):
            continue
        if type(v) is not TYPES[kind.rstrip("?")] or (isinstance(v, str) and not v.strip()):
            return f"字段 {key} 不符合 {kind} 的要求。"
    if value.keys() != schema.keys():
        return "多出了约定之外的字段。"
    return None


def inspect_reply(job, reply):
    if not job.get("json_object") or not reply or reply["result"] != "done":
        return None
    try:
        value = _parse(reply["text"])
    except ValueError as err:
        return dict(syntax=False, fields=None, error=str(err))
    if "json_fields" not in job:
        return dict(syntax=True, fields=None, error=None)
    error = _mismatch(value, _schema(job["json_fields"]))
    return dict(syntax=True, fields=not error, error=error)


def check(job, reply):
    result = inspect_reply(job, reply)
    return result and result["error"]
