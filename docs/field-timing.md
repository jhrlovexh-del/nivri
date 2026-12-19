# B8 机会成本与 B12 团队研发 · 原机取证

先保留通常流程。交接称原四对新流程慢约 22.5%，尚缺同批时间及质量原件。此页用于复核已发生的工作，不授权重发、付费、换槽或安装。空表、算术检查和规则命中都不产生模型成绩。

## 原机保管人逐项打勾

- [ ] 固定当时的台账、执行版本、两段方法原文、只读库副本、收件箱和独立时间日志。登记保管人与独立复核人、日期、时区、精度和时钟校准依据。个人信息只留本机。
- [ ] 按实际投递顺序逐行建表。核对 10 次投递、9 件原件、4 对、另 1 件未配和 1 次缺件。核不齐就列差异，禁止补齐或挑选。状态改变导致旧脚本读不到时保留历史，另列不可核原因。
- [ ] 按[回执复核](receipt-review.md)核对请求、信封、回信与会话唯一性。只删除方法和编号这两个可变槽，位置与其余输入必须一致。同成员、提供方、模型版本及条件可比才成对。相同材料跨成员归同组，记录谁先做、是否已见、是否并行。不得把不同写法的数字直接互换。
- [ ] 从真实派发日志取 t0，受理记录取 t1，原信 created_at 取 t2。保留原时区及偏移，转换到同一时间轴后确认 t0 ≤ t1 ≤ t2。时钟差无界、来源不清或次序冲突时记待核。回信匹配不能证实时钟。若有任务开始、首次可读、验收时间另列，勿用轮询或数据库写入时间代替。
- [ ] 独立阅卷人按原六项逐件引用原答和依据，记录新增错误。项目负责人另取原排期、工时、返工和费用凭据。无账单不能写免费。

每次投递复制一行，原时间与身份映射不出原机。用批内随机代号，空格表示未知并写原因。阶段单位为毫秒。

~~~text
行号,配对号,材料组,方法,先后,核验状态,时间来源与误差界,t0,t1,t2,前段,后段,总时长,首次可读,验收时刻,人工分钟,返工分钟,费用与币种,六项判定,错误,缺失或争议
~~~

## 脱敏复算模板

保管人对照标准 JSON 报告逐项填下表，先核实分母与顺序。每个数组依次为通常、新流程。两个时间数组只加四对内各臂的四件。第三个时间数组供独立对账。原报告若没有第三项，从逐件记录独立合计后段。保留原精度，勿从百分比反推。下列数量为待核交接值。核实前不要将 confirmed 改成 true。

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
print("逐对退化数", r["regressions"], "保留通常流程，缺件和未配仍在")
~~~

只在获准范围内共享必要合计及复核结论。禁止提交填好的表、身份、原题、原信、数据库或完整逐组剔除数组。全体减去某次剔除余量可反推出单组差异。原机按材料组整体剔除，记录方向是否翻转。只有一组时稳定性未知。

## 如何据此决策

- **B8** 对每个项目并列原估计、实际和偏差（实际减估计），列出被挤掉的任务、原截止、实际延误及替代选择依据。人工按真实投入去重，注明返工是否已包含。并行等待按区间并集单报。无事前预测时只报实际，无法观察的替代收益保留区间或未知。
- **B12** 每件前段为 t1−t0，后段为 t2−t1。后段包含排队与调度。总差为两段差之和。区分累计比与逐对比例均值。旧脚本逐件舍入毫秒，四对总差仅舍入就可能相差约 4 毫秒，另计时钟偏差。按各段上下界求候选上界减通常下界，结果 ≤ 0 才可称这批该口径不慢。并列逐对差、并行墙钟与验收耗时，缺数据不外推。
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
