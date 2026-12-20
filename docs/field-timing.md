# B8 机会成本与 B12 团队研发 · 原机取证

先保留通常流程。交接称原四对新流程慢约 22.5%，尚缺同批时间及质量原件。此页用于复核已发生的工作，不授权重发、付费、换槽或安装。空表、算术检查和规则命中都不产生模型成绩。原信在、未封分时可[先核时间](#没有六项判分能否先核时间)。有逐件时间时走路径三，按[比例和单段极限](#原四对只剩起止界时怎么核对慢幅)复核。

## 原机保管人逐项打勾

- [ ] 固定当时的台账、执行版本、两段方法原文、只读库副本、收件箱和独立时间日志。登记保管人与独立复核人、日期、时区、精度和时钟校准依据。个人信息只留本机。
- [ ] 按实际投递顺序逐行建表。核对 10 次投递、9 件原件、4 对、另 1 件未配和 1 次缺件。核不齐就列差异，禁止补齐或挑选。状态改变导致旧脚本读不到时保留历史，另列不可核原因。
- [ ] 按[回执复核](receipt-review.md)核对请求、信封、回信与会话唯一性。只删除方法和编号这两个可变槽，位置与其余输入必须一致。脚本的配对键只核接收人、提供方、名称和材料。另查宿主记录，确认同成员、同模型版本、权限与条件可比才成对。相同材料跨成员归同组，记录谁先做、是否已见、是否并行。不得把不同写法的数字直接互换。
- [ ] 从真实派发日志取 t0，受理记录取 t1，唯一合格回信的 created_at 取 t2。先按“同一问题先报未答”副表排除旧通知时间，并核首次保存窗口，冲突件不删。保留原时区及偏移，转换到同一时间轴后确认 t0 ≤ t1 ≤ t2。时钟差无界、来源不清或次序冲突时记待核。回信匹配不能证实时钟。若有任务开始、首次可读、验收时间另列，勿用轮询或数据库写入时间代替。
- [ ] 独立阅卷人按原六项逐件引用原答和依据，记录新增错误。项目负责人另取原排期、工时、返工和费用凭据。无账单不能写免费。

每次投递复制一行，原时间与身份映射不出原机。用批内随机代号，空格表示未知并写原因。阶段单位为毫秒。

~~~text
行号,配对号,材料组,方法,先后,核验状态,时间来源与误差界,t0,t1,t2,前段,后段,总时长,首次可读,验收时刻,人工分钟,返工分钟,费用与币种,六项判定,错误,缺失或争议
~~~

**先看原机留下了什么。** 有旧版说明走路径一，有 JSON 汇总走路径二，有逐件时间走路径三。三者并存时分别复算、核对差异，不能把同源转录当成独立证据。

- 只有库副本时，查[当时发送顺序](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L158-L227)和[事务取时](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L20-L99)。领取在发送调用前，绑定在调用返回后，事务时间截至秒。库内三个写入时间不能代替三次事件。不要从总时长中扣掉轮询间隔。
- 优先找当时清单的 `started`、`ack` 与对应信封的 `created_at`，逐个对照独立日志。确认受理的含义和计时边界相同。只有时长时不补绝对时间。没有受理时点时仍可核总耗时。
- [原件核对](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L40-L86)要求当前匹配、原任务且状态为 `submitted`。已结清的任务可能在现库查验失败。另查当时的只读一致快照，禁止改回旧状态。把已有原件但不可重验与确实未取得原件分栏。

## 路径一 · 原机只留有旧版说明文字

先找当时保存的 `--explain` 原输出。核对报告时间、执行提交、实际两种方法与投递批次。标题应为投递 10 次、原件 9 份、配成 4 对。分母相同仍可能是另一批。无法核对时停在「来源待核」。不需要重投或上传整份输出。

[旧版输出](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L174-L216)和[差额定义](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/replication.py#L38-L54)在 1517ef9 与 2be14fae 两个提交中逐字节相同。更早的 f94338e 只输出 JSON，走路径二。其他版本先核字段与精度。

从同一份旧说明摘四个数，单位都是秒，照录三位小数。总耗时箭头左为通常、右为新流程。仅新流程更慢时旧脚本才输出两段差，保留正负号。缺任一差额时只报已有量，禁止补零。下段可另存为库外 `summary.py`，用 `python -I -B summary.py` 运行。只输入四个数，不粘贴原文。仅在保管人已核实批次和版本时使用。

```python
import re

def ms(label, signed=False):
    text = input(label + "（秒）").strip()
    pattern = (r"[+-]" if signed else "") + r"[0-9]+\.[0-9]{3}"
    if not re.fullmatch(pattern, text):
        raise SystemExit("待核，保留三位小数，差额须带正负号")
    return int(text.replace(".", ""))

base = ms("通常总耗时")
new = ms("新流程总耗时")
early = ms("受理前差额", True)
late = ms("受理后差额", True)
gap = new - base
if not (new > base > 0 and gap == early + late
        and max(0, early) + max(0, late) <= new):
    raise SystemExit("待核，检查批次、方向、单位及两段能否同时成立")
print("旧报告总差、前差、后差（毫秒）", gap, early, late)
print("累计变化", format(gap / base, ".4%"))
print("新流程持平需缩短自身", format(gap / new, ".4%"))
for label, delta, other in (("受理前", early, late), ("受理后", late, early)):
    low, high = max(0, delta), new - max(0, other)
    print(label, "在新流程中的可能范围（毫秒）", low, high)
    if high < 2 * gap:
        print("按旧报告，即使这段用时减半仍无法持平")
```

脚本按新减通常核算。每段新流程时长至少为该段正差，故两段正差之和不能大于新流程总时长。通过仅说明这四个数在算术上相容。两段差可正可负，差额不是各臂的绝对耗时。各段上界为新总时长减另一段的最低可能时长。若上界小于总差的两倍，在其他开销不变时即使该段减半也不够。未排除不表示有效。上述界只适用于报告数值，实测判断还须计入误差。仅凭这四个数无法得知哪个具体任务变慢、退化对数、并行等待或实际人工成本。保留通常流程。

## 路径二 · 原机有标准 JSON 报告

若只能核实两组累计时间，先按臂保留总时长与前段，后段按臂相减，两臂之差均为新减通常。质量或分母未核时只报局部算术，不运行完整核对。

保管人对照标准 JSON 报告逐项填下表，先核实分母与顺序。每个数组依次为通常、新流程。只合计四对内各臂的四件。`after_ack_ms` 由 `elapsed_ms` 减 `ack_ms` 得出，只能检查抄录一致性。独立核对须另取同期事件日志。保留原精度，勿从百分比反推。下列数量为待核交接值。核实前不要将 confirmed 改成 true。

~~~json
{
  "confirmed": false,
  "order": ["baseline", "candidate"],
  "issued": 10, "verified": 9, "pairs": 4, "unpaired": 1,
  "issued_by_arm": [null, null], "missing": [null, null],
  "elapsed_ms": [null, null], "ack_ms": [null, null],
  "after_ack_ms": [null, null], "regressions": null
}
~~~

将上段存成库外 batch.json，下段存成同目录 compare.py，在该目录运行 `python -I -B compare.py`。仅用标准库。只读取此表，拒收完整原始报告。人工确认及汇总一致性不能替代独立查验原件。

~~~python
import json
from decimal import Decimal as D
from pathlib import Path

def check(ok):
    if not ok:
        raise SystemExit("待核，检查批次、分母、顺序、精度和缺项")

def unique(items):
    check(len(items) == len(dict(items)))
    return dict(items)

r = json.loads(Path("batch.json").read_text(encoding="utf-8-sig"),
               parse_float=D, object_pairs_hook=unique)
counts = dict(issued=10, verified=9, pairs=4, unpaired=1)
arms = ["issued_by_arm", "missing"]
times = ["elapsed_ms", "ack_ms", "after_ack_ms"]
check(type(r) is dict and set(r) == set(counts) | set(arms + times)
      | {"confirmed", "order", "regressions"})
check(r["confirmed"] is True and r["order"] == ["baseline", "candidate"])
for key, n in counts.items():
    check(type(r[key]) is int and r[key] == n)
for key in arms + times:
    row = r[key]
    check(type(row) is list and len(row) == 2)
    for x in row:
        check(type(x) in ((int,) if key in arms else (int, D)))
        check(0 <= x < 10**18 and D(x).as_tuple().exponent >= -6)
check(sum(r["issued_by_arm"]) == 10 and sum(r["missing"]) == 1)
check(all(i - m >= 4 for i, m in zip(r["issued_by_arm"], r["missing"])))
check(type(r["regressions"]) is int and 0 <= r["regressions"] <= 4)
total, pre, post = (list(map(D, r[k])) for k in times)
check(all(t == a + b for t, a, b in zip(total, pre, post)))
base, new = total
check(base > 0)
for label, (a, b) in zip(("总差", "受理前差", "受理后差"), (total, pre, post)):
    print(label, b - a, "ms")
print("累计相对变化", (new - base) / base * 100, "%")
if new > base:
    print("候选至少需缩短自身", (new - base) / new * 100, "%")
print("脚本标记的退化对数", r["regressions"], "保留通常流程，缺件和未配仍在")
~~~

只在获准范围内共享必要合计及复核结论。禁止提交填好的表、身份、原题、原信、数据库或完整逐组剔除数组。全体减去某次剔除余量可反推出单组差异。原机按材料组整体剔除，记录方向是否翻转。只有一组时稳定性未知。

### 只剩旧报告时，如何查一个材料组是否改变了分段结论

[旧简报](https://github.com/jhrlovexh-del/nivri/pull/37)与[交接时的记录](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/STATUS.md#L50)说，重复材料没有扭转耗时结论。两处记录来自同一工作，未给出批次及各组差额。先核是否为原四对。「未扭转」也可能包含持平，不能据此填稳定。原批次的慢约 22.5% 仍按交接保留。

先核对原机保留的 [JSON 报告字段](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L130-L168)，只处理能确认来源的那一批。缺件分类、人员投入和返工不能从报告反推。

|旧字段|可核事实|另取什么才可下结论|
|---|---|---|
|issued_by_arm、missing|按臂已列入清单及标为缺失的件数。清单中减去缺失，再各减四件可定位未配原件所属臂。|对照[当时录入约定](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/docs/receipt-review.md#L14-L18)和独立投递台账，分开标明无信、有信不可核、无法评分、等待超时后找回等情况。不能先认定两臂各五件。|
|candidate_first、slower_pairs|严格按开始较早、总时长较长计数，分别核对。|同刻不计入，余数可能含持平。只有两项合计不能定位哪些对既先发又慢。还需独立时间和顺序记录。|
|criteria、losses、gains|每维新减通常应等于改善次数减损失次数。两臂各自六维之和应等于各自 quality。|对照原答原句、独立评分及实际错误身份。总体持平也可能一对改善、另一对退化。|
|rework_ms、fees、independent_review、owner_learning|交接版本把这四项固定输出为空。|返工计时、实付凭证、复核人原判与本人独立作品分别取证。空值不能当零、失败或通过。|

**在原机做分段核对。** 限 [1517ef9 至交接版的分组方式](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/replication.py#L38-L80)。只有说明文字、更早无 sensitivity 的 JSON 或组数不明时，不能补造逐组行。

1. 在库外新建 `groups.csv`，无表头。只摘下列字段的数字，保留负号。第一行取 `sensitivity.materials` 和 `repeats`，用逗号隔开。第二行取 `all_pairs` 下的 `pairs,before_ack_ms,after_ack_ms,elapsed_ms`。该行后三列均为新减通常的**有符号整数毫秒差**。再按同样四列逐行摘 `leave_one_out` 的全部元素。每行是剔除一组后的**余量**，不能按原始单题填。只有一组时没有余量行。
2. 第二行三项差须逐列与上面 compare.py 的两臂相减结果相同。核对组数和实际材料，已见改写合并与旧版逐字分组有分歧时两种口径分开列。不要只挑有利的行。
3. 将下段另存为同目录 `groups.py`，在原机离线运行 `python -I -B groups.py`。只核整数报告的相容性及符号。不要传出填好的文件或逐组差额。

```python
import csv
import re

def check(ok):
    if not ok:
        raise SystemExit("待核，检查分组、列顺序和差额来源")

try:
    with open("groups.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, strict=True))
    check(2 <= len(rows) <= 6 and len(rows[0]) == 2)
    check(all(len(r) == 4 for r in rows[1:]))
    check(all(re.fullmatch(r"[+-]?[0-9]{1,18}", x) for r in rows for x in r))
    header, whole, *rest = [list(map(int, r)) for r in rows]
except (OSError, ValueError, csv.Error):
    raise SystemExit("待核，文件不可用或格式有误") from None

groups, repeats = header
check(whole[0] == 4 and 1 <= groups <= 4 and groups + repeats == 4)
check(len(rest) == (groups if groups > 1 else 0))
check(all(1 <= r[0] < 4 for r in rest))
check(all(r[1] + r[2] == r[3] for r in [whole] + rest))
for j in range(4):
    check(sum(r[j] for r in rest) == (groups - 1) * whole[j])
for j, phase in enumerate(("受理前", "受理后", "全程"), 1):
    if not rest:
        result = "只有一组，未知"
    elif whole[j] == 0:
        result = "全体持平，无严格方向"
    elif any(r[j] * whole[j] < 0 for r in rest):
        result = "至少一次反向"
    elif any(r[j] == 0 for r in rest):
        result = "至少一次归零，无反向"
    else:
        result = "每次仍更慢" if whole[j] > 0 else "每次仍更快"
    print(phase, result)
```

[旧版判据](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/replication.py#L77-L79)只对**全程**判定。只有一组应为 null，多组且每次严格同向才是 true。结果不符先查转录、版本和批次。每一组在所有余量中恰好出现「组数减一」次，因此四列分别满足上面的求和检查。这个条件只能排除一部分抄录错误。相容的汇总仍不能证明每一行真实、精度足够或材料独立。时间差接近误差界时转路径三。

### 公开实录 · 全程方向稳定，前段却可能归零

按取数时默认分支上由 push 触发、只有首次尝试的 Tests 工作流，从新到旧，固定 Click 的四次不同提交。核对[工作流原件](https://github.com/pallets/click/blob/656c391b60c93f2cb052967f7e9c66a8d678900d/.github/workflows/tests.yaml)。四次工作流文件相同，每次只有普通 Python 3.15 同时有 Ubuntu、Windows 两种作业。按提交分组，每组一对。原记录可在各行链接的 GitHub 作业接口读取。用 created_at、started_at、completed_at 计算前段和后段，单位为秒。

|运行编号|3.15 作业号 · 前段＋后段|Windows 作业号 · 前段＋后段|后者减前者的全程差|
|---|---|---|---:|
|[48441361458](https://api.github.com/repos/pallets/click/actions/runs/48441361458/jobs)|148793614746 · 3＋25|148793614507 · 3＋30|5|
|[48376179477](https://api.github.com/repos/pallets/click/actions/runs/48376179477/jobs)|148561408363 · 2＋20|148561408002 · 2＋30|10|
|[43914309534](https://api.github.com/repos/pallets/click/actions/runs/43914309534/jobs)|133464232252 · 2＋31|133464232071 · 2＋35|4|
|[43260822635](https://api.github.com/repos/pallets/click/actions/runs/43260822635/jobs)|131331298717 · 2＋20|131331298963 · 3＋40|21|

各对按同一 run_id 和 head_sha、首次尝试、步骤及完成状态核对。八个作业均成功。前段、后段、全程累计分别多 1、39、40 秒。依次移除一个提交，剩余全程差为 35、30、36、19 秒，和为 120 秒，恰为全程差的三倍。去掉最后一次列出的提交，前段差归零。秒级读数不支持对一秒差作精细归因。共享的工作流和缓存可能影响各次观察，不能把它们视为四次独立试验。这里仅查公开作业时段，不能换作原四对、人员投入、模型执行时间或 X2 得分。

### 还原旧报告与核实真实事件分开做

- [旧版逐件计算](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L69-L86)先把总时长、前段分别舍入到整数毫秒，再[按臂汇总相减](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L148-L162)。直接逐件舍入后段再相加可能与旧报告不同。四对总差与前差各自仅舍入就可能相差约 4 毫秒，后差约 8 毫秒。原机另按原始精度算三段，注明时钟及来源误差，保留两种结果。
- `regressions` 查的是任一维损失或该对的错误数上升。若旧错误消失、新错误出现，数量可能不变。逐对按原答位置列出新增和消失的具体错误，不能据零标记断言无新增错误。

## 路径三 · 原机有逐件时间，缺少可用汇总

保管人与复核人按上表对账后，仅摘时间界限到库外 `events.csv`。本模板只核原批次，表头下按已核实的派发时点 t0 先后填十行，允许受理及回件交错。行号为 1 到 10，臂为 B（通常）或 C（新流程）。四对各取一个不同的随机正整数配对号，相同材料共用一个随机正整数组号。未配原件在配对号填 U，缺件填 M，两者仅填行号、臂、配对号，保留七个空字段，原有资料留在上表。分母变化需另报，不套此表。

统一到 UTC 后选早于所有事件的同一起点。每个时点填相对起点的最早、最晚**整数微秒**，计入时钟误差和取整，向外取界。不得将误差未知填成零。仅有受理时点缺失或其误差无界时，留空该行两个受理字段。派发或回件无界时，整批总差待核。以下计算以原件另证事件顺序为前提，观察值逆序先查原因，不靠调换时间修补。

~~~csv
row,arm,pair,group,start_lo,start_hi,ack_lo,ack_hi,end_lo,end_hi
~~~

保存下段为同目录的 `bounds.py`，在该目录离线运行 `python -I -B bounds.py`。结果只在原机核查，不上传输出。每段的上下界分别取可能的最短、最长时长。总时长直接用首尾算，避免把同一受理时点的误差加两次。

```python
import csv

def check(ok):
    if not ok:
        raise SystemExit("待核，检查分母、配对、材料、时序和精度")

def number(s):
    check(0 < len(s) <= 20 and s.isascii() and s.isdecimal() and str(int(s)) == s)
    return int(s)

def span(a, b):
    return max(0, b[0] - a[1]), b[1] - a[0]

with open("events.csv", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f, strict=True))
check(len(rows) == 11 and rows[0] == (
    "row,arm,pair,group,start_lo,start_hi,ack_lo,ack_hi,end_lo,end_hi".split(",")))
pairs, groups, other = {}, {}, {}
earliest = 0
for i, row in enumerate(rows[1:], 1):
    check(len(row) == 10 and row[0] == str(i) and row[1] in ("B", "C"))
    arm, key, group = row[1:4]
    if key in ("M", "U"):
        check(key not in other and not any(row[3:]))
        other[key] = arm
        continue
    check(number(key) > 0 and number(group) > 0)
    check(groups.setdefault(key, group) == group)
    pair = pairs.setdefault(key, {})
    check(arm not in pair)
    a, c = tuple(map(number, row[4:6])), tuple(map(number, row[8:]))
    check(a[0] <= a[1] and c[0] <= c[1] and a[0] <= c[1])
    earliest = max(earliest, a[0])
    check(earliest <= min(a[1], c[1]))
    times = {"全程": span(a, c)}
    if any(row[6:8]):
        lo, hi = map(number, row[6:8])
        b = max(lo, a[0]), min(hi, c[1])
        check(b[0] <= b[1] and earliest <= hi)
        times.update(前段=span(a, b), 后段=span(b, c))
        times["全程"] = span((a[0], min(a[1], hi)), (max(c[0], lo), c[1]))
    pair[arm] = times
check(set(other) == {"U", "M"} and len(pairs) == 4)
check(all(set(p) == {"B", "C"} for p in pairs.values()))
print("未配、缺件所属臂", other["U"], other["M"])
for phase in ("全程", "前段", "后段"):
    diff = {}
    for k, p in pairs.items():
        if phase not in p["B"] or phase not in p["C"]:
            continue
        b, c = p["B"][phase], p["C"][phase]
        diff[k] = (c[0] - b[1], c[1] - b[0])
        print(phase, "配对号、通常界、新流程界、差额界", k, b, c, diff[k])
    if len(diff) != 4:
        print(phase, "可核对数", len(diff), "缺受理界限，不合计")
        continue
    for skip in [None] + sorted(set(groups.values())):
        kept = [d for k, d in diff.items() if groups[k] != skip]
        if kept:
            print(phase, "全体" if skip is None else "去掉材料组 " + skip,
                  "累计差额界（微秒）", tuple(map(sum, zip(*kept))))
        else:
            print(phase, "只有一个材料组，方向稳定性未知")

from fractions import Fraction

def totals(arm, phase):
    return tuple(map(sum, zip(*(p[arm][phase] for p in pairs.values()))))

bl, bh = totals("B", "全程")
cl, ch = totals("C", "全程")
print("通常、新流程累计微秒界", (bl, bh), (cl, ch))
if bl > 0:
    print("累计相对变化（%）", Fraction(100*(cl-bh), bh),
          "至", Fraction(100*(ch-bl), bl))
else:
    print("通常耗时下界为零，比例待核")
if all("前段" in t for p in pairs.values() for t in p.values()):
    for target, rest in [("前段", "后段"), ("后段", "前段")]:
        low, high = totals("C", rest)
        print("仅优化", target, "新流程剩余段微秒界", (low, high))
        print("剩余段不变，即使该段归零仍慢" if low > bh else "不能排除，提速未证")
else:
    print("受理界限不全，单段优化待核")
```

输出为新减通常。上界小于零才支持该口径严格缩短，下界大于零才支持变慢。上界为零支持不增，不能据此确认持平。下界为零只能排除严格缩短。跨零时方向待定。时钟误差相关或时点范围重叠时，逐件求和的界限可能偏宽。删去任一材料组后重新判断，不对单个成员逐行删题。缺受理时仅对资料齐全的对列分段，整批只核全程。该表不能独立证明配对、质量、费用或实际返工。如何复核 22.5% 和排除单段优化，见[慢幅判据](#原四对只剩起止界时怎么核对慢幅)。

### 受理日志遗失时，能否排除仅缩短发送调用的方案

**先核口径。** 取[交接时的发送程序](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L156-L192)逐行查。先提交领取事务，执行一次发送调用，收到成功返回和消息编号后才开绑定事务。[成功返回](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L27-L37)没有记录平台受理时刻。[信封摘要](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L104-L123)只覆盖正文，[旧复核工具](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L53-L70)另从清单和信封取三时点。请求和正文匹配仍须核时间来源。

**原机摘录。** 逐件核对同一任务、领取号、请求和回执的唯一关联。下表每行只在原机留一份，填秒或换算成上表的整数微秒。确认当时用的是[默认 UTC 截秒](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L20-L21)且[在事务开始时取时](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L80-L99)。若是导入数据、注入时间、另一个发送路径、时钟跳变未界定或回执有争议，先停用这些界限。

|取证项|摘录或换算|在上表中怎么用|
|---|---|---|
|领取及绑定|领取记录秒 A，绑定记录秒 B，取两时点覆盖的最大校时误差 e 秒。L = A − e，U = B + 1 秒 + e。|仅在能证原始 t0 落于发送调用内时，填 start_lo = L，start_hi = U。若 t0 为整个脚本启动，另取启动界。|
|受理|区分客户端返回、平台接收与任务真正开始。|无同口径依据时两个 ack 字段均留空。不得填 B。|
|原信创建|从原信及校时证据换算 E低、E高。若另能确认原信先于入库，取首次保存该回信事务的秒数 H，R = H + 1 秒 + 该时钟最大误差。|结束下界取 E低，上界可收紧为 min(E高，R)。若缺可信创建时间，能证同一请求在 t0 之后回信且 t0 在调用内时，仅用 [L，R] 作宽界，注明来源。|

[当场核实](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L205-L232)和[事后从原收件箱恢复](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L305-L328)都是先取得回信、后开保存事务。只认**首次**实际保存，没有新写入的重复读取不能当 H。即使同一秒也不能判耗时为零。时间顺序无解、无法对账或原批派发顺序不明时，不运行上表的整批复算。

**判定。** 令每件结束区间为 [P，Q]。当 t0 位于调用内时，全程界为 [max(0，P − U)，Q − L]。哪怕发送调用耗时归零、调用之外的耗时不变，仍至少要等 max(0，P − U)。原因是调用结束最迟为 U。不要从这个下界再扣一次调用时长。

1. 四件新流程的该下界之和减去四件通常的上界之和。差值严格大于零，则单靠压缩发送调用无法追平。逐组剔除后另报稳定性。差值不大于零，只能说未排除。
2. 若原报告另能给出可信的累计差下界 G，即使原起点早于领取，只要确证覆盖整个调用，也可把四件新流程的 U − L 相加。若合计小于 G，同样排除。G 要扣除记录精度和校时误差，不能仅凭“慢约 22.5%”代入秒数。
3. 要扩大到“受理前整段”，还需证明该段完整落在所用界内。排队联动、并发重排和质量改变不在这项算术判断内。原四对未取得这些界限，不能据此选定瓶颈或宣称改善。

**公开实录，单独压缩哪一段能追平。** 按公开记录返回次序，在 Sphinx 仓库先找一次运行有两次合格尝试的记录，再查同一头提交、工作流、触发类型和作业的相邻两份成功运行。下表是首次找到的合格组合。两个不同运行编号下均只含一个 `verbose` 作业，均为首次尝试，步骤名称及顺序一致。为便于复算，取[作业字段定义](https://github.com/github/rest-api-description/blob/26817cbfa03e1800bb2f5b225023d5b60201b951/descriptions/api.github.com/api.github.com.json#L172927-L172945)中的 `created_at`、`started_at`、`completed_at`，不用工作流的起止时间。单位秒，时间为 UTC。

|Sphinx 作业|创建、开始、结束|前段＋后段＝全程|安装 graphviz|渲染文档|
|---|---|---|---|---|
|[2026-12-14](https://api.github.com/repos/sphinx-doc/sphinx/actions/jobs/151617781683)|11:49:05、11:49:07、11:49:39|2＋32＝34|4|16|
|[2026-12-15](https://api.github.com/repos/sphinx-doc/sphinx/actions/jobs/152364502052)|08:00:27、08:00:29、08:01:17|2＋48＝50|19|12|

后一次渲染少用 4 秒，整项却多用 16 秒。以下只问“删去这一段，其余不变”能否在算术上排除持平。各时点放宽 ±1 秒是敏感性分析，未取得实际校时误差。

- 去掉慢件创建到开始的等待，仍差 48 − 34 = 14 秒。四个端点最多改变 4 秒，差额仍在 10 至 18 秒内，可以排除仅靠这段持平。
- 只去掉慢件的渲染，按显示值仍差 50 − 12 − 34 = 4 秒。三段六个时点，保守差额为 −2 至 10 秒。这个误差假设下，不能再排除持平，也不能断言可行。

[14 日运行](https://github.com/sphinx-doc/sphinx/actions/runs/49279344226)与[15 日运行](https://github.com/sphinx-doc/sphinx/actions/runs/49493146870)都指向[同一头提交的工作流](https://github.com/sphinx-doc/sphinx/blob/d32c62e63a90c9dddb09590f01888f1a976d2be9/.github/workflows/builddoc.yml)。默认检出可随[合并引用](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)变化。不能断言工作树、环境或产出质量相同，不能把差额归因于某个工具。公开数据已见，只核时段和算术，不计入原四对、成员或 X 项。

### C5 · 恢复时单独核对生成报告的工具

在原机留存**采集器、运行代码、报告工具**各自的完整提交或当时实际文件。与[交付记录](https://github.com/jhrlovexh-del/nivri/blob/3e66432/docs/integration.md#L72-L77)核对。旧端[迁移检查](https://github.com/jhrlovexh-del/nivri/blob/3e66432/scripts/check_upgrade.py#L23-L63)只取 `nivri/` 和 `nivri.py`，没有据此还原报告工具。可在完整副本只读运行 `git rev-parse REV:nivri REV:nivri.py REV:scripts/review_receipts.py`，把 REV 换成原提交。原机有未提交改动时需另查实存文件。

|实际提交|复核结果|不能推断|
|---|---|---|
|[2ad593b 至 121e3cb](https://github.com/jhrlovexh-del/nivri/compare/2ad593b...121e3cb)|两者均标 0.46.0，两个迁移对象相同。前者的报告工具与 2be14fae 相同，后者才在新流程更慢时增列持平需要节省的秒数和单段可行性。|旧简报缺持平行，不能判定未变慢、原件丢失或没有测过分段。|
|[1e8d383 至 b41423f](https://github.com/jhrlovexh-del/nivri/compare/1e8d383...b41423f)|两者均标 0.49.0，报告工具相同，后者在写最终回执时持有任务槽锁并清理相应活动任务。|工具一致不能证明运行时代码一致。|
|[688f1eb 至 ea97dd0](https://github.com/jhrlovexh-del/nivri/compare/688f1eb...ea97dd0)|这次只有说明文件改变。|提交不同也不足以证明工具变化。|

三组中后一提交分别与取样时的草稿 #44、#47、#48 一致。版本标识只用于追溯。原报告与今天的离线重算分别保存，缺少实际执行来源时不倒推原机用过哪份。以上不证明异机恢复成功。

### B8 单独对账

由排期人取当时计划，由工时保管人取真实占用区间，由项目负责人核对哪些原定工作实际延后。每人先合并自身重叠工作区间再求和，等待只有实际占人时才进人工。返工已含在总投入中时仅分列。项目等待、人员投入和费用分别报，不相加。截止变更另查原因，无因果凭据就只报同期延误。

~~~text
任务代号,原估人工分钟,实投去重分钟,其中返工分钟,偏差=实投-原估,原预算,实付,币种,凭据状态
受挤任务代号,原截止,变更记录,实际完成,延误分钟（完成减原截止与零取大者）,挤占依据,当时可行替代,结果范围与来源
~~~

## 如何据此决策

- **B8** 对每个项目并列原估计、实际和偏差（实际减估计），列出被挤掉的任务、原截止、实际延误及替代选择依据。人工按真实投入去重，注明返工是否已包含。并行等待按区间并集单报。无事前预测时只报实际，无法观察的替代收益保留区间或未知。
- **B12** 每件前段为 t1−t0，后段为 t2−t1。后段包含排队与调度。总差为两段差之和。区分累计比与逐对比例均值。按各段上下界求候选上界减通常下界，结果 ≤ 0 才可称这批该口径不慢。并列逐对差、并行墙钟与验收耗时，缺数据不外推。
- 若累计比确为 1.225，候选需缩短自身约 18.37%。只把一个环节耗时减半，该环节原占比须至少约 36.73%。若可节省上界小于总差下界，排除该单段方案。否则仍需真实改进后证据。
- 逐对任一维丢失或新增错误都记退化，别组收益不能抵消。缺件、未配、持平、费用及人工未核、方向冲突或退化均保留通常流程。历史复算无法证明改进有效。未来比较须另获授权，事前冻结质量与成本边界、材料分组及顺序，保留全部失败，不重测已见材料。

## 真实边界 · 同一国家的两座城市

B8、B12 的审计问题是，只有当地日期和钟点的派发日志能否与 UTC 回信逐件相减。X5 借此核对把法规转成工程判断时的适用边界。此例已披露，不再作为未见题。可读仓库历史未发现同一城市案例，原机曝光史未知。

[哈萨克斯坦政府 2024 年 1 月 19 日第 20 号决定](https://primeminister.kz/ru/decisions/19012024-20)修订后的第 3 条统一时区，第 3-1 条列明阿拉木图等地在 2 月 29 日至 3 月 1 日交界的 00:00 回拨一小时。[主管部门公告](https://www.gov.kz/memleket/entities/mti/press/news/details/688998?lang=ru)可交叉查阅。两者属同一政策来源。[IANA 2024a 的 asia 文件](https://data.iana.org/time-zones/tzdb-2024a/asia)提供实现对照，引用该政策，不能当另一份独立法令。法令独立于 Nivri 的判断。

在空目录用已下载的 [tzdata2024a.tar.gz](https://data.iana.org/time-zones/releases/tzdata2024a.tar.gz) 复算。核对本次下载 SHA-256 为 `0d0434459acbd2059a7a8da1f3304a84a86591f6ed69c6248fffa502b6edffe3`。以下使用 Linux 的 zic、zdump 与 GNU date。

~~~sh
tar -xOf tzdata2024a.tar.gz asia > asia
zic -d zone asia
TZDIR="$PWD/zone" zdump -V -c 2024,2025 Asia/Almaty Asia/Aqtobe
for city in Almaty Aqtobe
do
  for t in 17:59:59 18:00:00
  do
    TZ=":$PWD/zone/Asia/$city" date -d "2024-02-29 ${t}Z" -Is
  done
done
~~~

|2024-02-29 UTC|Asia/Almaty 阿拉木图|Asia/Aqtobe 阿克托别|
|---|---|---|
|17:59:59|23:59:59 +06:00|22:59:59 +05:00|
|18:00:00|23:00:00 +05:00|23:00:00 +05:00|

两个相邻真实时点在阿拉木图的表盘上逆序，23 时整段重复，两个读数都合法。阿克托别原已用 UTC+5，不能再减一小时。原机先查事件的偏移、地点与当时的时区数据版本，只有重复小时内的当地钟点时保留两个可能时点，找独立 UTC 记录消歧。若无法唯一确定则只报可证边界，不填精确差额。不得据此认定原四对跨越该事件、机器已正确校时或成员已掌握迁移方法。

## 真实边界 · 重跑清单里的新编号与旧时间

B8、B12、X2。问题是执行更快时是否也能更早拿到结果。先查有无可比的两次执行。2026 年 12 月 19 日只读 FastAPI、Uvicorn、HTTPX、pytest，随后查 Starlette、Pydantic、AnyIO 各自最近 100 个已结束的 GitHub Actions 工作流运行。按同一运行有多次尝试筛选，得到以下全部四批。没有触发工作流。抽取窗口会移动，复核时用表内固定编号。

|公开运行|第二次列出的任务|沿用前次时间的条目|这些条目的执行秒数之和|其他条目的执行秒数之和|其他条目第一次的状态|
|---|---:|---:|---:|---:|---|
|[Uvicorn](https://github.com/Kludex/uvicorn/actions/runs/49782912528)|22|20|1357|76|取消、失败|
|[Starlette](https://github.com/Kludex/starlette/actions/runs/50377983476)|1|0|0|237|失败|
|[AnyIO 甲](https://github.com/agronholm/anyio/actions/runs/46955825265)|18|16|1783|176|取消、跳过|
|[AnyIO 乙](https://github.com/agronholm/anyio/actions/runs/45923547837)|17|15|1653|113|失败、跳过|

[GitHub 重跑说明](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)明确指出，部分重跑会保留未纳入作业的上次输出。[上游工作流](https://github.com/Kludex/uvicorn/blob/4eabd7f34cac686052015f8f8e3312efbee178a9/.github/workflows/main.yml)中的 check 依赖 tests。具体重跑选择未单独核实。两个 API 都来自 GitHub，不能算作两家独立计时服务。

用[运行尝试接口](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run-attempt)和[作业清单](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)复核。以下只读命令以第一行为例。在可信终端用已配置的 GitHub CLI 运行，不公开原始日志或凭据。

```sh
run=repos/Kludex/uvicorn/actions/runs/49782912528
for attempt in 1 2
do
  gh api "$run/attempts/$attempt" --jq '[.head_sha,.run_attempt,.run_started_at,.conclusion]'
  gh api "$run/attempts/$attempt/jobs?per_page=100" --jq '{total_count,jobs:[.jobs[]|{name,id,labels,created_at,started_at,completed_at,conclusion,steps:[.steps[]|{name,number,started_at,completed_at,conclusion}]}]}'
done
```

1. 确认提交一致、各批返回数等于 total_count。同名任务两次各唯一，检查标签和步骤。按 UTC 比较。表中旧条目均在第二次 run_started_at 之前已结束，且任务起止、逐步时间和结果与首次完全一致。只凭任务编号不同不能算新执行。
2. 例如 Python 3.11 ubuntu-latest 的[第一次](https://github.com/Kludex/uvicorn/actions/runs/49782912528/job/153370490104)与[第二次](https://github.com/Kludex/uvicorn/actions/runs/49782912528/job/154122264615)所载执行均为 12 月 16 日 11:11:12 至 11:12:12 UTC。第二条创建于 12 月 17 日 07:18:43 UTC。不能将负等待时间截成零后保留其执行时间。
3. 对第二次清单逐件计算 completed_at 减 started_at。58 条共 5395 秒，其中 51 条共 4793 秒不能算第二次执行。余下 7 条共 602 秒。执行秒数之和不能解释为用户等待、计费或节约时间。比较前还需两次均成功、时序合法、环境和质量可比。两批 AnyIO 首次跳过的任务各有结束时间早于开始时间一秒的情况，不能补成零时长。这四批没有符合条件的配对，原问题保持未知。

这些外部记录说明应查真实执行来源。Nivri 原机仍需逐件核对派发与回信，不能将上述秒数、批次或失败率移入原四对。公开案例不再用于未见测量。

## B8、B12 的公开决策案例 · 能否沿用另一项开发研究的节时比例

**结论为不能。** 下列研究在可查仓库历史中未找到相同材料，原机曝光史未知。已公开，排除出盲题。A3、B11 可据此检查引用的适用条件，X5 单列跨项目迁移边界。没有将任何数字写入原批次。

- [METR 原论文第二版](https://arxiv.org/pdf/2507.09089v2)第 8 页图 4 分别展示事前预计耗时比 0.76 和实际报告的原始均值比 1.34。第 9 页脚注 12 与附录 D.1 说明，按任务事前无辅助耗时预测调整后，主结果为慢 19%。两处实际比较的引用都有效。事后主观估计快 20% 仍属估计。论文第 6 页说明总实现时间由开发者自报，含评审前后工作，部分评审后时间经插补。不能将其称为独立秒表测量。
- 逐列合计第 46 页表 7 的 16 名开发者，再合计表 8 的 14 个仓库，两次都是允许使用 136 件、不允许 110 件。两表同源，既不能构成 136 对，也不能用两组总时间之比代替均值比。此处核实了分母，未从逐件数据重估回归。[同团队后续说明](https://metr.org/blog/2026-02-24-uplift-update/)披露了参与者和任务选择问题，老参与者子组与新参与者的区间均跨零。不能用后来一次点估计改写上一批结果。
- [另一团队的 Copilot 研究](https://arxiv.org/pdf/2302.06590v1)第 4–6 页以建库至首次通过全部指定检查的提交计时。随机分组为 45 人、50 人，完成任务和调查的各 35 人。只在完成任务的条件下，用公布的平均分钟数算得 (160.89 − 71.17) / 160.89 ≈ 55.76%。完成率差异的置信区间含零。该结果不能外推为所有受派者节约的时间。两项研究有独立样本，任务、工具与计时终点不同，不能互作复现。

原机应先对齐全体投递、成对可核、实际验收三个分母。四对各臂件数相同，累计比才与两臂算术均值之比相等。缺件及未配另列。若只有完成者的回信，不能给全体投递宣布节时，更不能用开发者体感抵消返工。

## B8、B12 · 找回原缺件有可能改变决定吗

**先看旧报告，再决定为改判需要查多少原件。** 只限同批十投九件四对，固定原四对的计时、质量、材料分组和配对。原表封存，找回原缺件才另建复算副本。补发、重做、改配对都不算找回。这里的门槛用于节省追查工作，未测节省了多少时间。

1. 对照[当时的完整性和质量规则](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L112-L170)。原报告缺一件、另有一件未配，即使时间变快也不能进入复核。若两臂发出数为 6 与 4，缺件与未配件必在同一臂，全找回仍最多四对。只有 5 与 5 值得为第五对继续查。已有逐对退化也可直接排除改判。失败和原投递仍要记账。
2. 用路径二核准同一报告。D 为原四对累计新减通常的毫秒数，下文要求 D 严格为正。R 取[逐组移除后](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/replication.py#L57-L80)每行的 elapsed_ms，**保留正负号**。至少两组时，若最小 R ≥ 0，单靠补件不可能稳定翻转。稳定标记为真可直接排除，为假可能仅因余量为零。[交接摘要](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/STATUS.md#L50)未给同批标识和逐组值，不能代填。约 22.5% 也不能换算出 D。
3. 若仍可能，记 M 为全部 R 的最大值。第五对节时 s = 通常耗时 − 新耗时。若只知该对通常耗时且其值 ≤ M，新耗时非负，已足以排除。否则在原机核对[接收者、提供方、名称和带槽位的材料](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L31-L82)完全同组、两臂各一、请求与会话和编号均未复用。跨接收者的相同材料一起移除。
4. 第五对若单成一组，移除它就回到 D > 0。若加入已有组 g，至少两组时，累计和每次移除后都严格变快的充要条件是 **Rᵍ < 0 且 s > M**。原材料有 p 对时只需在剩余对数为 4−p 的行里查符号。符号不一致要回原分组定位，不能按时间猜。若始终只有一组，s > D 仅表示累计变快，稳定性为空，不能声称跨材料稳定。

怎么算出这个门槛？补后累计为 D−s。去掉 g 仍为 Rᵍ，去掉其他组 h 则为 Rʰ−s。设原有 m 组，每一对在余量中出现 m−1 次，所以余量之和为 (m−1)D。若 Rᵍ < 0，其他余量的均值为 D−Rᵍ/(m−1)，严格大于 D。因此最大余量已经覆盖累计门槛。

~~~text
原机只填已核字段，未知留空，不上传明细
同批凭据是否匹配,两臂发出数,缺件臂,未配臂,原退化数,原组数,D,最小R,M
找回原件是否可配,第五对是否单成组,原组对数p,对应余量符号,通常耗时上界,节时下界,节时上界
可排除改判的首条依据,尚需原件,时间能否稳定翻转,质量复核,并行覆盖复核,最终保留理由
~~~

按旧脚本逐件取整后复算，另按原始精度检查。若 D 下界为正且至少两组，Rᵍ 下界非负或 s 上界不高于 M 下界即可排除。Rᵍ 上界为负且 s 下界高于 M 上界才证实严格翻转。M 上下界分别取各行上、下界的最大值。区间交叠先待核。更正原记录、重分组均须另算。即使时间过关也须查新增退化及[累计与并行覆盖方向冲突](https://github.com/jhrlovexh-del/nivri/blob/b49f05a/scripts/review_receipts.py#L234-L247)。进入复核不等于采用，补齐旧件也不能证明改法有效。**X1 单列**，只记录当时可走的选择，不能把条件推论计作实测速差。

### 外部实录 · 删一组会不会改变方向

排除上文已见项目后，取 Flask [Tests 的 main 分支已结束 push](https://api.github.com/repos/pallets/flask/actions/workflows/1367898/runs?branch=main&event=push&status=completed&per_page=30)。以第 2518 次为界向前查，最近三次成功前有四次失败，再往前取连续五次首次成功的不同提交。[工作流](https://github.com/pallets/flask/blob/05e9c6bd630ecf4ec0ec884b1fc7901663737bc7/.github/workflows/tests.yaml#L12-L47)文件相同。固定每个提交为一组，取 tests 矩阵全部 ubuntu-latest 作业，排除单列的 typing 和另两种系统。每格为公开作业 completed_at 减 started_at 的秒数。

|公开运行|3.10|3.11|3.12|3.13|3.14|3.14t|3.15|Development Versions|Minimum Versions|PyPy|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|[#2490](https://github.com/pallets/flask/actions/runs/31529728082)|14|18|14|19|22|22|21|19|24|27|
|[#2491](https://github.com/pallets/flask/actions/runs/31530366888)|19|18|13|17|21|22|28|21|19|28|
|[#2493](https://github.com/pallets/flask/actions/runs/31532319231)|14|12|18|17|15|25|23|21|24|35|
|[#2495](https://github.com/pallets/flask/actions/runs/31542886842)|15|12|17|18|20|20|29|17|22|35|
|[#2497](https://github.com/pallets/flask/actions/runs/31965051447)|14|14|15|14|16|25|25|19|18|27|

各列两两相减，先合计五行，再分别扣一行。45 个组合中，40 个每次严格同向，4 个有反向，1 个只遇到零而无反向。以 3.12 减 3.11 为例，五行差为 −4、−5、6、5、1 秒，累计 +3，依次删除后为 +7、+8、−3、−2、+2。第三行的 [3.11](https://github.com/pallets/flask/actions/runs/31532319231/job/93915093908) 与 [3.12](https://github.com/pallets/flask/actions/runs/31532319231/job/93915093841) 时间重叠，两者不能相加作墙钟。

单看按时序加入第五行，前四行累计已有方向的 42 个组合都没有反转，其余 3 个原本持平。未另选窗口追求反转。这些组合共享作业，时间只到秒，未控制缓存和执行机，只能核算公开记录中的方向，不能估算失败成本、重复材料效应或 Nivri 的速度。

## B8、B12 · 哪一件即便大幅缩短也不改变在途时间

**先排除口径相同、来源不同的数字。** [交接后的算例](https://github.com/jhrlovexh-del/nivri/pull/44)中 10 秒与 12.25 秒恰好也差 22.5%。[临时材料](https://github.com/jhrlovexh-del/nivri/blob/121e3cb/tests/test_receipt_review.py#L128-L156)只造一对，[程序检查](https://github.com/jhrlovexh-del/nivri/blob/121e3cb/tests/test_receipt_review.py#L270-L292)固定回信并改变受理时刻。这些值不能填进原机四对。另查从交接到本草稿基线的历史说明，未见可绑定到该批的两臂发出数或分组余量。

### 本工程的原始并行记录

[同期说明](https://github.com/jhrlovexh-del/nivri/blob/1fa3600/docs/receipt-review.md#L75)记录每秒 100 刻度，截点 3689。下表来自另存的三行观测。起点读 Linux [进程状态第 22 项](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html)，减最早启动值。每轮先取 [CLOCK_BOOTTIME](https://man7.org/linux/man-pages/man3/clock_gettime.3.html)，再查状态。进程消失、被替换或进入僵尸状态时写入该轮取时。它不保证是实际退出时刻，半秒轮询间隔也不能当作误差上界。

|原行|相对起点|首次判定已结束的轮次取时|截至 3689 的长度|整行长度|单独去掉该行减少的覆盖|
|---|---:|---:|---:|---:|---:|
|一|0|5380|3689|5380|0|
|二|2692|7334|997|4642|0|
|三|0|8942|3689|8942|1608|

起点和轮次取时为原始刻度，后三列均按半开区间复算。到书面截点，累计 8375，覆盖 3689，对应 [83.75 和 36.89 秒](https://github.com/jhrlovexh-del/nivri/blob/1fa3600/STATUS.md#L16)。两处文字同源。三行记录印证起点和后续观测，未单独保留 3689 的采样行。同期三份输出文件相对创建时间约为 0、26.918、0 秒，末写约为 53.194、73.142、89.243 秒。仅作旁证，不据此绑定进程身份。

算到三行各自终点，恰有一、二、三项重叠的长度分别为 1608、4646、2688 刻度。各算一次为 89.42 秒，按重数相加为 189.64 秒。第二行长 46.42 秒，全部落在第三行内。若其他区间固定，即使移去第二行，在途时间也不会减少。第三行最多能独自减少 16.08 秒。移除只是检验上限，未取消实际工作，不能报节时、人工或外部四对成绩。

### 在原机筛选单件改法

仅适用于改一件新流程、该件起点不动、终点提前且其他任务的起止都不变。若节省会传导到后续任务或改变排队，须另取联动证据。对受理前提速，只有能证明实际回件也会提前时才可把缩短量当作回件提前量。

把下面代码**接在路径三的 bounds.py 末尾**。沿用已核实的八件时点与同一个相对原点。每件必定覆盖的区间取最晚开始至最早结束，倒置时为空。可能覆盖取最早开始至最晚结束。候选某件即使缩至零，其他件的必有区间仍在。用这些区间的并集减去通常流程可能覆盖的并集，就得到改后覆盖差下界。该件可能区间中未被其他件必有区间覆盖的长度，就是单改这一件可减少的覆盖上界。累计差下界另算。单位均为微秒。

~~~python
def covered(windows):
    total = 0
    right = None
    for start, end in sorted(windows):
        if end <= start:
            continue
        if right is None or start > right:
            right = start
        if end > right:
            total += end - right
            right = end
    return total

windows = {"B": {}, "C": {}}
for row in rows[1:]:
    if row[2] not in ("M", "U"):
        lo, hi = map(number, row[4:6])
        end_lo, end_hi = map(number, row[8:10])
        windows[row[1]][row[2]] = ((hi, end_lo), (lo, end_hi))

base = covered(outer for inner, outer in windows["B"].values())
base_sum = sum(p["B"]["全程"][1] for p in pairs.values())
for key, (_, outer) in windows["C"].items():
    fixed = [inner for k, (inner, _) in windows["C"].items() if k != key]
    floor = covered(fixed)
    cap = covered(fixed + [outer]) - floor
    remaining = sum(p["C"]["全程"][0] for k, p in pairs.items() if k != key)
    print("配对号、覆盖可减少上界、改后覆盖差下界、改后累计差下界",
          key, cap, floor - base, remaining - base_sum)
~~~

任一差下界大于零，改这一件不足以使两种口径都不慢。等于零可排除两者都严格更快。两者都小于零只表示未排除。改多件时须重新算并集，不能把单件上界相加。还需查质量、返工、实际验收时间和逐组稳定性。原四对未获同批时点，不据此选定瓶颈。

## B8、B12 · 从原库恢复获确认的预览时点

**能补的缺口。** 若原机当时走的是下述路径，保管人可把预览至确认、确认至领取两段单独算出来。它们可以帮助判断派发前是否另有长时间等待。原四对的 started、ack、created_at 不变。若 started 在领取之后，减少这些等待不能缩短该报告中的全程。

1. 先锁定原投递台账中的库和任务号。只在能证明使用当时[本人区默认事务时钟](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/web.py#L76-L96)、[预览后确认](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/owner.py#L186-L225)的直接派工或[草稿转派工](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/dispatch.py#L31-L66)时使用。仅有相同字段不能证明调用路径。[导入](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L136-L159)会保留原值，须另查来源。模拟时间、来源不明或复核子任务不适用。
2. 先按[原发送核对](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/receipts.py#L25-L75)绑定每次请求与原信。旧记录可能没有 mode，不能只筛 orca。只读一致副本，按同库已核实的整数任务号绑定下列查询的 `:job`。需要 SQLite JSON 函数。只在原机查看输出，禁止把编号和绝对时间带出原机。

~~~sql
SELECT id, kind, stamp,
       CASE WHEN kind='handoff' THEN json_extract(payload,'$.deadline') END AS deadline,
       CASE WHEN kind='handoff' THEN json_type(payload,'$.parent') END AS parent_type,
       CASE WHEN kind='handoff_sent' THEN json_extract(payload,'$.claim') END AS claim_id
FROM entries
WHERE (kind='handoff' AND id=:job)
   OR (kind IN ('handoff_claim','handoff_sent') AND ref=CAST(:job AS TEXT))
ORDER BY id;
~~~

3. 严格要求按序各一行，第一行 parent_type 为文本 `null`，第三行 claim_id 等于第二行 id。第一行的 ref 是待办材料号，重派可复用，不是本次任务号。任一项不符合就留待核，不挑其中一条。三个 stamp 分别为确认事务 J、上文的领取事务 A 和绑定事务 B。
4. 读取第一行的期限 D。[期限生成](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L234-L271)使用获确认的预览时间加[半小时](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L15)，故预览事务 V = D − 1800 秒。直接按原 UTC 秒值检查 0 ≤ J−V < 300。无回拨时还应有 J ≤ A < D，依据[过期判断](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L138-L146)及[领取条件](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L306-L323)。不满足先核版本、时钟和映射。
5. [取时截到秒](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L20-L21)，[每事务取一次](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L80-L100)。两端最大校时误差合计 e 秒，记录差 d 秒，对应实际间隔保守界为 [max(0,d−1−e), d+1+e]。分别算 J−V、A−J。合计直接用 A−V，避免重复放大中点误差。含闲置，不能折算人工分钟，也不能恢复未获确认的预览。

~~~text
批内行号,原配对号,臂,路径证据,绑定通过,时钟证据,预览至确认秒界,确认至领取秒界,预览至领取秒界,是否早于原计时,待核原因
~~~

仍对账十次投递、九件原件。原四对八件逐件保留，另两次单列。报告每段两臂均可核的原对数。未齐时不以子集代表四对。若原件未找到或不能证明上述路径，只写未知。当前未取得原机分段，仍用通常流程。

## B8、B12 · 同一份公开记录为何会得到相反的节时结论

[Shen 与 Tamkin 的主研究](https://arxiv.org/pdf/2601.20245v3#page=7)限时 35 分钟，辅助、对照各 26 人。[附录 B](https://arxiv.org/pdf/2601.20245v3#page=24)明确有 51 份录屏标注，辅助组缺一份。[作者公开目录](https://github.com/safety-research/how-ai-impacts-skill-formation/tree/55d2bbadfd3770ef4e1a69fe8d7fa37a29d39618/annotated_transcripts)逐份核得 25、26。与项目原四对无关。按下述方法只读事件和完成状态，不取对话正文。

|复算口径|辅助|对照|辅助减对照的每人均值|
|---|---:|---:|---:|
|全部公开记录，main_task_minutes|579 分 / 25 人|642 分 / 26 人|−91.94 秒|
|限定两题均完成，同一字段|579 分 / 25 人|503 分 / 22 人|+17.78 秒|
|同一批完成者，第一题打开至第二题正确输出|30060 秒 / 25 人|28260 秒 / 22 人|−82.15 秒|

- 按 condition 分组。只在后两行要求 summary 中 task1_complete 和 task2_complete 都为真。对照组未完成第二题的四份记录为 34、35、35、35 分，合计 139 分。仅去掉它们就会改变比较方向。不能把这些时间当作成功交付时长，也不能无声删去。
- 对完成者按 task_id 取 main_task_observations 的 task_start 和 task_completion 四个 timestamp，转成秒。每件各时点唯一且依次非降。顺序作差为第一题、任务间隔、第二题。辅助三段合计分别为 14008、1727、14325 秒，对照为 13587、1165、13508 秒。各自相加核对首尾差。
- 同批完成者用分钟字段乘 60 再减首尾差，每人平均余量为 187.20 和 87.27 秒。余量差约 99.93 秒，足以改变方向。没有依据把这段余量定名为返工或等待模型。[表 5](https://arxiv.org/pdf/2601.20245v3#page=25)区分正确输出与提交。第二题有唯一提交事件且不早于正确输出的两组各 21 份，不能给其余记录补写提交时点。

[原论文第 11 页](https://arxiv.org/pdf/2601.20245v3#page=11)未得出确定的加速或减速结论。表内为公开标注的描述性重算，不据完成者子集作因果推断。对本项目，先固定投递分母和终点，另列完整配对及验收。只有看到改动前后同等质量、同一时间口径与返工凭据，才讨论提速。

**B9、B10 与单列 X6。** [主研究第 9 页](https://arxiv.org/pdf/2601.20245v3#page=9)报告辅助组随后测验均分低 4.15 分，满分 27，折合约 15.4 个百分点。任务事件表不能复算该测验分差，也不能逐人验证无提示作答。不能从正确输出推定独立掌握，缺同人延迟新作不能给 X6 分。

## B8、B12、C6 · 能否先用原库判断在途是否重叠

**先查来源。** 仅适用已证走过下列发送路径、起点 t0 位于发送调用内、原信创建 t2 早于首次保存事务的原件。按前文核对原四对，缺件和未配件另列。保管人可在原机完成以下核对，不必先誊写绝对时间。若 t0 包含更早准备或终点含人工验收，不能用本段排除重叠。

1. 对每件核实同库同一请求的[领取、发送、首次回件、来源](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/receipts.py#L36-L75)。四行 entries.id 分别记为 a、b、h、p，小写字母只指行号。按上文的 :job 在原机只读副本上补查后两行。

~~~sql
SELECT kind, id, stamp,
       CASE WHEN kind='handoff_transport' THEN json_extract(payload,'$.receipt') END AS receipt
FROM entries
WHERE kind IN ('handoff_reply','handoff_transport') AND ref=CAST(:job AS TEXT)
ORDER BY id;
~~~

2. 各一行且 a < b < h < p，receipt 指向 h。[当场保存](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L222-L232)和[原信恢复](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L319-L328)均紧接着[写来源](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L104-L124)。按[原版写法](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L69-L104)，两行 stamp 应相同。确认同一连续追加史，无分叉、删改、导入、手填编号或触发器，行号未触顶时，[默认编号](https://www.sqlite.org/autoinc.html)还要求 p = h + 1。只查这两行相邻。异常则暂停推断，先查版本与来源。
3. [发送调用](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/orca_handoff.py#L158-L192)晚于 a 提交，早于 b 入库。若前一件 b 小于后一件 a，可定两次发送先后。若前一件 h 也小于后一件 a，前件原信已到才领取后件，两段在途必不重叠。反过来不成立，领取可早于发送，回件保存也可能滞后。
4. 每臂四件按 a 排序，只查三处相邻 h 与下一个 a。都通过，则该臂覆盖时长 W 等于同口径未舍入累计 T。两臂各自通过仍可能跨臂重叠。八件合排七处也都通过，方可据此排除跨臂重叠。

**相邻检查未通过时仍能算界。** 每臂按行号扫过四个 a 和四个 h，从零开始，遇 a 加一，遇 h 减一，峰值 m 是实际并发数上界。每个在途区间均含于对应的领取至保存区间，所以 T/m ≤ W ≤ T。有逐件时长下界时，再枚举四件的所有非空子集。按第 4 步只保留可确认互不重叠的子集，取这些子集的时长下界之和的最大值 S。即使另几件之间是否交错未知，W 也至少是 S。

在同一批次、同一起止口径并计入舍入和校时误差后，新流程的 max(S，累计下界/m) 若仍高于通常流程累计上界，则同臂并行也无法使覆盖时间追平。否则待核。复核人只需报告各臂适用件数、来源检查结果、m 和覆盖界，行号留在原机。跨库行号不得直接排序。**尚未取得原八件同库序列及时间界，不能由约 22.5% 倒推并发、瓶颈或节时。继续通常流程。**

## B8、B12、C6 · 比较速度前先核事件构成、分段和显示精度

**一份真实原表，三个不同的问题。** [英国政府 FIRE1001 工作簿](https://assets.publishing.service.gov.uk/media/6ada2bb9b62d80a107bc5c02/FIRE1001.xlsx)的封面日期为 2026 年 10 月 28 日。取 Data - annual 的 England、Primary，限 2010/11 至 2025/26 全部 16 个完整财年，排除尚未结束的 2026/27。D 列是纳入件数，E 为全程，F、G、H 为三个分段。时长按底层天数乘 86400 得秒，保留原值到最后一步。以下是公开统计复核，不是 Nivri 实测。

1. **当时发表了什么。** [旧公报第 4 页](https://assets.publishing.service.gov.uk/media/5c3e4078ed915d50d517cd03/response-times-fires-england-1718-hosb0119.pdf#page=4)说 2017/18 为 8 分 45 秒，和上一年相同。此引用成立。[修订说明第 21–22 页及表 4](https://assets.publishing.service.gov.uk/media/5e1e0202ed915d7c4567a71a/response-times-fires-england-1819-hosb0120.pdf#page=22)说明把仅有热损或烟损的事件纳入后，2016/17 和 2017/18 的全体 Primary 均少 7 秒。现表 Notes!A2 确认纳入，FIRE1001!I7、J7 均显示 8 分 38 秒。这 7 秒不能归功于工作变快。
2. **同口径下是否持平。** Data - annual 的 E1339 与 E1562 换算为 518.075522208、517.993649568 秒，后期约少 0.081873 秒。显示到整秒看不出差别。下列各类件数和均值来自总行下的四行，供复算。小数位用于核算，不能推断设备测时精度。
3. **两期构成相同会怎样。** 令每类权重等于该类当年件数除以当年总件数。每年四类件数之和都等于总数，按原权重回算的均值与总行差均不足 0.000001 秒。逐类算后年均值减前年均值，再把这些差分别按前一年或后一年权重相加，得 **+0.330072 秒、+0.379092 秒**。两种固定权重都与总行的下降方向相反。全表 15 次相邻比较中仅这一处两种权重均反向。换权只用来判断结论是否依赖构成，不能解释成真实发生的另一轮工作。

|类别|2016/17 件数|均值秒|2017/18 件数|均值秒|
|---|---:|---:|---:|---:|
|住宅|29368|466.396874208|29771|468.071324352|
|其他建筑|15319|509.664056256|15170|506.712767904|
|其他户外|5051|639.969291936|5278|646.695318528|
|道路车辆|17760|576.119911392|17086|575.238244320|
|合计及原表均值|67498|518.075522208|67305|517.993649568|

**分段不能倒填。** 16 年中，逐段取最近整秒后相加，有 4 年比全程取整少 1 秒，2 年多 1 秒。2023/24 第 2903 行全程 543.354407 秒，三段约 84.734879、90.892126、367.646537 秒。取整后 543 对 544，未取整时全程仍比分段和大约 0.080865 秒。来源未解释的余差单列，不强行归给某一段。

### 原机保管人如何用这条证据

- 先按原配对锁定八件和各自所属材料组，每对恰有一件通常和一件新流程。各件同权时，两臂各组件数必然相同。每组两臂分别求均值，乘相同组内对数后再合计，应还原原两臂累计。若相合，单靠两臂材料占比不同不能解释约 22.5% 的差距。若不相合，先查漏件、错挂、选择性剔除或权重变更。重复材料是否主导结论另按逐组剔除检查。
- 若仅剩工作簿，在只读原件中查[日期系统](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.workbookproperties.date1904?view=openxml-3.0.1)、格类型、原值、显示格式、公式与缓存。分清绝对时点、当地时间、纯钟面、时长和计量单位。不能为时区不明的序号补 UTC，也不能按日期偏移换算时长。没有日期和跨日证据时不靠钟面补一天。
- 仅当独立凭据确认按最近整秒取整且无其他误差时适用下表。每次取整误差最多半秒。若只是显示取整但底值还在，直接用底值。若曾截断或时钟误差未知，回到原时点区间，不沿用这些上界。

|原四对八件仅剩的取整量|新减通常的累计差误差上界|
|---|---|
|各件全程时长各取整一次|4 秒|
|各件起止时点分别取整后相减|8 秒|
|只有中间受理时点取整，两端完整|前后段各 4 秒，方向相反，全程不受影响|

若能核实的全程差额大于对应上界，单靠这项取整无法消除差距。只知道约 22.5% 时，不能据此断言差额多少秒。尚未取得原四对工作簿或逐件时间，继续通常流程。

## B8、B12 · 能否从预算到期时间找回预览记录

**先判适用性。** 只核原有资料，不补造日志。用途是核对事前时间额度及派工引用。预算预览、派工预览、实际发送分开。不要将此处的时间填入 t0、t1、t2。

1. 原机保管人核同一来源、工作区、写入版本与实际入口。限[交接版预算写入](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/owner.py#L46-L74)及同逻辑，要求有原始预览确认路径的独立凭据。取项目、节点、版本、角色和原任务实际选入的预算号，找到本人区对应的 remember。仅有同项目、相同分钟数、固定确认文字或同一天都不够。停用本身不生成新的到期行。
2. 确认使用[默认 UTC 整秒事务时钟](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/store.py#L70-L100)。排除定制时钟、代填、演示和来源未核实的导入。令 C 为该条 stamp，U 为其 until。按[当时写入](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/learning.py#L102-L112)，U 等于获确认的预览事务取时 P 加整数天 d。[确认入口](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/owner.py#L186-L226)要求 0 ≤ C−P < 300 秒，也有独立的进程计时限制。
3. 以整数秒取差 S = U−C。只在 S > 0 时算 `d = (S + 86399) // 86400`，再求 `P = U − 86400 × d 秒`。因为确认窗口小于一天，向上取整只可能得到一个天数。要求 1 ≤ d ≤ 730 且 0 ≤ C−P ≤ 299 秒，另与原期限选择和预览凭据核对。不满足则查错行、时钟或异版，不把越界值裁到边界。
4. [早期写法](https://github.com/jhrlovexh-del/nivri/blob/8a1fc0c/nivri/learning.py#L80-L90)直接在写入事务取时加天数，也会算出 C−P 为零。[实际工程的知识层替换](field-evidence.md)同样如此。公式只能核对已知路径，不能反向证明曾有预览、本人点击或提交完成。只带出可核件数、相对秒差及缺件原因。

**先排不可能的绑定。** 对无父任务的原派工，若是[锁定题面路径](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/wire.py#L35-L52)，禁止附加 memory_ids。题面本身可以合法写到时间，不能因此判定选入了某条预算。若原始未锁定任务明确选入该预算，另查[引用有效性](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/references.py#L9-L15)和[首次保存回执](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L343-L348)。在这一路径下，原库首次成功写入回执的事务取时 H 应满足 H < U。到期当秒已[转入待核](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/learning.py#L33-L36)，[引用失效](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L64-L72)会使[任务不再可交](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/handoff.py#L111-L118)。重交同一答复可能只返回旧编号，不能用重交时间。满足不等式仍需查停用、节点变化和原件。它不说明实际投入、等待或节时。

| 原机逐件填，原号留当地 | 入口与时钟可核 | 题面锁定或原选入依据 | S 秒 | d 天 | C−P 秒 | U−H 秒，仅适用时 | 冲突或缺件 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 原对号及流程 | 待核 | 待核 | | | | | |

尚未取得原四对的对应原行。不能据此推定它们采用哪个入口，继续通常流程。

## B8、B12 · 速度改善后，什么证据足以撤回改动

**真实撤回记录。** Django 将 UTC 对象换成另一实现。原提交者的[计时记录](https://github.com/django/django/pull/9484)针对一次 timezone.now 调用。改动前 2.77 微秒，改动后 937 纳秒。同为七轮，前者每轮十万次，后者每轮百万次。统一成每次纳秒，按所报均值算 (2770 − 937) ÷ 2770，约少 66.17%。不同内循环次数不能直接比整轮时长。没有逐轮原始时间，不能复算配对离散程度或推广到完整请求。

1. [合入时](https://github.com/django/django/blob/27ca5ce19f5f184018a61611c1bc319113b1d107/django/utils/timezone.py#L54-L79)，utc 常量换了对象，默认时区函数仍调用 pytz。下游[报告兼容性问题](https://github.com/django/django/pull/9484#issuecomment-399169042)后，[原工单](https://code.djangoproject.com/ticket/29514)指回使用方。问题是默认 UTC 时区与原常量不再是同一对象，不能据此说两边时钟读数不同。
2. 项目先[撤回主线改动](https://github.com/django/django/commit/2ec151e35da93047acfeea1b79c27010f2cb8594)，再[回移撤回](https://github.com/django/django/commit/3a6040246f16f92c7a45e606822d6940d94eae2a)。按 [PyPI 2.1](https://pypi.org/pypi/Django/2.1/json) 公布的 SHA-256 核 wheel，读出 django/utils/timezone.py，与 2.1 分支撤回提交的文件逐字节一致。[发行版](https://github.com/django/django/blob/2.1/django/utils/timezone.py#L55-L77)恢复原常量。这里核了原报告和发布结果，未重新跑性能试验。
3. **对原四对的具体用法。** 先锁每件交付必须保留的事实、依据和适用范围，再对照两个流程的实际原文。有质量损失时记录何处退化和谁据此决定回退，仍保留实测速度。一个调用的收益不能抵销其他环节的成本，也不能抵销关键质量损失。此案的时间和比例不进入本项目台账。

目前原四对只掌握新流程约慢 22.5% 的交接结论，分段、人工净投入和改动后实效仍缺。保留通常流程。

## B8、B12 · 四对里谁先发，足以改变保留通常流程的决定吗

**先取顺序，不取正文。** 保管人在原机对四对各填一行。先核同一批、原有配对与同一计时起止。两种顺序分别指新流程先发、通常流程先发。[旧清单处理](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L113-L158)的 order 只标列序，candidate_first 只数新流程严格早开始的对数，同刻也落在余数里。先确认 started 记录的是发送且时钟可比，另查发送事件或上文同库 b 早于另一件 a 的证据。清单先后、受理先后都不足以认定先发。并列、冲突、缺证保留待核，不得删对。

|本地对号|材料代号|先发流程|独立依据及时间精度|对应剔除行|剩余对数|需另取的差值及单位|
|---|---|---|---|---|---:|---|
| | | | | | | |

**取数顺序。** 只用同一份旧报告 sensitivity 里的累计差。D 取 all_pairs.elapsed_ms，Rᵍ 取 leave_one_out 中去掉材料 g 后的 elapsed_ms，均为新减通常，单位毫秒。保留原始清单顺序，按有效配对键首次出现建组，过滤未成对者，再按留下的对中[材料首次出现顺序](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/nivri/replication.py#L57-L79)定位各剔除行。核对剩余对数，顺序遗失不能靠数值猜配。剩三对时 D−Rᵍ 才是原来那一对的差。不能代入覆盖时长、分段比例或约 22.5%。

为查先发构成是否影响方向，把两种顺序内的**每对平均差**各取一半，记作 M。M 只作敏感性分析，原四对累计仍照报。

|四对已核先发数|还要查什么|复算与结论边界|
|---|---|---|
|2 比 2|全组只需 D|M = D/4。等权不会改变原方向。|
|1 比 3 或 3 比 1|少数顺序那一对的差 x。若独占材料 g，取 Rᵍ 即可|M = [x + (D−x)/3]/2 = (D+2x)/6。原 D 正时，只有 x ≤ −D/2 才能使 M 不大于零。独占时等价于 2Rᵍ ≥ 3D。|
|4 比 0 或 0 比 4|另一顺序没有观察|M 未知，不用猜值补齐。|

若只知 1 比 3 且四个材料各一对，不能定位少数对，可直接报范围 (3D−2最大余量)/6 到 (3D−2最小余量)/6。若有精度区间，求下界用 D 下界和余量上界，求上界反之。范围跨零就不能定方向。不要从同一报告的互推值声称得到独立佐证。

**删一组后还能比较吗？** 先查两种顺序是否各跨至少两组。1 比 3 时删去含少数对的材料必定失去一种顺序。即便旧报告 time_direction_stable 为真，仍缺这次比较。两种顺序各跨两组时，原分布必为 2 比 2。

- 四组各一对。去掉 g 后，与 g 同顺序的另一对 h 独占一半权重，重算为 (Rᵍ + D − Rʰ)/4。
- 两组各两对。每组都含两种顺序，去掉 g 后为 Rᵍ/2。
- 三组为两对、一对、一对。双对组含两种顺序。除余量外仅再取该组任一对的有符号差，另一对由该组差减出。每次删组后重算两个顺序各自的均值再取半和。

填好的表和余量只留原机。原批 D、先发分布及可定位的剔除行尚缺。即使 M 不大于零，也不能排除材料、队列、成员差异，不能证明改动有效。保留通常流程。

## B8、B12、A3、B2 · 原报告只剩文字，怎么排除用错版本

本项目确实遇到过来源行号变动。工程档案中的对账提醒引用[交接版 149–153 行](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L149-L153)。本次重查，[当前同一行号](https://github.com/jhrlovexh-del/nivri/blob/5de765f/scripts/review_receipts.py#L149-L153)已在算区间并集。原五行移到 [220–224 行](https://github.com/jhrlovexh-del/nivri/blob/5de765f/scripts/review_receipts.py#L220-L224)，逐字节一致。后段仍由总时长减前段，不能作为独立时间证据。提醒本来限定了用途，因此保留。变的是上游每件时长精度。

保管人先查保存时的命令、脚本修订和未经编辑的输出。仅对本仓可查历史中由原脚本直接生成、已有有效配对的报告，按下表筛掉不相容的版本。不能只靠一个特征认定唯一版本。

|原件还留着什么|可排除什么|仍须查什么|
|---|---|---|
|旧式总耗时说明，三位小数|单凭三位不能排除后来版本。早期[每件先取整毫秒](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L82-L83)，新版本遇到相关合计均为整毫秒也可显示三位。|逐件时点和实际生成版本。不可用小数位数倒推时钟分辨率。|
|出现“持平需节省”|[增加持平说明](https://github.com/jhrlovexh-del/nivri/blob/121e3cb/scripts/review_receipts.py#L207-L221)之后才有，不能当作交接版当时的原生输出。|是否后来离线复算。没有这句时还需查是否满足触发条件。|
|全量配对报告含 covered_ms 和 shared_ms|[加入在途并集](https://github.com/jhrlovexh-del/nivri/blob/1fa3600/scripts/review_receipts.py#L193-L207)之前的原脚本不会写这两列。|分开逐件累计与覆盖时长，不能按相同单位互换。|
|说明中总秒数有六位或九位小数|[微秒版](https://github.com/jhrlovexh-del/nivri/blob/67c4eb9/scripts/review_receipts.py#L205-L223)可有六位，[纳秒版](https://github.com/jhrlovexh-del/nivri/blob/739dda4/scripts/review_receipts.py#L252-L284)可有三、六或九位。六位不能唯一定位微秒版。|显示位数由多列合计共同决定，不能只看某一列末尾有几个零。|

后来的输出可能仍来自同一批原件。新旧报告必须先核批次与生成时点，不能算两批独立观测。原四对的生成文件仍缺，约 22.5% 只作交接结论，保留通常流程。

## B8、B12 · 本项目两份真实增量核对结果覆盖了哪些时间

单列 X1、X2 的工程依据。取[这段连续工作](https://github.com/jhrlovexh-del/nivri/compare/fef1cfe...ed0de77)中保留同一批本机命令时刻的十次增量。逐轮以实际前后提交为界，按路径、目标文件对象号、增加行、删除行对照本地结果和当时保存的远端增量表。三份文档共 25 处文件变动，四列逐项一致，累计新增 652 行，未发生删除。这个范围不能证明有删除、改名或冲突时也一致。双方依据同一仓库，不能算独立盲评。

按每次调用的启动和退出记录配对，假定同轮墙钟连续。十轮增量提交列表与变更路径这两条命令，各自用时之和合计 79,739 微秒。从前一条启动至后一条退出合计 114,571 微秒，中间相差 34,832 微秒。前一项已含在后一项中，两者不能相加。两者都没有覆盖后续逐文件核对。另一段从父列表命令退出至增量列表命令启动共 5,816,821 微秒，夹有服务查询和本地处理，不能全算网络时间。

这批原件能核两种输出的一致范围，缺两条完整可替代路径的独立计时与费用，不能据此节省任何工时。与外部原四对分别记账，保留通常流程。

## B8、B12 · 去掉两条核查命令能省多少

沿用上节十次推送，逐个提交核对 Git 提交者时间 C、[分支活动](https://github.com/jhrlovexh-del/nivri/activity)时间 A、本地技术记录中同一提交号的事务取时 S。按提交先后，单位秒。C 用 Git 的 %ct，不能用作者时间。S 是[截到整秒的事务取时](https://github.com/jhrlovexh-del/nivri/blob/da7e194/nivri/store.py#L81-L100)，还未提交事务。

|记录差|5972fc9|d7b074b|d652086|5ff29ae|7e3593d|69a4d02|2609c85|c3ecfe8|5de765f|ed0de77|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A−C|295|223|217|220|219|231|211|219|231|237|
|S−A|26|4|3|4|7|5|4|3|5|5|
|S−C|321|227|220|224|226|236|215|222|236|242|

两段相加消去服务端时钟，十次共 2,369 秒。第六次在 [Alpine](https://github.com/jhrlovexh-del/nivri/blob/69a4d02/docs/field-evidence.md#L929) 写入，单列 236 秒。余九次记录差 2,133 秒，不能全部算成测试、服务耗时或用户等待。

**核查有无越过终点。** 九次执行顺序都是等两条命令返回，再开登记事务。最后一条命令退出时间减 S，按上表顺序跳过第六次，单位微秒，依次为 711366、398282、928683、419149、728397、810949、567195、−4667、257727。八个正值都不足一秒，[取时丢弃小数](https://github.com/jhrlovexh-del/nivri/blob/da7e194/nivri/store.py#L20-L21)即可解释。不能据此认定先登记后核对。

**决定保留核查。** 假设同机时钟连续、提交日期未改写、两端均向下截秒。每次从记录差减一秒，再补回上述正差，得到九次总区间下界 2,128.821748 秒。对应的两条命令含空档合计 0.106825 秒。即使这段全部省掉且其余不变，也不到总区间的 0.0051%。尚未量到的逐文件检查不在这项上限内。时钟假设不成立时仅保留记录差。

**下一次按同一口径事前估计。** 本段首次提交到技术库取时，按九次中位数预计 226 秒。以实际 S−C 减 226 报偏差。超出既有最大值 321 秒先查等待环节，失败未写入就保留缺口。此处没有原四对的新时点、挤占或费用证据，继续用通常流程。

### B8、B12 · 事前估计与本次记录

[估计首次写入的提交](https://github.com/jhrlovexh-del/nivri/blob/e1dc9f8/docs/field-timing.md#L697-L704)对应 2026-12-19 UTC 的 C 21:50:02、A 21:53:32、S 21:53:36。按完整提交号核分支活动与技术库。两段记录差为 210 和 4 秒。合计 **214 秒，实际减预计为 −12 秒**，落在九轮历史最小值 215 秒之下。单次低于预估不能证明改法有效，本次没有更换核查方法。

另取本机单调钟，按相邻命令前后记录做差。全量检查的外层区间 206.310 秒。其后至推送前 1.958 秒，推送前至拉取前 1.781 秒，拉取前至开始核对分支活动 1.973 秒，核对分支活动至登记命令返回 2.086 秒。后者已越过 S。其后 17.146 秒还包括逐文件比对、恢复与复验，在估计范围外。单调钟区间与整秒差端点不同，不能相加。未量到使用者等待、被挤占的任务或原四对，继续保留通常流程。

## B8、B12 · 实际交接中哪一段占时最长

只查 [36b2996](https://github.com/jhrlovexh-del/nivri/commit/36b2996) 正常交付中的一次工程恢复。事前把当前清单循环和递归核查前件分别设为观测段。完整判据保留，未为计时重复执行。下面是同一台机器的单调钟相对值，单位纳秒。零点是登记命令返回后的记录时刻，UTC 2026-12-19 22:27:34.542921。原始工程日志留在库外。

|时点|相对值|
|---|---:|
|登记后|0|
|外层复验命令前|6,523,525,721|
|本层清单开始|6,567,092,176|
|本层清单完成|7,293,131,858|
|进入历史复验|7,303,722,046|
|历史复验返回|25,918,480,932|
|外层复验命令后|26,601,484,166|
|恢复复验收尾|26,640,265,698|

**复算。** 历史段为退出减进入，得 18.614759 秒，约占全段 69.9%。本层清单 0.726040 秒。外层命令耗时减去这两段，余 0.737160 秒。全段再减外层命令，余 6.562307 秒。四项互斥，只在最后转秒取六位小数。结束 UTC 22:28:01.183186，墙钟差与单调钟差相差不到一微秒。外层边界含打点和进程启停，不能解释为纯计算时间。

**决定。** 优先检查历史复验中重复读回的必要性，保留原件、逐层摘要、恢复一致性和旧判据。即使把本层清单耗时全部降到零，其余不变也只能少约 2.73%。不能把整个历史段算成可省。上述区间起于登记之后，既不含此前全量检查，也不能回答本人被占用多久。原四对继续使用通常流程，按页首原机清单取证。

## B8、B12　同一项文档交付，什么时间才算完成

B8、B12 记录同一事项的真实日历时长，B11、C6 用改前改后原件判实际采用。未在本项目可查 Markdown 历史搜到案号与评审号。公开后不再作为盲题。这是外部实例，不能填本项目原四对，不能换算人时、模型耗时、费用或 Nivri 成绩。

[工单 #38455](https://github.com/github/docs/issues/38455) 由 [PR #38603](https://github.com/github/docs/pull/38603) 明确 Fixes。日期为 2025-05-29，原时间为 UTC 整秒。起点采用[工单时间线](https://api.github.com/repos/github/docs/issues/38455/timeline?per_page=100)对 Copilot 的 assigned。同名 PR 内分配在 11:28:08，还同时分配给用户，不能代替工单。

|端点|时刻|距上一端点的秒数|
|---|---|---:|
|工单派给 Copilot|11:28:03|—|
|首轮开始|11:28:10|7|
|首轮结束|11:39:00|650|
|第二轮开始|15:08:44|12584|
|第二轮结束|15:17:23|519|
|用户账号批准|15:22:27|304|
|PR 合入|15:43:12|1245|
|工单关闭|15:43:13|1|

两轮平台区间 1,169 秒，派至关闭 15,310 秒。首轮结束至再启动包含评审前后其他阶段，不可算作人在工作或纯排队。[当时的官方说明第 29–37 行](https://github.com/github/docs/blob/574274f4f4d9f0fc65774590035b61c0e519d094/content/copilot/using-github-copilot/coding-agent/reviewing-a-pull-request-created-by-copilot.md#L29-L37)说明决定开新会话才会出现开始事件，留言未必触发。API 实际字段为 copilot_work_started 和 copilot_work_finished，不据此判工作质量。此处没有会话内部计时。

1. [初始提交](https://github.com/github/docs/commit/a7d2c92ae0387b63b81d878b9973b5db7bcb2f94) 11:28:06，0 文件。开 PR 为 11:28:07。[首个实质提交](https://github.com/github/docs/commit/fce41e02ba6c8d64ca74b1c170b5470dbb34770a)在 11:37:37，排序文档增加 46 行、删除 1 行。提交时间不是首次有人看见的时刻。11:38:52 首次请求审阅，早于首轮结束 8 秒。11:49:17 切入待审，11:50:18 机器人留评。
2. [用户账号评审](https://github.com/github/docs/pull/38603#pullrequestreview-2878597447)的首末行内意见创建于 14:56:52 和 15:08:21，提交为 15:08:34。16 条的 original_commit_id 均为首稿，当前 commit_id 均为[返工稿](https://github.com/github/docs/commit/c912567071e73101ab2b730fe61e2fa460fff0bf)，提交时间 15:14:12。按 original_line 找回要求删的 8 行及建议替换的 8 行，每条原文在首稿各出现一次，返工稿均不再出现。8 条建议新行逐字进入新增差异及返工稿。可核的[删除](https://github.com/github/docs/pull/38603#discussion_r2114148328)和[替换](https://github.com/github/docs/pull/38603#discussion_r2114154857)例。收到建议不等于独立形成正确解答。
3. [时间线](https://api.github.com/repos/github/docs/issues/38603/timeline?per_page=100)仅有 4 个 reviewed，[评审](https://api.github.com/repos/github/docs/pulls/38603/reviews?per_page=100)共 20 个。用[行内回复](https://api.github.com/repos/github/docs/pulls/38603/comments?per_page=100)的 in_reply_to_id 和 pull_request_review_id 对回，额外 16 个正好为机器人对上述 16 条意见各一次回复。批准账号与提出意见的账号不同。账号类型不证明没有辅助。
4. [合入提交](https://github.com/github/docs/commit/574274f4f4d9f0fc65774590035b61c0e519d094)时间与加入合并队列同为 15:33:37，早于 merged_at 575 秒。交付文件对象 313df0a8a220426143412b0daf1885d10115a984 与返工稿一致。未核线上发布或使用者验收。

**如何复算和决策。** 锁定工单、关联请求和时区后，逐段相减并核总和。两轮区间外还剩 14,141 秒。其中 12,584 秒落在两轮之间。即使只把这两轮平台工作区间耗时降为零、其他间隔完全不变，这个案例最多减少 1,169 / 15,310，约 7.64%。这是算术上限，未作提速试验。首次请求审阅已和工作区间重叠，不能把两段耗时直接相加。不同接口仍属同一平台。

原机复核先看四对各自的派发、受理、原信和可选的首次可读、验收端点是否齐备。若只有提交时间，保留缺口。不得把本例的工作开始套作原机受理，把合入套作回信，或把上述占比乘进原四对。仍按慢约 22.5% 的现有观察保留通常流程。

## B8、B12、C6　关单与交付的先后要查实物

[同一菜单修正的五份发行物](field-evidence.md)能核同一目标何时已经可获得。按[公开发行记录](https://api.github.com/repos/microsoft/PowerToys/releases?per_page=25)的 published_at 排序，排除草稿和预览，时间均为 2026 年 UTC。此处仅比较四个相邻公开节点和[关单时刻](https://api.github.com/repos/microsoft/PowerToys/issues/40775)。限定 x64 用户包，逐件核过对应资产的创建和更新时间都早于公开时间。

|事件|日期与时刻|相对关单的秒数|两库的巴西葡语资源|
|---|---|---:|---|
|[0.101.2362.0](https://github.com/microsoft/PowerToys/releases/tag/v0.101.2362.0)|08-25 08:34:52|−5,707,164|Nova+|
|[0.102.2933.0](https://github.com/microsoft/PowerToys/releases/tag/v0.102.2933.0)|10-21 07:45:57|−785,299|Novo+|
|[0.102.3001](https://github.com/microsoft/PowerToys/releases/tag/v0.102.3001)|10-27 10:10:02|−258,254|Novo+|
|[协作者回复并关单](https://github.com/microsoft/PowerToys/issues/40775#issuecomment-6519918185)|10-30 09:54:16|0|此行只记回复|
|[0.102.3101 热修](https://github.com/microsoft/PowerToys/releases/tag/v0.102.3101)|11-06 09:54:30|+604,814|Novo+|

**复算。** 表内首个符合要求的包比关单早 9 天 2 小时 8 分 19 秒。关单后首个正式包比关单晚 7 天 14 秒。若只看回复后的第一个包，会把本表已能确认的可得时刻推迟 785,299 + 604,814 ＝ 1,390,113 秒。两次发布之间的时差不表示多做了这么久，也没有证据声称维护者承诺的是首次修正。

**原机清单中的首次可读与验收**

- [ ] 若只有回信登记或最终验收点，向前查同一请求的交付记录。逐件核对内容和当时的实际可读权限，区分生成、送达、可读与实际打开。
- [ ] 记录首份满足要求的原件及此前最后一份不满足的原件。若有删改或缺档，单列最早有据时刻，首次可读仍留空。初稿不能给后补内容提前计时。
- [ ] 这些补充端点不改派发、受理与原信的原定义。外部发行间隔不能换算人工或代填原四对，继续保留通常流程。

## B8、B12、C6　发布时间、反馈时间和重开时间

按[原提报账号的三件复验记录](field-evidence.md)，只对同一事件按 UTC 直接作差。

|问题|起点|终点|日历差与限制|
|---|---|---|---|
|PowerToys 托盘入口|2026-01-28 07:04:21 发布|01-29 21:13:17 回复更新|38 小时 8 分 56 秒。回复创建早 48 秒，现存文字用更新时间。不能据此定位用户实际升级时刻。|
|Terminal 初始行数|2021-01-28 18:00:16 发布|01-31 16:28:51 原提报人报告|2 天 22 小时 28 分 35 秒。从反例到 03-30 22:09:24 重开又过 58 天 5 小时 40 分 33 秒。若用重开判首次反证，会漏掉这段已知问题期。|
|GitHub Desktop 后台处理|2026-03-05 14:53:15 合入|03-31 16:19:01 稳定版发布|26 天 1 小时 25 分 46 秒。中间已有预览，未填对方实际使用的版本。|

## B8、B12、C5　交接复核重复读了多少

**本项目工程记录。** 取随下表两次提交分别留存的离线交接包，包中每层复核脚本都对本层清单逐路径读取完整字节并比较摘要，外层覆盖内层，再调用原先的复核。两次完整复核都通过。包只留工程环境，下表提供可复算的汇总，不公开个人记录。本次只算清单指定的文件内容，排除解释器、数据库查询和其他判据自身的读写。

|提交|清单层数|逐层路径引用|按根目录相对路径去重|逐层长度和（字节）|同路径各算一次（字节）|
|---|---:|---:|---:|---:|---:|
|3fcfab5e|22|56,393|4,092|4,638,293,718|268,272,821|
|ede81bc7|23|60,612|4,219|4,909,717,099|271,423,381|

**复算。** 从最外层开始，给每层的清单键加上该层相对根目录的前缀，核路径未越界、为普通文件。相同完整路径在不同层的声明摘要必须一致。每次引用加实际文件长度，另记每个路径首次出现的长度，不合并同内容不同路径。第二包的外层已经覆盖全部内层路径，内层声明又要求读取 4,909,717,099 − 271,423,381 ＝ 4,638,293,718 字节，恰等于前包逐层长度和。最深层的同一路径被列了 23 次。两包相互嵌套，不能当两次独立对照。

**决定。** 第二包这部分重复长度占清单总长度约 94.47%。没有取得这批进程的系统读计数，不能当作磁盘读取比例或可省时间。未核包在整个读取期间不可变，继续逐层核对。不跳过历史业务判据，不跨恢复阶段共用旧读数。下一次正常交接由启动方记录整段用时、进程累计读取和存储层读数，分开判断。原四对时间、费用和质量仍缺原机记录，保留通常流程。

## B7、B8、B12　别把推荐、授权和实付填进同一格

**本项目原始要求。** 初版 e3ea5cb 的验收表第 36 行明确，实际预算、执行许可、模型选择和限额由宿主管理。核过交接版 2be14fae 和工程基线 be53a8f。[外发手册](handoff.md)第 42、81 行仍要求另核费用与宿主权限。本段复核现存记录，不授权任何新调用。

|要判的事|原机可查原件|还缺什么就留空|
|---|---|---|
|推荐几人，预计多少|[人数计算](../nivri/cooperation.py)的 capacity 与[人选](../nivri/team.py)的 plan。每人费用预估为 0 时不会按金额缩减人数。合计是预估乘实际候选人数，无候选时也可为 0|缺少预估不填 0。看到 0 也要查单价与候选人数，不能判定免费或已获授权|
|通知谁，谁实际签署|[阶段推进](../nivri/workflow.py)第 27–35、60–64、102–115 行。库内 route 沿用建项值。第 5 阶段写库后再按 critical 重算，在返回结果更新 route，另给首名候选发通知|缺当次返回值时，不能靠库内 route 还原全部复核候选或上限。通知对象、登记签署角色和实际作者分开查|
|允许使用和实际使用的模型|[转交工具](../scripts/orca_handoff.py)第 127–156、179–192 行。按同库任务号回查 handoff_sent 与 handoff_transport 的请求，再向宿主核对实际请求、会话和模型版本。provider 是目标 agent 标识的摘要|缺宿主模型记录不能凭摘要判同模型。另取事前批准的对象、次数、有效期与金额上限，不用回复反推许可|
|超时或未回信是否花费|[本机启动](../nivri/engine.py)第 320–341 行先登记运行，启动仍可失败。[回复解析](../nivri/provider.py)允许缺模型名和用量|执行端逐件核终态、用量、重试与取消。付款方逐件核账单、币种、折扣、退款或明确的零收费凭据。失败、无回信和无用量字段都不自动填 0|

**只读定位。** 原机保管人在同一来源的只读一致副本上，按实际版本查第 5 阶段。以下 SQL 适用于上述两版。只列轮次、原建议和角色，不输出正文。先按轮次核对，通知数与实际签署数不能相加。更早的 e3ea5cb 通知没有 origin，不能直接套用此筛选。

```sql
WITH p AS (
  SELECT id, ref, payload FROM entries
  WHERE kind='project' AND json_extract(payload,'$.stage')=5
)
SELECT p.id AS round_id, 'stored_route' AS source,
       json_extract(p.payload,'$.route.tier') AS tier,
       json_extract(p.payload,'$.route.estimated_cost_milli') AS estimated_milli,
       NULL AS role, NULL AS result
FROM p
UNION ALL
SELECT p.id, 'review_request', NULL, NULL, json_extract(s.payload,'$.role'), NULL
FROM p JOIN entries s ON s.kind='signal'
 AND json_extract(s.payload,'$.origin')='review_request'
 AND json_extract(s.payload,'$.subject')=p.ref
 AND json_extract(s.payload,'$.revision')=CAST(p.id AS TEXT)
UNION ALL
SELECT p.id, 'review', NULL, NULL, json_extract(r.payload,'$.role'),
       json_extract(r.payload,'$.result')
FROM p JOIN entries r ON r.kind='review' AND r.ref=p.ref
 AND json_extract(r.payload,'$.round')=p.id
 AND json_extract(r.payload,'$.version')=json_extract(p.payload,'$.version')
ORDER BY round_id, source;
```

**核查范围。** 在 be53a8f 随附的工程交接副本校验摘要后只读执行，未见第 5 阶段记录。这只能证明该副本无法提供复核轮次。未取得原机的外投账单、模型运行记录和原四对分段。保留通常流程。

## B8、B12、C5　区分重复核验、进程读取和存储层读取

**新一次正常交接。** 上次对 ede81bc7 的外部采样未命中进程。以下仅记录 be53a8f 另一次真实交接，由启动方读自身累计计数，等待整个嵌套复核返回。单调钟只包住复核命令，耗时 28.418566398 秒。子进程累计用户态 19.816806 秒，内核态 8.443822 秒。未计此前的全量检查和恢复，也未另跑一轮作比较。

|字段|启动前|回收子进程后|差值|
|---|---:|---:|---:|
|rchar，字节|857,577|7,297,632,124|7,296,774,547|
|read_bytes，字节|0|4,096|4,096|
|syscr，读调用|92|196,358|196,266|

[同版 Linux 说明](https://github.com/gregkh/linux/blob/v6.18.64/Documentation/filesystems/proc.rst#L1816-L1858)指出 rchar 含缓存命中，read_bytes 估计归到进程的存储层读取。核过[组计数](https://github.com/gregkh/linux/blob/v6.18.64/fs/proc/base.c#L3035-L3037)和[子进程归集](https://github.com/gregkh/linux/blob/v6.18.64/kernel/exit.c#L1264-L1265)。差值含启动方自身的少量读取，不能再加子孙计数。24 层清单指定读取 5,184,373,797 字节，与 rchar 差 2,112,400,750 字节，未分解到各操作。

**决策。** 本次没有证据把主要耗时归给存储设备吞吐。保留逐层完整性和历史业务核对。另将上一包按 4,219 份清单文件和 4 份外层凭据逐项核实，完整文件内容 272,263,378 字节，压缩包 132,173,656 字节。解码流及本次实际接收副本均逐路径核对一致，副本没有与原件共用同一文件。原包仍留存，未净释放空间。只证实同机交接，不认定异机恢复、节时或个人使用效率提升。

## B7、B8、B12　计费为零的作业耗了多久

原机保管人先按请求和实际尝试联系用量行与执行记录。分别记每个执行区间、各区间合并后的覆盖时间、全程起止和计费口径。用量含重试时先查齐每次尝试，不能把汇总账单分配给末次。工作并行时按区间起点排序，下一段起点早于当前终点就把终点延至二者较晚者，分离时再累加。空窗单列，未见开始或结束时不填零。

**外部实录。** [Werkzeug 的运行](https://github.com/pallets/werkzeug/actions/runs/42680148886)在取证时只有[一次尝试](https://api.github.com/repos/pallets/werkzeug/actions/runs/42680148886/attempts/1)。[作业](https://api.github.com/repos/pallets/werkzeug/actions/runs/42680148886/attempts/1/jobs?per_page=100)与[用量](https://api.github.com/repos/pallets/werkzeug/actions/runs/42680148886/timing)按完整编号一一核对。下表编号共同前缀为 12937217。按 UTC 整秒显示值取结束减开始。

|系统|作业尾号|各作业秒差|合计秒|计费毫秒|
|---|---|---|---:|---:|
|Ubuntu|0951、1264、1534、1545、1556、1766、1801、1934|15、22、32、22、21、19、24、59|214|0|
|macOS|1499|71|71|0|
|Windows|1775|51|51|0|

2026-11-09 从 19:06:29 启动到首作业开始间隔 3 秒。19:06:32 至 19:07:44 的作业区间并集为 72 秒，其中[Mac 作业](https://github.com/pallets/werkzeug/actions/runs/42680148886/job/129372171499)自 19:06:33 起，持续 71 秒。整次 75 秒与 run_duration_ms 的 75,000 毫秒相符。累计 336 作业秒，逐作业计费毫秒均为零。[用量说明](https://docs.github.com/en/rest/actions/workflow-runs#get-workflow-run-usage)指出含重跑且接口将停用，接口失效时不能据缺值推断免费。[运行器标签](https://github.com/pallets/werkzeug/blob/0f43c6ebd426039e4b99ec22535c2c8a2ec2f69f/.github/workflows/tests.yaml#L15-L45)符合[当时公开库标准运行器免费规则](https://github.com/github/docs/blob/8e7396e5e2e02bac9caba10c8d944f938bcd9b52/content/billing/concepts/product-billing/github-actions.md#L127-L137)。

**四对仍按原口径。** 只有同一臂、同一计时时钟或有校时依据才能合并区间。各作业秒差之和不能填进原四对的端到端用时列。服务执行、人工投入和用户等待另列。此例没有提供原四对中的任何一段，无法据此定位约 22.5% 的差距，保留通常流程。

## B7、B8、C6　核销时批准额、支出和退款分别看谁的凭据

[WikiCon Portugal 获批版](https://meta.wikimedia.org/w/index.php?oldid=19247811)列 1,764 欧元及当时折合的 2,000 美元。[基金会修改记录](https://meta.wikimedia.org/w/index.php?diff=19247811&oldid=19201963)显示批准状态的变化。以下三项能独立核到不同程度。

1. [结项页](https://meta.wikimedia.org/w/index.php?oldid=20166739)的四项欧元支出为 862.42、568.92、6.64、38.64。逐项和 1,476.62 加自报结余 287.38 恰为 1,764。总计栏原印 1476.072，与分项和相差 0.548。忠实抄录可保留原数，核销时保留冲突，不能改写原件或认定任一合计已获独立审计。
2. [基金会的回款编辑](https://meta.wikimedia.org/w/index.php?diff=20166573&oldid=20084461)把待退改为已收 312.70 美元。[审阅说明](https://meta.wikimedia.org/w/index.php?oldid=20166748)确认收到退款并接受报告。可以确认收款方登记的美元金额。缺换汇回单、手续费和逐项账单，不能据此证明欧元实付或套用申请时汇率。
3. 对本项目，宿主给每项事前授权、执行用量和价格档期，付款方给币种、账期、扣款、折扣与退款凭据。逐笔保留原单位、原值和对应关系。只见报价、估价或某次免费规则时，未核费用留空。与[实际运行中的用量复算](field-evidence.md)一样，外部项目的凭据不能替代本项目账单。

## B7、B8、B12　没有回信时先查计量，再分开复算两套时钟

### 原机先查哪一件

**外投。** 先查缺原件的那次，按[凭据关系](../nivri/receipts.py)核对同库同批的派工号、领取、发送、回信、转交记录。每层保留零条或多条的异常。即使未取得转交凭据，若有唯一发送记录，仍可由原机保管人按原请求向现存宿主记录查执行终态与计量。没有发送记录也不能仅凭此判未执行。全程不补发。

- 对照[转交实现](../scripts/orca_handoff.py)第 40–59、74–82、104–123、179–192 行和[原编码](../nivri/store.py)第 12–17 行。发送请求与发送返回的 messageId 对应。会话按含前缀的完整原标识对应。用原函数在本机正向核对，保留原类型、大小写及字符串编码的引号，不用数字序号或裸会话后缀代替。标识、摘要及正文不外传。
- 同一任务下列出各次执行与重试，再按唯一计量行核同账期、模型版本、输入、缓存及输出。一个计量行涉及多件且无拆分依据时只保留合计。无任务到计量行的对应关系，填未知。能找到账单也不能补出缺失的答复或分段。
- **旧本机试验另列。** [逐题报告](../scripts/local_pilot.py)第 102–109 行的 tokens 只记输出，缺值为空。[成对核验](../scripts/audit_pilot.py)第 181–189 行的同名字段合计输入和输出，缺失项按零相加。查原始 run_end 字段是否存在。[历史报告](audit.md)的分支恢复了同一份补证前记录，每个模型主批共享的 9 次只纳入一次，六个分支分别查其后新增的 6 次。追加批仅计三个分支各自新增的 6 次。先核各自共同前段完整相同，不能仅靠库内行号去重。以上按设计定位，未取得原机逐次计量，不能与外投混计。

### 一次真实运行里哪些秒数可以相加

沿用[日期案例](field-evidence.md)同一件外部[运行轨迹](https://swe-bench-submissions.s3.amazonaws.com/bash-only/20260217_mini-v2.0.0_gpt-5-mini/trajs/matplotlib__matplotlib-22871/matplotlib__matplotlib-22871.traj.json)，没有重新运行。按消息原序取带 usage 的 22 条回复，编号从 1 开始。用每条的工具调用号与后续输出核对，末次为退出记录。以下仅从存量字段复算。

|时钟和边界|计算|能说明什么|
|---|---|---|
|服务记录的[创建](https://github.com/openai/openai-python/blob/de8493fc149643b6cd84e5fb3d097d3d2ead0ace/src/openai/types/responses/response.py#L378-L379)至[完成](https://github.com/openai/openai-python/blob/de8493fc149643b6cd84e5fb3d097d3d2ead0ace/src/openai/types/responses/response.py#L488-L491)|每次 completed_at 减 created_at 合计 40 秒。相邻下一次创建减上次完成合计 96 秒。两者之和等于末次完成减首次创建 136 秒|第 1、21 次显示同秒仍有实际用量。96 秒包含回复之间的全部间隔，未直接测人时|
|宿主记录的[回复处理](https://github.com/SWE-agent/mini-swe-agent/blob/3a9b8e874d322a9cfb1f391ff4f4df67721c108c/src/minisweagent/models/litellm_response_model.py#L50-L62)至[整理工具结果](https://github.com/SWE-agent/mini-swe-agent/blob/3a9b8e874d322a9cfb1f391ff4f4df67721c108c/src/minisweagent/models/utils/actions_toolcall_response.py#L87-L104)|按轨迹所报 2.1.0 查 extra.timestamp。前 21 个已配结果减对应回复合计 86.838 秒，下一次回复减对应结果合计 49.153 秒，两者合计等于首末回复间 135.991 秒|保留原精度求和后显示到毫秒。缺首次回复之前、末次工具执行至退出及实际收件时点。时间来自系统时钟，不能保证单调|

**交叉检查。** 将下一次服务创建减去上一次宿主工具结果，21 处有 17 处为负。整秒显示和时钟差均可能影响结果，不能据此判定提前执行，不将负差改零。两行覆盖范围重叠，禁止相加。

**先查代价最高的区间。** 这次第 3 次递归搜索所在区间为 48.241 秒，第 10、17 次安装依赖的区间合计 23.031 秒。均含执行以外的开销。第 8、9、11、18 次的返回码均为零，输出仍有导入错误。若在原四对找到对应事件，先核范围、依赖状态和失败后的返工，保留原质量对照。原四对尚无这些区间的原件，不能把本例当成慢约 22.5% 的原因或可节省的时间。

### A3、C6　复核日期案例的交付边界

对照 [3.5.1](https://pypi.org/pypi/matplotlib/3.5.1/json)、[3.5.2](https://pypi.org/pypi/matplotlib/3.5.2/json)、[3.5.3](https://pypi.org/pypi/matplotlib/3.5.3/json)、[3.6.0](https://pypi.org/pypi/matplotlib/3.6.0/json) 源包发行摘要。逐包只读 lib/matplotlib 下的 dates.py、axis.py 和 tests/test_dates.py，与对应标签文件逐字节一致。3.5.1 已有 26 周正常对照。凭[回移提交](https://github.com/matplotlib/matplotlib/commit/bc506ee31f0f7735104393b499fe414ae05d6106)和[发行说明](https://github.com/matplotlib/matplotlib/releases/tag/v3.5.2)可定位到 3.5.2 的[两种要求](https://github.com/matplotlib/matplotlib/blob/4f5cacfde9024076d9ab0cb6ad1c9a7cf352d5f9/lib/matplotlib/tests/test_dates.py#L583-L627)、[年份条件](https://github.com/matplotlib/matplotlib/blob/4f5cacfde9024076d9ab0cb6ad1c9a7cf352d5f9/lib/matplotlib/dates.py#L795-L819)和[横轴右侧位置](https://github.com/matplotlib/matplotlib/blob/4f5cacfde9024076d9ab0cb6ad1c9a7cf352d5f9/lib/matplotlib/axis.py#L2009-L2032)。仅按原提交查[3.5.3](https://api.github.com/repos/matplotlib/matplotlib/compare/2666b0da44c244ce79febcee73a4dbf31700a187...v3.5.3)和[3.6.0](https://api.github.com/repos/matplotlib/matplotlib/compare/2666b0da44c244ce79febcee73a4dbf31700a187...v3.6.0)的历史会漏掉提前交付。维护者的版本与后来被评的智能体补丁分开。未见原提报者复验，也没有重新运行。

## B8、B12、C5　增量交接减少了什么

[跨日接续](field-evidence.md)前保存了一份完整工程包及两批后续变更。旧证据仍在原位。按归档相对路径统计普通文件字节数，含该层外侧校验表和读回记录。复核用时取原先各次启动进程的单调钟，范围从调用历史复核到返回，含该层依赖的历史检查。没有重新运行模型。

|工程提交|随这批新增的文件内容，字节|读取要求|当次复核秒数|
|---|---:|---|---:|
|49a894d|278,894,640|当时独立的完整包|27.843|
|8a79414|2,581,024|另需前一完整包|30.195|
|0e434ca|2,612,188|另需前两批|30.469|

**如何使用。** 接收端已有同一份经核实的前件时，本次只需带新增部分。若从空目录开始，仅有末批就缺前两批共 281,475,664 字节的文件内容。先核当前清单所指前件的头、清单摘要、恢复结果和版本，再沿依赖逐层取齐。前件缺失就停在该层，不能只靠最新版页面可读认定历史已恢复。

**实际交接。** 将三批和 8,290 字节的本次交接材料一同归档。共 4,816 条文件路径，未压缩合计 284,096,142 字节，归档为 160,667,621 字节。接收目录核了每条路径的字节、摘要及与源文件相互独立，另一个进程在接收目录完成历史复核。此后跨日新增的那条巡检随新的导出交付，不在上述归档数内。

**结论。** 新增资料量变小，历史仍要读。三次复核对象及缓存条件不同，用时未显示缩短，不能据此估算加速或归因。旧包均保留，未实际释放相应磁盘空间。原四对仍缺原机分段与同质量提速证明，保留通常流程。

## B8、B12、C5　跨日归档漏了哪几件，补回需要多少工作

**工程实物。** 前述 4,816 个路径对应跨日交接前制作的原包。另有一份跨日核对单，列了归档本身及前后读取、恢复等共 14 件。随后交出的工程副本能恢复事件，却没有把这张核对单指向的材料全部带上。用核对单逐项查 e096bb7 及三层前件，按内容找回 8 件。按交接约定的路径和相同摘要另查，未找到索引、原包、计划、恢复步骤、恢复端读取步骤和当时的读回库。不能把“清单完整”当成“清单所引用的材料齐全”。

|补件口径|实际文件字节|何时足够|
|---|---:|---|
|本机找回的索引、计划、两份步骤及读回库|1,215,777|可逐字段核 96 行。仍差原包|
|另带现成原包|160,667,621|这六件合计 161,883,398。先核原摘要，保留旧包|
|换成原压缩条目元数据和重建步骤|108,658|与第一行共 1,324,435。只适用于已核齐旧内容且能按原方式压缩的接收方|

**实做。** 固定索引和全体路径，按名称排序，从前件取得每份原始内容，按索引查长度和摘要。保留原条目的时间、权限等元数据，以 DEFLATE 级别 1 重建。使用 Python 3.13.5 和 zlib 1.3.1，读入并核对各件到写完关闭用 5.591 秒，随后单独核长度和全包摘要用 0.117 秒。另作整包逐字节比较，一致。计时起点在读索引和核读回库之后，终点在逐字节比较之前。缺前件或结果不一致时取原包，不能凭解压后内容相同填上原包摘要。

**决策。** 这次找回了五件，按同一来源重建了一件。两种补件口径相差 160,558,963 字节，未含其他取证材料、外层容器或传输开销。前件、原包和重建件均保留。没有观测传输节时、使用者操作、挤掉的任务或实付。原四对缺原机分段，不能抵销交接报告的约 22.5% 减速，继续通常流程。

## B8、B12 · 原机若保留 Orca 信箱和会话日志

**先找同一封信，再查它在哪一段等。** 现有交接没有实装版本或私件。以下是给原机保管人的只读定位单。先查原台账、当时 CLI、运行时提交和迁移状态。Nivri [派发脚本](../scripts/orca_handoff.py)第 19–37 行允许另选命令。在[首份复核脚本](https://github.com/jhrlovexh-del/nivri/commit/f94338e)提交前后，Orca 先后发布 [1.4.313](https://github.com/stablyai/orca/releases/tag/v1.4.313) 和 [1.4.314](https://github.com/stablyai/orca/releases/tag/v1.4.314)。以下按前者的[固定提交](https://github.com/stablyai/orca/commit/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e)核源码。提交日期不能确定投递日期或原机版本。

限定本机、单收件人、新会话、普通 question、直接开轮。跨机、异版、重试、合批和转寄须另核。只在获准的原机一致副本上查，保全必要的预写日志、采集时点和保留范围。两个库分别只读打开，关闭可信模式（`trusted_schema=OFF`），设 `query_only=ON`，在各自的同一读事务内绑定参数。先核表、列、JSON 类型、重复键与完整性。缺表、格式异常、时间覆盖不同或时钟不清即标相应段待核。不要启动应用、迁移、发送、重读在线信箱或把原始结果贴出。

### 先核发件和回件

1. [原清单](../scripts/review_receipts.py)第 87–133、184–201 行中缺件行只给方法与缺失标记。若需定位第十次，必须另有当时投递记录。对每封信，在原机用[原编码](../nivri/store.py)正向比对发送绑定和终端，先查全库复用，再核独立台账。[返回的消息号](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/cli/orchestration/messages/message-send-handler.ts#L284-L296)对应问题本身。回信有自己的号。[相同发送键](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-send.ts#L190-L218)可返回旧件，先排重放。
2. 把已核问题号绑定到 `:question`。以下两列仅在原机看。按[预留](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-send.ts#L291-L309)、[新会话建好后入信](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-conversation.ts#L64-L95)和[问题表](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/bot-requests/bot-request-store.ts#L10-L20)、[邮件表](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/schema/create-core-tables-sql.ts#L23-L51)取 R、M。两侧均无、只有一侧、用途不符分别记。两表默认 UTC 整秒，[补时区后缀](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/utc-timestamp.ts#L3-L23)不会提高精度。M 记录插入时刻，不能当事务完成、对方收到或开始作答。

```sql
WITH k(id) AS (VALUES(:question))
SELECT b.message_id IS NOT NULL AS has_reservation, m.id IS NOT NULL AS has_mail,
       b.purpose, b.created_at AS R, m.type, m.created_at AS M
FROM k LEFT JOIN bot_requests b ON b.message_id=k.id
       LEFT JOIN messages m ON m.id=k.id;
```

3. 按[回信归属与历史范围](field-evidence.md)一节先找全候选。只有唯一合格原回件才取其自身的 `messages.created_at` 对照 t2。清单和信箱同源时仍只有一个时钟。[后到答复](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/bot-requests/bot-request-outcomes.ts#L41-L61)可将结果更新为 answered 而保留旧 `recorded_at`。[投递指针](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/mailbox/structured-pointer/structured-mail-card-admission.ts#L192-L243)可[先标送达](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/messages/structured-mail-send-store.ts#L129-L164)，释放时又能[撤回送达标记](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/messages/structured-mail-send-store.ts#L240-L296)。这两列及已读标志均不能补 t2。

### 用原信找到宿主的提交和开轮

查[提交表及接受凭据](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/database/journal-domain-schema-001.ts#L194-L240)。先在覆盖整批的档案中找所有尝试，包括非当前行，切勿先选成功行。以[邮件来源数组](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/mailbox/structured-mail/structured-mail-sender-source.ts#L276-L287)接[原提交正文](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-submission-admission.ts#L189-L210)。在原机逐个核下列候选的会话、时期、邮箱、Run 和发送端是否与原件相符。命中多个、来源被清理、撤回或有无法归属的行，先保留争议。若有别的库或旧时期留存，逐一查重。

```sql
SELECT a.session_id, a.epoch, a.message_id, a.item_id,
       a.attempt_sequence, a.attempt_index, a.current, a.recovered,
       a.dispatch_state, a.accepted_sequence, a.provider_item_id,
       a.submitted_at AS S, a.steer_turn_item_id, a.request_failure,
       json_extract(a.admission_body_json,'$.from.orchestration.message') AS notice,
       json_type(m.value,'$.content.body') AS body_range,
       json_array_length(a.admission_body_json,'$.from.orchestration.messages') AS batch_n,
       json_extract(a.admission_body_json,'$.from.orchestration.mailbox') AS mailbox,
       json_extract(m.value,'$.runId') AS source_run,
       json_extract(m.value,'$.from') AS source_sender
FROM journal_submission_attempts a
JOIN json_each(a.admission_body_json,'$.from.orchestration.messages') m
WHERE json_extract(m.value,'$.messageId')=:question;
```

[整封与催取通知](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/mailbox/structured-mail/structured-mail-source.ts#L68-L112)能命中同一消息号。[正文位置](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/agent-session/journal/agent-session-message-source.ts#L45-L60)是可选的。须在本机按当时格式核正文区段与实际输入完全一致。只有指针就另查实际取件凭据，不能把通知开轮算作开始答题。

只对唯一的 `mail-notice`、单封、当前、无恢复、失败、转入或重试的直接输入，按同会话和时期绑定 `:session`、`:epoch`。用该行的客户端提交号 `a.message_id` 绑定 `:client`，不能拿问题号替换。S 是[保存提交](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-submission-admission.ts#L131-L155)，最初可为 pending。核接受状态、提供方项和游标与该次处理相符，pending 时也可能已有 accepted_sequence，它不能替代回执游标或时刻。[A 是宿主保存接受状态](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-dispatch.ts#L229-L255)，可迟记、可覆盖，与提交状态同源。无行不能推断拒绝。[已接受仍可能没开轮](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-accepted-unopened.ts#L8-L25)。

```sql
SELECT cursor_sequence,
       json_extract(payload_json,'$.cursor.epoch')=epoch AS same_epoch,
       json_extract(payload_json,'$.cursor.sequence')=cursor_sequence AS same_position,
       json_extract(payload_json,'$.clientMessageId')=message_id AS same_client,
       json_extract(payload_json,'$.providerItemId') AS provider_item,
       json_extract(payload_json,'$.acceptedAt') AS A
FROM journal_send_receipts
WHERE session_id=:session AND epoch=:epoch AND message_id=:client;
```

在[原条目](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-submission-records.ts#L196-L211)核实 `a.item_id` 确为开轮用户项，绑定 `:opener`。按[原记录](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-current-item.ts#L164-L195)与[开轮索引](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-domain-item-read-columns.ts#L55-L70)查同一时期全部回合，含冲突、隐藏项及子任务。索引由正文派生，仅核内部一致。开头应是可见根用户消息。其他回合无法排除时不计。若只有别名、先后推测、追加指示或多轮，不能把整轮摊给一封信。

```sql
SELECT root, hidden, subagent_row, kind, message_role, item_id=:opener AS input_row,
       opener_item_id=:opener AS same_index,
       json_extract(payload_json,'$.body.userItemId')=:opener AS same_body,
       json_extract(payload_json,'$.body.kind') AS record_type,
       json_extract(payload_json,'$.body.requestedAt') AS Q,
       json_extract(payload_json,'$.body.startedAt') AS P,
       json_extract(payload_json,'$.body.completedAt') AS E,
       json_extract(payload_json,'$.body.state') AS state,
       json_extract(payload_json,'$.body.outcome') AS outcome
FROM journal_items
WHERE session_id=:session AND epoch=:epoch
 AND (item_id=:opener OR kind='turn' OR json_extract(payload_json,'$.body.kind')='turn'
      OR opener_item_id=:opener OR json_extract(payload_json,'$.body.userItemId')=:opener);
```

### 复算时把等待和人时分开

核两处类型都为 turn，再按[时钟定义](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/agent-session/view/structured-agent-session-turn-timing.ts#L25-L38)取 Q 发起、P 宿主收到提供方开始通知、E 宿主观察到终态。屏显[可能改用提供方时长并取整](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/agent-session/view/structured-agent-session-turn-timing.ts#L138-L154)。P 不能证明模型开始计算，E [可能包含错误](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/agent-session/lifecycle/records/agent-session-turn-record.ts#L39-L54)。发信可早于 E。[通知](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-send.ts#L273-L289)也可能先于命令返回。若原 ack 确指命令返回，仍照原定义核 t0、t1、t2。次序冲突保留待核，不拿 A 替换或调序。

按上表同一批内行号另填下列副表。只出相对共同基准的毫秒区间和分类，每项未知留原因。绝对时刻、正文、编号、摘要和查询结果都留原机。

~~~text
行号,版本和范围,问题和回件唯一性,同源组,重放或合批,R,M,S,A,Q,P,E,时钟误差依据,入信耗时,入信到发起,发起到启动通知,启动通知到结束,与原段重叠,被占用人时,被挤任务凭据,待核原因
~~~

- 保管人先核原单位和同钟依据，按原精度、偏移与漂移把每点写为区间。整秒截断经核实时用该秒起至下一秒前，再扩入误差。任意 Y−X 的保守上下界是 Y 下界减 X 上界、Y 上界减 X 下界。无误差依据不报界。分别算 M−R、Q−M、P−Q、E−P。S、A 仅辅助定位，绝不假定 A 早于 Q。原两段照旧，副表不加到总时长里。
- 复核人逐对算同段「新下界减通常上界」至「新上界减通常下界」。跨零别下方向结论。要解释总差还需同一批、全部关联段齐全、排除重叠并核总差能闭合。仅有回合数字不能断言瓶颈。B8 另用原排期与实际操作区间取并集，扣除确证在做其他工作的交叠，等待、实际人时和被挤任务损失分栏。
- [真实慢查询报告](https://github.com/stablyai/orca/issues/52682#issuecomment-7495385795)在 Linux 1.4.292、磁盘争用、未过滤且上限一百万行时给出查询 10.965 秒和主事件循环停顿 14.653 秒。[同期源码](https://github.com/stablyai/orca/blob/b79050f0c0f944753ce491127937d607900b5fd1/src/main/runtime/orchestration/db/messages/message-inbox.ts#L241-L250)确有这条查询。两段可能重叠，不能相加，相减也不能认作其他工作。Nivri 按终端取最近 20 条的恢复读取范围不同。若原机留有[慢调用记录](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/observability/slow-rpc-trace.ts#L17-L80)，核实际耗时属性 `rpc.duration_ms`，不用事后创建的追踪段长度。阈值、限频和未开启记录均可能漏记，不能按时间最近强配请求。

**另一组可以核查的对照**　[上游改动作者自报的实库计时](https://github.com/stablyai/orca/pull/46477#issuecomment-7068207211)使用 macOS 热缓存、132,285 条消息、1,178 个 Run，报告五次均值及下列四种返回行一致。从[旧查询](https://github.com/stablyai/orca/blob/2542b2837d8d8d8f39d0f42e0df709fd2aad6cb6/src/main/runtime/orchestration/db/messages/message-inbox.ts#L232-L242)到[新查询](https://github.com/stablyai/orca/blob/83e4c56c527aef22c2397c4cf624994f5ddfcaa1/src/main/runtime/orchestration/db/messages/message-inbox.ts#L232-L242)，把可选 Run 条件拆为有筛选和无筛选两条语句。作者未公开逐次计时、原库或实际绑定上限，不能独立复算方差。

|查询范围|旧均值（毫秒）|新均值（毫秒）|新减旧（毫秒）|
|---|---:|---:|---:|
|最早的 Run|41.7|0.04|−41.66|
|年龄居中的 Run|31.3|0.05|−31.25|
|最近的 Run|0.05|0.05|0|
|无 Run 筛选|0.05|0.10|+0.05|

这些差值只按公示小数相减，不能解释为精度提高，也不能仅凭末行断言变慢。最关键的是[按终端另走一个查询](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/rpc/methods/orchestration/messaging/message-methods.ts#L32-L47)，上表没有测它。**不能把改成按 Run 取信当作等价提速**，收件范围会改变。也不能用这组数据推算另一台 Linux 机器的收益。

**当前决定**　外部报告只能指导查哪段。若同一回件在 t2 后才被检索，检索本身解释不了该件 t2−t0 的增量。尚缺四对实装、时钟、原件、质量与人时，保留通常流程。

## B8、B12 · 只省返工，够不够追平

**先看同一批任务中压不掉的工时。** METR 公开表里两段都有数字的 230 件中，允许 AI 组**仅提交评审前**平均 119.358 分钟。另一组**两段合计**平均 97.243 分钟。前者已经多出 22.116 分钟。保持两组对象及首段不变，只减少允许组后段，均值仍追不平。差额用未舍入值计算。两组任务不同，不能据此断言 AI 在每件任务上都慢，或把 22.116 分钟当成原四对的 22.5%。

### 先校对组别和空白

这是本页先前引用研究的[逐任务数据](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/7ff2d7670235f531dff77eff58355bd77392f396/data_complete.csv)，同一研究只计一次。[旧说明](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/3e430372a7658604e260c511da0dcea2410ad7a9/README.md#L31-L40)确实把 0 写为允许。引用旧文时保留版本。依据[维护者确认](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/issues/1#issuecomment-3946631279)、[修订后定义](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/7ff2d7670235f531dff77eff58355bd77392f396/README.md#L31-L40)及[论文第 8 页](https://arxiv.org/pdf/2507.09089v2#page=8)，1 为允许，0 为不允许。允许不保证实际调用。修订前后的数据文件及计算程序分别为同一 Git 对象。

按[计时说明第 41 页](https://arxiv.org/pdf/2507.09089v2#page=41)，首段计理解、实施、自查及提交评审等主动工时。后段计修订、解冲突等主动工时。等待评审三天、实际改动 20 分钟只记 20 分钟。没有获得评审和直接获批都可填零。零不能证明首稿通过，修订时间也不能直接算缺陷代价。

|公开表的记录与复算|不允许 AI|允许 AI|
|---|---:|---:|
|全部任务数|110|136|
|全部首段合计（分钟）|9,999|16,257.5|
|后段空白 / 填零 / 正值|7 / 53 / 50|9 / 56 / 71|
|两段都有数字的任务数|103|127|
|这些任务首段合计（分钟）|9,016|15,158.5|
|这些任务后段合计（分钟）|1,000|1,898|
|这些任务两段合计的均值（分钟）|97.243|134.303|

同一批 230 件的两组均值相差 37.060 分钟，其中后段相差 5.236 分钟。[论文第 23 页](https://arxiv.org/pdf/2507.09089v2#page=23)称后段差异未达到统计显著。没有逐件原评语、独立质量分和被挤任务凭据。无法把两组视为同质量交付，也不能把差额当作机会损失。

**缺件会改变哪项结论。** [论文附录 C.3.4](https://arxiv.org/pdf/2507.09089v2#page=27)写到 27 件未评审、约 12%。公开表后段只有 16 个空格（6.50%），没有逐件评审和预先插补标志。不能据相差 11 就选 11 个零改成缺失。若仅把这 16 格视为未知非负工时，其余数字固定，设两组缺失后段合计为 U₀、U₁ 分钟。允许组的全样本原始均值要不高于另一组，必须有

```text
(18155.5 + U₁) / 136 ≤ (10999 + U₀) / 110
U₀ ≥ 501241/136 + (110/136) × U₁
```

即使不计 U₁，七个空格平均也至少要约 526.514 分钟。无原始上界，不能宣称反转不可能。此式只用于均值，不能拿它界定回归系数。

### 两种算法核对公布结果

按[同组均值补空格](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/7ff2d7670235f531dff77eff58355bd77392f396/regression.py#L9-L62)，再按[含截距的对数回归](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/7ff2d7670235f531dff77eff58355bd77392f396/regression.py#L78-L136)控制事前无 AI 预测时长。逐项最小二乘与下方先剔除预测时长影响的算法结果相符。正数表示允许组用时更长。

|样本与计时终点|两组算术均值之比减一|调整后的用时变化|
|---|---:|---:|
|两段有数的 230 件，只算首段|36.36%|21.83%|
|同 230 件，合计两段|38.11%|20.12%|
|全 246 件，后段空白按组补均值|33.67%|18.84%|

最后一行能解释原文的 34% 与 19%。同样 230 件计入后段，原始比变大，调整后点估计却变小。两列估计方法不同，不能反推修订本身节时。全表主结果按公布算法的同方差、HC3、按开发者聚类三种 95% 区间分别约为 1.26% 至 39.48%、1.30% 至 39.41%、1.63% 至 38.96%，和[发布者的舍入结果](https://github.com/METR/Measuring-Early-2025-AI-on-Exp-OSS-Devs/blob/7ff2d7670235f531dff77eff58355bd77392f396/README.md#L19-L27)相符。它们不覆盖原始记录定义不清的风险。

**另列论文假设，不算观测。** 仅照附录两种极端设定处理公开表的空格。允许组补 60、另一组补 0 分钟，复算为慢 22.94%。反向处理为慢 14.20%。附录按该顺序写 14%、23%。数字取整后成对出现，方向对应关系仍有争议。缺论文当时逐件缺失标志，保留原文与复算两栏，不自行对调。

<details>
<summary>按固定原表复算，使用 Python 标准库</summary>

将上面固定提交的原始 CSV 原字节保存为 `data_complete.csv`。以下代码在同目录执行，输出各组件数、首段分钟、后段空白与零和正数件数、两段有数时的两笔合计。随后输出上表三行的调整后百分数，最后两行仅是附录敏感性计算。不读取个人资料或运行外部仓库程序。

```python
import csv, hashlib, io, math
from fractions import Fraction as F
from pathlib import Path
from statistics import mean

raw = Path("data_complete.csv").read_bytes()
blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
if hashlib.sha1(blob).hexdigest() != "b61294d8214aa723d2b15986ab050e516955004a":
    raise SystemExit("表格版本待核")
rows = []
for r in csv.DictReader(io.StringIO(raw.decode())):
    a = F(r["ai_treatment"])
    x = math.log(float(r["predicted_time_no_ai"]))
    p = F(r["initial_implementation_time"])
    v = r["post_review_implementation_time"]
    rows.append((a, x, p, F(v) if v else None))

avg = {}
for arm in (0, 1):
    g = [(p, v) for a, x, p, v in rows if a == arm]
    h = [(p, v) for p, v in g if v is not None]
    avg[arm] = mean(v for p, v in h)
    print(arm, len(g), sum(p for p, v in g), len(g)-len(h),
          sum(v == 0 for p, v in h), sum(v > 0 for p, v in h),
          sum(p for p, v in h), sum(v for p, v in h))

def estimate(points):
    arms, xs, ys = zip(*points)
    mx, ma = mean(xs), mean(arms)
    k = sum((x-mx)*(a-ma) for a, x, y in points) / sum((x-mx)**2 for x in xs)
    z = [(a-ma)-k*(x-mx) for a, x, y in points]
    beta = sum(w*y for w, y in zip(z, ys)) / sum(w*w for w in z)
    print(len(points), round(100*math.expm1(beta), 4))

both = [row for row in rows if row[3] is not None]
estimate([(float(a), x, math.log(p)) for a, x, p, v in both])
estimate([(float(a), x, math.log(p+v)) for a, x, p, v in both])
for fill in (avg, {0: 0, 1: 60}, {0: 60, 1: 0}):
    estimate([(float(a), x, math.log(p+(fill[a] if v is None else v)))
              for a, x, p, v in rows])
```

</details>

**用于原四对。** 先问候选改动会影响 t0 至 t2 的哪部分。若返工全部在 t2 后，减少它可以影响最终验收和人时，不能消除收到原回信之前的差额。对可确认位于计时窗口内、互不重叠且可消除的部分，按同一任务求可省上界。若新流程总下界减可省上界仍大于通常流程总上界，该改动单独不足。未知区间不填零。缺时钟、质量、费用和原评语，仍走通常流程。

### 本项目两次交接实际耗在哪一段

取 fbee0cb、a532a49 两次工程记录中同一进程时钟体系下的相邻分界，分别相减后再比较。以当次推送和取回的提交核对记录，并按文件摘要确认前批补件随下一批带入。不重跑计时。下表时间均为经过秒数，保留六位小数。

|区间|前次|后次|后减前|
|---|---:|---:|---:|
|开始检查至检查完成|210.748264|213.171108|+2.422844|
|检查完成至推送前|10.190486|2.582776|−7.607710|
|推送前至取回前|1.807659|1.660328|−0.147331|
|取回前至读回前|8.731978|2.608753|−6.123224|
|读回前至登记|1.744289|1.920173|+0.175884|
|登记至恢复核验结束|37.389570|45.166525|+7.776955|
|以上合计|270.612246|267.109663|−3.502582|
|末段内的复核子进程，已计入合计|34.593715|42.301043|+7.707328|

末段其余部分只增加约 0.070 秒。若复核时间不变，后次单是复核已比前次整个末段多 4.911 秒，压缩其他末段动作不能追平。全程差的方向却相反。两次材料、等待和缓存条件不同，不能据此宣称加速。多处日志提到复核也不证明同一件被重做几次。独立复核须取得两批原单调时钟、子进程起止和摘要，只凭此表能核算术。工程计时不替代原四对、人工工时或成员成绩。

## B8、B12 · 首次正确、提交、交付不能用一个时钟代替

[Trio 研究第三版](https://arxiv.org/pdf/2601.20245v3)第 11–14、24–25 页可与[作者公开的 51 份标注](https://github.com/safety-research/how-ai-impacts-skill-formation/tree/55d2bbadfd3770ef4e1a69fe8d7fa37a29d39618/annotated_transcripts)相互定位。全样本 52 人，允许 AI 组少一份录像。仅用主任务标注，排除热身。下表每列按各自有记录者计算，事件时长从首次打开题目起算。

|编程阶段|主任务整分钟字段，份数、合计、中位|两题都完成|到最后正确输出，份数、中位秒|到最后提交，份数、中位秒|
|---|---|---:|---|---|
|允许 AI|25、579、21|25|25、1147|20、1244|
|禁用 AI|26、642、23.5|22|22、1225.5|23、1328|

**怎样复算。** 每份按 `condition` 分组，分开取 `main_task_minutes` 与 `summary` 中两题完成标记。对 `main_task_observations` 的时分秒换算为秒。按表 5 分开取 `task_completion` 和 `task_submission` 两种终点。各自须有两个不同题号，每题的最早 `task_start` 不晚于自己的最后终点。用两题最后终点的较晚者减两题最早开始的较早者。保留其他记录在整分钟列。不能用两列中位数相减估计逐人提交开销。

- 允许组全完成，只有 20 份能按两题提交计时，少 5 份。禁用组 23 份能按提交计时，最多 22 份两题都完成，至少有一份提交不能证明完成。该组主任务 35 分钟共四份，三份未完成第二题，一份完成。触及上限也无法判断完成。
- 第 14 页允许组完成时间中位 19 分钟。将 25 个整分钟值升序排，第 12、13、14 位为 21、21、22。补任意一人后，中间两位的均值只可能在 21 到 21.5 之间。改用最后正确输出，低于、等于、高于 1147 秒各 12、1、12 份，中位 19 分 07 秒，与文字相容。作者具体取法待核，不能直接判原文有误或把 19 分钟当提交用时。
- 图 6 用时差异的 p 值为 0.391，不能推出不慢。只取完成者会丢掉禁用组的四份。测验分数与延迟证据见[独立能力](field-evidence.md)。

**回到原四对。** 原机保管人把首次正确、末次正确、实际提交、约定渠道收讫和验收分别指回原件，按同一题号和同一修订配对。首次正确后若又改错，仍保留原轨迹。缺提交证据只标该段待核，有提交没有完成也留在原分母。先按原定起止和质量要求复原全程，再把排队、操作、返工与等待分开。不得因末段较快改换主终点。原四对仍缺原始计时和质量，保留通常流程。

## C5、B8、B12 · 一包原件逐条查，重复计算可减少多少

上一轮云端恢复中，核对旧交接包的子进程共 39.791 秒，包含读盘、逐层交接和材料复算。向内连续追查 11 层，每层两份文档的版本组合都不同，仍须逐版读。每层引用表对应 224 条引用、132 个不同的完整提交与路径组合、99 个不同内容对象。222 条含行界，指向其中 97 个对象。

**本次实际改动限云端交接复核工具。** 在一次解包内，第一次遇到对象时对读出的不可变字节算 Git 对象号和 SHA-256，第一次需要行界时才分行计数。每条引用仍重核来源、版本、路径、两项预期值和行界。重复文件名、未列成员、缺件、摘要不符或行界异常仍阻止通过。换包即清空。未改历史包或产品的恢复逻辑。

按 d28bc34 的真实包回读，224 条逐条比对只算 99 组双摘要，222 处行界只分行 97 次，各少 125 次。历史 11 层按同样结构各有 125 次重复，这是可减少的工作量，历史耗时不变。只凭次数无法分出秒数。即使两个复核步骤打开相同脚本，若分别查文本片段与全字节一致性，仍保留两项。不能把整段 39.791 秒当作可节省时间。

## B8、B12 与单列 X2 · 先查两边到底做了哪些工作

[公开摘要复算](field-evidence.md)的 1600 个文档与系统组合中，154 个涉及自动评分前缀未解析。若只留六条件逐字相符的 66 个，其中仍有 5 个涉及该问题。不可把剩下 61 个的处理成本外推到全批。也不能拿 20 个已存响应乘以一次请求的时长或单价。[生成代码](https://github.com/nlpyang/geval/blob/6f84404ce4503d2ba0cde0293c5d402ecf2976a8/gpt4_eval.py#L26-L47)会从一次返回中取多个候选。只凭响应数无法恢复请求次数、重试、是否并行或账单。

原机核对时，以原始任务和方法为行，从每次真实请求反查对应候选、解析结果、人工接手及最终收件。一次返回多份候选只登记一次该请求的实际耗时与计费。多请求并行时分别保留每次计量和实际重叠区间。整件缺日志仍留在原批，单列无法核对的请求数或费用。只有执行证据证实有人处理解析失败才计入返工。不能给原四对增加推定时长，仍保留通常流程。

## A1、B8、B12 · 答复发出、被读到和人动手相隔多久

**先排除不适用。** 交接点 2be14fae 的[原派发](../scripts/orca_handoff.py)第 164–179 行是给指定助手开新会话送普通问题。工作端向协调方提问、原生会话里的非阻塞提问、终端审批各有不同的记录。先按宿主实装、派发绑定、会话、运行轮次和请求关系确认具体路径。只有时间相邻不能配对。三种情形均未在原四对得到证实。

### 答复已入信箱，工作端可能尚未读到

[实际报告](https://github.com/stablyai/orca/issues/60908)记载，在桌面 1.4.295 上，协调方在工作端结束本轮之前发出答复，四次都出现未报告就停止的告警。报告说回信与问题相隔 5 至 91 秒。没有逐件时刻，不能反推四次的平均值、已读时间或人工等待。这四次与 Nivri 原四对没有配对关系。

按 1.4.295 的[回复登记](https://github.com/stablyai/orca/blob/4eaacae04356849f4e104fa013bbd31551631ed6/src/main/runtime/orchestration/db/questions/question-threads.ts#L142-L169)核对，回复入信箱后，问题即改为已答。[轮次结束时](https://github.com/stablyai/orca/blob/4eaacae04356849f4e104fa013bbd31551631ed6/src/main/runtime/orchestration/workers/turn-stops/worker-turn-stop-report.ts#L139-L170)会查[是否仍等回复](https://github.com/stablyai/orca/blob/4eaacae04356849f4e104fa013bbd31551631ed6/src/main/runtime/orchestration/db/questions/question-threads.ts#L178-L199)。本地分支要求问题待答且没有序号更大的来信，异机分支改用时刻。已有回复就可能不再满足。另有等待邮件、已有报告等条件，不能仅凭问题状态断定哪一条引发告警。[1.4.313](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/questions/question-threads.ts#L195-L224)还查助手请求表。不可把新分支的字段直接套回旧版。

### 非阻塞提问

[上游对仍在排队的答复的改动](https://github.com/stablyai/orca/pull/58172)说明，代理工作期间宿主可以先接住答复。界面会收起问题，代理可能尚未取用。[另一项更正](https://github.com/stablyai/orca/pull/42946)记载此前跳过只在按下的设备隐藏，而其他代理的消息也能误消等待。

- 以 [1.4.313](https://github.com/stablyai/orca/releases/tag/v1.4.313) 为定位样本。[发问](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/native-chat/input/questions/codex-async-question-input.ts#L3-L22)可一次多项且不阻塞。[答复格式](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/native-chat/input/questions/native-chat-ask-answer.ts#L102-L117)给已答项目加题面引用，未填项可省略。这种原引不能判错。
- [排队比对](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/native-chat/input/questions/native-chat-ask-answer.ts#L35-L41)只看题面引用出现在开头或双换行后。[界面汇总](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/native-chat/input/native-chat-ask.ts#L195-L221)同组命中一项就略过该组。[待答查询](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/native-chat/agent-session-journal/journal-sql-status-async-questions.ts#L31-L53)还能因后续已送达的个人消息结束查找。三个动作都不用核每项决定。
- 如果另有宿主事项，沿[指向的提问事件、答复各项与跳过行](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/bots/bot-item-question-answers.ts#L64-L114)核具体原文。[事项联动](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/bots/bot-item-chat-questions.ts#L7-L34)可连带处理被替代的问题。已收起、被替代、跳过、实际送达和明确授权逐项分列。仅在有明确许可时按实际答复指明的操作与范围记授权。

### 终端待答

[最初报告](https://github.com/stablyai/orca/issues/54983)称约两分钟无人触碰，协调端显示关闭且决定为空，终端仍显示问题。[同期解释](https://github.com/stablyai/orca/issues/54983#issuecomment-7345138282)和[合入说明](https://github.com/stablyai/orca/pull/55003)指出内部监听预算 122 秒，不能拿来替代报告人的实际时长。作者只报 1.4.28x，并提到 1.4.285 的措辞。不能擅定确切实装。

2026 年 12 月 2 日 14:08:41 UTC 合入，工单摘要关单为 14:08:43，事件为 14:08:44，按一次处理。[1.4.287](https://github.com/stablyai/orca/blob/2b532cbb78828706c43415fb5052adddca152c19/src/main/runtime/orchestration/workers/approvals/terminal-worker-approval-holds.ts#L282-L298)当日 11:08:56 已发布，待答分支只含助手情形。12 月 4 日 00:21:08 发布的 [1.4.288](https://github.com/stablyai/orca/blob/ef8cac5d3286ccdee82a25714860b2834288699a/src/main/runtime/orchestration/workers/approvals/terminal-worker-approval-holds.ts#L285-L307)已改，主工作端也再判定。该文件 1.4.285 至 287 字节相同，另组 288、289、290、313 源码字节相同。289 查到标签，发布页接口返回 404，不报已发行。变更主线前后两份源码的包版本都写 1.4.214，不能依赖包版本倒推代码。

**原机查三件事。** 以下位置均按 1.4.313 核对。

1. [一次还是两次](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/workers/approvals/worker-approval-report.ts#L22-L47)。同库同轮先核任务、派发、工作端及审批编号。逐项对上发起、关闭和补记。补记不另计一次审批，冲突保留。不能用活跃列表当历史全集。
2. [谁答的](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/shared/orchestration/approvals/worker-approval-payload.ts#L17-L91)。自动超时写 expired，其他关闭即使没有决定也能写 answered。只有 by 为 person 且有明确允许或拒绝才列入宿主记作人答的候选。另核实际身份和操作范围。协调方作答、转回终端、工作结束和未知均不能归给本人。
3. [何时操作](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/messages/message-insert.ts#L95-L121)。处理标记可在写入时一并标已读、已送达。[另一张决定表](https://github.com/stablyai/orca/blob/be7fd3666532d39bb58b0dc59d0b5c0dd1e39e1e/src/main/runtime/orchestration/db/decision-gates/decision-gate-store.ts#L124-L166)在解决或超时时都能写结束时刻。两表不能仅凭同任务拼在一起。

同批行号下，保管人只交付下表相对区间。缺时钟依据、身份、原动作或下游接收凭据的格子写待核与具体原因。必须保留未操作、跳过、超时和记录缺失之间的差别。

```text
批内行号,实际渠道和版本,同件依据,决定者类别,可见至开答,各次实际操作起止,提交至入信,入信至工作端取用,取用至继续,并行区间,同钟依据,待核原因
```

同人重叠的实际操作区间先求并集。不同人的投入另算，未阻塞其他工作的等待不得整段从总时长扣除。若只有同一连续时钟整秒截断的开关两条记录，显示差 d 秒只能把登记间隔保守限制在 max(0, d−1) 至 d+1 秒，不能给实际人时定界。没有原四对的对应原件，仍保留通常流程。

### C4、C5 的工程计时怎样避免重复相加

9c56b06 复核进程共 40.141168893 秒，外层记录的历史段 39.775260000 秒、当次材料 0.294087711 秒，其余 0.071821182 秒。输出中还出现历史包自己的当次材料段 0.452803069 秒，完全落在外层历史段内。把这段再加进去，光是三个子段就超过外层全程 0.380981887 秒。按同一进程的起止和包层级取最外层不交叠区间，不能按同名标签求和。

此前 32 次工程交接的原目录各有四次 Git 启动与成功退出。核对启动参数、进程内相同编号以及前后提交，其中每次仅一条带父提交查询的命令。原清单只给了计数脚本和结果，缺原始事件。现补交去掉工作目录和进程标识后的起止配对、参数及原件摘要。只证这段被记录的同步调用，不覆盖其他步骤或人的工作时间。

## B8、B12 · 同一问题先报未答，后来真的收到答复

**原机清单补查。** 找回同一问题的全部旧通知和回件，逐封看用途。只从能对应原答的那一封取 t2。若只剩终态与记录时间，t2 留空。保留原通知和当时的决定，不重发。此项接在上文“先核发件和回件”第 3 步后。

[Linux 初报](https://github.com/stablyai/orca/issues/70646)记录了通知，报告者明确说其中一个会话只有状态邮件，不能凭更晚的会话末态补出答复。另一个账号在[macOS 1.4.310 的两件普通本机问题](https://github.com/stablyai/orca/issues/70646#issuecomment-7758416517)中按原问题核对了回件。两件均无须重发，最终已答，旧通知仍在。原问题为各自零点，以下为报告所列相对时间换算的秒数。两地并非同一批工作。

|原件|未答通知 N|报告的工作结束 W|答复到达 R|通知到工作结束 W−N|工作结束到答复 R−W|误取通知会少算 R−N|
|---|---:|---:|---:|---:|---:|---:|
|A|58|405|433|347|28|375|
|B|354|2169|2250|1815|81|1896|

**可复核的部分。** 逐行用后两段相加对照总差。两条报告均称结果表时间仍落在通知时。1.4.310 [结果表及写入](https://github.com/stablyai/orca/blob/7c936cc5dd3f0223d0841aba906aa9f738243b04/src/main/runtime/orchestration/db/bot-requests/bot-request-outcomes.ts#L11-L60)按问题号保存一行，后答遇到冲突只更新状态。[通知入口](https://github.com/stablyai/orca/blob/7c936cc5dd3f0223d0841aba906aa9f738243b04/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-sender-notice.ts#L61-L87)把终态登记和通知放在同一事务中。源码解释为何会看到旧时间。它不能替代未公开的逐件原信、实装和时钟。报告未证明使用本项目的新会话参数，R 也不当然等于原信创建。上述差值不能用来修正原四对或计入人时。

**B11、C6 还要核哪一封被采用。**

- 先从[本地终态通知](https://github.com/stablyai/orca/blob/7c936cc5dd3f0223d0841aba906aa9f738243b04/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-sender-notice.ts#L166-L219)核是否沿用了原线程。通知能指向原信，并不因此具备答复载荷。查[派发和恢复](../scripts/orca_handoff.py)第 40–82、205–232、277–301 行。轮询先按载荷中的请求号找，找回时线程或载荷任一匹配即继续严查。若同线程通知缺答复载荷又在找回窗口内，后者可拒收，不能把拒收记为成员漏答。是否实际遇到须核原窗口。
- [答复处理](https://github.com/stablyai/orca/blob/7c936cc5dd3f0223d0841aba906aa9f738243b04/src/main/runtime/rpc/methods/orchestration/messaging/bot-request-answer.ts#L47-L68)还可同时把[同一助手其他会话中仍打开的转交](https://github.com/stablyai/orca/blob/7c936cc5dd3f0223d0841aba906aa9f738243b04/src/main/runtime/orchestration/mailbox/questions/question-reconcile.ts#L152-L178)记为已答。按原请求与转交关系去重，不能把每条已答记录都当成独立原件。不要从普通问题借用交接任务的结束字段。
- 保管人核全量信件和留存范围，独立复核人核身份、方向、前件、期限和信封。多封信时分别登记首封合格原答、实际存入版本、评分所依据版本和下游实际使用版本。核程序的正文与信封绑定，再核原评分单、交付物和原生事件。正文相同仍可能来自不同信，缺少可分辨的依据时保留争议。原配对要求唯一合格回件，不能选一封消除冲突。

~~~text
批内行号,原会话和派发可核,完整候选数,通知数,实际答复数,是否转交,有无旧时间,通知相对时界,答复相对时界,首个合格可辨,已存已评已用各自依据是否齐全,返工动作凭据,人工占用区间,是否可填t2,待核原因
~~~

**机会成本。** 只有找到收到通知后确实启动的重复工作和停手凭据，才按不重叠区间计实际多花的人时。另核被挤占的工作。无重发不等于无人返工。另一项[新会话审批现场](https://github.com/stablyai/orca/issues/60944)在[同一报告者的后续记录](https://github.com/stablyai/orca/issues/60944#issuecomment-7524371329)中，允许一次后有一件答回原问题，另四个会话又出现待批。只凭第一次允许不能断言整轮结束。没有人动手的起止，等待时间保留为等待。未经授权不重试、不点批准、不改权限。

## B8、B12 · 原信已到，首次保存还来得及吗

**先保留未进四对的两次投递。** 原信创建、原机首次存答、从已存答文返回回执是三个事件。若两种方法的剩余取件时间不同，只比较保存成功的回件，可能漏掉等得最久的任务。现有交接无法判定这是否发生。

1. 按上文“从原库恢复获确认的预览时点”和“能否先用原库判断在途是否重叠”两条只读查询，逐次核同一派工的领取秒 A、投递绑定秒 B、原始截止秒 D 和首次存答事务秒 H。D 为确认过的预览起点加 30 分钟。只适用已核版本、同机原生写入、默认 UTC 整秒、时钟连续且未回拨的路径。补录、导入及重派另查。
2. [当场存答与恢复](../scripts/orca_handoff.py)第 194–236、239–270、305–328 行都要在首次存答事务重新核状态。[状态与写入](../nivri/handoff.py)第 145–155、360–365 行要求未超时、仍可提交。故首次保存须满足 **A ≤ B ≤ H < D**。H 等于 D 已不满足。已存回件的状态判断先于过期判断，事后仍可看到它。有效的已存回执不能单独证明首次写入时刻。仅有绑定也不能推定 B 早于 D。
3. 按臂列 D−A 和 D−B。已有 H 时另列 D−H。先核算未配、缺件、迟到、有原信但未保存、原因不明各多少，同件有多个标签时只占一次投递。两臂分别查是否有从未取回或在截止前来不及存入的原件。任何冲突均保留，不以新件顶替。
4. 若能另证 t0 在发送调用内、t2 对应原信且先于 H 的事务取时，每端时钟误差至多 e 秒，则 **t2−t0 < H+1−A+2e ≤ D−A+2e**。首个不等号来自整秒向下取整，第二个来自 H 和 D 都是整秒。H 佚失时，只有另证原路径首次保存成功才可用最右界。独立实测下界若已达到上界，查绑定、时钟和口径，拒绝据此补数。缺件不能直接套界。
5. 原命令第 127、205–236、331–351 行默认最多 60 轮。若执行到整轮耗尽的超时报错，首轮不睡，最后一轮检查截止前已睡过 59 次。另证每次实际至少 4 秒且两端误差界有效时，必须有 **D−B+2e > 236 秒**。不满足即可排除该解释，满足仍须检查实际调用记录。提前退出、并发取回、恢复另列。两次轮询之间的睡眠可与作答重叠，不能从 t2−t0 扣掉 236 秒。

~~~text
批内行号,方法,原生首次保存可核,领取到截止秒,绑定到截止秒,首次保存到截止秒,每端误差界秒,原信创建区间与截止关系,能否排除完整轮询耗尽,未存或未配原因,时序冲突
~~~

只传相对间隔与分类。上一节本机问题的通知到回件即使超过 236 秒，也不能用来认定调用过这条命令。仍然缺原四对的受理、回件、质量和被挤占工作，保留通常流程。

**可独立复核的计时反例。** [外部评审批注](https://github.com/dotnet/docs/pull/52288#discussion_r2926953857)和[同一条下的 Bot 回复](https://github.com/dotnet/docs/pull/52288#discussion_r2926967796)创建于 2026 年 3 月 12 日 UTC 19:39:18、19:41:46，相隔 148 秒。后者指向的[修订提交](https://github.com/dotnet/docs/commit/1fd61495ad21c6f2906b99d9940418828b4939bd)提交者时间为 19:41:39，按显示时间相差 7 秒。提交者时钟和平台时钟未独立校准。148 秒仅是两条平台记录的创建间隔。不能拿 7 秒当传输时间，或把 148 秒当本人操作时间。后来又有 User 修改，最终被采用的文本见[交付倒查](field-evidence.md)。

## 失败前已经花了多久

B8、B12 的[工程交接](https://github.com/jhrlovexh-del/nivri/commit/29f30e31d6e8aab805e76a5545c16d0551864b39)有两次完整的进程起止记录。每行从启动离线复核到子进程退出，取同机单调时钟差，不含打包、排障或传输。含旧档的一列已在总时长内。

|结果|复核总秒数|其中读旧档及复核的秒数|其余秒数|
|---|---:|---:|---:|
|指定路径缺件，退出失败|44.802781698|44.296134237|0.506647461|
|补齐后复核通过|45.758836980|45.027537320|0.731299660|

失败时已花 44.296 秒核旧档。退出前没有取得当批通过记录。成功行也包含必要的旧档核查。两行合计 90.561618678 秒，不能相减后称为修复成本。下次先查本批应带路径与内容，遇缺件先定位，资料齐备后仍核全链。详见[原包恢复](field-evidence.md#离线恢复四个路径)。本批容器中单独找缺件、恢复的时间不含启动或历史复核，不能用来估算净节省。

**回到原四对。** [存储事务](../nivri/store.py)第 70–78、81–102 行先取得写锁，随后取一次时钟。写入沿用该值，退出上下文才提交，失败会回滚。上节 H 小于 D 约束的是首个成功存答事务的取时。要判提交完成是否也早于 D，另找同事务提交完成或原库随后已可读的时间上界。只有 H 时该格待核。原信创建 t2 更不能从 H 反推。只缩短原信到达后的复核，无法改变 t0 到 t2 的差额。原四对尚无新增计时原件，保留通常流程。

## 已在检查窗口内的工作

B8、B12 核对[同一次交付](https://github.com/jhrlovexh-del/nivri/commit/3818ec85b24af614dc8637e45282c692f2bd6965)。从工程档案沿前件摘要回查，对应材料见[复用与接手](field-evidence.md#复用与接手)。时点如下，均为该机 2026 年 12 月 19 日 UTC。

|原始记录|时钟所示|
|---|---|
|提交命令返回|22:46:23.950547|
|启动检查至检查返回|22:46:25.237340 至 22:50:06.156436|
|核原材料，读取经验|22:47:07|
|登记复用，已列出补件|22:48:24|
|开始推送|22:50:08.623876|

检查起止的单调钟差为 220.919094322 秒，同机 UTC 差为 220.919096 秒。中间两条整秒记录相差 77 秒，若时钟连续且只有截秒误差，间隔大于 76 秒、小于 78 秒。这两次取时在检查窗口内。不能把 77 秒另加到 220.919 秒上，也不能把 77 秒全算成补件用工或声称节省了这么久。提交命令返回时正文已定，本批能直接核实的是推送前补齐了离线核对依据。

原四对复算先把每个动作的区间与起止依据放回对应任务。对同一时钟的等待和并行工作求区间并集，另记实际人时。若要声称缩短某段能让交付提前，还须核后续是否必须等它完成，及另一条并行工作何时结束。此处没有原四对的新时点或质量裁决。继续通常流程。

## 首条已修回复不能作为终点

B8、B12 核[同版两条质疑](field-evidence.md#决定前看到了哪些质疑)。以下只算外部公开事件间隔。按同一条质疑串联回复，按同一条提交历史核撤销。时间均为 2026-12-10 UTC。

|可复算的区间|秒|说明|
|---|---:|---|
|[跨日质疑](https://github.com/stablyai/orca/pull/62902#discussion_r4880189831) 22:26:06 → [作者称已修](https://github.com/stablyai/orca/pull/62902#discussion_r4880295657) 22:35:59|593|早一秒的[另一条确认](https://github.com/stablyai/orca/pull/62902#discussion_r4880295374)针对是否已配置。|
|作者称已修 → [作者撤回](https://github.com/stablyai/orca/pull/62902#discussion_r4880330127) 22:39:13 → [机器人改口](https://github.com/stablyai/orca/pull/62902#discussion_r4880338104) 22:39:54|194、41|首个截止点会漏掉撤回。|
|[提交日期判断](https://github.com/stablyai/orca/commit/dc136e410310e0e36be4414e93108c657870eaa0) 22:35:53 → [撤销](https://github.com/stablyai/orca/commit/834bf225757c37bc298a0490a7ae4d099d4404d1) 22:39:09|196|取提交记录的时间，不能拿回复时刻拼接。|
|[改为刷新失败清空](https://github.com/stablyai/orca/commit/19c45d9eef5659195691a758a3a208fc9b724f69) 22:40:50 → [撤销](https://github.com/stablyai/orca/commit/890774e3d659176f83fd8553c5822bf5ef4d10b2) 22:41:58|68|对照前一次撤销与本次撤销的整树，均为 `57e3ca7e`，中间为 `bdab016a`。|
|跨日质疑 → [明确接受风险](https://github.com/stablyai/orca/pull/62902#discussion_r4880366008) 22:42:38 → [评审坚持未修](https://github.com/stablyai/orca/pull/62902#discussion_r4880377953) 22:43:38|992、60|合计 1,052 秒，比截到首次“已修”多 459 秒，仍无该问题修复完成的时刻。|

从原机取原四对时，保留每次首次交付、异议、撤回和最后可验交付的原始次序，按最终同质量结果配对。已决定接受风险与已消除风险分栏。无法满足原质量要求时先记失败，不能把较早的回复选成成功终点。重叠区间不相加，另查主动工时、等待、被推迟的工作及恢复时间。这里的 459 秒不代表返工人时，更不能填进原四对。

B7 的费用也要回到原账。[接口](https://github.com/stablyai/orca/blob/97a29f12b9681a51373a07b86b1cd1a4dea30b1b/src/main/backend/usage-service.ts#L103-L139)传递估价，部分缺价与全无报价走不同路径，另一路缺价可计零。[显示格式](https://github.com/stablyai/orca/blob/97a29f12b9681a51373a07b86b1cd1a4dea30b1b/src/shared/agent-usage/display/api-spend-format.ts#L44-L59)能退回用量，[悬停说明](https://github.com/stablyai/orca/blob/97a29f12b9681a51373a07b86b1cd1a4dea30b1b/src/renderer/src/components/status-bar/usage/usage-chip-title.ts#L68-L115)聚合本机登录。不能把本机当单任务、估价当实付、无报价当免费。[另一帖的 20,000 与 7](https://github.com/stablyai/orca/pull/63160#issuecomment-7596169367)是给定语料下计数代理读到的项数，未测真实工作时长。原四对仍只据交接保留“新流程慢约 22.5%”，沿用通常流程。

## 空应用缓存与系统缓存

B8、B12。[这份真实提案](https://github.com/stablyai/orca/pull/64454)的 Performance 表报告同一 Windows 快照，每种负载下按 A、B、B、A 执行，A 保留按全文件大小设置的等待，B 移除它。每格是两次均值。清的是应用缓存，系统文件缓存保留。原作者另标了合成截图，截图不用于计时或质量判定。

|作者报告的窗口|A 均值（秒）|B 均值（秒）|同窗口 A 减 B（秒）|
|---|---:|---:|---:|
|同时有检查|99.44|12.83|86.61|
|重负载检查结束后|92.11|2.16|89.95|

若错把并发时 A 和重负载检查结束后的 B 相减，会报 97.28 秒，比同一并发窗口多 10.67 秒。只能按原表复算，未取到逐次起止、实施前源码与每次覆盖清单，无法逐对还原、归因或验证同质量。[当前提案](https://github.com/stablyai/orca/blob/2bb06da9c03d0f73015f3e283256cae1a7999a21/src/main/antigravity-usage/scanner.ts#L65-L94)在文件指纹相同时复用已有记录，也可能在读取失败时保留旧值。[指纹](https://github.com/stablyai/orca/blob/2bb06da9c03d0f73015f3e283256cae1a7999a21/src/main/antigravity-usage/conversation-sources.ts#L75-L94)含数据库及其预写日志。结果非空不能证明扫描完整。

**回查原四对。** 原机保管人仅查已有资料。每边先找分段起止、并发检查的起止及对应快照，分列应用缓存、系统缓存、读取失败后沿用的旧结果。可在原机附表按分段记下，缺记录填未知。对相交窗口先合并再取交集，交叠时长只作环境说明，不能从耗时扣除。复核人先比最后交付的覆盖、遗漏和时效，再在同一对内计算新减通常，禁止跨对拼凑较好的端点。

~~~text
配对代号,流程,分段,起点微秒,终点微秒,并发检查区间微秒,应用缓存,系统缓存,输入快照可核,缺失或沿用旧结果,同质量终点可核,原机依据代号
~~~

本例能识别混用窗口造成的偏差，不能解释 Nivri 原四对为何慢。没有可重算的分段原件，保留通常流程和交接所述约慢 22.5% 的结论。未启动新试验。

## 辅导时间和作答起止

B8、B12。配合[B9、B10 和单列 X6](field-evidence.md#复习提醒与独立首答)核两种常见偏差。下列结果来自外部记录，均不计入原四对。

**一项研究有三种时间口径。** [论文方法](https://arxiv.org/pdf/2611.20061v1#page=10)按整场不足六分钟排除五人。最终匿名表的 `practice_minutes` 只计辅导，四组各有 44、52、46、12 人在这一段少于六分钟。若误套整场门槛会再删 154/400 人，四组删去比例也不同。[计时处理](https://arxiv.org/pdf/2611.20061v1#page=17)将超过第三四分位数加三倍四分位距的值截到上限，涉及计时器的 1.5%。不能由公开列还原每次原始等待。

|问题|按公开表复算|能回答的范围|
|---|---|---|
|实际列均值差多少|13.2621 − (6.7701 + 7.3160)/2 ≈ 6.2190 分钟|辅导组与两种解释组等权均值之差，使用未舍入列计算。|
|控制前测后差多少|[脚本对比编码](https://github.com/the-oak-lab/scaffolded-error-correction/blob/98c52a668fc6ba76fa330eb9539ab893616111ba/socratic_analysis.R#L7-L28)与标准化前测做完整交互，最小二乘得 6.20485 分钟，t=10.7012|按[表 S3](https://arxiv.org/pdf/2611.20061v1#page=44)引用 6.21 分钟、t=10.70 合法。公开列复算的系数直接保留两位为 6.20，末位差异待核，不擅改表。|
|能否证明按时交付|没有项目交付时刻、截止和被挤掉的工作|不能从辅导时长推断交付延误或净收益。|

**另一个系统按动作归集时间。** 在前述 KDD 的 2,690 对中，后一步 `Step Duration (sec)` 与结束减开始的绝对差超过一秒有 170 对。若把开始换成首次事务，则有 2,630 对。按[官方定义](https://kdd.org/kdd-cup/view/kdd-cup-2010-student-performance-evaluation/Data)，该列合计归入步骤的各次事务时长。差值不能自动命名为等待或返工。

原四对在原机分列端到端、各段起止、按动作归集的时长及截尾规则。先固定比较终点和质量，跨段重叠只计一次。缺少起止证据时保留原列，不反推未记录的开始。沿用通常流程。

## 停派前后发生了什么

**B8 核实际被占用的人时，B12 核从请求到同质验收的全程。** A1 同时核是否遵守本人暂停决定。沿用[原四对口径](#原机保管人逐项打勾)，只追已有原件，不清空草稿、不重发、不改设置。

### 哪个时钟能说明等待

- [1.4.253 现场](https://github.com/stablyai/orca/issues/38539#issuecomment-6732019783)只报终端草稿保持超过十分钟，清空后两条通知一起通过。不能给每条各记十分钟，更不能算二十分钟主动工作。[十分钟常量](https://github.com/stablyai/orca/blob/27eb5e2a6c5017c6fdcba4fee16bf54256550c6f/src/main/runtime/claude-open-dialog-hold.ts#L3-L5)用于[输入或无归属草稿的判断](https://github.com/stablyai/orca/blob/27eb5e2a6c5017c6fdcba4fee16bf54256550c6f/src/main/runtime/terminal/wait/terminal-wait-settlements.ts#L146-L179)。它不从消息入队起算，另有对话等待分支。越过该时长仍未投递，不足以证明计时器失效。
- [最初报告](https://github.com/stablyai/orca/issues/38539)提到 500 毫秒。[1.4.314 默认值](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/runtime/orchestration/mailbox/terminal-pointer/mailbox-pointer-stage.ts#L25-L32)可受配置及 [Windows 主机延迟](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/runtime/orchestration/terminal-authority/write-orchestration-pointer-pty.ts#L71-L84)影响。[排程](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/runtime/orchestration/mailbox/terminal-pointer/mailbox-pointer-stage.ts#L161-L207)约束最早尝试回车的时刻。不能倒填早期安装的实耗，也不代表投递完成。
- [1.4.314 另一现场](https://github.com/stablyai/orca/issues/69316#issuecomment-7875291477)报告禁用提示后同一邮件在一秒内送达。没有原等待起止、同负载配对和验收结果。两份简报原先未到，不能把缺失记成零或与另一案例相减。

### 原机按任务查顺序

只在同一获准只读副本查。每个事件一行，原任务与复核任务按各自编号分开。保留没有后续事件的任务和找不到原任务的事件。任务编号、时间和原始关联只供本机核对。

```sql
WITH trail AS (
 SELECT id,stamp,kind,CASE WHEN kind='handoff' THEN CAST(id AS TEXT) ELSE ref END task,
        CASE WHEN kind='handoff_stop' THEN json_extract(payload,'$.reason')='restore' END restored,
        CASE WHEN kind='channel_event' THEN json_extract(payload,'$.phase')
             WHEN kind='routine_result' THEN json_extract(payload,'$.outcome') END detail
 FROM entries WHERE kind IN ('handoff','handoff_claim','handoff_sent','handoff_stop',
   'channel_open','channel_event','routine_result','handoff_reply','handoff_accept')
)
SELECT e.task,j.id job,json_extract(j.payload,'$.parent') parent,
       e.id,e.stamp,e.kind,e.restored,e.detail
FROM trail e LEFT JOIN entries j ON j.kind='handoff' AND CAST(j.id AS TEXT)=e.task
ORDER BY e.task,e.id;
```

先核同库写入顺序。缺任务、事件早于任务、重复或来源冲突逐项保留。restored 为 1 表示[恢复程序](../nivri/handoff.py)第 205–219 行自动停派。无原因字段得空值，另查第 291–297 行对应的原始操作。已领取、已提交甚至复核通过时都可能登记停派。当前状态还可能先显示争议，不能据状态反推本人操作。

| 本地写入 | 仍需哪份原件 | 复核人如何处理 |
| --- | --- | --- |
| [领取到外发回执](../scripts/orca_handoff.py)第 158–192 行 | 同一请求的宿主发起、接收、开始执行和停止回执 | 领取先提交，调用发生在两次写入之间。停派夹在其中，晚写回执无法判定发起在停派哪一侧。缺回执不重发 |
| [例行转交](../scripts/grok_routine.py)第 68–105 行 | 同一转交的渠道请求、实际运行和产物 | 先登记取用，后请求，再写结果。accepted 只说明收到 HTTP 200。普通[取用](../nivri/channels.py)也能写 channel_open，不能单凭此行算一次发送 |
| 暂停与返工 | 本人暂停范围及生效点、渠道时钟偏差、已在途的任务、补发与改正记录 | 分报停派后新发、停派前已发后执行和顺序不明。只有生效上界早于发起下界才判明确后发。无在途取消约定时，另记实际后果，不推定取消已生效 |

将可核对的等待、重新输入、澄清、撤销与重做分别落回原臂。主动操作按人合并重叠区间，被挤任务另取原计划与实际去向。机器等待只按原端点进入墙钟，不能把已含的返工再加一次。缺同任务关联或时钟重叠就报界或待核。原四对分段与质量原件仍缺，新流程约慢 22.5% 沿用交接值，保留通常流程。

## 同一变化的耗时与吞吐量

**B8、B12 先核“慢”的分母。** [CPython 的 Linux 实测记录](https://github.com/python/cpython/issues/100425#issuecomment-1364481390)写约慢 30%。所列每次求和的五次汇总均值为旧版 37.6、新版 55.2 微秒。每条命令还各展示一次取五轮最佳的输出，旧版 37.6、新版 55.0。不要将展示值混入均值。

| 对同一组均值提问 | 算法 | 结果 |
| --- | --- | ---: |
| 每次比原来多用多少时间 | (55.2 − 37.6) ÷ 37.6 | 46.81% |
| 串行连续做同样工作，单位时间少做多少 | 1 − 37.6 ÷ 55.2 | 31.88% |
| 要回到原用时，新版自身须减去多少 | (55.2 − 37.6) ÷ 55.2 | 31.88% |

照引“约慢 30%”保留原话。第二行是由时长倒推的比率，未测系统吞吐量，也不能代原作者指定分母。[两次提交比较](https://github.com/python/cpython/compare/1ecfd1ebf1f53ef6ac82085b25ed09952b470d4e...3e46f9fe05b40ee42009878620f448d3a4b44cb5)横跨七个提交，含[求和改动](https://github.com/python/cpython/commit/5d84966cce6c596da22922a07f49bde959ff5201)和其他改动。命令每次重新生成同分布输入，未留下同一份输入的逐次配对。不能把整个差额归因于某一个分支。

[另一个平台的原始记录](https://github.com/python/cpython/issues/100425#issuecomment-1362861192)比较的是早期提交。[作者回应](https://github.com/python/cpython/issues/100425#issuecomment-1363330180)也区分平台，并说明还没计过换用另一种求和步骤的耗时。讨论中出现过新方案，不能把原方法的时间移给它。

**同一批已交结果也可能省略不同工序。** [M4 的 245 号说明第 11、14–15 页](https://github.com/Mcompetitions/M4-methods/blob/6c1067e5a57161249b17289a565178dc7a3fb3ca/245%20-%20pmontman/M4-Method-Description.pdf#page=11)分别给出预训练模型、预先计算的单项预测和特征，以及从头训练的路径。说明中“数小时”不能回填某次执行。[118 号第 6 页](https://github.com/Mcompetitions/M4-methods/blob/6c1067e5a57161249b17289a565178dc7a3fb3ca/118%20-%20slaweks17/ES_RNN_SlawekSmyl.pdf#page=6)列四个程序，分点预测与区间预测，并可并行。不能把四项相加当点预测墙钟。复算已发布的误差也没有计到产出预测的时间。

**回到原四对。** 保管人先按原输出确认 22.5% 的分母、汇总方式和版本。复核人逐臂对照开始时已有材料、哪些步骤本次真实执行、结果能否用相同质量验收。只在累计时长比确为 1.225 时，回到原用时才需从新流程自身缩短约 18.37%。该数是条件目标。缺实际分段和工作范围，保留通常流程。

## 身份重发与唤醒成本

**B8、B12 先分事件、用量和实付。** [C1 的重发记录](field-evidence.md#身份通知出现了多少次)来自另一账号。以下只复核已公开汇总，未取得逐次用量明细、账单或本人计时。不能把两份报告当作同一批请求。

| 宿主原件 | 可复算的数 | 不能据此推断 |
| --- | --- | --- |
| [12 月 11–16 日现场](https://github.com/stablyai/orca/issues/71183)，同一安装的七个机器人与终端 | 闲置超过 65 分钟后，机器人 37 次中 37 次完整重发，终端 5 次中 5 次。另按消息触发列 35 次，其中随首条消息带身份更新块的有 13 次，其余三组为 9、8、5 次 | 35 与 37 的筛选条件不同，不补造差额两次的原因。13 次带更新块不能证明更新触发唤醒，也不能把这 13 次写入的约 300 万个词元都归给身份文件 |
| [同账号注明由助手代答的跟进](https://github.com/stablyai/orca/issues/71183#issuecomment-7770249676)，窗口扩为 12 月 5–16 日 | 分组 13、11、8、5 仍合计 37。报告列出的 25 次疑似空闲压缩中，14 次在观察期内未再有消息，占 56% | 不能按总数相等把两表逐次配对。54–55 分钟是观察到的间隔，超过 65 分钟是分组规则。未核到开关值，期末未再收到消息也不等于永远不再用 |
| 同一跟进按唤醒时平均写入量比较 | 8 次压缩组约 18 万，13 次未压缩组约 26.7 万。按后者作分母，前者约低 32.6% | 分组不同，缺同输入配对和压缩本身成本。此比例不等于节时、净节费或身份保留率 |

**回到被引的原表。** 跟进提到从 268k 到 140k。[上游计量表](https://github.com/stablyai/orca/pull/57173)的 268k 是上下文长度。该行不压缩是 536k 个折算单位，压缩加下一条消息是 140k 个折算单位，前者约为后者的 3.83 倍。表中采用一小时缓存费率，缓存读、写、输出分别按基础输入价的 0.1、2、5 倍。可照引原话，实际比较须同列同单位。不能用唤醒时的写入量去验证整条路径的费用倍数，也不能沿用这套权重给 Nivri 估账。

**原机保管人如何取。** 先按同一会话逐次对回版本、启动或恢复、上次活动、身份文件实际变动、压缩原因和后续首次消息。再由计费保管人按真实账单分别取普通输入、缓存读取、不同期限的缓存写入和输出，核是否已含在输入中。压缩与后续请求各记一次，未再唤醒也保留已经发生的压缩成本。实际付款按账单核，无分摊依据只报用量。团队另取主动操作时段、首个合格答复、验收与返工。原四对缺这些对应记录，仍用通常流程，交接所称约慢 22.5% 未改。

## 同一份答案为何会在另一台机器上失分

**B8、B12，核同一件的可比成本。** [原始报告](https://github.com/evalplus/evalplus/issues/5)记载同一答案文件在本机约 40% 通过，换远端约 23%，手动把最短时限从 50 毫秒改至 5 秒后约 40%。[同一人跟进](https://github.com/evalplus/evalplus/issues/5#issuecomment-1603508910)称 100 毫秒也约 40%。[当时实现](https://github.com/evalplus/evalplus/blob/829272070656fc9b8eb353e858f8b918d534d66c/evalplus/eval/__init__.py#L128-L177)对每个输入取 50 毫秒与两倍参考耗时中较大者。[后续改动](https://github.com/evalplus/evalplus/blob/98b02c6b0aab0f704dcb2d93329eb7c85aca59f2/evalplus/eval/__init__.py#L172-L177)将前者默认改为 100 毫秒。报告没有给每件实耗，不能算出节省的秒数或推定所有差异都由机器引起。

**不能靠删去超时排快慢。** 另一个[参考解复评记录](https://github.com/evalplus/evalplus/issues/335)列出每机曾经未过的题，明确排除 HumanEval 32。按表中每题均跑足所列轮数复算，缺逐次日志，以下只适用于被列出的题。

|机器及并发|筛出题数 × 轮数|失败|超时|其余通过|至少几题出现过两种结果|
|---|---|---|---|---|---|
|macOS，8 核 16 个进程|10 × 5|39|0|11|每题至多过 4 次，至少 3 题|
|Linux，4 核 8 个进程|7 × 3|14|2|5|每题至多过 2 次，至少 3 题|

两边共同的是 HumanEval 139 与 MBPP 255、389、392、583、599、630。macOS 还列 HumanEval 83 与 MBPP 271、603。扣除独有三题的未通过次数，共同七题 macOS 最少 39−3×5=24 次未过，最多 min(35,39−3)=35 次。按各自总次数计算，macOS 在 68.57%–100% 之间，Linux 为 16/21 即 76.19%，排不出高低。若漏掉超时而仍除以 21，Linux 就只剩 66.67%，会制造低于另一边下界的表象。两机协议与负载不同，未通过比例也无法代替耗时。

报告人称 macOS 空闲时逐题各三轮均过。核当时 [单输入异常处理](https://github.com/evalplus/evalplus/blob/v0.3.1/evalplus/eval/__init__.py#L150-L216)与[整组状态](https://github.com/evalplus/evalplus/blob/v0.3.1/evalplus/eval/__init__.py#L261-L281)，单输入触及时限可能归为失败。不能靠失败标签判答案错，也不能把 39 次都归为超时。

**对回原机四对。** [原卷复现记录](https://github.com/evalplus/evalplus/issues/54)第一包先用 24.11 秒计算参考结果，第二包读取缓存，两包进度栏均显示约 5 秒。它们使用已生成的不同答案，进度栏没有覆盖生成和首次准备。[放宽时限建议](https://github.com/evalplus/evalplus/issues/54#issuecomment-1829146787)晚于清理后的回报，不可倒填。取证时逐对保留以下分界。

1. 同一原件、同一截止规则下，分别标明参考计算、缓存读写、排队、执行、复核与返工的已记起止。耗时取原机实记，时限另列。预先准备若在任务外共享，保留原账，列明谁承担及有无分摊依据。
2. 逐次关联实际评测版本、有效参数、并发、单项和整组退出原因。失败但无分段证据，记失败、原因待核。保留所有重试和放弃，按既定质量条件取首次可交付时点，不用最后一次成功耗时覆盖前面的等待。
3. 同件缺一侧或计时口径改变时单列，不以另一包、进度条或参数补齐。原四对仍缺可对回的分段，不据这些外部记录调整约慢 22.5% 的交接结论，维持通常流程。

## 四个分支里的前段只能算一次

**B8、B12，已发生的本机模型核查。** [当时存档方式](https://github.com/jhrlovexh-del/nivri/commit/78a3adcae1daecc2c90b96dfa2e34928d7035b57)见 `scripts/inquiry_pilot.py` 第 43–81、113–188 行。按[引用与截断报告](field-evidence.md#相同引用通过率下的两种失分)的完整批次，每款模型的前段有四题各三次请求，后段四个分支各追加三题、两种问法。每款 12+4×6=36 次。两个模型只加八个分支整库，会得到 8×18=144 次，再加两个前库会得到 168 次。真实报告为 72 次，前段每件只算一次。不能据次数倍数推算时间倍数。

1. 保管人按模型与批次分组。先核前库与建档导出全部记录，再逐库按登记号核完整前缀的五列内容。必须一致。原库和四份前缀中同一记录只收一次，缺件或前缀不同先查来源。分支新增即使本地编号相同也要分别保留。
2. 逐库双向对回每一请求、唯一结束和摘要。若全程按空库顺序且无其他登记，前段到 42，恢复会话 43。无新材料分支的三条明确追问后核对，先查结束号 47、51、55。另三分支各题多一条材料，先查 48、53、58。号只作定位，须核实际分支、题号、问法、前件及所附证据。
3. 先查每条结束记录的 `elapsed_ms`、`prompt_tokens`、`completion_tokens` 是否存在及有效。旧摘要累加时缺项按零，加总相等不能证明齐件。按前段一次和各分支增量分别报已有合计、未知件数与覆盖，再对回摘要。截断的实耗保留。不要把拆到四个分支的共用时间再收四遍。
4. 当时 `nivri/engine.py` 第 247–257、283–314 行从工作线程开始量到准备写回事务前，按整毫秒向下取整。请求超时 75 秒，登记期限另加 5 秒。`scripts/revision_pilot.py` 第 103–117 行从获任务号后另等至多约 85 秒才停止轮询。三者不可相加。按当时实现，正常与截断项均须低于 75000 毫秒才会保留该状态。72 项在该字段累计至多 5399928 毫秒，仅是记录上界。没有逐项实耗或端到端时长。

### 同一组公开回执能证明多少成本

[八份既有录制](field-evidence.md#已返回内容也可能没有完整交付)中，只取每份最后响应的 usage 一次。三件流式按原顺序拼回事件，另五件按归档键序、两空格缩进、非 ASCII 转义且末尾不加换行复原。八件均能复算出录制时登记的响应体 SHA-256。此法只核这批存档，不能证明原件之外的计费或用户体验。

|终态|件数|输入 token|输出 token|合计|
|---|---|---|---|---|
|未完成|6|365|160|525|
|完成|2|130|102|232|
|全部|8|495|262|757|

**漏算与重复。** 只保留已完成会漏记 525 个 token。推理明细中的 64 已包含在输出内。三份流的增量和终态相符，也不能重复计量。不能把 525/757 当作经济损失比例，缺有效单价和实付。两份截断文字请求只差流式开关，输出均为 16 个 token，文字分别有 75 和 59 个字符，不能视为同一答卷。

**计时反例。** 两份并行调用请求仅流式开关不同，生成的两组工具参数逐字相同，输入、输出各为 65、51。2026 年 10 月 11 日 UTC 21 时 13 分，流式的录制开始、服务创建、服务完成三时点的秒数为 28、29、30，非流式为 31、31、32。服务字段之差均为 1 秒。若把[发送前取的本机时刻](https://github.com/kartsan03/wiretruth/blob/bdbf10ab374566ae5e2e97271d19b1389cec82a3/src/wiretruth/recorder.py#L420-L447)错作服务创建时刻，就变成 2 秒对 1 秒。记录只有整秒，未核跨钟偏差，缺本机末字节与验收时刻，不能判断哪条更快。另六份没有服务完成时刻。

将[入库目录](https://github.com/kartsan03/wiretruth/tree/7b26a312f033a08a245fe50b188c42f9428f5840/suite/fixtures/openai-responses)八个原文件放在同一目录，用 Python 3.12 或 3.13 正常启用断言，在该目录离线复算。程序不导入附件、不发请求。摘要不符时先核版本和字节表示，不覆盖原件。

~~~python
import hashlib, json
from pathlib import Path

seen, sums = set(), {}
tags = ["tools.parallel-calls", "truncation.text", "truncation.tool-call-args"]
tags += [t + "-stream" for t in tags]
tags += ["truncation.structured-output", "truncation.reasoning-only"]
for tag in tags:
    f = json.loads(Path(tag + ".json").read_bytes())
    p = f["provenance"]
    assert f["tier"] == "recorded" and not f["derived_from"]
    assert p["ci_run"] == "https://github.com/kartsan03/wiretruth/actions/runs/38175457862"
    exchange, = f["exchanges"]
    r = exchange["response"]
    assert r["status"] == 200 and r["end"] == "clean"
    b = r["body"]
    if "sse" in b:
        text = "".join(b["sse"])
        events = [json.loads(s.split("data: ", 1)[1]) for s in b["sse"]]
        assert [e["sequence_number"] for e in events] == list(range(len(events)))
        final = events[-1]["response"]
        assert events[-1]["type"] == "response." + final["status"]
    else:
        final = b["json"]
        text = json.dumps(final, indent=2, ensure_ascii=True)
    assert hashlib.sha256(text.encode()).hexdigest() == p["raw_sha256"]
    assert final["id"] not in seen
    seen.add(final["id"])
    u = final["usage"]
    amounts = [u["input_tokens"], u["output_tokens"], u["total_tokens"]]
    assert sum(amounts[:2]) == amounts[2]
    group = sums.setdefault(final["status"], [0, 0, 0])
    for i, n in enumerate(amounts):
        group[i] += n
    print(tag, p["recorded_at"], final["created_at"], final["completed_at"], amounts)
print(sums)
~~~

原四对仍缺逐件计时、质量与成本凭据。此处分支计数和不同主机的时间字段均不能代填，继续使用通常流程，未证明消除约 22.5% 的耗时差。

## 两次请求共用的等待如何计时

**B8、B12。** 按[两份短号相同的公开协作记录](field-evidence.md#两份回放短号相同)对照事件时间和元数据 K、L 列。使用[原始事件时钟](https://p-lambda.github.io/coauthor/assets/js/async.js)的毫秒差，首末跨度不含未记录的准备、提交和验收。计算从请求到候选展示的时间段时，每次请求加一，每次新展示减一。从零变一开始，回到零结束。以下只指候选尚未全部显示的窗口，不能据此假定人一直没有做别的事。

|创作表行|事件数|首末跨度|换算分钟与原表|逐次等待之和|并集|
|---|---|---|---|---|---|
|664|2165|752424 毫秒|12.54|15398 毫秒|15398 毫秒|
|724|2439|558815 毫秒|9.31|41283 毫秒|39164 毫秒|

**多算的 2119 毫秒有原件。** 第二场以事件 2293 为零点。两次请求依次在 0、93 毫秒，两次展示在 2212、2277 毫秒。两次等待相加为 2212+2277−93=4396 毫秒，两段并集只有 2277 毫秒。无须假定哪个响应先返回。事件 2304 选中候选，2306 的实际插入与第二组下标 4 逐字相符，第一组无此文本。可以定位选用了哪组，不能据此断言第一组没有耗时或无需计费。

同题的两位作者、过程和结果不同，不能按 12.54 与 9.31 分钟给流程排序。回到原四对，须分别保留每次请求、展示、本人操作、实际交付和费用。共用等待只算一次，各次用量单列。缺展示或同钟依据不补零。原四对未恢复分段，约慢 22.5% 的交接结论不变，维持通常流程。

## 查询记录里哪些能算出展示前的等待

**B8、B12。** 在[未点选建议的 56 场](field-evidence.md#没点选建议能否说明本人独立完成)中，37 场既无请求也无展示。另 19 场按[CoAuthor 表 1、2](https://arxiv.org/pdf/2201.06796)区分发起事件与完整的查询过程。用户侧 suggestion-get 后可以有一次接口侧关闭或光标前移，再到接口侧 suggestion-open。只按原始事件号连续对齐。

|创作或议论|场数|用户发起事件|原表 G 列合计|可配对到展示的完整过程|
|---|---|---|---|---|
|创作|7|19|16|16|
|议论|12|58|23|23|

11 场发起次数和展示次数相等，另 8 场发起较多。元数据与完整过程的计数相符。38 段直接相邻，1 段间隔光标前移。以议论表第 606 行为例，18 个发起事件只有 1 次展示。事件 1230、1231、1232 分别对应发起、接口移动光标、展示，以发起为零点相差 0、3、2265 毫秒。不能将这一段耗时套给其他 17 个发起事件。

39 个完整过程的末减首合计 83920 毫秒，范围 1393–3513 毫秒。19 场首末日志跨度合计 11900640 毫秒。另 38 个发起事件缺符合上述顺序的展示，可能涉及不同原因，不能据此判服务失败、零成本或已产生同数的计费调用。已量到的展示时差不覆盖全部等待，更不等于可节省的时间。原四对仍缺逐件分段，保留通常流程。

**两种看似合理的算法为什么不可靠。** 不核顺序，给每个请求配之后的首次展示，会得到 58 段共 2731006 毫秒，还有 19 次到会话结束都找不到之后的展示。有多次请求共用同一终点。合并重叠后仍有 1134076 毫秒，其中 7 个合并区间包含 4076 次用户文本插入或删除事件。合并只能处理重叠，不能证明这一整段都在等候。

**另看展示到关闭。** 39 组展示均有对应的关闭事件，合计 396141 毫秒。37 组由用户关闭，两组由接口关闭。区间内部没有文本插删，仍无法确认用户始终在阅读或被阻塞。以下脚本只适用于这批记录。按上节两张元数据表筛 H 等于零，用 C 列完整号在[目录](https://coauthor.stanford.edu/browse/)定位回放，将对应的 v1.0 逐行事件文件各一次作为参数传给 Python 3.12 或 3.13，启用断言。核对文件数、发起、展示、候选条数，以及两段总毫秒。遇到缺件先核范围，不补零。

~~~python
from collections import Counter
from pathlib import Path
import json,sys

totals = Counter()
for path in sys.argv[1:]:
    log = list(map(json.loads, Path(path).read_bytes().splitlines()))
    assert all(i == e["eventNum"] for i, e in enumerate(log))
    times = [e["eventTimestamp"] for e in log]
    assert times == sorted(times)
    get = opened = size = shown = latency = 0
    active = None
    for i, e in enumerate(log):
        name = e["eventName"]
        assert name not in ("suggestion-reopen", "suggestion-select")
        assert (name, e["eventSource"]) != ("text-insert", "api")
        if name == "suggestion-get":
            get += 1
        if name == "suggestion-open":
            assert i and active is None and e["eventSource"] == "api"
            j = i - 1
            if log[j]["eventSource"] == "api" and log[j]["eventName"] in (
                "suggestion-close", "cursor-forward"
            ):
                j -= 1
            assert j >= 0 and log[j]["eventName"] == "suggestion-get"
            assert log[j]["eventSource"] == "user"
            suggestions = e["currentSuggestions"]
            assert suggestions and all(x["trimmed"].strip() for x in suggestions)
            size += len(suggestions)
            latency += times[i] - times[j]
            active = i
            opened += 1
        if name == "suggestion-close":
            assert active is not None
            shown += times[i] - times[active]
            active = None
    assert active is None
    totals.update(files=1, get=get, opened=opened, candidates=size,
                  request_ms=latency, display_ms=shown)
print(dict(totals))
~~~

## 条件批准时执行到哪一步

**B8、B12，另核 C6。** [公开变更](https://github.com/scipy/scipy/pull/27158)的[批准记录](https://github.com/scipy/scipy/pull/27158#pullrequestreview-6328635262)带有检查通过的条件。以批准指向的 8f7494e 对齐[同一运行](https://github.com/scipy/scipy/actions/runs/49251751132)和[具体任务](https://github.com/scipy/scipy/actions/runs/49251751132/job/151551936493)，以下均为 2026 年 12 月 14 日 UTC。

1. 首次尝试 09:12:43 开始，次秒状态为 action_required。后一次 09:59:53 开始。不能把中间间隔归作持续计算时间。
2. 任务 10:00:13 开始，测试步骤 10:20:27 开始，10:20:53 条件批准。到批准时，该步骤已走 26 秒，仍有 657 秒才结束。步骤 10:31:50 结束，任务 10:31:56 失败。步骤 683 秒已包含在任务的 1903 秒中，不能重复累加。
3. 第二次尝试状态为失败，记录的更新时间 10:43:08。14:06:59 合入。更新时间与合入相隔 12231 秒，不能据此推定人在等、这段时间可节省，或所有检查都已通过。

**失败归属。** 该任务公开日志结尾 18 个失败项均记为执行进程崩溃。9 个在线性代数，3 个在稀疏模块，插值和优化各 2 个，聚类和特殊函数各 1 个。唯一的特殊函数失败项是 test_orthogonal.py 中的 test_roots_jacobi，未列此次变更的两个用例。不能直接归因于所改函数，也不能据失败清单缺名宣称原问题已复验。原四对仍缺各臂分段和交付原件，维持通常流程，约慢 22.5% 的交接结论未改。

## 从报告到出包

**B8、B12，真实使用方的公开时间。** 先按[两库报告与发行原件](field-evidence.md#向下游确认后究竟发了哪一份)分开记时。以下均为 2026 年 UTC。GitHub 取事件时间，PyPI 取 sdist 文件的 upload_time_iso_8601。保留后者小数，遇到秒级事件，差值只列到整秒。两条处理路径有重叠。

|起点到终点|两端记录|按所列时间相减|
|---|---|---:|
|SciPy 报告至 CAMB 报告|06-22 07:53:44 至 08:17:43|23 分 59 秒|
|CAMB 报告至[议题出现修改引用](https://api.github.com/repos/cmbant/CAMB/issues/202/timeline)|06-22 08:17:43 至 11:13:53|2 小时 56 分 10 秒|
|CAMB 关单至该库 2.0.0 源码包上传|06-22 11:17:31 至 07-16 08:23:47.152271|23 天 21 小时 6 分 16 秒|
|上游邀请核对至原报告人确认|06-30 12:44:35 至 17:46:52|5 小时 2 分 17 秒|
|[上游批准至合入](https://github.com/scipy/scipy/pull/25542)|08-19 22:10:59 至 22:11:30|31 秒|
|合入至 SciPy 1.18.1 源码包上传|08-19 22:11:30 至 08-21 23:28:50.599285|2 天 1 小时 17 分 20 秒|

CAMB 包先于上游合入。SciPy 包又早于 GitHub 发布页的 08-21 23:52:53。关单、下游可获取处理、上游可获取修正和用户实际恢复是四个不同终点。上表不能相加为人工时长，也不能把等待上游的全部日历时间都算作下游损失。原四对仍按原受理与回信边界，不能用这些差值补时。

## 只改一组能否追平

**B8、B12，原机离线复算。** 只适用于交接时同一份整数毫秒报告。原机保管人先按本文路径二核来源、两臂与分母。用同一份报告填 batch.json 和 groups.csv，按原顺序保留全部余量。旧程序按材料合组，不可把已见改写另算新材料。若逐字分组与真实材料归属不一致，只作旧表核验。

设前段或后段的通常累计为 B，新累计为 C。全体差减去剔除某组后的余量，得该组差 d。每组新耗时至少为 max(d,0)，通常耗时至少为 max(−d,0)。两臂各自减去各组最低用时之和，应剩同一个非负数 H。它是各组两臂用时较小者之和。给某一组分配全部 H，就得到该组新耗时的宽松上界。各组上界不能同时兑现。全程还要单独检查，取全程上界和两段上界之和中较小的一个。

另记报告里的 slower_pairs 为 k。正差组至少含一对更慢的记录。若组内 n 对全慢，整数总差至少 n 毫秒。因此 k 至少为正差组数，至多为 4 减去全程组差小于该组对数的组数。四组各一对时上下限重合。这些都是必要条件。

把下段存为 ceiling.py。只在干净目录使用本页同版、已核对源码的 compare.py、groups.py 及上面两个本地数据文件。运行 `python -I -B ceiling.py`，按提示键入同份报告的 slower_pairs。前两个脚本会先各自输出单表结果。若中止，不能把单表结果当交叉核对通过。只有一组时用全体行，不另造余量。

~~~python
import runpy
from pathlib import Path

def check(ok):
    if not ok:
        raise SystemExit("待核，批次、两臂、分组差额或慢对数不相容")

def table(name):
    try:
        return runpy.run_path(str(Path(__file__).with_name(name)))
    except (OSError, ValueError, KeyError, ArithmeticError):
        raise SystemExit("待核，缺少同版文件或录入有误") from None

b = table("compare.py")
g = table("groups.py")
s = input("原报告 slower_pairs，缺失直接回车 ").strip()
check(s in ("0", "1", "2", "3", "4"))
whole, rest = g["whole"], g["rest"]
rows = [[x - y for x, y in zip(whole, r)] for r in rest] or [whole]
check(sum(r[0] for r in rows) == 4 and min(r[0] for r in rows) > 0)
lo = sum(r[3] > 0 for r in rows)
hi = 4 - sum(r[3] < r[0] for r in rows)
check(lo <= int(s) <= hi)
limits = []
for j, key in enumerate(("ack_ms", "after_ack_ms", "elapsed_ms"), 1):
    a, c = b["r"][key]
    check(type(a) is int and type(c) is int and c - a == whole[j])
    low = [max(0, r[j]) for r in rows]
    h = c - sum(low)
    check(h == a - sum(max(0, -r[j]) for r in rows) and h >= 0)
    limits.append([v + h for v in low])
print("必要条件相容，慢对数允许范围", lo, hi)
gap = whole[3]
if gap > 0:
    for i, (pre, post, both) in enumerate(zip(*limits), 1):
        cap = min(both, pre + post)
        print("组序", i, "前、后、全程各自最多可省毫秒", pre, post, cap)
        print("即使全免仍不足" if cap < gap else "未能排除，实际节省未知")
else:
    print("报告累计未更慢，另核质量、精度和缺件")
~~~

只在原机看组序和上界。节省按该组降至零、其他所有时间与质量不变估算。不得把上界记为可实现收益或据此删任务。接近边界须按原始时点核舍入和时钟误差。未拿到原四对同批累计、全部余量和慢对数，无法给任何组贴结论。新流程约慢 22.5% 仍按交接保留，继续通常流程。

## 预览评论有两个时点

**B8、B12 的外部计时核对。** [同一条预览通知](https://github.com/sagemath/sage/pull/42565#issuecomment-5025758653)创建于 2026-07-20 18:29:03 UTC，[评论元数据](https://api.github.com/repos/sagemath/sage/issues/comments/5025758653)显示最后更新在 07-23 16:33:09。现存文字指向 a712f1d4。按创建时刻排，预览会早于[换稿事件](https://api.github.com/repos/sagemath/sage/issues/42565/timeline)两天以上。没有历史正文，不能据此判新稿提前可用。

对照[质疑与正式批准](field-evidence.md#质疑和批准指的是同一稿吗)，7 月 23 日按可查事件分开算。换稿为 15:09:20，向同一评审请审为 15:14:21，间隔 5 分 1 秒。到预览评论更新再过 1 小时 18 分 48 秒，至 19:36:49 旧线程回复再过 3 小时 3 分 40 秒，距 19:38:22 新稿正式批准还有 1 分 33 秒。请审至批准合计 4 小时 24 分 1 秒。更新时点只约束所查评论，无法识别构建完成、评审开始或劳动时间。

原四对若另有可编辑的通知，保管人先核消息是否覆盖、当时正文和所指版本。只有最新文字和首次创建时间时，保留两项原值，不能把最新内容回填到早期事件。缺原受理或原回信仍记缺，继续通常流程。

## 未读到表时花掉了多少时间

**B8、B12，外部既往轨迹。** [小写命令案例](field-evidence.md#小写命令能匹配就能读完整张表吗)的[采集文件](https://swe-bench-submissions.s3.amazonaws.com/bash-only/20260217_mini-v2.0.0_gpt-5-mini/trajs/astropy__astropy-14365/astropy__astropy-14365.traj.json)里 mini_version 为 2.1.0。以下用原始小数相减，位数只反映存档。messages 从 0 编号。

- 对偶数项 2 至 22，以 function_call 的 call_id 核紧邻奇数项。查配对唯一和时间非降后，按 extra.timestamp 算。偶数项到相应回件共 2.3548055 秒，回件至下一个偶数项共 34.5140164 秒。合计 36.8688219 秒，等于第 24 项减第 2 项。第 25 项没有对应的时间字段。未覆盖首次响应前、最后提交后的工作和独立验收。
- 逐段查回执。10 至 11 项补丁输入不被识别，间隔 0.0578870 秒。16 至 17 项尝试读表，缺依赖退出，间隔 0.1551664 秒。18 至 19 项只查正则，间隔 0.0564792 秒。最后一段回答的问题更窄，不能把两段相减当作等效提速。这些间隔已在上面第一项里。
- 另按 2 至 24 项各自的 completed_at 减 created_at 相加，得到 30 秒。最早创建到最后完成跨度 38 秒。两种读数均为整数秒。若把后一项 created_at 和前一条工具回件的小数时点直接相减，11 处里 9 处看似倒序。不能据此证明并发，亦不能把两种时长再相加。

本案揭示局部计时可能把一个未完成的动作换成另一个更短的动作。原四对须用相同交付和质量终点，缺原件不估节省。继续通常流程。

## 两件任务的时间相同而结果不同

**B8、B12。** [矩阵原卷](field-evidence.md#通过的两项到底核了什么)与[小写命令原卷](field-evidence.md#小写命令能匹配就能读完整张表吗)均记录 gpt-5-mini-2025-08-07，采集版本均为 2.1.0。用原文件的 instance_id 选择记录，先各自按调用号对齐，响应编号无重合。下表按[同一计时方法](#未读到表时花掉了多少时间)复算，日期均为 2026-02-16，时间用 UTC。

|原卷|首次创建至最后完成|逐次调用时长和|首个响应记录至末个响应记录|其中工具回件间隔之和|独立判卷|
|---|---|---:|---:|---:|---|
|右侧嵌套|06:20:10 至 06:20:48|30 秒|36.6846806 秒|2.4402516 秒|通过|
|小写命令|06:20:53 至 06:21:31|30 秒|36.8688219 秒|2.3548055 秒|未通过|

两件各有 12 次调用。按整秒相减，跨度同为 38 秒，间隔 5 秒。按各自 extra.timestamp 算的两段时长不同。不能把两项当作先后两臂或把中间空档指认为反思、学习或换题成本。若只按模型、同一分钟的开始时间、调用次数和整秒时长找回执，两条都会命中，可能把成败挂反。

原四对先在原机把请求、会话、任务和唯一回件逐件对回，再合计。仅有时长和成功总数时不能把错误与耗时关联，也不能决定应优先加速哪一件。通常流程不变。

## 哪些原答能进入正式复核

**B8、B12，先核分母。** [历史六对简报](https://github.com/jhrlovexh-del/nivri/commit/dc392a7c32fdfc724e2ebfe5dc99e0dada7f7960)在 STATUS.md 第 22 行记录，旧流程满足「严格单行 JSON 和指定字段」的是 1/6，新流程最终为 6/6，首次观察回信中位约 34 秒与 46 秒，包含检查间隔。它与原四对是不同的记录，不得拼成同一批或用来复算 22.5%。

|原机应拿什么|历史代码可以查到什么|怎样避免漏计|
|---|---|---|
|各臂最初的派工、字段清单和原信|[旧版](https://github.com/jhrlovexh-del/nivri/commit/595ffc31bb5c2599d2274c7e6aa0fbbfee4f0fd7)的 nivri/output.py 第 8–38 行只核单行对象语法等约束，没有指定字段表。[新版](https://github.com/jhrlovexh-del/nivri/commit/8e05ecea7d43a812598f00302ec372500d2aa345)同文件第 47–54、92–102 行把版本置为 2，字段表可选。未指定时 fields 为 None|逐件分开核语法、字段、任务判断和时间。旧状态不能独证字段正确，None 不算通过。找不到同版字段清单则保持未知，不能据此推翻当年的人工结论|
|全部父件、原回件和复核子件|新版 nivri/handoff.py 第 91–114、190–195 行将格式错误标为 format_error。正式复核入口只接受 submitted 或 unknown|按全部派工起表，先保留超时、缺件、失败和格式被拦的原回件，再向右接子件。无子件可能有原信，也可能另有人工查看。缺复核耗时留空，不写零|
|配对来源和实际所用的版本|简报所在提交的 nivri/evolution.py 第 91–120 行把单行要求、格式版本及字段表都纳入配对条件。旧版缺版本与新版明确为 2 时，该入口无法把两件配成一对|先查当年简报是人工逐件配对还是由其他入口产生。不得删掉判据差异来凑同条件比较|

**复核人留在原机的结论。** 对每一臂列出发出件数、已回原件数、其中格式被拦件数、取得可用复核的原件数、后补件数。同一父件多次复核只算一次取得复核，时长按实际事件另列。后补与先前超时可能重合，不能把这些列相加。按当时观察点和最终恢复分别保留质量与用时。若只抽出有复核子件的部分重算，就可能漏掉两臂不同的前置失败。原始逐件表仍缺，保留通常流程。

[同文异分实例](field-evidence.md#同一段回答的总分相同就没有分歧吗)说明只核总分还可能漏掉逐项变化。外部人工评分不提供这两批的耗时，也不补本项目成员成绩。

## 两份归档包含多少重复工作

**B8、B12，先查工作量。** [烤箱与天气两例](field-evidence.md#同一个温度能否同时有依据和缺依据)涉及 RAGTruth 两次发布。旧表有 2,971 份来源和 17,826 条回答，更新表有 2,965 份来源和 17,790 条回答。两表共同的 17,790 个回答号里，有 13,020 个所指 source_id 已变。这些号的模型名却都没变。只用回答号和模型名会错配，连烤箱题的新号 11939 在旧表也会找到同模型的另一道题 14301。

**复算方法。** 分别读取两版 dataset 目录中的 source_info 和 response 两份逐行文件。先在各自版本内检查 source_id 唯一、回答 id 唯一、(source_id, model, temperature) 唯一。用第三种键跨版连接，要求任务类型、source_info 内容、完整 prompt 与 split 一致。另查来源名 source，989 行由 MS MARCO 改记为 MARCO。旧表另有六份来源没有新表对应件，不插补。下表按每份回答是否存在至少一条标签统计，箭头只表示发布次序。

|同键的回答|无→无|有→有|无→有|有→无|合计|
|---|---:|---:|---:|---:|---:|
|原文完全相同|7,673|5,761|296|104|13,834|
|仅旧文开头多一或两个普通空格|2,339|1,256|351|10|3,956|

首行「有→无」的 104 是外部标注消失的回答数，与 Nivri 待核的 104 对数字没有关联。第二行不能按原文相同处理，按实际字符偏移复核标签。两行合计 647 条由无标签变为有标签，646 条的所有新增标签都注明 implicit_true。余下一件另查，不能把全部 647 条写成新发现的事实错误。两边都有标签的记录仍可能改了区间或类别。

**X2 单列。** 两版归档不能证明现场生成过两次。相同部分可用于检查重新判分有没有拿错件。表中没有足够证据证明每次判分的输入展示、是否独立、耗时与费用。不把两版相加作为模型工作量，也不从重复条数推算节时。本项目原四对仍缺原机时间记录，保留通常流程。

**库外复算。** 取上文两版的四个原始数据文件，保留逐行原字节。将下段存成 relabels.py，运行 `python -I -B relabels.py 旧来源 旧回答 新来源 新回答`，四个位置分别传入文件路径。来源取 source_info，回答取 response。先核 Git 文件对象号，再检查逐件配对。输出列顺序同表。「新增全标 implicit_true」只复算标注者填写的标记，外部事实仍须另核。

~~~python
from pathlib import Path
from collections import Counter
import hashlib
import json
import sys

def require(ok):
    if not ok:
        raise SystemExit("待核，检查文件版本、顺序、配对与句段")

def rows(path, blob):
    data = Path(path).read_bytes()
    head = b"blob " + str(len(data)).encode() + b"\0"
    require(hashlib.sha1(head + data).hexdigest() == blob)
    return [json.loads(line) for line in data.splitlines()]

def index(data, fields):
    result = {tuple(row[k] for k in fields): row for row in data}
    require(len(result) == len(data))
    return result

require(len(sys.argv) == 5)
blobs = ["4bc2936d25758fbf0dabb1d323ea279fe9526013",
         "5c5cd585ddfce68e3810291ffb4056314b8f0004",
         "119277774009f110aa58596b93f9512f62594a89",
         "f9ae5913fb9976684f3e13be3cd3465062db54cc"]
s, a, t, b = [rows(p, v) for p, v in zip(sys.argv[1:], blobs)]
p, q = (index(d, ["source_id"]) for d in (s, t))
i, j = (index(d, ["id"]) for d in (a, b))
r, w = (index(d, ["source_id", "model", "temperature"]) for d in (a, b))
require(q.keys() <= p.keys() and j.keys() <= i.keys() and w.keys() <= r.keys())
for k in q:
    require(all(p[k][v] == q[k][v] for v in ["task_type", "source_info", "prompt"]))
count = Counter()
for k, y in w.items():
    x = r[k]
    require((k[0],) in q and x["split"] == y["split"])
    equal = x["response"] == y["response"]
    require(equal or x["response"].lstrip(" ") == y["response"])
    mode = "原文相同" if equal else "仅旧文开头多空格"
    count[mode, bool(x["labels"]), bool(y["labels"])] += 1
    for z in y["labels"]:
        require(y["response"][z["start"]:z["end"]] == z["text"])
    if not x["labels"] and y["labels"]:
        count["新增全标 implicit_true"] += all(z["implicit_true"] for z in y["labels"])
print("同号换题", sum(i[k]["source_id"] != j[k]["source_id"] for k in j))
for mode in ["原文相同", "仅旧文开头多空格"]:
    print(mode, [count[mode, x, y] for x in [False, True] for y in [False, True]])
print("新增全标 implicit_true", count["新增全标 implicit_true"])
~~~

## 一份表少了四个字节核对花了多久

**B8、B12、C5。** [交接原件](field-evidence.md#能打开的两份表是否都是原件)有异，保留两份，先查准稿再定位。以下是本次工程取证主机的两段实际记录。每行从本段起点算，单位为纳秒，同一单调时钟相邻读数相减。段间有人工作和等待，未计。两段做不同的事。

|段|操作|相邻时点差|累计|
|---|---|---:|---:|
|取源|启动命令行进程、取 Git 文件对象并落盘|1428904053|1428904053|
|取源|解析返回值、解码|56632911|1485536964|
|取源|验对象号、与原始下载件逐字节比对|11073675|1496610639|
|回查|打开旧包，读索引和原件，验摘要、与核准件比对|36051357|36051357|
|回查|读两份表及树记录，定位字节和字段，查同题回答|532395784|568447141|
|回查|核旧公开包的配对脚本和未附文件|1470108|569917249|

只读本地两份候选文件时，先认准树中对象。下面的复核只适用于这次归档，参数依次为核准原件和当时的短文件。只有原件时只验原件。没有现场短文件的人不能独立复现传输差异，不要改造文件凑一对。脚本不输出正文。

~~~python
from pathlib import Path
import hashlib, json, sys

def load(path, expected):
    data = Path(path).read_bytes()
    header = b"blob " + str(len(data)).encode() + b"\0"
    if hashlib.sha1(header + data).hexdigest() != expected:
        raise SystemExit("与本次留存件不符，另查版本和原件")
    return data

if len(sys.argv) not in (2, 3):
    raise SystemExit("需原件，可附当时落盘件")
a = load(sys.argv[1], "aa023f68630df887958b49cd61e7efe5062c2342")
if len(sys.argv) == 2:
    print("原件对象相符，落盘差异待核")
    raise SystemExit
b = load(sys.argv[2], "fd68324763a317ac2e3fe618734b8958d394bd04")
i = next(n for n, pair in enumerate(zip(a, b)) if pair[0] != pair[1])
print(len(a), len(b), i + 1, a.count(b"\n", 0, i) + 1, a[i+6:] == b[i+2:])
x, y = json.loads(a), json.loads(b)
key, = [k for k in x["eli5"] if "bm25" in k and k.endswith(".rerank")]
def cite(t):
    return t["eli5"][key]["eli5_80"]["sentences"][5]["citations"][0]
print(len(cite(x)["text"]), len(cite(y)["text"]))
cite(y)["text"] = cite(x)["text"]
print("其余字段相同", x == y)
~~~

先用树内对象号筛掉错件，只有不一致才查字段，能避免以错误副本重新判分。这里未量到第一次取得短文件的耗时、人的工时、挤掉的任务或另一流程总时长。这两段不能拼进原四对。仍按新流程慢约 22.5% 保留通常流程。

## 两张表的毫秒读数全都对上时

**B8、B12，兼查 B9。** 在[首答材料](field-evidence.md#末次选择能当作第一次作答吗)里实际对了两张事件表。取 [KT2 的 9 行](https://github.com/riiid/ednet/blob/27db572eeaf4455a1f6c029ba27e34f78bb49d73/README.md#L101-L112)和 [KT4 的 12 行](https://github.com/riiid/ednet/blob/27db572eeaf4455a1f6c029ba27e34f78bb49d73/README.md#L175-L190)。各自去掉表头，逐行按 timestamp 比对，前 9 对全部相等。再核 item_id，9 对全部不同。比如第 6 行一处是作答，另一处是排除选项。第 9 行一处提交，另一处刚打开讲解。[作者注明](https://github.com/riiid/ednet/blob/27db572eeaf4455a1f6c029ba27e34f78bb49d73/README.md#L28-L30)时间经过平移。不能用时点相同串出跨表学习历程，也无法由此判定重合原因。

回到原四对，原机保管人先按同一任务、材料版本、流程、运行回执和尝试序号定归属，再按操作含义配起止。同一读数对应两个任务时保留各自行，找不到归属就把该段留空，不能用另一任务的起止补齐。只有明确归属于同一次运行的共同等待才能在合计中去重。此次重合来自公开示例，未提供原四对任何一个时点。保留通常流程。

## 十二次拒收能解释多少等待

**B8、B12。** 在[另一份实际故障报告](https://github.com/stablyai/orca/issues/73349)里，Orca 1.4.314 重新连接后先前那一轮已完成。后续首次提交到最后拒收从 06:05 到 31:11，均为相对分秒。记录了 12 次拒收、三种载荷指纹，包含重试、提醒和邮件。另一会话期间接受了四次提交，不能拼入这条时间线。

|要核的量|按公开记录复算|适用边界|
|---|---|---|
|首尾窗口|(31 × 60 + 11) − (6 × 60 + 5) = 1,506 秒|从首次后续提交算起，首尾只显示到秒|
|每次从交出到判定|30,048–30,169 毫秒|报告提供范围，缺逐行起止|
|十二段相加|12 × 30,048 至 12 × 30,169 毫秒，即 360.576–362.028 秒|允许重叠时，墙钟覆盖时长至多 362.028 秒|
|窗口内未被这些段覆盖的时间|若同钟、段长和窗口可信，即使按上界满算，仍有约 1,144 秒不在这些段内|按显示值算 1,506 − 362.028。不能把余量称为人时、模型慢、排队或可省时间|

**核对实现。** 依据 [1.4.314 发布记录](https://github.com/stablyai/orca/releases/tag/v1.4.314)，查[尝试表主键](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/native-chat/agent-session-journal/database/journal-domain-schema-001.ts#L194-L233)。按会话、时期、客户端消息号、尝试序列和序号定位，保留非当前行。不能用三个指纹代替三个任务。[登记时](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/native-chat/agent-session-journal/journal-domain-submission-admission.ts#L131-L145)已有 submittedAt 和 pending。[后续状态写入](https://github.com/stablyai/orca/blob/822f479c1040e6e534018c9a62a35640fd69a00a/src/main/native-chat/agent-session-journal/journal-domain-dispatch-attempt.ts#L74-L122)才分别查 handedOverAt、resolvedAt 和具体拒收原因。若只有后来覆盖的值，不能据此反推第一次交出。

拒收分支本身就会清空提供方条目标识。单凭空值不能判定代理从未收到。此报告还有显式未到达标记、相符错误状态及未见新开轮的对话记录。没有逐行原件和独立账单，不能认定费用为零或具体超时原因。这 12 次不计成员答错。

**回查原四对。** 先按[问题归属](field-evidence.md#五封回信分别回答哪个问题)找全每次尝试，另标实际渠道。保管人从同钟原始记录分出提交至交出、交出至受理或拒收、拒收至下次实际操作、合格答复至验收。区间重叠取并集，失联空档单列。别把[双机修复](https://github.com/stablyai/orca/pull/56980)中邮件过滤的微秒级开销当成送达时间。没有原四对的同质分段，仍按慢约 22.5% 保留通常流程。

## 两次报错和三名执行者

**B8、B12。** [实际断线记录](field-evidence.md#启动报错能否说明没有开工)中首台服务器的两封完成邮件，报告人只说约十分钟后和约一小时后到达。没有每次开工、完成、排队和投递起止，不能把两段相加算工时、相减算执行差，或用最后收到邮件的时刻认定关键工作结束。

**原机保管人的只读顺序。** 先查当时应用、执行端版本和路线。报告只明确了桌面端版本。下面是 1.4.304 的可核位置，未知远端不可照搬。只保留匿名配对代号和相对区间，实际身份、正文、标识、收据及机器信息留原机。

1. 发起端按任务、配对会话、请求键、每次发送序号核预留。换机器另起一行，同一标题仅供查找。若日志只剩当前行，历史发送时点留空。
2. 接收端在已有副本内按[调用方和请求号](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/orchestration/db/mutation-receipts/mutation-receipt-store.ts#L51-L92)找收据，再核方法和载荷摘要。仅有收据内容不能判完成，[未完操作也能写入中间收据](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/orchestration/db/mutation-receipts/mutation-receipt-store.ts#L137-L169)。[操作完成登记](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/orchestration/db/mutation-receipts/mutation-receipt-store.ts#L199-L225)也不等于执行者已交付。
3. 由收据中的任务和派工号对回[执行记录](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/orchestration/db/dispatch-row-writer.ts#L103-L119)及[相关字段](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/orchestration/db/row-column-lists.ts#L50-L86)。原始执行、重试、后续跟进分开。核明实际启动、交付、作废、另行采用的成果和返工。[晚到的启动错误](https://github.com/stablyai/orca/blob/4bc25c26e6925c18d440acee96522eb1917e4468/src/main/runtime/rpc/methods/orchestration/worker/start/worker-start-receipt.ts#L47-L77)也可能遇到已交付的结果。单凭报错不能删除该行。

批内副表每次尝试一行，窗口以同钟相对毫秒表示。未知留空并写明原因。对主表原记录只追加可核关联，不重排四对。

~~~text
批内行号,工作代号,执行端代号,尝试序号,发送依据,收据状态,实际派工依据,与前件关系,开工,结束,首次收件,采用或作废,人时区间,费用依据,缺项原因
~~~

同一人重叠操作取并集。机器用量按实有凭据去重列账。质量和实际采用按成果独立判。**X1 单列。** [后续提案的五秒限制](https://github.com/stablyai/orca/blob/b2a9ae675e3edc5281bec140737868ed1ced0f08/src/main/runtime/orchestration/federation/recover-peer-worker-start.ts#L12-L23)是事后的恢复预算，不能从两封旧信的时间里扣减。原四对缺独立分段，通常流程继续保留。

## 关单后才有实际使用者反馈

**B8、B12、C6。** 对[原报告人复验](field-evidence.md#同是已验证却只查到一份分步反馈)，按公开事件发生时间重建。以下均为 2026 年 12 月 UTC。版本发布取 published_at，不取建档时间。

|事件|日期与时刻|与上一行相差秒数|
|---|---|---:|
|[修复合入](https://github.com/stablyai/orca/pull/67544)|14 日 02:19:10|—|
|[原用户报告旧版故障](https://github.com/stablyai/orca/issues/68145)|14 日 08:25:08|21,958|
|[另一人请求下版复核](https://github.com/stablyai/orca/issues/68145#issuecomment-7692755432)|14 日 08:46:40|1,292|
|[1.4.310 发布](https://github.com/stablyai/orca/releases/tag/v1.4.310)|14 日 10:06:33|4,793|
|[问题关闭](https://api.github.com/repos/stablyai/orca/issues/68145)|14 日 21:40:08|41,615|
|[原报告人回信](https://github.com/stablyai/orca/issues/68145#issuecomment-7753565748)|15 日 23:39:53|93,585|

在合入后才报告故障，并不能推翻这次修复。[旧版 1.4.309 与合入的关系](https://github.com/stablyai/orca/compare/af9880360dd7607216191be83a248231137d1787...6c21a7f1b26fa222553c9dbaffd73342982b6369)是历史分叉，旧版不含该合入提交，是否另有等效改动另查。[复验版本](https://github.com/stablyai/orca/compare/af9880360dd7607216191be83a248231137d1787...7c936cc5dd3f0223d0841aba906aa9f738243b04)包含它且另有 83 个提交，不能把效果只归给这一个改动。

关单比公开回信早 25 小时 59 分 45 秒。截止关单时，这封回信仍不可用。按实际回信时点追加证据，不能倒填。没有安装、开始操作、提示送达和收到回答的完整同钟记录。93,585 秒是两个公开事件的间隔，既不等于实际工作时间也不能记入原四对，仍保留通常流程。

## 只统计完成件会漏掉多少启动时间

**B8、B12。** 从[五次等待初始化的实际复查](field-evidence.md#仍然丢任务时回执有何变化)仅取 [1.4.241 的 Took 列](https://github.com/stablyai/orca/issues/22649#issuecomment-6422166921)，把每次显示值换算为秒。保留成功组原来的范围，不编造单次时间。

|范围|复算|按显示值逐次相加|
|---|---|---:|
|完成的 1、2、5|每次在 1 分 48 秒至 2 分 04 秒之间，取保守界 3 × 108 至 3 × 124|324–372 秒|
|结果未知的 3、4|2 分 55 秒和 3 分 31 秒，175 + 211|386 秒|
|主路径五次|上下界各加 386|710–758 秒|

两次结果未知占 386/758 至 386/710，约 **50.9%–54.4%**。分母为逐次时长之和。即使只占五次中的两次，这两次仍占一半以上。不能把这段全算成可节省时间，缺各段起止和重叠情况，无法复原整批墙钟或受阻人时。跳过初始化的 25 秒另列。另一个版本的六分钟是查看时点，不能把它当同口径的完成时间。

原机复核时，先按投递顺序对回含失败的全批，列哪些有同口径起止、哪些只有截至某刻的状态。完整配对时长另报，任一方丢件或超时仍留在全批。没有证据将这五次与 Nivri 原四对关联。通常流程保留。

## 查清单之外的缺件花了多久

**B8、B12，兼查 C5。** [这次工程交接](field-evidence.md#交接后能读到几份角色指南)在旧包中实际查到缺少四份角色指南。一次本机只读检查从打开旧包前开始，用单调时钟记录。没有重放成员任务。

|动作|本段纳秒|自起点累计纳秒|
|---|---:|---:|
|开包列路径，取角色和适配器，与固定修订核原文|10,450,852|10,450,852|
|从角色定义推导应有指南，枚举该修订的两个目录|4,641,465|15,092,317|
|找出未带路径，逐件核两个目录里旧包已含的 25 份文件|142,207,743|157,300,060|

缺件可以从应有路径与实际路径的差集识别。下次先列缺项，再决定是否具备现场验收条件。其余文件仍须核内容。最后一段计入启动多个 Git 进程的时间，未单独量出读盘成本。没有同质的替代流程对照，不能称节省了这些时间。原四对仍保留通常流程。

## 原四对只剩起止界时怎么核对慢幅

**B8、B12。** 用上文路径三的全程输出，先核旧报告与逐件记录是否同批、同单位、同端点。通常累计在 [B低，B高]，新流程累计在 [C低，C高]，单位微秒。以下只核四对，未配和缺件仍进全批账。比例按累计之比算，不平均四个百分比。

|复核问题|限于原四对的判据|
|---|---|
|交接的约 22.5% 能否复算|B低为正时，相对变化界为 100 × (C低/B高 − 1) 至 100 × (C高/B低 − 1)，以百分数表示。输出保留精确分数。若 B低为零则比例未知。先核旧版毫秒舍入，保留原报告与逐件两列。没有原口径和舍入说明，不能用“约”设容差，落入区间也只说明相容|
|整批配对耗时是否不增|全程差上界 ≤ 0 才能支持该批计时不增，差下界 > 0 支持变慢。其余待核。对照去掉各材料组的结果，分清累计、单件与并行墙钟。还须核同件质量、费用、返工、曝光与全批失败|
|只优化一个阶段够不够|假定另一段不变，即使选中段减为零，剩余段累计下界仍大于 B高就可以排除该方案。只在四对受理边界都可核时用。若不能排除，也没有可实现的提速证据。不能同时把共用时点的两个最坏误差相加|

**这次取证实际花了多久。** [公开模板与工程原件比对](field-evidence.md#模板里的技能名是谁填的)在同一进程内计时。先在计时外核包内程序与固定修订，导入模块。以打开只读工程档案之前为零点，单调时钟读数如下。

|本次实际操作|本段纳秒|累计纳秒|
|---|---:|---:|
|原库、备份、恢复库逐行对齐，验尾并查成员字段|6,918,808|6,918,808|
|重开只读恢复库，取得公开模板，核变更数为零及输出字段|505,055|7,423,863|
|在包内查指南及所引文档，确认链接文字和目标非空|984,342|8,408,205|

后续用固定修订逐字节核两份文档在计时外。只测一次本机读取，不含用户时间、宿主加载和成员执行。不能用这三段填原四对。通常流程保留。

## 两种复核各用哪段时间

**B8、B12。** 原四对看各次请求，单列的 [X2](field-evidence.md#两臂配对能直接算作静默比较吗)看一次原答的两种处理。原机保管人先辨认哪一类记录在手，再交复核人计算。不能从四对里挑两段首答时间相近的就视为只发生了一次。

|可回查原件|计时和费用如何归属|
|---|---|
|分别投递的两臂|各自从实际派发算到该次回件。不能相减抵销两个不同的生成阶段。旧脚本里两臂累计相等仍保留通常流程，详见 [2be14fae](https://github.com/jhrlovexh-del/nivri/commit/2be14fae3a31f0e04eda74bb77b1f9f6e5bf7708) 的 scripts/review_receipts.py 第 149–166 行。时间不增加也不自动采纳|
|确有同一份原答的两版后处理|每件单列一次生成 G，两种处理分别为 B 和 C。报两处理各自起止、工作量及费用，另取用户实际可用时刻和最终决定。若 B、C 并行，只把重叠的等待算一次，机器资源和各笔账单仍逐项核对。没有发生过的单独交付时长只能估算|
|只有主路返回、日志缺失或有后台重发|核对候选是否未调度、调度后失败、实际另发、记账延迟或日志丢失。查候选启动至退出期间的主路错误、延误、恢复与返工。未查到不填零，后台另发不能算同一次生成。任何费用凭据都不得从“静默”二字推定|

**防止靠扩大分母制造追平。** 只对同一批且同一原答、同一起算口径、串行相加成立的记录，把 G、B、C 各自加总。两种处理差为 C − B，共同加上 G 后仍为 (G + C) − (G + B) = C − B。B 为正且 C 大于 B 时，若 G 为正，(C − B)/(G + B) 小于 (C − B)/B，差额并未减少。不要把两条含 G 的假想路线相加作为实际投入。分母无界或为零时不报相对变化。受理时点也不能代作生成完成时点。

[逐件界限](#原四对只剩起止界时怎么核对慢幅)若仅在零处相接，须先查共用时钟约束能否让端点同时取到。差上界为零支持不增，不能单凭外界证明实际持平。原四对缺同批原件，仍保留通常流程。

## 同一站三份文件的取证成本

**B8、B12。** [降水记录](field-evidence.md#零个达标日能否写成整月无雨)有三层材料。一次本地取数从已落盘的原件开始，用同一单调时钟记累计时刻，先读入并分行，再取指定站号和三个月份。复核人可逐段用后一时刻减前一时刻。原文件会更新，大小仅标识本次快照。

|操作|当次输入字节|本段纳秒|累计纳秒|
|---|---:|---:|---:|
|读取站表|11,441,526|55,565,269|55,565,269|
|读取逐日 CSV|12,100,490|79,234,363|134,799,632|
|读取定宽日值|4,780,080|8,495,373|143,295,005|
|分别筛出站记录、带表头日记录和三条月记录|沿用前三项|38,371,968|181,666,973|

三份输入共 28,322,096 字节，选中的内容分别为 86、40,339、810 字节，合计 41,235 字节。留存完整来源和选取依据后，接收方只需上述片段即可复核三份文件间的对应关系。查是否漏选或是否更新仍需要核回完整原件。气象局报表、数据说明、网络下载、落盘、后续逐日比对和人时均在表外。不能把字节差当节省时间。原四对仍缺派发至回件和质量原件，保留通常流程。

## 后一期有成绩时能确定实际间隔吗

**B9、单列 X6。** [英格兰自然拼读结果](field-evidence.md#同为百分之八十九能否算复测保持)中，学年、统计口径和真实作答日期要分开。[方法文件](https://explore-education-statistics.service.gov.uk/methodology/phonics-screening-check-attainment)附录 C 说明，2021 年度常规测评取消，2022 年二年级末统计可用二年级秋季结果替代一年级结果。不能据字段名直接推算相隔一个学年。

同一文件的表 2 把新口径回算到早年。2023 年旧口径 88.51%，新口径 88.40%，只差 −0.11 个百分点。各自取整却是 89% 和 88%。这是同一年的两种口径，不支持“同一批人后测退步一个百分点”。表 2 的比较须使用该表同列版本，不能拿后来更新的终值替换其中一侧。

原机复核时，交付、登记、到期、实际首次复作分别取时。仅有后期登记或沿用旧作品，就不计算两份原作的间隔。先核定实际作品与时钟依据再判是否满足约定。与 B8、B12 的流程用时分列。

## 没有六项判分能否先核时间

**B8、B12，B11 另判。** 原机有投递清单、当时的一致库副本及原信时，保管人可先核时间。原件只留原机。没有匹配的原件或只有纸面时长，仍走本页前三条路径。无需等评分，不得给未知格补零。

1. 先对[原机清单](#原机保管人逐项打勾)和[回执字段](receipt-review.md)。仍需来源、任务、输入、方法、编号、派发时刻和原信。保留缺件行与未配原件。用实际原信的时间，不能用托管端推送、轮询、登记或转抄时间代替。
2. 在可信副本根目录用 `python -I -B -X utf8 scripts/review_receipts.py --timing-only` 从标准输入读私有清单，与原复核命令使用同一份匹配及去重逻辑。无需提供 `criteria` 和 `errors`，即使提供也不读作得分。只有确无受理记录才可省略该件 `ack` 或填 null。空串、歧义或冲突记录先回原件查证，禁止为了通过而删掉存疑时刻。时区、精度和时钟偏差须另核。
3. 先核 `issued / verified / pairs / unpaired` 是否为 10 / 9 / 4 / 1，两臂 `missing` 是否合计 1。再核同一批次、同一成员、版本和权限。数字相同不足以认定同批。`elapsed_ms` 只累计完整对，数组依次为通常、新流程。分母不同另列，不套四对结论。无完整对则耗时未知。
4. 只有 `segmented_pairs = pairs = 4` 才读原四对的 `ack_ms` 和 `after_ack_ms`。少一件受理，两臂的前后段总值同时留空，全程仍可核。用[逐件上下界](#原四对只剩起止界时怎么核对慢幅)另报不确定性。先看 `slower_pairs`、两臂各自合并重叠后的 `covered_ms` 和 `direction_conflict`。累计与在途方向相悖先查并发，不能把后段差直接算成模型用时。
5. `timing_only` 为真时，质量、错数、退化对数和原综合敏感性报告均为 null，决定保持证据不足。禁止将它作为含分数的标准报告填给路径二。另由未参与答题的阅卷人按[六格](field-evidence.md)逐项封分。六格和错误数都核清后再用原入口，同一清单的时间与分母必须能对上。

原四对尚无可核的逐件时间，约慢 22.5% 仍是交接观察，保留通常流程。这项改动只消除了先填分数才能取时的限制。合成回执用于核程序，无新增投递或效果分。

## 查一次跨日接续用了多少次读取

**X1 单列，取自工程过程。** 本次要重新核实[同步回执](field-evidence.md#巡检只留一行时如何核对中间的接续)及其前件是否都能与远端活动对齐。事前封存的分支清单含建支共 82 条。保管人选择[按分支取活动](https://docs.github.com/en/rest/repos/repos#list-repository-activities)每页 100 条，另一个当时可用的方案为每页 30 条。预先约定若有下一页、漏项、版本变化或前后件冲突，停止签认完整。

- 实走路径发起一次列表查询，返回 82 条，无下一页，逐项对齐。单调时钟从启动只读客户端前到收到输出，468.398298 毫秒。未计本地核对、查询其他端点或人工复核。
- 未走路径按同一静止清单估计需向上取整 82 ÷ 30，即 3 页。若范围缩到 30 条以内，两法都只需 1 页。如果大页多发两次重试，与三次小页顺利取齐相比就没有请求数优势。没有进行重试。
- 未观测小页耗时、并发影响、实际挤占及同口径费用，无法签认净收益。事前选择和本次读数只留作过程依据，缺独立复核，不填 X1 实分，不折入四对。

## 相同答案是否来自同一次处理

**X1、X2 单列，B8、B12 另算。** [第 35 份草稿](https://github.com/jhrlovexh-del/nivri/pull/35)的 5.833 秒与 0.992 秒指仓库相邻关系检查。另有两种任务走原法，累计分别多 4.4% 与 8.9%。这几项都是历史摘要，未取得逐次执行原件。保留通常流程。不要将这些“四对”并入外部四对，也不要把一次比较的候选成绩移给另一次实际选择。

### 从提交树定位旧报告

[当时的续接说明](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/STATUS.md)提到前一提交的工程验收，草稿又列出本次独立副本所查的 35、35、136 条。两段描述应各自核实。下表从四份实际提交重建可见的题簿范围，没有执行旧试验。三列均为问题条数及当时 frozen 的前 12 位，只用于查找，认定同批须核完整提交、完整摘要、原始输入和实际调用。

|草稿头|相邻 integration|回退 rollback|导入 imports|
|---|---|---|---|
|[32](https://github.com/jhrlovexh-del/nivri/pull/32) f595759|32 · 2b0a90e458a7|32 · fd3ff43bd3f5|252 · e06c01171e05|
|[33](https://github.com/jhrlovexh-del/nivri/pull/33) 8887476|33 · 592e821dd76c|33 · 0b67d87f1c4f|260 · 60e97f2f4e46|
|[34](https://github.com/jhrlovexh-del/nivri/pull/34) 6b10777|34 · bffee2fb4281|34 · 2cbf13ccaf5c|268 · aa14dd732c52|
|[35](https://github.com/jhrlovexh-del/nivri/pull/35) fe90a78|35 · 8d2b7b0f100d|35 · fc2151a0439f|136 · f1370a2c2c92|

1. 按[原版清单](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/inspect_relations.py#L47-L54)逐份取该提交的 docs/integration.md 中 main 与连续编号行，末尾追加本提交。按[问题顺序](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/inspect_relations.py#L125-L147)生成有序二元组。沿父提交回溯判祖先关系，另用 Git 的 merge-base --is-ancestor 核对。相邻与回退两类在四份提交上都全为真。第 35 份两类的答案列表相同，问题只在最后一对相交。单看答案摘要无法区分这两种工作。
2. 取前三份问题并集与第 35 份逐条相交。相邻类有 34 条重合，其中 32 条在前三份都出现过。回退类完整重合为零，因第一项总是当批头，第二项仍有 34 个沿用。四份报告摘要均不同，不能推出逐题独立。是否实际读取过这三份历史报告还需原机凭据。
3. 按[原版静态导入规则](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/inspect_relations.py#L79-L102)解析各树，沿反向边从变更模块求所有可达测试。第 34 份为 67 个测试模块乘 4 个变更模块，第 35 份为 68 乘 2。两批各有 122 个真值，但没有共同的名称对。反而第 33 与第 35 份有 65 个共同名称对，全部指向 opportunities。逐个比对，65 份对应测试文件相同，目标模块不同，65 个答案都没变。应保留两次源文件，不能把同名同答案写成同一输入。
4. 对每类按[原编码](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/nivri/relation_plan.py#L15-L16)计算 stamp([queries, answers])。四个提交的[四文件实现摘要](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/review_experiment.py#L66-L77)均以 a1861d675cb4 开头。它不覆盖选法入口 scripts/review_forecast.py，前一提交 6b10777 还没有这个文件。另取真实运行的选法程序版本，不能凭相同实现摘要断定使用了同一建议。

### 原机分别核建议和执行

- **X1。** 在[当时入口](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/review_forecast.py#L36-L71)查读入清单、当时可用时间、预算及历史文件原件。fit_ns 截止于 derive 之后，重建参考、最后选法 propose 都在其后。reason 只给建议。要查真实执行，还需建议送达时间、实际选择、运行参数、退出记录及挤占成本。不能仅将 fit_ns 加到某一臂就称已计全。
- **X2。** 未开 compare 时入口没有执行两臂。开启后，[测量入口](https://github.com/jhrlovexh-del/nivri/blob/fe90a78/scripts/review_experiment.py#L80-L104)再取一次参考并固定跑四对，不随建议改变。外层 wall_ns 已含内层 report.wall_ns，后者已含内部参考和各次执行。分开核原始时钟，不得嵌套相加。参考内容相同也不是同一次调用。成员任务仍须有一次生成回执、两路读取同件的记录、主路决定前后的可见范围、逐项盲分、用量及账单。上述工程材料不能给 X1 或 X2 填实分。
