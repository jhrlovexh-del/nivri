"""Server-owned inputs, checks and rendering. Only the isolated runner executes a decision."""

import ast
import base64
import hashlib
import io
import math
import re
import zipfile
from pathlib import Path

from . import bpsk_replay as replay
from . import workshop
from .lab_contract import protocol as protocol
from .mission_flow import Halt
from .store import require


def recorded_protocol_v1(goal):
    """Frozen 0.115 semantics for read-only replay. Never use to start or resume work."""
    goal = goal.replace("−", "-").replace("－", "-")
    require(
        re.search(r"\bbpsk\b|bpsk|二相相移键控", goal, re.I)
        and re.search("误码|仿真|实验|模拟|BER", goal, re.I)
        and not re.search(
            r"不要|别运行|不得执行|不执行|只问|举例|例如|比如|无需运行|不开跑|仅解释|只解释|请勿|禁止|暂不|只需解释|怎么|如何|[?？]",
            goal,
        ),
        "请给出要执行的 BPSK 仿真目标。提问、举例或禁止运行时请勿启动实验。",
    )
    require(
        not re.search(
            r"瑞利|衰落|调制编码|多径|有色|软判|QPSK|MATLAB|不等概|非相干|Rayleigh|Rician|多普勒|干扰信道|卷积码",
            goal,
            re.I,
        ),
        "本项目仅支持 Python、等概 BPSK、加性高斯白噪声与相干硬判决。",
    )
    rest = re.sub(r"(?i)e[bᵦ]?\s*/\s*n[0₀]|BPSK", "", goal)
    spec = {"db": [-2, 0, 2, 4], "n": 512, "seed": 115}
    for key, pattern in (
        ("n", r"每(?:个信噪比)?点\s*(\d+)\s*(?:比特|位|bits?)"),
        ("seed", r"(?:随机种子|种子|seed)\s*[=:：为]?\s*(\d+)"),
    ):
        found = re.findall(pattern, rest, re.I)
        require(len(found) <= 1, "每个实验参数只能设置一次")
        if found:
            spec[key] = int(found[0])
            rest = re.sub(pattern, "", rest, flags=re.I)
    levels = re.search(r"(?<![\d.])(-?\d+(?:\s*[,，、]\s*-?\d+)+)\s*dB", rest, re.I)
    if levels:
        spec["db"] = [int(v) for v in re.split("[,，、]", levels[1])]
        rest = rest[: levels.start()] + rest[levels.end() :]
    require(
        not re.search(r"\d|一万|百万|万次|万比特|千比特", rest),
        "未识别的参数。可写 −2,0,2,4 dB（负号用半角）、每点 512 比特、种子 115。",
    )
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


def solver(expression):
    # Only a single numeric decision per received sample. No names besides x, int and abs.
    require(
        type(expression) is str and 0 < len(expression) <= 160,
        "只输出用于单个样本 x 的 Python 判决表达式",
    )
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (ValueError, SyntaxError, RecursionError):
        raise ValueError("判决表达式不是合法的 Python 表达式") from None
    allowed = (
        ast.Expression,
        ast.Compare,
        ast.IfExp,
        ast.Name,
        ast.Load,
        ast.Constant,
        ast.UnaryOp,
        ast.USub,
        ast.UAdd,
        ast.Gt,
        ast.GtE,
        ast.Lt,
        ast.LtE,
        ast.Eq,
        ast.NotEq,
        ast.BinOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Call,
    )
    nodes = list(ast.walk(tree))
    require(
        len(nodes) <= 42 and any(isinstance(n, ast.Name) and n.id == "x" for n in nodes),
        "必须使用接收样本 x，表达式要简短",
    )
    for n in nodes:
        require(isinstance(n, allowed), "仅允许条件、比较、加减乘与 int、abs")
        if isinstance(n, ast.Name):
            require(n.id in {"x", "int", "abs"}, "只能使用 x、int、abs")
        if isinstance(n, ast.Call):
            require(
                isinstance(n.func, ast.Name)
                and n.func.id in {"int", "abs"}
                and len(n.args) == 1
                and not n.keywords,
                "函数参数错误",
            )
        if isinstance(n, ast.Constant):
            require(type(n.value) in (int, float) and abs(n.value) <= 10, "常量越界")
    return "def solve(value):\n    return [int(" + ast.unparse(tree.body) + ") for x in value]\n"


PROBES = [-3.0, -1.0, -0.0001, 0.0, 0.0001, 1.0, 3.0]


def comparison_space(symbols):
    """Bound generation by the two calibration symbols, not by the requested SNR grid."""
    left, right = sorted(symbols)
    center = (left + right) / 2
    return [f"x {op} {center!r}" for op in ("<", "<=", ">", ">=")]


def infer_threshold(symbols, tie):
    """Search linear comparators on calibration symbols only, never on the experiment data."""
    import operator

    left, right = sorted(symbols)
    midpoint = (left + right) / 2
    cases = {**symbols, midpoint: tie}
    matches = []
    for op, fn in (("<", operator.lt), ("<=", operator.le), (">", operator.gt), (">=", operator.ge)):
        if all(int(fn(x, midpoint)) == label for x, label in cases.items()):
            matches.append(f"x {op} {midpoint!r}")
    require(len(matches) == 1, "校准数据不能唯一确定判决")
    return matches[0]


def interrupted(exc):
    # A runtime failure cannot be attributed to the author. Keep only safe categories.
    reason = exc.receipt.get("reason")
    return Halt(
        {"container timeout": "lab_timeout", "local Docker client unavailable": "lab_client"}.get(
            reason, "lab_offline"
        )
    )


