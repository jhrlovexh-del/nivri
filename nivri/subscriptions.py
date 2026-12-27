"""Read only officially exposed quota fields. Never persist raw provider output."""

import re
import threading
from math import isfinite

from . import connections
from .native_apps import Claude, status_json
from .provider import ProviderError
from .store import require


def _percent(n):
    require(type(n) in (int, float) and isfinite(n) and 0 <= n <= 100, "无法读取用量")
    return round(n, 1)


def summary(provider, data):
    if provider == "antigravity":
        command = data["command"]
        require(
            command["name"] == "usage"
            and data["status"] == "SUCCESS"
            and type(data["num_turns"]) is int
            and data["num_turns"] == 0,
            "未能读取模型用量",
        )
        entries = []
        seen = set()
        labels = {"gemini-weekly": "Gemini 本周", "gemini-5h": "Gemini 五小时"}
        for g in command["data"]["groups"]:
            for b in g["buckets"]:
                if b["id"] in labels:
                    require(b["id"] not in seen, "重复的用量窗口")
                    seen.add(b["id"])
                    n = b["remaining_fraction"]
                    require(type(n) in (float, int) and 0 <= n <= 1, "无法核对剩余额度")
                    entries.append(f"{labels[b['id']]}剩余 {_percent(n * 100)}%")
        require(entries, "未能确认 Gemini 用量")
        return "，".join(entries) + "。客户端未确认超额点数设置，仅手动转交。"
    require(
        provider == "grok" and data["status"] == "ok" and not data.get("partialFailure"), "无法核对订阅"
    )
    billing = data.get("payAsYouGo")
    require(billing is None or type(billing) is dict, "无法核实付费设置")
    mode = (billing or {}).get("mode")
    require(mode is None or type(mode) is str, "无法核实付费设置")
    desc = {"unlimited": "按量付费未设上限", "disabled": "按量付费已关闭", "off": "按量付费已关闭"}.get(
        mode, "按量付费状态或上限未确认"
    )
    return f"Grok 当前周期已用 {_percent(data['usedPercent'])}%。{desc}，仅手动转交。"


def _selected(cmd, account, names):
    """Check the local directory identity before consulting any usage window."""
    if "model_key" not in cmd:
        return
    for name in names:
        try:
            model = connections.AppModel(cmd["provider"], name, account)
        except ValueError:
            continue
        if model.key == cmd["model_key"]:
            return
    raise ProviderError("app_selection_changed")


def inspect(cmd):
    require(
        set(cmd) in ({"op", "provider"}, {"op", "provider", "model_key"})
        and (
            "model_key" not in cmd
            or (
                isinstance(cmd["model_key"], str)
                and re.fullmatch(r"app-[0-9a-f]{64}", cmd["model_key"])
            )
        )
        and cmd["op"] == "subscription_status"
        and cmd["provider"] in ("codex", "antigravity", "grok", "cursor", "claude"),
        "请选择订阅来源",
    )
    provider = cmd["provider"]
    client = connections.APPS[provider]()
    timer = threading.Timer(35, client.stop)
    timer.daemon = True
    timer.start()
    try:
        with client.session():
            if provider == "claude":
                _selected(cmd, "manual", [Claude.slot])
                return dict(
                    count=None,
                    login=client.personal_plan(),
                    quota="余量与超额设置未核实",
                    mode="manual",
                    note="未读取模型目录。请在 Claude Code 选择模型，回填时保留原始回应。",
                )
            account, names = client.catalog()
            _selected(cmd, account, names)
            if provider == "codex":
                used = client.allowance()
                require(names and used, "没有取得有效用量窗口")
                login = "ChatGPT 个人登录已核对"
                quota = "已核对用量窗口，每次发送前复查"
                note = (
                    "ChatGPT 用量窗口已用 "
                    + "、".join(f"{p}%" for p in used)
                    + "。每次发送前重新核对。"
                )
            elif provider == "cursor":
                login = "Cursor 登录已核对"
                quota = "额度与超额费用未核实"
                note = "已核对 Cursor 登录，无法确认额外费用，仅手动转交。"
            else:
                require(
                    names and (provider != "grok" or account in ("grok.com", "cursor.com", "x.ai")),
                    "请核对应用登录",
                )
                payload = status_json(client.invoke(["usage", "--json"]))
                note = summary(provider, payload)
                if provider == "antigravity":
                    login = "Google 客户端已响应，账号身份未核实"
                    quota = "有用量记录，额外点数设置未核实"
                else:
                    login = "Grok Build · " + account + " 登录"
                    quota = "有用量记录，实际可用额度未核实"
                if provider == "grok" and account == "cursor.com":
                    note = "Grok Build 当前使用 Cursor 登录。" + note
            require(bool(names), "没有可核对的模型")
            return dict(
                note=note,
                count=len(names),
                login=login,
                quota=quota,
                mode="scoped" if provider == "codex" else "manual",
            )
    except (ProviderError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as e:
        if provider == "codex" and str(e) in connections.ERRORS:
            raise ValueError(connections.ERRORS[str(e)]) from None
        if isinstance(e, ProviderError) and str(e) == "app_selection_changed":
            raise ValueError("无法匹配所选账号或模型，请重新读取目录。未发送任务。") from None
        if provider == "claude":
            raise ValueError("没有核实 Claude Code 默认个人方案登录。未发送任务。") from None
        raise ValueError("无法核实订阅用量。请核对官方客户端的登录与版本，本次没有发送问题。") from None
    finally:
        timer.cancel()
