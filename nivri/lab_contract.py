"""Full-input local experiment contract. Any unconsumed condition stops a new run."""

import csv
import io
import re
from fractions import Fraction
from itertools import pairwise

from .store import require


def recount(raw, summary, rows, samples):
    """Check the serialized measurements, using a fresh sample stream and no cached errors."""
    data = csv.reader(io.StringIO(raw), strict=True)
    counts = csv.reader(io.StringIO(summary), strict=True)
    require(
        next(data, []) == ["eb_n0_db", "index", "sent", "received", "decoded", "error"],
        "原始数据列不符",
    )
    require(next(counts, []) == ["eb_n0_db", "bits", "errors", "ber", "theory"], "统计列不符")
    totals = []
    for row in rows:
        db, n, errors, rate, _ = row
        require(next(counts, []) == list(map(str, row)), "交付统计与实测不符")
        total = 0
        for i in range(n):
            point, index, sent, x = next(samples)
            fields = next(data, [])
            require(
                (db, i) == (point, index) and fields[:4] == [str(db), str(i), str(sent), repr(x)],
                "原始样本或顺序不符",
            )
            bit = min((1, 0), key=lambda b: abs(x - (2 * b - 1)))
            error = int(bit != sent)
            require(fields[4:] == [str(bit), str(error)], "逐位判决或计错不符")
            total += error
        require(total == errors and rate == total / n, "独立计数不符")
        totals.append(total)
    require(all(next(stream, None) is None for stream in (data, counts, samples)), "存在多余样本")
    return totals


def comparison_proof(totals):
    a, b = totals[0], totals[-1]
    return f"从原始收发比特重新计数。A = {a}，B = {b}。\n{a} - {b} = {a - b}\n{b} - {a} = {b - a}"


# The explicit Run action supplies the verb for a bare experiment title.
# No catch-all text slots. The order of alternatives matters (longest literal first).
_WORDS = """
请 麻烦 帮忙 帮我 给我 为我 做一下 做个 做一个 做 运行一下 运行 执行 开始 完成 进行
生成 给出 给 制作 输出 交付 提供 返回 附上 写出 绘制 画出 并 并且 并给出
一个 一次 一份 一张 一条 实现 计算 求 用 使用 采用 基于 在 下的 下 中的 中 的 和 与 以及 及
bpsk 二相相移键控 二进制相移键控 等概 等概率 单位能量 相干 硬判决
awgn 加性高斯白噪声 高斯白噪声 实高斯白噪声 信道为 信道用 信道 信道是
误码率 误码 实测 实验 仿真 模拟 ber simulation simulate run
eb/n0 eb/n₀ 信噪比 为 设置为 取值为 设为 取
python 可复跑 可复现 复跑 的 代码 脚本 源码 程序 源文件
每个 逐点 各点 的 原始 数据 计数 结果 记录 csv 表格 统计 表 对照 比较 理论 参考值
曲线图 误码数 曲线 图表 图 报告 结论 分析 解读 说明
""".split()
_TERMS = "|".join(map(re.escape, sorted(set(_WORDS), key=lambda x: (-len(x), x))))
_PART = re.compile(
    r"(?P<db>-?[0-9]+(?:\s*[,，、]\s*-?[0-9]+)+)\s*db"
    r"|每(?:个信噪比)?点\s*(?P<n>[0-9]+)\s*(?:比特|位|bits?)"
    r"|(?:随机种子|种子|seed)\s*[=:：为]?\s*(?P<seed>[0-9]+)"
    r"|(?P<skip>[\s,，、。:：;；()（）]+|\.(?![0-9]))"
    rf"|(?P<word>{_TERMS})"
)
_PAUSE = re.compile(
    r"别|不(?:必|用|要|执行|运行|做|跑)|暂缓|暂停|取消|停止|等等|先等|假如|假设|举例|例如|比如"
    r"|询问|只问|只帮|只想|仅|什么|怎么|如何|能否|是否|[?？]|请勿|无需|禁止|例子"
    r"|\b(?:don['’]t|not|never|stop|cancel|wait|example|explain|how)\b"
)
_EXPERIMENT = {"误码率", "误码", "误码数", "实验", "仿真", "模拟", "ber", "simulation", "simulate"}
_MODULATION = {"bpsk", "二相相移键控", "二进制相移键控"}


