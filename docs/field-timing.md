# B8 机会成本与 B12 团队研发 · 原机取证

先保留通常流程。交接称原四对新流程慢约 22.5%，尚缺同批时间及质量原件。此页用于复核已发生的工作，不授权重发、付费、换槽或安装。空表、算术检查和规则命中都不产生模型成绩。

## 原机保管人逐项打勾

- [ ] 固定当时的台账、执行版本、两段方法原文、只读库副本、收件箱和独立时间日志。登记保管人与独立复核人、日期、时区、精度和时钟校准依据。个人信息只留本机。
- [ ] 按实际投递顺序逐行建表。核对 10 次投递、9 件原件、4 对、另 1 件未配和 1 次缺件。核不齐就列差异，禁止补齐或挑选。状态改变导致旧脚本读不到时保留历史，另列不可核原因。
- [ ] 按[回执复核](receipt-review.md)核对请求、信封、回信与会话唯一性。只删除方法和编号这两个可变槽，位置与其余输入必须一致。脚本的配对键只核接收人、提供方、名称和材料。另查宿主记录，确认同成员、同模型版本、权限与条件可比才成对。相同材料跨成员归同组，记录谁先做、是否已见、是否并行。不得把不同写法的数字直接互换。
- [ ] 从真实派发日志取 t0，受理记录取 t1，原信 created_at 取 t2。保留原时区及偏移，转换到同一时间轴后确认 t0 ≤ t1 ≤ t2。时钟差无界、来源不清或次序冲突时记待核。回信匹配不能证实时钟。若有任务开始、首次可读、验收时间另列，勿用轮询或数据库写入时间代替。
- [ ] 独立阅卷人按原六项逐件引用原答和依据，记录新增错误。项目负责人另取原排期、工时、返工和费用凭据。无账单不能写免费。

每次投递复制一行，原时间与身份映射不出原机。用批内随机代号，空格表示未知并写原因。阶段单位为毫秒。

~~~text
行号,配对号,材料组,方法,先后,核验状态,时间来源与误差界,t0,t1,t2,前段,后段,总时长,首次可读,验收时刻,人工分钟,返工分钟,费用与币种,六项判定,错误,缺失或争议
~~~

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

### 还原旧报告与核实真实事件分开做

- [旧版逐件计算](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L69-L86)先把总时长、前段分别舍入到整数毫秒，再[按臂汇总相减](https://github.com/jhrlovexh-del/nivri/blob/2be14fae/scripts/review_receipts.py#L148-L162)。直接逐件舍入后段再相加可能与旧报告不同。四对总差与前差各自仅舍入就可能相差约 4 毫秒，后差约 8 毫秒。原机另按原始精度算三段，注明时钟及来源误差，保留两种结果。
- `regressions` 查的是任一维损失或该对的错误数上升。若旧错误消失、新错误出现，数量可能不变。逐对按原答位置列出新增和消失的具体错误，不能据零标记断言无新增错误。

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
