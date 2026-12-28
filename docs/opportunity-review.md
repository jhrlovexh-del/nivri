# B8 · 从提出到首次合格交付

用本人本地的 `nivri run request.json` 分步操作。只读查询和立项登记都不对成员开放。不得输入密钥、真实账单正文、个人身份或工作目录。以下数值全是合成示例，记录号用当前库的返回值。项目与原生 `advance`、`review` 命令沿用既有流程。

## 先登记

在项目第一次从发现进入评估时，照常写明 `alternative`、`displaced`、`test`、`minutes`、`stop` 等项。例如选择手算作为替代，推迟补实验报告，限时 60 分钟。在进入学习或派工前，登记一次本轮方法、币种、质量门槛和已知替代。`expected` 是评估记录号。

```json
{"op":"opportunity_plan","key":"demo","expected":12,"method":"团队","floor":90,"currency":"CNY","choices":[{"method":"手算","feasible":true,"minutes":30,"cents":100,"quality":91},{"method":"复制","feasible":true,"minutes":1,"cents":0,"quality":50},{"method":"另购","feasible":true,"minutes":20,"cents":150,"quality":95}]}
```

在声明可行、时间预算内、预计质量达标的备选中，优先比同币种金额，再比分钟。与原立项的替代不一致时拒绝登记。这里的最低费用只对已登记选项成立。费用以该币种的百分之一为单位。项目退回评估、更换版本、签收后重开均需另起比较。未登记的旧项目保留 `unplanned`。

## 复核并签收

独立复核人可在原有 `review` 请求附加 `"assessment":{"quality":93,"severe":0}`。质量为 0 至 100 的整数，严重错误为非负计数。原有通过、退回及签收规则不变。只有当前轮的独立通过、达到期初门槛且无严重错误才给出 `first_qualified_seconds`。未评分保留未知。阶段 6 的签收关联计划、阶段 5 原件、复核和时间，读取时复算一致性。这不防止能改写整个本地库的人伪造材料。

## 核算

先提交 `{"op":"opportunity_review","key":"demo","expected":36}`，用当前项目记录号读取交付号。可追加本人保存的投入清单再查一次。清单只用于此次核算。`source` 和 `bill` 用可回查的短定位，不录入原文。以下例子需对应一笔在第 1380 秒签收的合成交付。

```json
{"op":"opportunity_review","key":"demo","expected":36,"ledger":{"delivery":36,"source":"合成表第8行","member":[[1,0,600],[2,300,900]],"human":[[200,260],[1250,1370]],"wait":[[1,180],[30,210]],"rework":[[900,1380]],"maintenance":[],"payment":null}}
```

- 所有区间从创建项目起以秒计，含开始、不含结束。成员行首是席位号。只登记首轮请求，其并集 900 秒、累计 1200 秒。同席位重叠拒计，返工另列 480 秒，墙钟 1380 秒包含等候与复核。
- 本人投入、等待、返工和维护按各自区间并集列示，可能同时发生，不能相加冒充墙钟。维护可记至本次查询。无记录填 `null`，确证为零填 `[]`。已核对的零金额也需 `{"currency":"CNY","cents":0,"bill":"合成零账单第8行"}`。缺支付凭据不填零。
- 时间线来自原项目。各项明细和金额为本人提供，程序只校验结构、区间与交付对应关系。事前报价不代表对照实付。单个项目的 `net_savings` 始终未知，`field_evidence` 始终为假。

合成回归见 [定向用例](../tests/test_opportunity_review.py)。
