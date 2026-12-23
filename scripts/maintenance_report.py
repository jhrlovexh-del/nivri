"""Render a local Markdown brief of verified study outputs. Never include raw member messages."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

from nivri import maintenance_review, workshop
from nivri.store import require

LABELS = dict(ordinary="顺序团队", scheduled="并行团队", tools="纯工具", transfer="有经验组")


def runtime(root, index, outcome, *, audit=None):
    folder = root / (audit or f"check-{index}")
    if not (folder / "restore.json").exists():
        return "没有完整运行时复验。"
    protocol = workshop.load(folder / "protocol.json")
    require(protocol["modified"] == outcome["sha256"], "runtime evidence belongs to another wheel")

    def status(row):
        if not row:
            return "未测"
        return "通过" if row["status"] == 0 else "失败"

    lines = ["| 独立安装 | 普通导入 | 严格导入 | 发现的上游测试 |", "|---|---|---|---|"]
    probes = []
    for key, title in (("before", "原包"), ("after", "修订包"), ("restore", "重新安装原包")):
        data = workshop.load(folder / (key + ".json")).get("actual", {})
        probe = data.get("probes")
        if probe and probe["status"] == 0:
            probes.append(json.loads(probe["output"].splitlines()[-1]))
        tests = data.get("tests")
        count = re.search(r"\b(\d+) passed\b", tests["output"]) if tests else None
        label = status(tests) + (f" {count.group(1)} 项" if count else "")
        lines.append(
            f"| [{title}]({folder.name}/{key}.json) | {status(data.get('normal'))} | {status(data.get('strict'))} | {label} |"
        )
    if len(probes) == 3 and probes[0] == probes[1] == probes[2] and probes[0]["normal"] > 0:
        p = probes[0]
        lines.extend(
            [
                "",
                f"三个环境的抽样摘要一致。{p['functions']} 个函数产生 {p['observations']} 个可记录观察，其中 {p['normal']} 个正常返回。其余记录异常类型，不能据此证明全部输入正确。",
            ]
        )
    return "\n".join(lines)


def render(root):
    records = maintenance_review.summarize(root)
    elapsed = workshop.load(root / "completion.json")["seconds"]
    queue = workshop.load(root / "scan" / "queue.json")
    lines = [
        "# 公开发行包维护记录",
        "",
        f"本批从候选采集到各组完成用时 {elapsed:.1f} 秒。{len(queue)} 项入队，按事先预算处理 {len(records)} 项。",
        "",
        "目标是修复严格编译失败。模型、工具和复验各自留有记录。候选包只供隔离验证，未发布。",
        "",
        "[查看预算](plan.json) · [来源及排除理由](pool/pool.json) · [查看队列](scan/queue.json)",
        "",
    ]
    for i, record in enumerate(records):
        entry = queue[i]
        row = entry["release"]
        require(re.fullmatch(r"[\w.-]+", row["project"]), "unsafe name")
        lines.extend([f"## {row['project']} {row['version']}", ""])
        if "blocked" in record:
            lines.extend([f"[范围检查未通过](study/{i}/blocked.json)", ""])
            continue
        folder = root / "study" / str(i)
        decision = workshop.load(folder / "decision.json")
        lines.extend(
            [
                f"[原包](pool/{record['archive']}.whl) · [编译诊断](study/{i}/input.json) · [执行前决定](study/{i}/decision.json)",
                "",
                "有经验组优先尝试工具，搜索受阻时再请求模型。"
                if decision.get("tools_first")
                else ("有经验组调整搜索顺序。" if decision["use"] else "没有匹配的历史方法。"),
                "",
                "| 组别 | 安装验收 | 秒 | 本机请求 | 采用的模型编辑 | 产物 |",
                "|---|---|---:|---:|---:|---|",
            ]
        )
        for arm in decision["order"]:
            path = folder / arm
            outcome = workshop.load(path / "result.json")
            requests = len(list(path.glob("*-request.json")))
            adopted = record["member_edits"][arm]
            ok = outcome["accepted"]
            link = f"study/{i}/{arm}"
            links = (
                f"[差异]({link}/change.diff) · [修订包]({link}/{quote(outcome['wheel'])})"
                if ok
                else "未通过"
            )
            lines.append(
                f"| [{LABELS[arm]}]({link}/result.json) | {'通过' if ok else '失败'} | {record['seconds'][arm]:.3f} | {requests} | {adopted} | {links} |"
            )
        lines.extend(
            [
                "",
                f"各组修订包字节一致，本次用时最短的是{LABELS[record['fastest']]}。"
                if record["identical"]
                else "有失败或产物不同，暂不按耗时评定优劣。",
                "",
                runtime(root, i, workshop.load(folder / "scheduled" / "result.json")),
                "",
            ]
        )
        for arm in decision["order"]:
            audit = f"audit-{i}-{arm}"
            if len(records) == 1 and not (root / audit).exists():
                audit = f"audit-{arm}"
            if (root / audit / "restore.json").exists():
                lines.extend(
                    [
                        "### " + LABELS[arm] + "补充环境复验",
                        "",
                        runtime(root, i, workshop.load(folder / arm / "result.json"), audit=audit),
                        "",
                    ]
                )
    lines.extend(
        [
            "## 证据范围",
            "",
            "每组计时包含本地请求、搜索、构建、安装与回退。采集和筛选计入整批用时。另做的运行时检查、环境准备、开发维护、人工复核和设备成本没有并入分组计时。单批结果不能推算团队总体提速。查看源码归档、依赖和测试范围时以各目录的 protocol.json 为准。",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--supplement", action="store_true")
    args = parser.parse_args()
    report = render(args.root)
    with (args.root / ("补充复核.md" if args.supplement else "交付复核.md")).open(
        "x", encoding="utf-8"
    ) as f:
        f.write(report)
