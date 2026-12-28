# Nivri 0.112 · 一个成员的经验怎样帮到另一个成员

**最终目的在于下一次判断更可靠。** 合作中产生的好方法应当能脱离最初的模型和会话，被另一位成员检查和选用。坏方法要留下可以解释它为何失效的反例。本人保有选择、否决、继续学习和独立完成工作的权利。

[逐项差距](product-review.md) · [验收与负例](acceptance.md) · [本地实现](../nivri/team_rules.py) · [回归样例](../tests/test_team_rules.py)

## 从一个实际操作看变化

假设同一项目连续交付三份统计表。约定单行 JSON，字段为 `sent:int, queued:int, all:int`。原始回执都已锁定，作者和复核人分开。只用本机成员，不附记忆、其他方法或提示。以下是隔离验证用的合成样本。

| 阶段 | 已发送、排队中、总数 | Nivri 做什么 | 谁能决定下一步 |
| --- | --- | --- | --- |
| 形成假设 | 2、3、5 和 4、7、11 已签收，6、9、14 被退回 | 从字段相等、求和、乘积与文本长度等候选关系中找出 `all = queued + sent`，在下一份任务确认时固定依据 | 多个解释同样好就保留疑问 |
| 静默检验 | 12、7、19 和 7、8、16 | 各自收到回件后先记录是否符合，再由复核人独立判断。前者经本人验收，后者被退回 | 两次预测分别命中不同结果，才允许借用 |
| 换人 | 新成员收到另一份任务 | 本人在「预览派工」里展开「团队自查」，能看来源、加入或移除并重新预览。领取内容只多一个自查假设 | 未选择时不附加。被提示过的成功不增加验证依据 |
| 推翻 | 新成员返回 12、11、22，复核人和本人接受实际例外 | 记下与原判断不一致的复核编号，阻止后续借用，也拦截已确认尚未领取的相关提示 | 合理例外可以签收，等式不能代替业务事实 |

这组数字说明数据通路。现实中总数可能还包含已撤销项，计数也可能有重叠。应以任务原始口径为准。乘法和文本长度另有测试，程序里没有写死字段名或上表等式。现有能力限于结构化回件，暂不从任意对话提炼通用编程方法。

## Alma 源码读到了哪一层

