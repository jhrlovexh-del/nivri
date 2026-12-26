# 从一个目标到可核对的交付

## 开工前的取舍

先冻结目标、证据和停止条件，再写实现和反例。三处既有故障在 0.115 的本机隔离复核已观察到。暂缓句仍到达模型，未知噪声被原样忽略，结构化观察正确的审校能让相反文字获准。对照中的模型由脚本代替，测量为已有记录。

| 问题 | 决定如何实现 | 否决条件 |
|---|---|---|
| 用户只在询问或准备 | 实验的服务端入口先检查请求的执行含义。明确禁止、询问、举例、指令有冲突或未知部分均不创建任务。成功启动仍须单独的运行操作。 | 只拦单个否定词或只在网页拦截。 |
| 不支持的信道成为默认实验 | 对受支持的表达做完整消费。只在用户确实没指定参数时使用默认值。不能识别的尾句、中间限定、前置修饰和重复参数均先停。 | 从长句挑几个命中词就运行，或删掉不认识的条件再运行。 |
| 报告语义与测量矛盾 | 按计数和样本数复算首尾、每段和持平。作者提出可检验观察，程序核对后写入报告。不接受附加自由断言。只返工报告分支，独立复核仍有否决权。 | 用首尾变化证明全程单调，允许模型的通过票覆盖数值矛盾，或直接改原文冒充成员纠正。 |
| 旧回执与新规则 | 冻结旧版本重建逻辑，仅用于既有交付的只读追溯。新任务、接续和经验迁移不得绕过现行条件。 | 改写历史、把新版本的判断追记给旧成员、对结果未知的请求自动重发。 |
| 陌生表格项目 | 只在本机处理本次明确提供的数据。根据目标和字段生成需要的产物，用登记的工具构建依赖。成员的选择由程序复算，独立审校后打包。 | 按文件名或预知的样本数值写分支。未指明的分母、缺值或不确定的单位不得自行填补。不执行模型返回的任意代码。 |
| 学习与迁移 | 经验与当前数据分别存放。只允许在限定范围内复用经过复核的结构或方法，换任务重验。未经独立比较的改法不能升级为通用能力。 | 带出其他项目的原话、数据、身份或权限。训练样本当作陌生验收样本。同一条记录算多次收益。 |

先用原有的错误输入验证其失败，再用正向、变式、反例和历史重建验收。测试负责检查上述决定。数量本身不能证明团队进步。

## 先查过哪些实现

下列链接指向本次读取的 GitHub 提交。Python 运行时直接用标准库。其余按源码中的机制自行实现，未整包安装，也未把别的项目源码或账号接入产品。

- [RasaHQ/rasa · 歧义时退回](https://github.com/RasaHQ/rasa/blob/60a3cff9c08183760355b07bd60f5223d8916d6b/rasa/nlu/classifiers/fallback_classifier.py#L99-L148)　Rasa 把低置信度和两个意图接近分开处理。这里没有校准过的分类概率，采用可说明理由的拒绝与补充条件，不造分数。
- [openai/openai-agents-python · 在执行前拦截](https://github.com/openai/openai-agents-python/blob/9df823344a055f074ff9758cf97e3887b0f0c586/src/agents/guardrail.py#L82-L109)　OpenAI Agents SDK 支持输入校验与执行的先后选择。会消耗调用或动用工具的动作必须等输入检查完成。
- [lark-parser/lark · 完整输入](https://github.com/lark-parser/lark/blob/68c8727e1ed13d07c267cd08b780c256b3fee63f/lark/parsers/lalr_parser_state.py#L67-L109)　Lark 处理意外令牌并在输入结束时核实终态。这里的语法规模小，使用有边界的本机解析器。
- [python-jsonschema/jsonschema · 额外字段](https://github.com/python-jsonschema/jsonschema/blob/cb35553e8e5b702b1043a90aa049e65a4573d737/jsonschema/_keywords.py#L39-L62)　jsonschema 分离额外属性和必需属性。允许的字段、已消费的条件和剩余内容分别核对。
- [pandas-dev/pandas · 趋势与相等](https://github.com/pandas-dev/pandas/blob/f6b3856d5baf960c829c804278301d07d730e34d/pandas/_libs/algos.pyx#L1024-L1093)　pandas 比较相邻值，单调和唯一分开维护。经验比例用原始分数比较，首末点与逐点结论分别验证。
- [pydantic/pydantic-ai · 把验证失败返回原步骤](https://github.com/pydantic/pydantic-ai/blob/4d81a9c27e31ff48037cf78c0077e225a358781b/pydantic_ai_slim/pydantic_ai/_output.py#L580-L598)　Pydantic AI 把模型主动请求重做转成有原因的反馈。这里由程序给出哪项证据不符，保留预算、重试上限与原稿。
- [yetone/alma · 末步工具选择](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turns/subagent.go#L648-L666)　Alma 在末步可关闭工具。这里保留独立复核的调用余量，不能用总结替代工具回执。
- [snakemake/snakemake · 重做受影响的分支](https://github.com/snakemake/snakemake/blob/4bea323113c0037a06e6d1a4d887e023c51c1bc3/src/snakemake/dag.py#L1364-L1451)　Snakemake 从输入变化判断重跑范围。这里还要让对应的旧批准失效。
- [python/cpython · 有依赖的工作](https://github.com/python/cpython/blob/2d90d063eafd9e71c3af5b4dc2ed53b5297db263/Lib/graphlib.py#L41-L111)　CPython graphlib 校验依赖图。Nivri 继续用 TopologicalSorter，另检查工作是否确实服务于本次成果。
- [langchain-ai/langgraph · 按需要分发任务](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L811-L851)　LangGraph 的 Send 可以按运行时输入生成工作。这里保留固定的工具边界，任务数量和依赖由当前目标决定。
- [python/cpython · 精确比较](https://github.com/python/cpython/blob/2d90d063eafd9e71c3af5b4dc2ed53b5297db263/Lib/fractions.py#L956-L987)　CPython Fraction 用分子分母处理有理数比较。只有展示时才把测量结果四舍五入。
- [yetone/alma · 记忆整理](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/memories/sleep.go#L518-L563)　Alma 将精确去重、过期和相似性处理分开。这里不借用跨用户默认配置，不把内容相似当作允许共享。
- [langchain-ai/langmem · 记忆与命名空间](https://github.com/langchain-ai/langmem/blob/fe6d15e70d8bb0747683be4ac251f7841d8fafad/src/langmem/knowledge/extraction.py#L832-L866)　LangMem 把存储管理和方法抽取分开。这里的项目边界和可传递字段要显式限制。
- [stanfordnlp/dspy · 候选方法](https://github.com/stanfordnlp/dspy/blob/79269142cddf9759a44318f68a89c0717daddf3e/dspy/teleprompt/bootstrap.py#L192-L217)　DSPy 根据评价结果筛选模型轨迹。这里原始失败和实际修复者也要留档。
- [stanfordnlp/dspy · 独立验证集](https://github.com/stanfordnlp/dspy/blob/79269142cddf9759a44318f68a89c0717daddf3e/dspy/teleprompt/random_search.py#L57-L63)　DSPy 随机搜索允许未指定验证集时回用训练集。Nivri 的升级判断要拒绝这种重合，缺少独立数据就保持候选。
