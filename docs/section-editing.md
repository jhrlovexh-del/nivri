# 逐栏交付与定向返工

## 明确截断后的有限修补

本机版本 [b13361 解析结构化请求](https://github.com/ggml-org/llama.cpp/blob/96ffc6887ffc1661383339799b5ec9133230cc09/tools/server/server-common.cpp#L1549-L1572)，[按字段长度构造重复规则](https://github.com/ggml-org/llama.cpp/blob/96ffc6887ffc1661383339799b5ec9133230cc09/common/json-schema-to-grammar.cpp#L1017-L1027)。字符数和生成词元不等价，字段限制只留出空间，不能保证完整表达。成员的最大输出和任务预算仍然有效。不能静默删去明确的字数或问题数量要求。

只有新建的本机栏目任务在模型一致、收到正式长度终止信号后，记录消耗并限定修补。没有收到结束信号时不能自动重发。旧协议保持原样。原文不能通过截断回执补入，下一次请求未使用残文。复核回件截断也不能得出通过意见。

## 先验判断和参考源码

上次本机任务有两份回件。后一次自由改写丢失了一个指定栏目，复核先引用不存在的行，再复制整稿。程序本来可以及早发现缺项。为避免把问题归因于一次随机生成或改提示碰运气，这版改动限定在有明确栏目的本机自动文稿。

- [llama.cpp 对结构化请求的处理](https://github.com/ggml-org/llama.cpp/blob/a08d6ab729313aececdd998b2c803edce9600b87/tools/server/server-common.cpp#L1579-L1596)以及[必填字段的语法构造](https://github.com/ggml-org/llama.cpp/blob/a08d6ab729313aececdd998b2c803edce9600b87/common/json-schema-to-grammar.cpp#L731-L781)允许把无须预测的结构交给程序。实际本机引擎以现有固定版本为准。服务器声称支持格式，仍要在接收处重验。
- [Pydantic AI 的输出错误分流](https://github.com/pydantic/pydantic-ai/blob/4d81a9c27e31ff48037cf78c0077e225a358781b/pydantic_ai_slim/pydantic_ai/_output.py#L223-L299)和[DSPy 的有限次反馈](https://github.com/stanfordnlp/dspy/blob/79269142cddf9759a44318f68a89c0717daddf3e/dspy/predict/refine.py#L100-L171)启发了按处置类别返回具体原因、限制返工调用的设计。Nivri 自行实现校验和返工，不能选出一份有缺项的相对高分稿代替合格稿。
- [Alma 在途任务标识与控制](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/turns/subagent_control.go#L103-L162)和[LangGraph 分支传参](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L811-L844)仍对应本机按任务传递材料、保存回件和只作必要重跑。没有复制或执行第三方仓库代码。

## 约束和反例

1. 只有用户明确列出栏目时锁定标题和顺序。每组只提交自己各栏的正文，程序检查缺项、占位、越栏、重复、已声明的句数或问题数和主持稿现场用语。程序只作排版和核对，合稿逐字保留通过检查的正文。没有清单时继续使用自主规划。旧版回件仍按原协议验证。
2. 校验失败时保留原件，交给出错的组修补，并更新明确引用它的后续组。独立组不重写。两轮返工上限，给最终复核留出调用。第二次出现相同故障而文字不变时停止。断点只接续没有发出的请求。
3. 复核使用不同的模型，不给分工、作者、之前的意见和判定。要求对每栏引用具体内容并解释作用或缺陷。空泛判断、整句复制、引用另一栏、理由和通过相矛盾、未知结论均不得交付。栏目名确定位置，评语出自复核人；原文覆盖与实际语义质量分开看。
4. 在本机使用模拟接口检验各条否决和恢复路径，离线重放旧失败和已交付文稿，禁止把原件再次送往模型。随后仅用一个全新非私密的合成主持稿目标，通过浏览器给一次目标，最多 7 次本机调用。核对每个栏目是否有可直接说的话、听众可以执行的具体动作、是否契合主题，以及每个复核意见能否在成稿定位。如实报告误放或未交付。不依据这一份样例宣布通用效果。
