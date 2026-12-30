# C6 · 先看交付，再比较投入

本人可以在个人工作区登记和查看整批对照，也可用 `nivri run request.json` 离线核查。登记不发起派工、模型调用、付款或调配。以下只演示合成例子。真实样本、费用及参与者需另行授权。

## 在工作台按批次核对

进入个人工作区，选「交付记录 → 配对核对」，选择事前登记的批次。当前版本从本机个人库读取，外部登记的旧交付、演示区和发行核对区不参与。查看和刷新都不写账。原始材料、账单行与代号不传入此视图。

1. 先核对两边的合格数和严重错误，再看投入。质量退步或多次返工即使省钱也不能直接判优。
2. 整批净收益按通常做法减候选方法显示，负值表示候选更贵。金额单位是登记币种的百分之一。涉及不足一分时同时列出分数，避免把取整后的零当作未知。
3. 展开每对查看顺序、质量、等待、返工、本人和成员时间、实付、额外损失及清单更正编号。缺件、失效、本人时间重叠、未事先计价均无法确认净额。若其他窗口补录或更正过清单，选「刷新批次」获取最新结果。

参考 [Actual 的对账差额](https://github.com/actualbudget/actual/blob/4a53775f8c89a9fc1e77ea94d1a5467213394d4e/packages/desktop-client/src/components/accounts/Reconcile.tsx#L42-L71)和[相应测试](https://github.com/actualbudget/actual/blob/4a53775f8c89a9fc1e77ea94d1a5467213394d4e/packages/desktop-client/src/components/accounts/Reconcile.test.tsx#L33-L80)、[GrowthBook 的基准顺序](https://github.com/growthbook/growthbook/blob/f8514197e974f69c8b7a6f3e30063bc159642270/packages/front-end/components/Experiment/ResultsTable.tsx#L478-L507)。复算仍由本项目原有的配对核对和计价程序完成。建议只限本人复核，不自动采用。

## 由本人补记投入和更正

展开对应的一对，选「登记通常清单」或「登记候选清单」。仅已签收且事先登记过时间单价的项目可以录入。观察期未结束时会提示剩余秒数，到期后刷新。每次只确认一份清单，不付款、不派工。

旧清单若显示「待核实结算」，先找到账单，再选「更正」。更正前暂不核算净额，其他项目仍可使用各自的独立凭据。旧清单已占用的凭据行不能移给其他项目。若原签收或历史记录本身失效，不能用追加清单恢复计价。

1. 先核对批次、方法与签收号。时段以项目创建为第 0 秒，每行填起止秒数。例如 `0 25` 表示前 25 秒。成员时段还要在行首加成员编号。本人参与的返工也要填入本人时段，重叠部分只算一次。已核实没有的时段填「无」，证据不全先暂缓。
2. 填实付、结算依据和每行明细。明细按起秒、止秒、带符号的金额和代号分四列，例如 `0 60 -5 退款行2`。抵扣后须与实付相等。再写立项时被推迟的工作、后果和额外损失。只用脱敏代号。
3. 在预览里核对实付、本人时间与损失，展开原始时段和明细检查。返回修改或取消不记账。本人确认后追加清单，查看整批最新结果。录入费用不改变原有质量结论。
4. 更正需要完整重填、注明更正依据并核对旧编号。系统保留旧版。签收撤回、另一窗口已更正，或者负责人、独立复核人、清单中列明的成员在预览后换任，都要重新预览。已签收的历史仍以当时的成员版本复算。若确认时连接中断，先刷新核对当前清单编号，再决定是否需要更正。

浏览器沿用本机一次性确认，命令行用下方原有格式。参考 [Actual 的拆分差额](https://github.com/actualbudget/actual/blob/4a53775f8c89a9fc1e77ea94d1a5467213394d4e/packages/loot-core/src/shared/transactions.ts#L21-L29)和 [Django Formtools 的预览复核](https://github.com/jazzband/django-formtools/blob/eb9dec4033c8fdd50ff2a3d6c7f15d7bbeaf6cf7/formtools/preview.py#L57-L88)。参见[确认与更正回归](../tests/test_outcome_entry.py)。

## 在创建任何比较项目之前登记

在个人工作区打开「交付记录 → 配对核对 → 事前登记批次」。先选两位不同的成员，分别负责项目和独立复核。用短代号填写两个方法、要复算的验收条件、时限和费用上限。最低可行替代须由本人核实，在质量、时间和费用范围内可用。如果它就是通常方法，两处名称要完全一致。

1. 选择是否计价。选择「登记每小时单价」时，明确填写金额和依据代号。确认本人时间不折价可以填 0，实际工时仍须记录。选择「不计价」后不能事后补价。
2. 每行一对，两边按同一份材料核验。填写各自的新项目编号。默认两对，最多四十对。奇数对可登记，但不能消除先后次序的影响，也不能据此报净收益。
3. 预览时核对成员版本、每对的顺序和所有金额。返回修改不写库。本人确认时重新核对全批，任一编号被占用或相关成员换任都得重新预览。确认只生成一条批次记录，不能修改，也没有创建或派发项目。第一项结束后再创建第二项。

参考 [OSF 独立登记记录](https://github.com/CenterForOpenScience/osf.io/blob/aab1c2994aceb2a2f80aa07cea9154ca27f7c28d/osf/models/node.py#L1409-L1471)、[MLflow 参数冲突检查](https://github.com/mlflow/mlflow/blob/95f7bcd61ab7d9c7de337c09c0048af62d75d900/mlflow/store/tracking/sqlalchemy_store.py#L2284-L2315)和 [React Hook Form 的动态行标识](https://github.com/react-hook-form/react-hook-form/blob/904acafdfbea4a4e979813ea4431856711c51861/src/useFieldArray.ts#L228-L296)。这里仍用本机数据库，整批在首个项目创建前固定，不调用外部服务。

### 本机命令行登记

每一批固定同一任务族、难度、两种方法、预算、独立验收人、质量门槛、停止条件和维护观察期。`cases` 写入每份材料、通常方法项目键和候选方法项目键。材料用可核对的短定位作为两个项目相同的 `goal`，不能带私人原文。第一对先通常后候选，第二对反过来，依次交替。

```json
{"op":"outcome_plan","key":"compare","owner":1,"reviewer":3,"family":"计算","difficulty":"常规","minutes":60,"cap_cents":200,"currency":"CNY","floor":90,"test":"原题复算","stop":"超时","baseline":"常规","candidate":"团队","observe_seconds":0,"cheapest":{"method":"手算","feasible":true,"quality":91,"minutes":30,"cents":100},"cases":[{"material":"独立案例0","baseline":"a0","candidate":"b0"},{"material":"独立案例1","baseline":"a1","candidate":"b1"}]}
```

返回的记录号用于后面的检查。每个项目按 [B8 立项、复核与签收](opportunity-review.md)单独记录。上例按 `a0、b0、b1、a1` 执行。起点为项目首次建立，终点为首次签收，超时按起点和登记时限核对。独立验收人须是预先指定的同一个成员版本。相同条件、方法名、最低可行替代与原记录对不上时保留不匹配状态。通常方法本身就是最低可行方法时，由候选侧记录这项替代。计划中的金额只是预估。

## 读取整批

```json
{"op":"outcome_review","key":"compare","expected":8}
```

`expected` 换成登记记录号。查询不接受挑选部分项目。可附 `ledgers` 对象，以项目键指向相应的 B8 投入清单，每份交付引用各自的工时和账单行。`observe_seconds` 是签收后的维护观察期，维护只能落在签收之后至该期结束的区间内，未到期的维护投入记为未知。无效账单不能遮住质量或超时。

- `completion` 依次为合格数和事前登记数。先看各项状态、严重错误与每对质量，再看投入。缺件、失败、超时均保留，未签收的超时只知道至少已耗用时限，不能充作精确墙钟。`observed_severe` 汇总各轮已知的严重错误出现次数，同一问题跨轮可能重复出现。每对的分数和严重错误数单列末次复核值。原生失败次数另列，退回实现不会消除旧记录。缺一项时全批 `severe` 未知。
- `delta` 取候选减通常，时间为秒，费用为约定币种的百分之一。时间、质量和费用各有已知数、缺项数、范围、中位数与按最近秩计算的第 90 百分位。相邻两对也要按事前顺序完成，整批错序不能判优。单对结果和偶数对的完整平衡比较分开。
- 严重错误、质量退步、候选失败、超时或超预算都保留通常做法。费用不清等缺件不能判优。在完整、平衡、各项不差且有一项改善时，最多进入本人复核。`adopted` 和 `field_evidence` 始终为假。只报告所登记的这些项目，无法独立证明原始材料真实性、两次提交彼此未见、账单属实或团队普遍提速。

[合成反例与检查](../tests/test_outcome_review.py)包括快 20% 仍多放过一个严重错误。

## 复算有凭据的净收益

只在新批次的 `outcome_plan` 增加 `"valuation":{"hourly_cents":3600,"source":"期初计价约定01"}`。这表示按登记币种，每小时本人时间折合 3600 分。填 0 表示明确选择不折价，仍须登记人时和计价依据。旧批次不补单价。常规方法是本次实测对照，不能用事前最低报价替代其真实支付。

签收并等到观察期结束后，本人用 `nivri run request.json` 为每项交付各记一份清单。下例假设签收用时 1000 秒、观察期 20 秒。所有编号和定位都是合成示例，使用时换成当前本机的批次、交付和原始行的短代号。只用脱敏代号，原始账单不入库。

```json
{
  "op":"outcome_receipt","key":"compare","expected":8,"project":"a0",
  "ledger":{
    "delivery":36,"source":"计时表01行9","member":[[1,0,50]],
    "human":[[0,100],[20,45]],"wait":[[0,80]],"rework":[[0,30]],"maintenance":[[1000,1020]],
    "payment":{"bill":"结算01行9","cents":80,"currency":"CNY"}
  },
  "lines":[
    {"source":"账单01行11","delivery":36,"start":0,"end":1000,"currency":"CNY","cents":85},
    {"source":"退款01行2","delivery":36,"start":0,"end":1000,"currency":"CNY","cents":-5}
  ],
  "impact":{"work":"补实验报告","consequence":"delayed","currency":"CNY","cents":7,"source":"后续损失01行9"}
}
```

- 账单每行绑定交付、币种及半开计费区间。实付汇总须等于明细含抵扣的合计。零实付也需独立结算记录和明细。“账单待补”“明细未知”等占位文字不能证明零实付。工时、结算、各明细和挤占后果要有不同的凭据行，已更正的旧行也不能借给别的项目。
- 同一私人库的本人时间跨批次核对。只计最新清单的区间，旧版用于核查更正链。若两个批次的本人时间重叠，都暂不报净额。其他批次后录入或更正时，重新查询即可看到变化。时段可能相交而另一份清单无法回放时，owner_overlap 保留未知。
- `work` 与立项时被推迟的工作一致。`consequence` 分无影响 `unaffected`、推迟 `delayed` 和放弃 `lost`。只填额外损失，不能再填已计的人时或已付费用。无影响时该项须为零。后果或金额尚不可知就暂不结账。更正时提交全量清单，加上 `"replaces":旧清单编号,"reason":"更正依据代号"`。历史链保留，过期替换被拒绝。
- 按上文读取整批，此时禁止临时传入 `ledgers`。`accounting.receipts` 依登记顺序列出每对的通常、候选清单编号、实付、本人秒数与损失。工时取并集，另计签收后本人维护。同一秒的本人时间不能跨项目重复计价。成员累计、墙钟、等待和返工仍分别列示。
- `net_savings` 的方向是通常减候选。净额等于少付的金额、避免的额外损失、节省的本人秒数乘事前每小时单价再除以 3600，三项相加。`exact_cents` 中的两个整数是分子和分母。整批先求和，最后才舍入到分，恰好半分取偶数。`net_cents` 为负表示候选更贵。质量、顺序、预算或凭据条件不满足时保留未知。单项投入上升或挤占加重时，合计为正也不能自动切换方法。

参考 [FOCUS 账单金额](https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec/blob/09d09ab07fbbb098eea09452222154c5d14eb407/specification/datasets/cost_and_usage/columns/billedcost.md#L13-L21)和 [OpenCost 的费用分列](https://github.com/opencost/opencost/blob/3535a89e5aa7d76f267c4b8bf0187f72f134b383/core/pkg/opencost/cloudcost.go#L78-L91)。这里只复算本人提供的已结算明细和原项目历史。无法单凭本地记录核实外部付款、材料盲隔离、实际损失或整库被重写的情形。见[合成核算与更正回归](../tests/test_net_benefit.py)。