def protocol(goal):
    require(type(goal) is str and 0 < len(goal) <= 2000, "请给出简短的 BPSK 实验目标。")
    text = goal.strip().lower().replace("−", "-").replace("－", "-")
    require(not _PAUSE.search(text), "这句话可能在暂缓、询问或举例。没有启动 BPSK 实验。")
    pos, words, params, sequence = 0, set(), {}, []
    while pos < len(text):
        match = _PART.match(text, pos)
        if not match:
            # Show the location only. Do not copy arbitrary user data to diagnostics.
            raise ValueError(
                f"BPSK 目标第 {pos + 1} 个字符起的条件无法确认。仅支持等概 BPSK、"
                "高斯白噪声和相干硬判决。请核对条件，未启动实验。"
            )
        pos = match.end()
        key = match.lastgroup
        if key == "skip":
            continue
        value = match[key]
        if key == "word":
            words.add(value)
            sequence.append(value)
            continue
        sequence.append(key)
        require(key not in params, "BPSK 每个实验参数只能设置一次。")
        params[key] = [int(x) for x in re.split("[,，、]", value)] if key == "db" else int(value)
    require(words & _MODULATION and words & _EXPERIMENT, "请给出要执行的 BPSK 仿真目标。")
    for index, token in enumerate(sequence):
        rest = sequence[index + 1 :]
        if token in {"信道为", "信道用", "信道是"}:
            require(
                rest and rest[0] in {"awgn", "高斯白噪声", "加性高斯白噪声", "实高斯白噪声"},
                "请说明完整的 BPSK 信道，未启动实验。",
            )
        if token in {"为", "设置为", "取值为", "设为", "取"}:
            require(rest and rest[0] == "db", "请明确 BPSK 取值，未启动实验。")
    require(
        sequence[-1]
        not in {
            "用",
            "使用",
            "采用",
            "基于",
            "与",
            "以及",
            "和",
            "按",
            "并且",
            "信道用",
            "在",
            "并",
            "及",
            "的",
        },
        "请补充完整的 BPSK 实验条件。",
    )
    spec = {"db": [-2, 0, 2, 4], "n": 512, "seed": 115} | params
    db = spec["db"]
    require(
        2 <= len(db) <= 8
        and sorted(set(db)) == db
        and -10 <= db[0] < db[-1] <= 12
        and 64 <= spec["n"]
        and spec["n"] * len(db) <= 2560
        and 0 <= spec["seed"] < 2**32,
        "请用 2 至 8 个升序整数点（-10 至 12 dB），每点至少 64 比特，合计不超过 2560，种子为无符号 32 位整数。",
    )
    return spec


# All user-facing assertions must be independently checkable. The model can supply
# a short observation or a complete sentence in this limited observation language.
_PROPOSITION = re.compile(
    r"(?:信噪比(?:增加|提高|逐点升高|升高)(?:时|后)[,，]?(?:实测)?误码率)?"
    r"(?P<scope>首末|首尾|总体|逐点|每点|始终)?"
    r"(?P<change>下降|降低|减少|升高|上升|增加|不变|相同|持平)"
    r"(?:[，。]有限样本仍有波动)?[。.]?"
)
_POLARITY = {
    "下降": -1,
    "降低": -1,
    "减少": -1,
    "上升": 1,
    "升高": 1,
    "增加": 1,
    "持平": 0,
    "不变": 0,
    "相同": 0,
}
_WORD = {-1: "下降", 0: "持平", 1: "上升"}


def sign(delta):
    return (delta > 0) - (delta < 0)


def observation(note, rows):
    """Check the full claim and render numerical facts only from the verified rows."""
    require(
        len(rows) >= 2 and all(0 <= errors <= total and total > 0 for _, total, errors, *_ in rows),
        "缺少有效的实测计数。",
    )
    require(all(a[0] < b[0] for a, b in pairwise(rows)), "信噪比点必须严格升序。")
    rates = [Fraction(errors, total) for _, total, errors, *_ in rows]
    first_last = sign(rates[-1] - rates[0])
    moves = [sign(b - a) for a, b in pairwise(rates)]
    claim = _PROPOSITION.fullmatch(note.strip())
    require(claim, "解读只能提交表中首末误码率的变化，选择下降、上升或持平。")
    predicted = _POLARITY[claim["change"]]
    strict = claim["scope"] in {"逐点", "每点", "始终"}
    require(
        predicted == first_last and (not strict or all(v == predicted for v in moves)),
        "解读与实测比例不符。请分别比较首末两点和每两个相邻点，不要把总体趋势写成逐点趋势。",
    )
    if len(set(moves)) == 1:
        shape = "各点相同" if not first_last else "逐点" + _WORD[first_last]
    else:
        shape = "、".join(f"{moves.count(v)} 段{_WORD[v]}" for v in (-1, 0, 1) if v in moves)
    return f"随信噪比升高，实测误码率首末两点相比{_WORD[first_last]}。按相邻点核对，{shape}。"
