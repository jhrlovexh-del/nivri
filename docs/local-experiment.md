# 用一个目标交付本机实验

0.117 增加[跨实验反例](counterexample-learning.md)。同项目、同绑定出现过可验证的方向错误时，换新种子的下一次任务会尝试由另一成员独立作答，程序在后台比较两种判决，再根据实际测量决定是否提前切换到旧方法。可在原实验中停用。勾选“本次独立运行”可以跳过历史。相同权重的不同成员不算独立模型。仅程序修复、没有成员首次成功时，成员不会获得这项成绩。

0.116 会检查整句目标。限定条件不能识别时将停止，不会自动换成高斯白噪声。实验作者根据首末行提出下降、持平或上升，程序独立核对分数与每一段的实际趋势并生成说明。旧版结果只保留原样重建。见[设计与反例](goal-contract.md)。

在个人开发工作区的「自主协作」选择「BPSK 仿真实验」，写下“完成 BPSK 在加性高斯白噪声中的误码率仿真，交付可复跑代码、逐点计数、曲线和结论”。点击「运行本机实验」。无需手填分工、转交回复或指定返工步骤。只读、核心练习和订阅模式不执行此实验。

支持等概 BPSK、实高斯白噪声、单位能量、相干硬判决。默认 −2、0、2、4 dB，每点 512 比特，种子 115。例如可写“完成 BPSK 误码率仿真，-3,0,3 dB，每点 600 比特，种子 52”。取 2 至 8 个升序整数点，范围 −10 至 12 dB，每点至少 64 比特，合计最多 2560 比特。参数由限定语法提取，不能保证识别所有自然语言约束。其他信道、任意代码工程和文献调研不在本入口的交付范围。

## 准备与打开

需要两份不同的本机模型、可用的本机推理服务和现有 [workshop](../nivri/workshop.py) 指定的 Docker Desktop Linux 引擎与已缓存的镜像。首次请按 [README](../README.md) 构建。不会下载镜像、使用订阅或在宿主机解释模型代码。若容器不可用，保留失败原因并停止。

~~~powershell
.venv\Scripts\python.exe -I -B -X utf8 scripts\team_lab.py --experiment --server "$server" --writer "$writer" --reviewer "$reviewer"
~~~

三个变量是可信 llama-server 和两份本机 GGUF 文件路径。命令使用独立的 local/experiment-team。加 --run 从标准输入读取一行目标并在成功时保存 ZIP。再次不加 --run 启动，在同一工作区查看。保留权重与端口组合，已有绑定不被覆盖。停止用 Ctrl+C。测试浏览器交互使用 `python -X utf8 scripts/e2e_experiment.py`，它用脚本回复和真实的本机隔离容器。

## 怎样判断结果

1. 项目主责拆分算法、对照和写作任务，选择先统计还是独立计算理论。服务端以登记的产物类型编译六个有前置关系的节点。保留非实施成员复核。符合条件时参考同项目、同版本、同一绑定最近一次有效交付的分工。不会因此晋级、跨项目分享记忆或沿用旧授权。
2. 两个标定符号决定判决阈值。执行模型从四种 Python 比较表达式中选择。程序固定函数包装、隔离运行，验证每个判决和额外边界样本。出现反例后把已失败的选项从下次生成范围中排除。上游退回只使相应下游失效。连续两次判决失败时改由程序在两个标定符号和等距规则上搜索唯一的比较器，不使用测试样本拟合。该次修复不计入模型能力。
3. 每点以异或统计错误，用独立的最近符号规则复核。理论采用 [BPSK 误码率公式](https://faculty.uccs.edu/mwickert/wp-content/uploads/sites/58/2024/10/N5625_5.pdf#page=55)。按独立比特的二项误差模型，用 Hoeffding 界并合并各点误报上界，阈值为 sqrt(log(2m/0.01)/(2n))，其中 m 为点数、n 为每点比特数。这是检测明显异常的宽松边界。小样本不能证明低误码率性能。
4. 审校模型看当版代码和报告，独立判断首末点计数变化、零点结果和是否交付。若观察不符则把核数与核码拆开，第二个容器提供新观测供审校读取。任一项错误、证据不足、有效否决或预算耗尽不得交付。计数和边界之外的文字理解仍需本人判断。最多两轮返工，模型调用与原文稿共用相同上限。未知在途请求禁止重发。进程异常中断后，可从最近任务的“核对回执并接续本机实验”显式恢复，使用相同项目、绑定和总调用上限。
5. 文件包包含 simulate.py、raw.csv、counts.csv、curve.svg、report.md。下载后在空目录单独复跑 simulate.py，比较逐位判决、各点计数和数值误差。不同平台浮点库可能给出末位差异。UI 只把完整可重建且对应批准的版本标为已交付。未代替本人签收。

## 使用了哪些开源实现

- 直接调用 [CPython graphlib](https://github.com/python/cpython/blob/571fa87af0afe84df9719bc8ef54fa5a3a7dcd8c/Lib/graphlib.py#L86-L123) 进行拓扑排序。先拒绝缺失前置，避免库隐式添加节点。图变化、参与者选择和失效传播由 [project_policy](../nivri/project_policy.py) 实现。
- [Snakemake 依赖传播](https://github.com/snakemake/snakemake/blob/4bea323113c0037a06e6d1a4d887e023c51c1bc3/src/snakemake/dag.py#L1620-L1636)、[LangGraph 断点恢复测试](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/tests/test_pregel.py#L1016-L1026) 给出受影响分支和成功回件复用的参考。这里使用 Nivri 的 SQLite 事件表和 [Session 重放](../nivri/lab_flow.py)。重放要求父回执、请求内容、身份及文件摘要匹配。
- [Alma 子任务末步](https://github.com/yetone/alma/blob/83163e0847819b30cecfd1d0369db0cfaf7289e1/server-go/internal/turns/subagent.go#L649-L662) 会在收尾时限制继续选工具。[Nivri](../nivri/missions.py) 在开工时即预留后续必要调用。[OpenHands 重复检测](https://github.com/OpenHands/software-agent-sdk/blob/a0ff958f9174a54133fcf6d9684913f7809cb5cf/openhands-sdk/openhands/sdk/conversation/stuck_detector.py#L134-L164) 和 [Magentic 重规划](https://github.com/microsoft/agent-framework/blob/7e23e3f1c7e8ef2f19169da71cc72cba02974731/python/packages/orchestrations/agent_framework_orchestrations/_magentic.py#L1152-L1161) 启发了失败分类及更换求解方法。
- 这些项目均按固定提交阅读。除 Python 标准库外，这里独立实现所需机制，没有嵌入它们的运行时。通用方法的晋级、跨项目迁移和长期效果另行验收。
