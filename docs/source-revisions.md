# 让新依据改变旧答

## 先看依赖关系，再决定复算范围

- [Dagster 的数据版本](https://github.com/dagster-io/dagster/blob/23a6e44cd7c661708ba69044b86fc8af59edff3a/python_modules/dagster/dagster/_core/definitions/data_version.py#L560-L638) 区分依赖、代码和数据变化。Nivri 按项目版本、原始证据编号和内容核对，不凭列名相同就把两件事绑定在一起。
- [Graphiti 的时间字段](https://github.com/getzep/graphiti/blob/6a2a9daa06ea75c8e6f3aec362aba04273db78a9/graphiti_core/edges.py#L84-L102) 区分发现错误的时间与事实本身的有效区间。这里保留旧交付与原始回执，另从项目证据计算它当前是否仍适用。没有载明实际生效日期就不臆测。
- [LangGraph 的更新处理](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/pregel/_algo.py#L315-L333) 只处理受影响的输入。现有 Nivri 项目已经有证据更正与撤回，本轮将它们接入实际交付和经验借用。

## 事先确定的反例

表格任务可选用同一项目的一份原始证据。更正时检查当前项目、证据、引用关系和所有受影响的已交付目标。比较精确值和并列对象，另列数据已改但结论未动的指标。更正不能改写已经完成的历史。过去的决定不能批准新版本。只有新的交付与独立审校成功，才允许重新推荐。

只试算更正不可触发模型或写入。若同一输入有两个使用者，不能遗漏一个。证据撤回、再度更正、替换成不适用格式、替换时恰有任务在运行，都要阻止旧依据继续使用。旧表格仍可复现，修订不得把旧项目分享授权转给新任务。私人数据仅在本机，不能把一份表格转给订阅客户端。
