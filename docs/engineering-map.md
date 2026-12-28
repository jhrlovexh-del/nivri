# 从成员创建到交付复查

0.111 的原句提取、漏项复核、待验收入口和与 Alma 等项目的源码对照，见[本轮复核](product-review.md)。下表记录较早阶段的基线及长期缺口。

本地开发基线 a064c9f 及后续公开巡查接入。原有 [25 项及否决条件](acceptance.md) 和 [增强要求](goal-review.md) 继续有效。每行前两列描述实现。后面列出局部可借鉴的设计、尚需自研的部分及验收方法。没有单一上游能替代身份连续性、独立复核或实际成效的整体验收。

## 逐项实现与缺口

|目标|已有行为与代码|上游线索|自研缺口与状态设计|下次工作|验收观察|
|---|---|---|---|---|---|
|A1 理解你|确认后改个人事实，练习可改变本机提示。[growth](../nivri/growth.py) · [owner](../nivri/owner.py)|[Hermes](#hermes) · [LangGraph](#langgraph)|意图与有效期分离，按原话生成待确认差异，撤回按版本失效|下次排期只读有效决定|假设句造成的错误写入数、撤回后误用数|
|A2 从错误中学习|重放已知错误，同字段复用检查。[工具历史](../nivri/forge_history.py)在升级前回放旧补丁，单独测量移除每条规则的影响。[regression](../nivri/regression.py) · [bench](../nivri/bench.py)|[Inspect](#inspect) · [Hermes](#hermes)|失败原件关联原因假设、辨别试验和修复版本|派工前查同范围错误，失败停用|陌生同类任务返工率及新增错项|
|A3 更新专业知识|公开发行双索引按授权前台巡查，可随时撤销。[frontier](../nivri/frontier.py) · [upstream](../nivri/upstream.py)|[Huginn](#huginn) · [GPTResearcher](#gptresearcher)|结论与一手来源建反向依赖，变更只冻结受影响项|下次引用前核对勘误|已撤回结论漏拦率与误冻结率|
|A4 把方法沉淀成技能|从数值表推导可下载程序，范围有限。[study_formula](../nivri/study_formula.py) · [tool_library](../nivri/tool_library.py)|[Hermes](#hermes) · [OpenHands](#openhands)|工具产物绑定源码、测试、依赖、能力清单与旧版|隔离重放后按输入契约调用|隐藏样本正确率、回退后复现|
|A5 成员相互学习|本地同项目可跨成员复用专项检查。[bench](../nivri/bench.py) · [handoff](../nivri/handoff.py)|[OpenHands](#openhands) · [Hermes](#hermes)|接收者单独试用，记录采用、执行、评审三类事件|新成员按契约核对，不继承原成绩|区分检索与执行，比较接收者新任务返工|
|A6 发现自身不足|[回件漏项与自查停用](../nivri/incident.py)、[公式隔离核验](../nivri/study_oracle.py)已接入，通用归因待核。[opportunities](../nivri/opportunities.py) · [cooperation](../nivri/cooperation.py)|[Inspect](#inspect) · [GEPA](#gepa)|记录未预警事例，对照成功样本反驳原因|只选择能区分剩余解释的最小试验|漏报率、错误归因和无效重试成本|
|A7 重新审视职责|可见负荷与缺位，职责修订保留历史。[team](../nivri/team.py) · [cooperation](../nivri/cooperation.py)|[Symphony](#symphony)|按角色关联交付、退回、等待，冻结调整前分工|按月提出分工差异供本人决定|相同任务族的重复劳动与等待变化|
|B1 识别自己的未知与假设|保存未知条件，数值假设有反例。[workflow](../nivri/workflow.py) · [project_study](../nivri/project_study.py)|[GPTResearcher](#gptresearcher)|断言关联必要前提、可证伪条件与未覆盖范围|优先找能改变结论的缺失证据|盲测隐藏前提发现率|
|B2 六层记忆和遗忘|六层记忆，冲突和过期可停用。[learning](../nivri/learning.py) · [team](../nivri/team.py)|[Hermes](#hermes)|每次引用记录来源、权限版本、失效期和用途|读取前重新核验，写回时防旧上下文复活|跨期过期引用、越界读取|
|B3 主动探索|双索引一致才可留提醒，探索有方向。[frontier](../nivri/frontier.py) · [allocation](../nivri/allocation.py)|[Huginn](#huginn) · [Mastodon](#mastodon)|订阅按平台、只读范围、游标和撤销代数分区|新线索先匹配项目依赖和行动价值|人工盲评有效提醒、漏报与重复项|
|B4 独立思考方式|空白成员、模板可选，支持多种导入。[roles](../nivri/roles.py) · [profiles](../nivri/profiles.py)|[Orca](#orca)|把可迁移身份与工作范围、表达风格分开版本化|新任务按成员职责和冲突条件选人|不选模板、超六人、同模板不同策略实作|
|B5 独立判断和交叉质疑|先封存后揭示，复核排除实施人。[workflow](../nivri/workflow.py) · [cooperation](../nivri/cooperation.py)|[LangGraph](#langgraph) · [OpenHands](#openhands)|记录共用来源、模型及揭示前可见资料|识别依赖后再挑独立反证人|同源一致意见不得增加事实置信|
|B6 技能 S0–S4|历史环境与当次绑定授权分离，换绑仍核验账号、模型、版本和工具。未授予实证 S4。[bench](../nivri/bench.py) · [learning](../nivri/learning.py)|[GEPA](#gepa) · [Inspect](#inspect)|本机程序的跨包修复不计入成员成绩。同成员、方法和执行环境需两条独立项目血缘与可恢复旧版|每次使用前检查反例、撤销和过期|同源改名、复用回执、失败后仍升阶均否决|
|B7 资源 T0–T4|五档策略和预算上限。[roles](../nivri/roles.py) · [team](../nivri/team.py)|[PydanticAI](#pydanticai) · [Inspect](#inspect)|预留成本与实际计量分账，未知额度停止|先算最小足够档，再确定可行人数|超支率和可降档却升级的比例|
|B8 机会成本|可登记替代、时机与放弃成本。[workflow](../nivri/workflow.py) · [coordinator](../nivri/coordinator.py)|[Inspect](#inspect)|记录被挤占任务、预测区间与真实耗时|下次同类排期按预测偏差校准|预测误差、失败后剩余价值|
|B9 本人能力 L0–L5|按本人自述和延迟变式改变引导。[growth](../nivri/growth.py) · [learning](../nivri/learning.py)|[FSRS](#fsrs) · [Inspect](#inspect)|分主题估计独立成功和依赖，缺样本保留未知|按间隔和帮助程度选下一题|无提示陌生题成功率，排除跟做|
|B10 保护你的独立能力|点选练习后只传策略，允许直接交付。[engine](../nivri/engine.py) · [growth](../nivri/growth.py)|[LangGraph](#langgraph) · [FSRS](#fsrs)|逐步提示与代做分别记账，独立测验隔离模型答案|先独立尝试，再按本人请求增加帮助|独立解题和指出助手错误的比例|
|B11 成员能力考试|封存变式，换绑及连接修订隔离成绩。[exams](../nivri/exams.py) · [profiles](../nivri/profiles.py)|[Inspect](#inspect)|题族、版本、工具环境与盲评分离，开放任务需真实产物|只用当前执行配置实测结果选人|遗漏、事实错误、失败分母与时间|
|B12 团队内部研发|[forge](../nivri/forge.py) 对指定公开 Python 包搜索字符编辑、编写工具并在后续项目先运行旧版。[动态检查](../nivri/forge_probe.py) 对封存的单文件另查运行时错误。通用研发未证实。[release_cycle](../nivri/release_cycle.py) · [autonomous](../nivri/autonomous.py)|[Symphony](#symphony) · [OpenHands](#openhands)|任务图固定目标，候选补丁、原始失败及隔离复核各绑定内容摘要|新问题先复现，再由成员自主提出改法|未预设修法的新项目能否通过原版失败和完整复核|
|C1 长期身份和自由选模型|成员编号、项目绑定、连接修订分离，应用以手动转交为限。[profiles](../nivri/profiles.py) · [model_center](../nivri/model_center.py) · [engine](../nivri/engine.py)|[Orca](#orca) · [PydanticAI](#pydanticai)|发行方、账号指纹、模型版本和额度快照逐次核对|重启后沿用历史，变更触发重考，迟到回复失效|断连、换号、临时切换均不能越权或丢历史|
|C2 五娃的两年路线|记录成果用途与规划复核。[growth](../nivri/growth.py) · [workflow](../nivri/workflow.py)|[LangGraph](#langgraph)|个人规划主责映射到稳定成员编号，学期目标和机会成本关联|用已确认路线筛选下一项目|本人确认的课程、竞赛、科研实际复用|
|C3 工作流从发现到交付|决定生成唯一待办，验收结果回到原会。[meeting_task](../nivri/meeting_task.py) · [handoff](../nivri/handoff.py)|[Symphony](#symphony) · [LangGraph](#langgraph)|任务、评审和返修依赖同一交付版本，保留待确认项|当前最早未完成步骤决定动作|项目改变后旧审批不能交付|
|C4 持续运行和少打扰|到期提示、有限轮询与去重。[team](../nivri/team.py) · [release_cycle](../nivri/release_cycle.py)|[Huginn](#huginn) · [Symphony](#symphony)|来源游标、恢复租约、退避和通知去重原子提交|重启优先核对未知结果，避免重复发送|断电、跨日、重放后的漏项与打扰|
|C5 可迁移、复现、回退|导出、恢复、绑定失效和回退。[store](../nivri/store.py) · [profiles](../nivri/profiles.py)|[LangGraph](#langgraph)|迁移清单包含依赖版本与不可携带授权|恢复先验证摘要，再重新授权|旧版回退后原数据一致，迁移后零旧授权|
|C6 按实际结果评价|已有部分配对成本和复核记录。[paired_research](../nivri/paired_research.py) · [cooperation](../nivri/cooperation.py)|[Inspect](#inspect) · [Scientist](#scientist)|同一需求固定开始和首次合格终点，计入人工、等待、失败|质量约束下优先选择更低成本路线|独立任务配对差异和不确定区间，不用缓存耗时替代|
|X1 反事实对照|固定旧方法与从头拟合同留出集比较。[project_study](../nivri/project_study.py) · [paired_research](../nivri/paired_research.py)|[Scientist](#scientist) · [Inspect](#inspect)|固定处理前快照与同一验收函数，缺失对照留空|以配对错项决定是否继续试验|同时统计新增错误与修复错误|
|X2 静默比较|纯本地影子计算，不调外部服务。[project_study](../nivri/project_study.py) · [release_checks](../nivri/release_checks.py)|[Scientist](#scientist)|影子路径只读冻结输入，取消、超时和失败单独计量|不写正式结论，独立通过后才晋用|零重复外发、零额外付费与结果污染|
|X3 主动质疑|[按版本对照指标、采样和决定](../nivri/scrutiny.py)，程序触发单列。[frontier](../nivri/frontier.py) · [workflow](../nivri/workflow.py)|[GPTResearcher](#gptresearcher)|异议绑定原主张、证据、提示时点和决定时点|原结论未确认前优先展示实质反例|剔除受提示、决定后提出及无证据异议|
|X4 发现团队角色缺口|阻碍分为预算、参与冲突、范围和渠道等。[cooperation](../nivri/cooperation.py) · [coordinator](../nivri/coordinator.py)|[Symphony](#symphony) · [OpenHands](#openhands)|故障排除后比较培训、改责、换模、增员的边际收益|先修复最早可证实的障碍，由本人决定人事|因权限或连接故障误建议增员的次数|
|X5 跨领域迁移|同名列换序适配和祖先去重。[project_study](../nivri/project_study.py) · [transfer](../nivri/transfer.py)|[GEPA](#gepa) · [Hermes](#hermes)|迁移契约还需量纲、因果方向和失效条件|只在新数据重放后采用，来源撤销废止下游|独立跨领域样本净改善及负迁移|
|X6 回看个人成长|分开记录首次尝试、延迟复测和再练习。[growth](../nivri/growth.py) · [engine](../nivri/engine.py)|[FSRS](#fsrs) · [Inspect](#inspect)|关联本人新作品、目标变化、提示量与独立评价|依据最近可核结果调整帮助|不同题族的间隔后独立完成和纠错率|

## 源码对照

任务书的十五个项目和两个补充项目均按指定文件核对。下列许可取自对应版本仓库的许可文件，模型权重、平台协议及传递依赖单独核对。这里只引用设计与源码位置。实际运行的外部语音组件见 [使用说明](../README.md)。

### Orca

运行器生成文件和用户维护文件生命周期不同。迁移只投影获准字段，连接重新选择。

[seededBotHomeFiles](https://github.com/stablyai/orca/blob/eb1e652d4b30ce681e1f430b54c3c9647c80e152/src/main/bots/bot-home.ts#L263) · [startBotSession](https://github.com/stablyai/orca/blob/eb1e652d4b30ce681e1f430b54c3c9647c80e152/src/main/bots/bot-chat-session.ts#L252) · [MIT](https://github.com/stablyai/orca/blob/eb1e652d4b30ce681e1f430b54c3c9647c80e152/LICENSE)

### Hermes

写入可暂存，技能变更串行化。单次扫描不能证明工具有效或提供授权。

[_gate_or_stage](https://github.com/NousResearch/hermes-agent/blob/33088b31a4ab238328e44d43a2cb2818e780f5ca/tools/memory_tool.py#L84) · [_skill_mutation_lock](https://github.com/NousResearch/hermes-agent/blob/33088b31a4ab238328e44d43a2cb2818e780f5ca/tools/skill_manager_tool.py#L113) · [MIT](https://github.com/NousResearch/hermes-agent/blob/33088b31a4ab238328e44d43a2cb2818e780f5ca/LICENSE)

### GEPA

把反思候选、接受判据和最终选择分开。训练失败可用于提案，留出集不能回流给提案者。

[propose_new_texts](https://github.com/gepa-ai/gepa/blob/a1c0d0339aaac1b547448c3b7f0aa7eab63ecc47/src/gepa/proposer/reflective_mutation/reflective_mutation.py#L105) · [should_accept](https://github.com/gepa-ai/gepa/blob/a1c0d0339aaac1b547448c3b7f0aa7eab63ecc47/src/gepa/core/engine.py#L103) · [MIT](https://github.com/gepa-ai/gepa/blob/a1c0d0339aaac1b547448c3b7f0aa7eab63ecc47/LICENSE)

### OpenHands

将委派动作与观测分离。编辑器和终端均需独立工作目录及命令范围，不能把工具调用成功当作交付。

[DelegateObservation](https://github.com/OpenHands/software-agent-sdk/blob/0e2b2cb07efba06e1b2d57c84a3824d20655c061/openhands-tools/openhands/tools/delegate/definition.py#L51) · [FileEditorExecutor](https://github.com/OpenHands/software-agent-sdk/blob/0e2b2cb07efba06e1b2d57c84a3824d20655c061/openhands-tools/openhands/tools/file_editor/impl.py#L22) · [TerminalExecutor](https://github.com/OpenHands/software-agent-sdk/blob/0e2b2cb07efba06e1b2d57c84a3824d20655c061/openhands-tools/openhands/tools/terminal/impl.py#L74) · [MIT](https://github.com/OpenHands/software-agent-sdk/blob/0e2b2cb07efba06e1b2d57c84a3824d20655c061/LICENSE)

### Symphony

先核对运行中工作及停滞，再调度新项。仅工作区存在不能证明上次工作已完成。

[reconcile_running_issues](https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/lib/symphony_elixir/orchestrator.ex#L259) · [create_for_issue](https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/lib/symphony_elixir/workspace.ex#L13) · [Apache-2.0](https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/LICENSE)

### LangGraph

中断与恢复要能定位到同一次调用，恢复前重新核对原项目和权限。

[class Interrupt](https://github.com/langchain-ai/langgraph/blob/2d0dc8c66c5b11e74e58dbe7fa01a09b28158d26/libs/langgraph/langgraph/types.py#L663) · [class Command](https://github.com/langchain-ai/langgraph/blob/2d0dc8c66c5b11e74e58dbe7fa01a09b28158d26/libs/langgraph/langgraph/types.py#L906) · [MIT](https://github.com/langchain-ai/langgraph/blob/2d0dc8c66c5b11e74e58dbe7fa01a09b28158d26/LICENSE)

### GPTResearcher

收集来源和核稿分开，修订次数有界。用完轮次时保留争议，不能自动采信。

[_get_initial_search_results](https://github.com/assafelovic/gpt-researcher/blob/972de01cdb27dd5008f165d54cf813189b2a2d2e/gpt_researcher/skills/researcher.py#L69) · [route_fact_check](https://github.com/assafelovic/gpt-researcher/blob/972de01cdb27dd5008f165d54cf813189b2a2d2e/multi_agents/agents/fact_review.py#L8) · [Apache-2.0](https://github.com/assafelovic/gpt-researcher/blob/972de01cdb27dd5008f165d54cf813189b2a2d2e/LICENSE)

### Huginn

去重关联具体条目。Nivri 还需按项目版本、原始来源和行动价值筛选。

[check_and_track](https://github.com/huginn/huginn/blob/8ae044da1c350515781e7fa0e992761bf4fdc485/app/models/agents/rss_agent.rb#L178) · [MIT](https://github.com/huginn/huginn/blob/8ae044da1c350515781e7fa0e992761bf4fdc485/LICENSE)

### Mastodon

只参考分页协议边界。授权范围和游标各自保存，未复制服务端实现。

[pagination_params](https://github.com/mastodon/mastodon/blob/6e98c3131289330628cf8bc138580be77dadb4f1/app/controllers/api/v1/accounts/statuses_controller.rb#L30) · [AGPL-3.0](https://github.com/mastodon/mastodon/blob/6e98c3131289330628cf8bc138580be77dadb4f1/LICENSE)

### Inspect

保留样本、事件与重评分关系。评审变更不得覆盖原分母或把失败算成未参试。

[_get_updated_scores](https://github.com/UKGovernmentBEIS/inspect_ai/blob/1a5908e602304d1e3c59030c286ae46666200da8/src/inspect_ai/_eval/score.py#L220) · [class EvalSample](https://github.com/UKGovernmentBEIS/inspect_ai/blob/1a5908e602304d1e3c59030c286ae46666200da8/src/inspect_ai/log/_log.py#L303) · [MIT](https://github.com/UKGovernmentBEIS/inspect_ai/blob/1a5908e602304d1e3c59030c286ae46666200da8/LICENSE)

### Scientist

候选与对照分别记录异常。影子路径不允许重复外发或写入正式记录。

[compare_errors](https://github.com/github/scientist/blob/2cd5c16210a4f4c938f48395b2860ebe0ccf56e7/lib/scientist/experiment.rb#L153) · [ignore_mismatched_observation](https://github.com/github/scientist/blob/2cd5c16210a4f4c938f48395b2860ebe0ccf56e7/lib/scientist/experiment.rb#L182) · [MIT](https://github.com/github/scientist/blob/2cd5c16210a4f4c938f48395b2860ebe0ccf56e7/LICENSE.txt)

### FSRS

以间隔和复习历史调整复测时机。记忆可提取性不能代表独立研发能力。

[get_card_retrievability](https://github.com/open-spaced-repetition/py-fsrs/blob/cb8b14e5157d14e7f8e448be2e5cbb933197ff6c/fsrs/scheduler.py#L210) · [review_card](https://github.com/open-spaced-repetition/py-fsrs/blob/cb8b14e5157d14e7f8e448be2e5cbb933197ff6c/fsrs/scheduler.py#L236) · [MIT](https://github.com/open-spaced-repetition/py-fsrs/blob/cb8b14e5157d14e7f8e448be2e5cbb933197ff6c/LICENSE)

### Qwen3ASR

每个说话轮次单独保留增量状态和末尾补齐。未加载其权重，不能据此比较识别效果。

[init_streaming_state](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_asr.py#L584) · [finish_streaming_transcribe](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_asr.py#L617) · [Apache-2.0](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/LICENSE)

### Sherpa

识别器和流分离，解码就绪后再推进。实际集成 Python 流式识别，未使用其语音合成。

[OnlineRecognizer::DecodeStreams](https://github.com/k2-fsa/sherpa-onnx/blob/4e3b1c3532f42e6e0db7926201baf5db027293d8/sherpa-onnx/csrc/online-recognizer.cc#L309) · [OfflineTts::Generate](https://github.com/k2-fsa/sherpa-onnx/blob/4e3b1c3532f42e6e0db7926201baf5db027293d8/sherpa-onnx/csrc/offline-tts.cc#L302) · [Apache-2.0](https://github.com/k2-fsa/sherpa-onnx/blob/4e3b1c3532f42e6e0db7926201baf5db027293d8/LICENSE)

### LiveKit

区分中断请求与播放停止。音频未播放部分不能进入已传达的会议决定。

[def interrupt](https://github.com/livekit/agents/blob/9592e041aad27fa61b45994435ca2a11ba69c7dd/livekit-agents/livekit/agents/voice/agent_session.py#L357) · [Apache-2.0](https://github.com/livekit/agents/blob/9592e041aad27fa61b45994435ca2a11ba69c7dd/LICENSE)

### PydanticAI

补充研究。调用前检查和结算后约束分开，无法凭本地计数推断账号剩余额度。

[_check_token_limits](https://github.com/pydantic/pydantic-ai/blob/4e57451c9aa847db3430bd213528a1d56d90ed41/pydantic_ai_slim/pydantic_ai/usage.py#L712) · [MIT](https://github.com/pydantic/pydantic-ai/blob/4e57451c9aa847db3430bd213528a1d56d90ed41/LICENSE)

### AutoGen

补充研究。取消要传播到关联工作，结果提交时仍需核对版本，防止迟到回复生效。

[def cancel](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-core/src/autogen_core/_cancellation_token.py#L14) · [link_future](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-core/src/autogen_core/_cancellation_token.py#L35) · [MIT 代码](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/LICENSE-CODE)
