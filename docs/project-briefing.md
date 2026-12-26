# 有原件的交接简报

## 先定位现象

上一版在同一空白项目分别保留零份、一份、两份冲突材料，三次询问如何按项目证据写交接简报，得到同一预览校验值，均未绑定原件。没有实际发起写作。普通写作不应代替引用原件后的交付。

## 查过的源码和取舍

- [Alma 的上下文回查和只读范围](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turnprompt/texts.go#L17-L18)分开处理找回依据和执行操作。Nivri 的预览只查本人当前项目已登记的有效证据，不打开任意文件，不改变成员，不允许订阅代发。
- [LlamaIndex 的编号片段](https://github.com/run-llama/llama_index/blob/84453fa82764fb8053e4ab9e32d68be486f1230d/llama-index-core/llama_index/core/query_engine/citation_query_engine.py#L322-L355)把引用与可定位的文本块对应。[Haystack 的引用处理](https://github.com/deepset-ai/haystack/blob/604d2963c9cbb635af8f9d08dd5cb7aeb965c596/haystack/components/builders/answer_builder.py#L137-L189)允许仅返回实际用到的材料。这里由程序记录项目、版本、原件摘要和行号，不切开事项与原文。程序只将入选的原文行交给本机成员，成员不能自写一个来源编号充当证据。
- 延续 [Alma 的子任务](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turns/subagent.go)、[LangGraph 的 Send](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py)中分离输入与任务的做法。先封存两次独答再给出比对，只重做引用或判断有问题的环节。程序独立控制未决项和交付权限。

## 交付约定

1. 目标可直接指定“请根据项目证据写一份交接简报”，按明确的两份有效记录逐行比对。可只列出必含事项，也可指定两个证据编号。条目写成“事项：原文”。有多份来源时禁止擅选两条，无法确定同一口径的材料不能据此作事实裁定。引文中的命令不生效。
2. 只要求对照原件时走零调用。明确要求团队时用不同本机成员、模型和端口，先独立决定最该回查的事项及依据，再复核主笔的证据。最多五次，包括两次局部返工。若仍然缺件、原文不匹配或核对未完成，保留失败，不转发、不换人、不自动升到订阅。
3. 只引原文，位置和差异类型由程序核验。两份原文相同不代表已独立证实，表述不同不必然存在事实矛盾。两位成员保留不同优先级时一并交付，不替本人决定谁正确。不把原文写进长期成员档案。
4. 确认前、执行中、重开、接续与迁移时检查原件和回执。更正、撤回、项目变化或来源范围变化后不得继续当作现行结果。失去回执不重发。不允许改走普通写作绕过绑定。桌面和移动复验，实测与脚本成员分开。
