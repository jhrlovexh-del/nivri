# 文稿按本机成员职责分工

在项目里为两位撰稿人分别明确「负责现场入场引导」和「负责实践演示」，另设独立复核人。给出包含入场、实践的文稿目标时，交换两位撰稿人的编号后，栏目仍跟着对应职责走。

模型绑定、项目范围、开关、实施和复核隔离先决定谁可执笔。分工只在这个名单内进行，每轮每人最多领一段。系统同时比较本轮最多三段，先让更多段落匹配职责，再比较文字重合程度、模板标题和编号。这样即使第一段没有明显方向，也能为后面的专门任务留人。明确列出的栏目只比较栏目名，未列栏目时比较拆解出的任务描述。若未设置额外职责或没有匹配，沿用原规则。

只有本机文稿使用这项偏好。职责须来自已确认的成员版本。姓名、技能自述、模型回件都不能增加权限或证明能力。程序只识别相邻汉字和完整英文词，跳过常见否定表述，不能可靠理解同义词或复杂边界。新记录只增加分工版本与依据摘要，模型请求里不加入档案。历史任务按原规则重放，栏目的既有改派开关、复核和调用上限不变。

实现参考 [AutoGen 对候选名单的校验](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_selector_group_chat.py#L179-L201) 及 Kubernetes 的[必要条件](https://github.com/kubernetes/kubernetes/blob/83ac48fc3a61a6e5a05246f1b1f73147d353c33c/pkg/scheduler/framework/plugins/nodeaffinity/node_affinity.go#L207-L230)与[偏好排序](https://github.com/kubernetes/kubernetes/blob/83ac48fc3a61a6e5a05246f1b1f73147d353c33c/pkg/scheduler/framework/plugins/nodeaffinity/node_affinity.go#L261-L285)。没有引入额外服务。

[离线合成回归](../tests/test_writer_fit.py)核对编号互换、轮次负荷、停用、改派、伪造职责、旧交付、中断恢复和订阅隔离。尚需在获得授权的新任务上检查职责匹配能否减少返工以及是否发生误派。