def failed_decision(x, y):
    return f"复算失败，收到 x={x:.7g} 时给出 {y}。请核对正负方向与零点归属。"


def measure(spec, code):
    values = [x for *_, x in replay.samples(spec)] + PROBES
    try:
        result = workshop.execute(code, values)
    except workshop.RuntimeInterrupted as exc:
        raise interrupted(exc) from exc
    answers = result.get("actual")
    require(
        type(answers) is list
        and len(answers) == len(values)
        and all(type(a) is int and a in (0, 1) for a in answers),
        "运行失败，判决必须对每个输入返回 0 或 1",
    )
    for x, y in zip(values, answers, strict=True):
        if y != int(x >= 0):
            raise ValueError(failed_decision(x, y))
    return "".join(map(str, answers))


def verify(spec, record):
    raw = list(replay.samples(spec))
    values = [x for *_, x in raw] + PROBES
    require(
        len(record) == len(values)
        and all(y == ("0" if x < 0 else "1") for x, y in zip(values, record, strict=True)),
        "判决记录不符",
    )
    rows, files = replay.tables(spec, raw, [int(c) for c in record[: len(raw)]])
    for i, (db, n, errors, rate, expected) in enumerate(rows):
        # Independent nearest-symbol check, including exact zeros. No re-sampling on failure.
        direct = sum(bit != (abs(x - 1) <= abs(x + 1)) for _, _, bit, x in raw[i * n : (i + 1) * n])
        require(errors == direct and rate == direct / n, "原始记录与误码统计不符")
        if abs(rate - expected) > math.sqrt(math.log(2 * len(rows) / 0.01) / (2 * n)):
            raise Halt("lab_outlier")
    return rows, files


def curve(rows):
    # All SVG values originate from numeric measurements. Never inject a model's markup.
    def px(db):
        return 74 + 560 * (db - rows[0][0]) / (rows[-1][0] - rows[0][0])

    top = max(0.05, math.ceil(max(max(r[3], r[4]) for r in rows) * 20) / 20)

    def py(ber):
        return 322 - 244 * ber / top

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 690 396" role="img" aria-label="BPSK bit error rate">',
        '<rect width="690" height="396" rx="12" fill="#fbfcfa"/>',
        '<g font-family="Arial,sans-serif" fill="#213738" font-size="14">',
        '<text x="26" y="38" font-size="19" font-weight="600">BPSK / AWGN</text>',
        '<text x="344" y="382" text-anchor="middle">Eb/N0 (dB)</text>',
    ]
    for j in range(5):
        value = top * j / 4
        y = py(value)
        parts.append(
            f'<path d="M74 {y:.2f}h560" stroke="#dce5e2"/><text x="64" y="{y + 5:.2f}" text-anchor="end">{value:.2%}</text>'
        )
    for db, *_ in rows:
        parts.append(f'<text x="{px(db):.2f}" y="348" text-anchor="middle">{db}</text>')
    for series, color, label, x in [(4, "#ac5721", "Theory", 413), (3, "#007c78", "Observed", 524)]:
        parts.append(
            f'<path d="M{x} 33h20" stroke="{color}" stroke-width="3"/><text x="{x + 27}" y="38">{label}</text>'
        )
        points = " ".join(f"{px(r[0]):.2f},{py(r[series]):.2f}" for r in rows)
        parts.append(f'<polyline stroke="{color}" stroke-width="2.5" fill="none" points="{points}"/>')
        for r in rows:
            parts.append(f'<circle cx="{px(r[0]):.2f}" cy="{py(r[series]):.2f}" r="4" fill="{color}"/>')
    return "".join(parts) + "</g></svg>"


def experiment_source(spec, code):
    source = Path(replay.__file__).read_text(encoding="utf8").replace("\r\n", "\n")
    return (
        source
        + "\n\n"
        + code
        + '\n\nif __name__ == "__main__":\n    reproduce('
        + repr(dict(sorted(spec.items())))
        + ", solve)\n"
    )


def package(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name), text.encode("utf8"), compress_type=zipfile.ZIP_DEFLATED)
    return base64.b64encode(data.getvalue()).decode("ascii")


def inventory(files):
    return {name: hashlib.sha256(text.encode("utf8")).hexdigest() for name, text in files.items()}


def notes(spec, rows, analysis):
    lines = [
        "# BPSK 误码率实验",
        "",
        f"等概比特，单位能量，实高斯白噪声。0 映射为 −1，1 映射为 +1。每点 {spec['n']} 比特，随机种子 {spec['seed']}。",
        "",
        "| Eb/N0 (dB) | 错误 / 总数 | 实测 BER | 理论 BER |",
        "|---:|---:|---:|---:|",
    ]
    lines.extend(f"| {db} | {e} / {n} | {p:.4%} | {q:.4%} |" for db, n, e, p, q in rows)
    lines.extend(
        [
            "",
            "见 curve.svg，绿色为实测，棕色为理论。",
            "",
            "## 结果解读",
            "",
            analysis,
            "",
            "理论值为 erfc(√γ)/2，其中 γ 为线性 Eb/N0。每个判决已与独立的最近符号规则逐位核对。"
            "有限样本会有波动，未观察到错误也不能推断真实误码率为零。"
            "按 Hoeffding 界与多点联合上界检查偏差，整体误报上限设为 1%，仅用于发现明显异常。",
            "",
            "## 复跑",
            "",
            "将 simulate.py 单独放入空目录，运行 python -I -B simulate.py，再与包中 raw.csv 和 counts.csv 核对。"
            "使用同版本 Python 和相同数学库，跨环境浮点末位可能不同。",
            "",
        ]
    )
    return "\n".join(lines)
