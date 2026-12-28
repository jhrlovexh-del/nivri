# 用一次恢复缺陷改进验收步骤

工作台旧版曾发生过这样的故障。恢复损坏的备份时，调用方捕获了校验错误，在同一事务里还能看到写入的部分成员。换用原文件重试就会遇到非空库检查。只断言抛出了异常会漏掉这个错误。

## 在本机复跑

构建环境见 [README](../README.md)。以下命令只使用自建临时库和合成备份，不读取个人区、不调用模型、也不执行输入提供的脚本。需要独立复查时先保留第一步的输出，再执行第二步。

```powershell
$py = ".venv\Scripts\python.exe"
$plan = & $py -I -B -X utf8 nivri.py recovery-trial --seed 73 | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 6
$report = & $py -I -B -X utf8 nivri.py recovery-trial --seed 73 --expect $plan.fingerprint | ConvertFrom-Json
$report | Select-Object decision, rule, misses_before, misses_after, failed_calls, regressions
$report.runs | Where-Object { $_.case -eq "checksum" } | Format-Table index, implementation, response, unchanged, retry, reopened
```

## 怎么判断

1. 固定方案。种子改变备份内容与交替顺序。方案包含输入摘要、检查顺序、程序源码摘要、Python 与 SQLite 版本。任一改变则终止原方案。基线为 [0.21 的恢复函数](https://github.com/jhrlovexh-del/nivri/blob/70d1920153af00bfb271f97ab7582bea5077194d/nivri/store.py)，使用当前模块内保留的同一函数体，复跑前核对改名后的源码摘要。两边共享当前依赖。完整历史环境需另行检出验证。
2. 观察同一输入。每个场景各运行两次原实现和现实现，按 ABBA 或 BAAB 交替，每次新建 SQLite 文件。用完整判据核对响应、恢复后的预期内容、原事务重试、重开后的逐行结果、数据库完整性与外层事务。有效文件应恢复全部内容，已有数据必须保留。对这两个正常对照不要求重试。
3. 选出改法。只用校验错误及两项正常对照。起点仅检查响应。在仍被漏放的观察中，每次选能发现最多漏放的预设检查，平局按方案顺序。候选一旦生成就固定。再核对缺少尾部、跳行、尾随内容、记录截断、首行损坏和重复行。保留变式不参与选择。
4. 查看原始观察。每个输入与实现的组合只计一次，重复运行核对一致性。用 `misses_before` 和 `misses_after` 对照简化检查漏掉了几项完整判据已识别的缺陷。它们是规则的漏判次数。当前实现的失败另列在 `regressions`。单位为纳秒的 `elapsed_ns` 只计首个恢复调用，`total_ns` 还包含试验数据库的建立、适用时重试和重开。系统负载、磁盘缓存和运行顺序都会影响时间，不能据此认定节省人工。
5. 停止或送审。出现故障、不一致、现实现退化或变式无改进就停止。IO 和数据库故障保留次数与异常类型，不收集错误原文。编号缺失、重放或顺序变化会拒绝评分。通过也只形成待复核建议，需另由未参与者核查源文件、原例、未知输入和取舍。

## 能说明的范围

这是同一工程问题的离线回放。合成变式与完整判据均由开发者设计，候选来自有限的检查集合，尚无独立盲测或跨工程迁移证据。工具不会修改恢复策略、安装技能或给成员升级。原恢复命令仍然可用。若报告失效，请保留原结果并暂停使用建议。见[回退说明](operations.md)。
