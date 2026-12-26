"""Read only officially exposed quota fields. Never persist raw provider output."""

import json
import threading
from math import isfinite

from . import connections
from .provider import ProviderError
from .store import require


def _percent(n):
    require(type(n) in (int, float) and isfinite(n) and 0 <= n <= 100, "无法读取用量")
    return round(n, 1)


def summary(provider, data):
    if provider == "antigravity":
        command = data["command"]
        require(
            command["name"] == "usage" and data["status"] == "SUCCESS" and data["num_turns"] == 0,
            "未能读取模型用量",
        )
        entries = []
        labels = {"gemini-weekly": "Gemini 本周", "gemini-5h": "Gemini 五小时"}
        for g in command["data"]["groups"]:
            for b in g["buckets"]:
                if b["id"] in labels:
                    n = b["remaining_fraction"]
                    require(type(n) in (float, int) and 0 <= n <= 1, "无法核对剩余额度")
                    entries.append(f"{labels[b['id']]}剩余 {_percent(n * 100)}%")
        require(entries, "未能确认 Gemini 用量")
        return "，".join(entries) + "。客户端未确认超额点数设置，仅手动转交。"
    require(
        provider == "grok" and data["status"] == "ok" and not data.get("partialFailure"), "无法核对订阅"
    )
    mode = (data.get("payAsYouGo") or {}).get("mode")
    desc = {"unlimited": "按量付费未设上限", "disabled": "按量付费已关闭", "off": "按量付费已关闭"}.get(
        mode, "按量付费状态或上限未确认"
    )
    return f"Grok 当前周期已用 {_percent(data['usedPercent'])}%。{desc}，仅手动转交。"


def inspect(cmd):
    require(
        set(cmd) == {"op", "provider"}
        and cmd["provider"] in ("codex", "antigravity", "grok", "cursor"),
        "请选择订阅来源",
    )
    provider = cmd["provider"]
    client = connections.APPS[provider]()
    timer = threading.Timer(35, client.stop)
    timer.daemon = True
    timer.start()
    try:
        with client.session():
            if provider == "codex":
                _, names = client.catalog()
                used = client.allowance()
                note = (
                    "ChatGPT 用量窗口已用 "
                    + "、".join(f"{p}%" for p in used)
                    + "。每次发送前重新核对。"
                )
            elif provider == "cursor":
                _, names = client.catalog()
                note = "已核对 Cursor 登录，无法确认额外费用，仅手动转交。"
            else:
                account, names = client.catalog()
                require(
                    names and (provider != "grok" or account in ("grok.com", "cursor.com", "x.ai")),
                    "请核对应用登录",
                )
                payload = json.loads(client.invoke(["usage", "--json"]))
                note = summary(provider, payload)
                if provider == "grok" and account == "cursor.com":
                    note = "Grok Build 当前使用 Cursor 登录。" + note
            return dict(note=note, count=len(names))
    except (ProviderError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as e:
        if provider == "codex" and str(e) in connections.ERRORS:
            raise ValueError(connections.ERRORS[str(e)]) from None
        raise ValueError("无法核实订阅用量。请核对官方客户端的登录与版本，本次没有发送问题。") from None
    finally:
        timer.cancel()
