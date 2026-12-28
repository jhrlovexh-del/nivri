# 何时可以开工

一条目标可以明确说明要交付什么，却仍在等人签字、场地获批或资料到齐。一句话里的顺序词也可能只是“先查资料再写”。自动派工要分别检查任务对象、现在能不能动手，以及可以交给谁。单独询问成员仍可讨论，限制在本机的内容不能送去外部模型。

## 代码依据和具体取舍

- [Alma 审批交接](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/ios-native/Alma/Networking/HandoffApprovals.swift#L10-L49)用请求号关联待决事项及答复。[OpenAI Agents 的处理](https://github.com/openai/openai-agents-python/blob/9df823344a055f074ff9758cf97e3887b0f0c586/src/agents/run_state.py#L1745-L1788)区分具体的待批条目和作用范围。保留 Nivri 现有任务编号与一次性许可，意图标签不能授权调用，特别是不能授权对外发送。
- [LangGraph 暂停与接续](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L958-L1007)在继续之前检查恢复值。Nivri 在恢复前重新核对当前意图，执行期间在下一次发送前检查新出现的暂停，不重发已记账的请求。
- [Rasa 的不确定判断](https://github.com/RasaHQ/rasa/blob/60a3cff9c08183760355b07bd60f5223d8916d6b/rasa/nlu/classifiers/fallback_classifier.py#L99-L127)把证据不足和分类冲突分开。Nivri 保留个人样例冲突时暂缓的规则，另按引用、条件、行动和讨论范围解析句子。不借用外部模型判断授权，没有引入新依赖。

## 动工前固定的反例

在 0.135 的 52 条人工开发样例中，21 条暂缓里有 18 条会被判成可执行，10 条讨论里有 9 条会被误放，21 条执行里有 2 条误拦。误放仅指意图判定，未调用模型。另核对手动任务、自动预览、订阅预览、暂停后的接续与实际出站前检查。对照内部先后顺序、已满足的条件、引用原话、含“取消”的文稿主题与限制发布的正常写作。开发样例用于回归，不能替代本人未见表达。

本机不会去猜测批准是否已发生。这类条件暂缓后由本人更新目标，再经现有流程重新预览。没有定时开工、后台监听或自动取得额外权限。
