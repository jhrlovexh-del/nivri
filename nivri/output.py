"""A narrow owner-selected format, without guessing or repairing payloads."""

import json
from decimal import Decimal

from .store import require

INSTRUCTION = "只回复一个单行 JSON 对象。键和字符串请用英文双引号，不加代码围栏和说明。"


def contract(d, job):
    if "json_object" in d:
        require(d["json_object"] is True, "请重新选择答复格式")
        job["json_object"] = True


def _reject(_):
    raise ValueError("不是有效的 JSON 数字")


def _unique(pairs):
    require(len(dict(pairs)) == len(pairs), "对象中出现了重复字段")
    return dict(pairs)


def check(job, reply):
    if not job.get("json_object") or not reply or reply["result"] != "done":
        return None
    text = reply["text"]
    if "\n" in text or "\r" in text:
        return "答复有多行，需要一个单行 JSON 对象。"
    try:
        value = json.loads(text, object_pairs_hook=_unique, parse_constant=_reject, parse_float=Decimal)
    except json.JSONDecodeError as err:
        return f"第 {err.colno} 列无法解析。请检查双引号、逗号或额外说明。"
    except (ValueError, RecursionError, ArithmeticError):
        return "请检查重复字段、无效数字或嵌套深度。"
    return None if isinstance(value, dict) else "最外层应为 JSON 对象。"
