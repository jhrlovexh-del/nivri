# 文稿的来源与中断

打开历史项目会在本机重新检查文稿。若显示「核对回执并接续本机文稿」，点击后只继续当前任务中尚未发出的步骤。已知的返工、原调用上限、已用次数和服务用时保留。交接前确认没有其他程序继续写入同一库。订阅和存在未收回请求的任务只查记录，不会重新发送。

旧版本读取成品时只校验了末次决策和正文摘要。未独立核实同一轮的分工、上游材料、工具来源、审校原话及局部返工。历史验证和中断接续共用一条重放路径。

## 上游代码与本地决定

- [Temporal Python 的历史重放](https://github.com/temporalio/sdk-python/blob/93fc7628e7dffbc14f5e97157a7af50a7bada570/temporalio/worker/_replayer.py#L126-L151) 在历史与工作流不一致时返回或抛出错误。这里以记录的成员版本、模型绑定、原始请求摘要和响应重新运行文稿决策，不启动客户端。
- [LangGraph 的并发写入](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/pregel/_algo.py#L233-L279) 区分一批独立写入与下一步依赖。在本项目中，只允许同批独立执行的请求与回复交错。未收到的回应不能当作未发出过。先验证整个前缀，再允许同一绑定接续未发送部分。
- [Alma](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/memories/extractprompts.go) 的记忆整理建议与[Graphiti 的有效时间](https://github.com/getzep/graphiti/blob/6a2a9daa06ea75c8e6f3aec362aba04273db78a9/graphiti_core/edges.py#L84-L104) 提供两种修订线索。陈述有效和当年确实交付过是两个问题。历史回件要能重建，失效依据不能继续背书。

## 拒绝条件

拿错模型、改写计划或原稿、取消退回、审校内容与当版成品不匹配、伪造请求摘要、增加孤立回件，都不能继续展示为已验证。历史检查不得发请求。订阅任务不支持接续。新本机任务须单独点击接续，任何未核对的请求、撤回后的授权、绑定变化或已用尽的预算都会阻止继续。检查本机记录的一致性，不能证明外部提供方实际的训练方式，也不能防范有权改写整个工作区的主体。
