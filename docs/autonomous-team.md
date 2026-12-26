# 只给团队一个目标

0.117 支持[本机试判和纠正](intent-learning.md)及[文稿核对与接续](document-trace.md)。对断点后的步骤按原预算继续。未知请求和订阅任务不重发。表格与仿真从交付类型选择，具有各自的复算规则。

0.113 先解决短文稿的自主交付。例子是“为大学新生写一份读书会主持提纲。必须包含：开场、讨论、收尾。每部分写一句主持人可以直接说的话，讨论时给出两个可供选择的具体问题。” 项目和模型已就绪后，在「自主协作」输入目标，点一次「交给团队」。不需要另列任务、选接手人、搬运回信或者逐次同意改稿。

## 两种运行方式

已有个人开发工作区可直接使用。项目需允许完整交付。至少两名成员在此项目绑定可用的本机模型，复核人不能是项目主责或已有贡献者，端口和模型名均须与执行组不同。一个执行成员也可与另一个复核成员组队。不同端口、不同别名不能证明底层模型不同，外部自配服务要自行核实。本次试用启动器另外比较权重文件摘要。

也可在完成 [README 构建](../README.md)后，用已在本机且信任的 llama-server 和两份不同 GGUF 试用。下例的三个变量分别是这三个文件的路径。程序不下载模型，不读取平台凭据。

```powershell
.venv\Scripts\python.exe -I -B -X utf8 scripts/team_lab.py --server "$server" --writer "$writer" --reviewer "$reviewer"
```

仅监听回环地址，默认工作台端口 18753，模型端口 18751、18752。用 `--port` 可整体换端口。按 Ctrl+C 正常结束。首次在独立空目录 `local/team-workspace` 建立「我的团队」，主笔、策划共用写作模型，审校另用一个模型。重开保留记录，不覆盖已有绑定或重新启用被暂停的成员。命令末加 `--run` 时只从标准输入读一个目标，使用另一份 `local/team-cli` 数据，未交付返回非零。输入和模型回件均留在本机，不宜放入外部共享目录。

## 哪一步由谁做

1. 主笔生成 2 至 3 个子任务，标明是否要用前一项的成果。系统检查重名、越界和循环依赖，在本项目实际可用的成员里先平衡负荷，再比对专业视角与任务关键词。成员名、视角、模型可以分别更换。不能由模型增加成员或改授权。
2. 执行者只见所领任务和指定的前置正文。不同服务上的无依赖任务可以并行，同一服务串行。主笔拿到各项回件后整合。模型只写文本，无法由计划触发外部命令。
3. 另一成员只收到目标和本版正文。不给出其他成员、分工、历史判断和旧稿。先要求给出行号、理由和结论。回件无效时，行短且不重复的小稿可以再从原文选一句，由程序计算行号。有明确保留短语时优先核对该句。引用明显错行、只复述原文、通过时没有目标以外的正文依据，都不能算通过。正文关键词检查是启发式判断，正确行号不能保证正确解释。
4. 本机另查显式清单、要求原样出现的短语，以及部分明确的每段一句和指定数量的问题。支持“必须包含：甲、乙。”和“原样保留「短语」”等写法。问题选项按每个备选问题一句处理。未识别的自然语言仍依赖模型。即使模型通过，本机检查也能退回。
5. 复核退回时，若引用的整行只属于一位执行者，就让其改写，按依赖重新计算受影响的下游任务，保留其他回件。定位不唯一或本机查出整稿遗漏时由主笔修订。只有明确命名、互补、无重叠的段落才允许程序拼接，拼接后要重新复核。最多两轮返工。重复文稿、证据不足、预算不够、绑定变化或超时都停止交付。
6. 最终正文、最后一份独立复核和 SHA-256 一起保留。可展开「查看分工依据、回件与复核」并下载 UTF-8 Markdown。成稿没有替本人签收、写入已验证记忆、给成员晋级或自动发给第三方。