本次检查的是 [yetone/alma 的固定提交](https://github.com/yetone/alma/tree/fb27d4d46deeb0f17c9261faef7ef5539b6930a8)。下文依据其实现和测试源码做静态分析，未运行 Alma，未引入其源文件、后台进程或数据。上版提及的同名记忆算法研究另见[前次对比](product-review.md)。

### 多智能体协作

- [线程上下文](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/electron/tools/subagentContext.ts#L9-L80)保存线程、当前消息、取消信号和活动回调。[子任务控制](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/turns/subagent_control.go#L103-L166)把追加指令放入对应运行的队列，准备下一步时取出并清空，也能按线程停止任务。[控制测试](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/turns/subagent_control_test.go#L26-L106)核对只消费一次和停止范围。这里解决的是运行归属、并发和取消。
- [运行循环](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/turns/subagent.go#L603-L670)在步骤间处理追加指令、上下文压缩和收尾。[最后一步](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/turns/subagent.go#L983-L1004)预留交代结果的机会，[测试](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/turns/subagent_test.go#L160-L229)分别覆盖工具错误、模型错误和收尾预算。[恢复入口](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/electron/tools/subagentResumeMode.ts#L1-L18)区分本人点击继续与启动恢复，避免父线程重复答复。这些机制本身不证明独立判断。
- Nivri 采用任务、回件、预测、复核和验收的明确次序。重复回件不重复记录，晚到的复核只能否决，不能补造预测。本人在[派工预览](../ui/src/Handoff.tsx)中决定向哪个成员传递方法，未读任务在领取时重新核对。考虑到独立复核，已经确认的任务不静默追加新指令。当前仍需成员主动领取，没有启动无人值守的多模型执行。

### 长期记忆

- [回合结束](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/afterturn.go#L121-L138)分别调度记忆和技能等工作。[检索](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/retrieve.go#L152-L245)检查隐身会话，区分词检索和向量路径，查询改写超时时可用原句。[整理](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/sleep.go#L517-L576)分层处理完全重复、临时过期和相似项。[预览](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/sleep.go#L599-L643)通过相同流程估算待处理项，可能使用模型资源。将试算与真实写入分开，仍要单独核对成本。
- [403 故障复盘](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/postmortem/549-memory-failed-where-nobody-looked.md#L5-L18)说明没有新增记忆和提取根本没成功需要区分。[提取入口](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/extract.go#L98-L128)在没有可用模型或未完成提取时不写成功标识。[健康状态](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/extracthealth.go#L50-L96)对拒绝和连续失败给出提示并抑制重复告警。[测试](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/extracthealth_test.go#L80-L122)涵盖备用模型、完全失败和恢复。还要注意[单项写入](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/memories/extract.go#L415-L443)有记录错误后继续的路径，回合完成不能证明每项都持久化。
- Nivri 用本机事件重建来源，不合并过去的原始回件。项目正常推进可以接续，项目或绑定越界、来源争议、方法版本变化会挡住使用。区分样本不足、多解、程序不支持、格式错误、未执行、依据失效、本人暂停和反例。恢复时只保留能重新核实的历史判断，不恢复旧领取权。跨设备、不同真实提供方的连续性尚待验证。

### 自主进化

- [技能提取条件](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/skill.go#L76-L113)考虑开关、隐身、累计工具调用和新增量。[测试](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/skill_test.go#L51-L88)覆盖开关和调用去重。[提取流程](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/skillextract.go#L84-L182)先分析价值，再生成或更新技能。关闭自动保存时留下建议，[用户响应](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/skillsuggest.go#L54-L114)处理采纳或拒绝。[连续拒绝](https://github.com/yetone/alma/blob/fb27d4d46deeb0f17c9261faef7ef5539b6930a8/server-go/internal/afterturn/skillquiet.go#L19-L61)后的静默期依次为 1、3、7、14、30 天。这能减少打扰，工具调用次数不能说明方法提高了正确率。
- Nivri 的开发者实现了[有限的关系搜索](../nivri/induction.py)及验证规则。**具体等式由 Nivri 在派工时根据历史案例生成**。第一份确认后固定原始复核集合和程序指纹。后续两类样本只作检验，不加入拟合。复核人给退回，或复核通过后本人签收，才形成对照。成员看过方法的回件不能给方法加分，失败可以叫停。本人暂停后，恢复也不会让旧授权自行复活。
- 字段只允许受限名称和类型，程序使用内置运算符，不执行历史文本。样本按格式、任务与答复去重。数字改名、标点和大小写等变体不多算，有冲突则停止或保留疑问。此法无法识别全部语义改写。不同任务也可能有完全相同的字段和不同的统计口径，所以默认不附加。每次借用均需本人确认。触发反例后本范围内不自动重启，下一版仍需从新范围的证据重新验证。

## 还缺的证据

1. **系统学到了检查方法**可由回件顺序、保留的来源、程序指纹和现场重算核实。**成员真正学会**还需要在不提供提示时独立完成陌生任务。**本人掌握**还需本人隔日与延迟复测，三者单列。
2. **两类预测均与复核一致**只决定是否可以在界面选用提示。不能代替对照组。应在未见任务上预先固定样本、基线、质量标准和停止条件，比较首次合格率、误报、漏报、退回次数、人工时间、等待和实际费用。包括失败、超时和未完成项。
3. 真实工程成果仍缺独立复核。优先让已有的两份发行兼容候选获得未参与实施者的原始判断。真实团队试验需另有授权，不复用已经消耗的任务名额。
