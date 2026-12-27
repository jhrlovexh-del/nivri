# 共同误判后的算法返工

两名成员都选了数记录条数。程序能复算出两人的算法在同一组都错，交给主笔的反馈却仍然只列错误和同事提出的相同算法。再问一遍很容易重复首答。0.149 的实际功率案例留作失败记录，不再次提交。

## 设计依据

- [Alma 的任务运行](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turns/task_run.go#L72-L113)把任务标识和工具调用一起交给运行环境，[失败记录](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turns/task_run.go#L593-L632)保存关键工具上下文。Nivri 将本次对照绑到成员本人首答、开发输入和具体实现。
- [DSPy 的 Refine](https://github.com/stanfordnlp/dspy/blob/d6efe94560c759487afc4c7f746f3cd9ad74e128/dspy/predict/refine.py#L103-L174)根据执行轨迹与外部评判给不同模块具体建议。这里用数值反例，主笔先改算法，复核人另选计算器。两人的责任和回件分别追踪。
- [LangGraph 核对工具回件](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/prebuilt/langgraph/prebuilt/tool_node.py#L1618-L1649)要求结果对应正确的调用标识。每份对照都记录请求和回件，恢复后重新核算，不能换组、换算法或给另一个席位挪用。
- [smolagents 的执行上限与终审](https://github.com/huggingface/smolagents/blob/e31bf18292d54d7708759a6b026f88f7cf06b6cc/src/smolagents/agents.py#L543-L626)在退出前检查最后的答案。Nivri 沿用现有上限和程序的独立核算，不在用完次数后索要额外回答。

这些做法用本机已有协议实现，未复制第三方源码，也没有引入额外模型服务。

## 何时触发

只适用于目标未直接指定算法、六次预算的本机团队。两名成员各自盲答，复核人再质疑原稿。双方的算法都能在开发组被推翻、程序已找到唯一的最简候选且能够验证时，才启用数值对照。未解析的回答、真实暂缓、没有唯一解和未复现的错误不能充当反例。

1. 程序取主笔自己的一个失败样例。若复核人给过可复算的反证就优先选它。并列展示原提案与候选程序的实际结果和原表参考值。主笔要重新选择，继续坚持错误算法或放弃时停止。
2. 主笔改对后冻结源码。复核人根据自己的一个失败样例、冻结程序和两种计算结果，重新选择独立计算器。可能时避开主笔用过的反例。首答代替不了这次选择。
3. 计算器执行复核人实际选择的算法。与冻结程序不符就停止。符合时，复核人仍须对新输入的结果与程序给出明确结论。仅通过后才开启两个留出组。

报告分开写明首答、程序提供的候选、证据、改选与最后复核。对照本身由程序生成。票数、顺序、是否换人都不能越过核算、预算、来源与撤回规则。

## 复查

运行 `python -m pytest -q tests/test_group_contrast.py tests/test_group_calculator.py tests/test_group_team.py`。重建前端后运行 `python scripts/e2e_goal.py`。首轮相关测试 282 项通过，另补两列数据上各错一种算法、已有正确首答不发送对照两项通过。自动分工浏览器流程通过，末次排字调整后再次以受控端点检查共同误判后的交付和否决及原有路径，1440、390、320 宽度均可重开。