一次最多 12 次调用、8 分钟。可以下调或中途停止。无效的拆解和复核各允许再判断一次，受同一预算约束。服务超时或失联时不重发。刷新只读当前进度，进程中断后可查回件，不自动续发。需要人工更改任务时，可停止并另给一个目标。原有手动派工和本人独立练习保留。

## 读源码后做了哪些取舍

以下为固定提交的源文件与测试。只借鉴机制，未引入框架或照搬代码。

- Alma 在子任务循环中把最后一步留给报告，禁止该步继续选工具。输入队列只消费一次，取消能定位对应运行，重启恢复和用户主动继续有不同的唤醒方式。[循环](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/subagent.go#L606-L665)、[末步](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/subagent.go#L983-L1004)、[信号与取消](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/subagent_control.go#L97-L164)、[恢复](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/electron/tools/subagentResumeMode.ts#L1-L18)、[反例](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/subagent_test.go#L160-L229)。Nivri 给整合和复核预留调用次数，在发出和接收两端重新核对项目和绑定，重启后不代用户重新提交。
- Alma 将运行记录与终态区分保存。[任务运行](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/task_run.go#L158-L196)、[收尾](https://github.com/yetone/alma/blob/2e6f6d3b89223d63b713932d43c24d850ea5b898/server-go/internal/turns/task_finish.go#L47-L79)。Nivri 将请求、回件、退回、复核和成稿关联到同一目标，允许核对哪个判断对应哪版文字。
- AutoGen 的 Magentic-One 先验证进度记录及发言者，检测卡住后再规划。[调度源码](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_magentic_one/_magentic_one_orchestrator.py#L329-L412)。Nivri 让模型提任务，运行时决定谁可执行，确定性检查依赖，文稿原地重复时停下，尚不在失败后扩大目标或重建全图。
- CrewAI 把失败原因带回下一次调用，并限制重试次数。[源码](https://github.com/crewAIInc/crewAI/blob/d5bde8b3e464faf44c47bf07a30d6aed84b31ff2/lib/crewai/src/crewai/task.py#L1541-L1605)、[反馈测试](https://github.com/crewAIInc/crewAI/blob/d5bde8b3e464faf44c47bf07a30d6aed84b31ff2/lib/crewai/tests/test_task_guardrails.py#L73-L140)、[上限测试](https://github.com/crewAIInc/crewAI/blob/d5bde8b3e464faf44c47bf07a30d6aed84b31ff2/lib/crewai/tests/test_task_guardrails.py#L484-L543)。Nivri 区分可纠正的文稿缺陷与发送结果未知，只对前者带着依据返工。
- LangGraph 按任务标识保存写入，取消、中断和错误各自处理。[提交实现](https://github.com/langchain-ai/langgraph/blob/2d0dc8c66c5b11e74e58dbe7fa01a09b28158d26/libs/langgraph/langgraph/pregel/_runner.py#L588-L631)、[待写入记录测试](https://github.com/langchain-ai/langgraph/blob/2d0dc8c66c5b11e74e58dbe7fa01a09b28158d26/libs/langgraph/tests/test_checkpoint_migration.py#L396-L414)。Nivri 将请求先存入本机事件表，迟到的结果不能变成交付。这里只实现中断后查阅，没有通用断点恢复。

## 验证与缺口

[调度](../nivri/mission_flow.py) · [运行与回执](../nivri/missions.py) · [工作台](../ui/src/Mission.tsx) · [回归](../tests/test_missions.py) · [浏览器](../scripts/e2e_missions.py) · [实测记录](../STATUS.md)

脚本可重复触发并发、局部退回、取消和错误回件。真实模型的质量单列。文稿交付不能证明能执行代码、查证外部事实、生成任意文件，或能在真实团队中随时间进步。后续四项分别需要可撤销的长期记忆、在新样本上可被推翻的改进、同条件的真实团队对照，以及本人无提示独立完成的记录。保留 [25＋6 的否决条件](acceptance.md)。
