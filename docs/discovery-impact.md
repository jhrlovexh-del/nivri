# B3 · 一条发现有没有改变行动

本人从 `nivri run request.json` 登记一次团队观察期。以下为合成示例，数字换成本机回执号。功能只记录与核对。不会启动搜索、调用模型或直接变更比例。

## 先约定收集与抽查

```json
{"op":"discovery_plan","key":"spring","days":2,"followup_days":5,"audit_every":3}
```

全队同一时刻只有一个窗口。以上从登记开始收集两天，再等五天复查。按 `core`、`adjacent`、`open` 三类分别取未提醒记录的第 1、4、7…条。所有已提醒或改变行动的条目都须跟进。缺少登记字段的同期旧入口记录仍进名单，列入待核。跨期同来源同版本换名不能作为新发现。请用不超过 100 字的短定位，保留原始材料在本机。

## 记录当时的选择与去向

复用原有 `explore` 和 `outcome`。首次发现附加 `discovery`。渠道可选 `watch`、`search`、`request`、`other`。是否自主为自报，受托发现不得填自主。`urgent` 只沿用原本地提醒入口。没有即时提醒时才能作为静默对照。决策中 `spent` 为处理分钟，`interruption` 为其中的打扰分钟。仅阅读或采纳但未改变原选择不计行动改变。

```json
{"op":"explore","role":1,"key":"case1","lane":"core","source":"合成公告第1项","version":"v1","observation":"时间变更","impact":"避免返工","check":"核对原记录","urgent":true,"discovery":{"plan":4,"channel":"watch","autonomous":true,"choice":"直接开工"}}
```

```json
{"op":"outcome","role":1,"key":"case1","entry":5,"used":true,"spent":12,"proof":"决策表第1行","decision":{"read":true,"action":"等修订后开工","interruption":3}}
```

## 到期后核对

用 `{"op":"discovery_review","key":"spring","expected":4}` 查询名单、抽中的静默记录、待复查和缺乏原件的条目。`expected` 为计划号。到期后本人逐项核对，`result` 为原始决策收据号，另记新的后续原件定位。

```json
{"op":"discovery_check","key":"spring","expected":4,"entry":5,"result":7,"proof":"合成复盘第1行","verdict":"effective"}
```

- 有改变才可记 `effective` 或 `ineffective`。没改变的静默抽查记 `missed` 或 `neutral`，已提醒但未改变的记 `irrelevant` 或 `neutral`。明确写作未知或未提供的原选择和行动列为待核。后续凭据不得复用任一已登记来源或决策凭据。无从判断用 `unknown`，后续追加时附 `previous` 指向未知记录。漏报只反映被抽查的范围。
- 只有自主、改变行动、经后续核对有效三者同时成立才计入 `useful`。三类每类至少三条，同时有提醒和静默抽查，观察到期、记录齐全且分配未更换，才比较有效发现占比。最高、最低必须唯一。以静默抽查数作漏报分母，以提醒数作误报分母。目标方向在这两项、每条处理和打扰时间上都不能变差。本人换比例后需新开观察，旧窗口不能再建议调配。去掉任一条记录仍支持同方向，才建议移 5 个百分点。
- 本人在独立原件上判断是否确实改变了行动。程序仅核实记录关系、规范化文字差异与本人给出的后续结果。没有验证真实注意力、自主性或因果。`applied` 与 `field_evidence` 始终为假。

[离线回归](../tests/test_discovery_impact.py)覆盖多次阅读、有效提醒、误报、未提醒、补充观察和跨期复用。
