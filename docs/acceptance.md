# Nivri 的 25 项验收表

适用版本 0.28。运行方法见 [README](../README.md)。程序回归在隔离的合成数据上执行，实测另列。表内最后一列是开放的验收条件，不能因程序测试通过而勾销。个人安装记录和身份回执留在本地。

| 测试简称 | 可执行文件 |
| --- | --- |
| 契约 | [test_contract.py](../tests/test_contract.py) |
| 本人确认 | [test_owner.py](../tests/test_owner.py) 和 [浏览器用例](../scripts/e2e_owner.py) |
| 更正与独立练习 | [记录生效与撤回](../tests/test_references.py) · [错题与练习](../tests/test_continuity.py) · [浏览器](../scripts/e2e_references.py) |
| 本机比较 | [规则](../tests/test_rules.py) · [浏览器](../scripts/e2e_judgment.py) |
| 判断核查 | [比较与决策隔离](../tests/test_judgment.py) |
| 拆查核验 | [分步隔离和回执](../tests/test_diagnostics.py) · [配对回归](../tests/test_diagnostic_pilot.py) · [浏览器](../scripts/e2e_diagnostics.py) · [实测](diagnostics.md) |
| 按方案核验 | [预览与记录](../tests/test_audit.py) · [配对与判分](../tests/test_audit_pilot.py) · [浏览器](../scripts/e2e_audit.py) · [实测](audit.md) |
| 补证 | [回执与时序](../tests/test_inquiry.py) · [判分与隔离](../tests/test_inquiry_pilot.py) · [试验约定](inquiry.md) |
| 证据比较 | [比较、隔离与回执](../tests/test_comparison.py) · [判分](../tests/test_conflict_pilot.py) · [浏览器](../scripts/e2e_conflict.py) · [实测](conflicts.md) |
| 复问 | [程序](../tests/test_revision.py) · [判分](../tests/test_revision_pilot.py) · [浏览器](../scripts/e2e_revision.py) · [模型试验](revision.md) |
| 学习 | [test_learning.py](../tests/test_learning.py) |
| 协作 | [test_flow.py](../tests/test_flow.py) |
| 接续 | [test_connect.py](../tests/test_connect.py) |
| 单次派工 | [领取与验收](../tests/test_handoff.py) · [宿主核对](../tests/test_orca_handoff.py) · [浏览器检查](../scripts/e2e_handoff.py) |
| 收件箱 | [test_inbox.py](../tests/test_inbox.py) |
| 本机模型 | [执行测试](../tests/test_model.py)、[通信与评分测试](../tests/test_provider.py) 和 [浏览器用例](../scripts/e2e_model.py) |
| 身份 | [test_adapter.py](../tests/test_adapter.py) |
| 网页 | [test_web.py](../tests/test_web.py) 和 [浏览器测试](../scripts/e2e.py) |

## 一、七种学习机制

| 编号与目标 | 实现位置 | 已验程序行为 | 仍需验证 |
| --- | --- | --- | --- |
| A1 理解使用者 | [owner](../nivri/owner.py) · [service.execute](../nivri/service.py) · [learning.memory](../nivri/learning.py) | 契约 test_owner_intent_and_replacement 与本人确认测试通过。举例、讨论、缺意图或导入的确认标签均不能授权写入。项目时间经预览、本人确认才生效。取消、过期、重放、跨项目与并发改写旧值受阻，纠正保留旧值。[按次选择](../nivri/references.py)使时间预算能进入计划与提问。有效上限单独显示，模型漏答时仍可核查。 | 目标、节奏、偏好与能力仍由人或宿主标注。[合成小样本](../STATUS.md)发现误判断，开放表达、未见变式和真实使用中的误写率待测。 |
| A2 从错误学习 | [regression](../nivri/regression.py) | 接续 test_replay 通过。经验要有原因、纠正与回归方法。相同题面先失败再通过，记录两个版本，答题端看不到标准答案。取题与判分都要求原经验有效，失效后只显示历史成绩。 | 开放题需独立评判。真实错误复发率待跟踪。 |
| A3 专业知识更新 | [service](../nivri/service.py) 的 explore、reuse · [learning.current](../nivri/learning.py) · [项目证据](../nivri/evidence.py) | 协作 test_knowledge_and_reuse 与学习 test_memory 通过。同一来源同版去重，旧版或过期事实不直接复用。[本机比较](../nivri/judgment.py)在缺值或口径不同时暂缓，模型意见不覆盖规则。复问覆盖连续修订、跨会话恢复、失效预览、迟到答复及无效引文。实测 1.5B 独立重答的 4 道变化题有 2 道同时给对数值、编号和原句或算式。 | 获取一手资料和判断哪些旧说法需要修正仍依赖实际成员，核心没有自动抓取器。引用编号匹配不能保证结论有依据。并列材料的可信度交由模型建议，原材料和旧回答可追溯，是否采信仍由人决定。[补证](inquiry.md)保留模型在新增材料出现前的原答。两款模型只问原题与明确追问时，各自均为 0/3 完整提出。[给定核验方案](../tests/test_audit.py)与自行核验已分开记录，实测出现读出审批为空又当成满足条件的错误。只有步骤、依据和判断相互吻合才算完整执行。0.9 指定行后 1.5B 读对 18/18 组字段，给定标准字段后合格与否只判对 14/18。浏览器中还出现复述原值正确却判断错误。0.10 [独立判断](judgment.md)中 1.5B 能比较可比值，仍会忽略不可比条件，也会在已明确给出不同的情况下坚持。 |
| A4 沉淀技能 | [skills](../skills) · [learning.skill](../nivri/learning.py) | 学习 test_skill 通过。提供六份按任务选用的指南，支持方法、流程、工具及降级。 | 内置字段检查器可本机复验。其他工具和真实 S4 仍待核对。 |
| A5 相互学习 | [team.context](../nivri/team.py) · [service](../nivri/service.py) | 学习 test_memory、协作 test_knowledge_and_reuse 通过。成员私有记录隔离，复用检查版本、目标和凭据。选用记忆时重新核查成员、项目与有效期，不能通过复问自动转发。 | 需在真实交接中抽验是否节省工作且没有过度共享。同账号不能提供强隔离。 |
| A6 发现不足 | [team.metrics](../nivri/team.py) · [learning.reflect](../nivri/learning.py) | 契约 test_role_review_and_diagnostics 通过。非日常复盘缺能力差距、拟改动或测试会被拒绝。汇总复核失败与重复反例。 | 仅精确匹配重复描述。真实漏项、工具过时与误判率要靠人工抽查。 |
| A7 重审定位 | [team.configure](../nivri/team.py) · [connect.agent](../nivri/connect.py) | 契约 test_role_review_and_diagnostics 和接续 test_agent_scope 通过。角色更新记录本人授权、原因和原版本。成员入口不能改身份。 | 每月由本人决定是否调整。角色改变后还要重新预览宿主文件，权限不自动变化。 |

## 二、十二项增强能力

| 编号与目标 | 实现位置 | 已验程序行为 | 仍需验证 |
| --- | --- | --- | --- |
| B1 元认知 | [workflow.project](../nivri/workflow.py) · [roles.POLICY](../nivri/roles.py) | 协作 test_demo_and_gates 通过。进入复核需产物、假设、未知、失败例和自检。 | 人工检查反例能否推翻判断、依据是否真实。 |
| B2 分层记忆与遗忘 | [learning](../nivri/learning.py) 的 LAYERS、current、memory | 学习 test_memory、契约 test_owner_intent_and_replacement 通过。身份、用户、项目、知识、经验、技能均有来源、日期、范围、可信度与复查条件，冲突隔离，旧项可追。已失效的引用不再作为当前预算或错题判据。 | 过期停止使用，仍保留历史。实际遗忘策略和保留期限需本人复查。 |
| B3 主动探索 | [roles.wheel](../nivri/roles.py) · [learning.balance](../nivri/learning.py) | 学习 test_explore、接续 test_exploration_feedback 通过。20 个自然日分 12 / 5 / 3 个机会。对已核实结果按投入与使用情况提出调整，重复结果只取最新。 | 时间分配为建议。中断的天数和实际完成比例会有差异，采纳量也不能替代长期价值。 |
| B4 不同思维方式 | [roles.ROLES](../nivri/roles.py) · [skills](../skills) | 学习 test_dynamic_roles 与协作 test_grade 通过。竞赛策略、开源、工程、科研、成长、外部变化各有问题、跨域入口和主责。八成员样例可用。 | 真实成员是否能独立提出用户没想到的替代选择待评。 |
| B5 独立判断与交叉质疑 | [workflow.discussion](../nivri/workflow.py) | 协作 test_meeting 通过。未提交完不能揭示，公开前仅可核对摘要，之后留质疑、异议和重启条件。决定需主持人操作。 | 承诺摘要不提供强保密。证据比较能显式控制是否提供旧答，换序重问，同一模型多次回答不能代替独立成员。严格盲评要分开运行环境，检查成员是否提前看到意见。 |
| B6 技能 S0–S4 | [learning.skill](../nivri/learning.py) | 学习 test_skill 通过。新版本从零开始，拒绝跳级与重复凭据，工具需测试和回退，两份不同真实任务回执才允许报 S4。 | 回执中的真实、通过是申报值，需要查原件。 |
| B7 资源 T0–T4 | [roles.tier](../nivri/roles.py) · [team.plan](../nivri/team.py) | 契约 test_lenses_and_budget、学习 test_dynamic_roles 通过。本地、直接、主责、复核、多视角按风险推荐，排除参与实施者，不启动模型。同口径的给定值可在本机直接核对。 | [本机执行](model.md)需本人确认，仅向选定的本机服务提交请求，有时间与输出上限。尚无自动跨提供方调度。 |
| B8 机会成本 | [workflow.project](../nivri/workflow.py) | 契约 test_lenses_and_budget 通过。必须写明收益、成本、时间、替代、挤占、时机、停止与失败后保留的成果。缺停止条件无法推进。 | 需回看实际投入和被挤掉的工作，检验估计偏差。 |
| B9 本人画像 L0–L5 | [learning.practice / profile](../nivri/learning.py) | 学习 test_practice 与接续 test_explanation_is_independent 通过。区分辅助程度、瓶颈、错误修正、方法、复习风险。独立解释不能使用提示。 | 需延迟测验与未见变式。暂未证实个人能力提升。 |
| B10 保护独立能力 | [roles.MODES](../nivri/roles.py) · [workflow](../nivri/workflow.py) | 协作 test_demo_and_gates 通过。本人练习、共同完成、自动处理分别提示。交付后另凭本项目本人无提示的 L2、L4 或 L5 练习才能记录能力沉淀。L3 跟做被拒，旧版依据不足会标明。 | 真人抽查明确要交付时是否按时交付，有无过度代做或强制教学。 |
| B11 成员考试 | [exams](../nivri/exams.py) | 协作 test_grade 覆盖六类。每次生成一对短答，参考答案在交卷前从接口隐藏。正确率、遗漏、错答、用时、费用、重复、理解分开，跨版本报告退化。 | 短答错项仅是事实错误的近似指标。后四项手填。[同题对照](../scripts/local_pilot.py)只检查短答格式和精确命中，另报固定否定基线。证据比较另查固定答案、对照题、换序与原文，观察到只给暂缓和引用正确却判断错误的反例。[接续试验](continuity.md)只测给定信息的使用。题型代码公开，需补充隔离的真实成员盲测和多次测量。 |
| B12 团队研发 | [learning.experiment](../nivri/learning.py) · [service](../nivri/service.py) 的 adoption | 学习 test_experiment 与契约 test_adoption_and_followup 通过。更快却漏项会拒绝。可以试点、采用、再测和撤回。 | 试验输入、工具安全和节省时间需实测。登记决定不会自动安装工具。 |

## 三、六项整体要求

| 编号与目标 | 实现位置 | 已验程序行为 | 仍需验证 |
| --- | --- | --- | --- |
| C1 身份重构 | [team.soul](../nivri/team.py) · [scripts/orca.py](../scripts/orca.py) | 身份 test_orca 通过。目录映射、预览指纹、保留原文、备份与回退，拦截错误指纹和过期回退。 | 宿主重新载入后的实际行为需在新会话验证。 |
| C2 两年路线 | [VISION](../VISION.md) · [长期发展指南](../skills/nivri-learning/SKILL.md) · [team.context](../nivri/team.py) | 契约 test_owner_intent_and_replacement 通过。个人目标可随上下文读取，成长视角统筹课程发展、升学、职业、实验室和资源。 | 私人路线仅在本人安装中配置。每学期核查同一成果支撑多项目标的效果。 |
| C3 接通既有工作 | [connect.sync](../nivri/connect.py) · [workflow](../nivri/workflow.py) | 接续 test_mirror、协作 test_demo_and_gates 通过。数字事件去重、显式结清、八阶段、自检、非作者复核、失败回退和旧凭据失效。[收件箱](../nivri/inbox.py) 另通过四个复核与归档反例，包括只读兼容旧记录。 | 每种宿主都要独立映射事件和负责人。原始材料、消息和整个项目库不自动复制。 |
| C4 持续运行 | [team.tick](../nivri/team.py) · [运行手册](operations.md) | 接续 test_repeat_tick_and_reviews 与契约 test_signals_do_not_multiply 通过。模拟 181 天检查四个周期，连续相同 100 次输入只留一个待办。 | 需已有定时器或启动工作台触发。未完成跨学期运行观测。 |
| C5 可迁移与回退 | [store](../nivri/store.py) · [operations](operations.md) | 学习 test_migration 和网页测试通过。篡改导出被拒绝，干净副本构建及恢复后可读取同一记录。复问试验 6 次导出后在新库校验恢复，核对历史回答、回执和修订关系。 | 仍需异机、不同操作系统和将来新版本的兼容测试。 |
| C6 按结果评价 | [exams](../nivri/exams.py) · [team.metrics](../nivri/team.py) · [STATUS](../STATUS.md) | 协作 test_grade 与契约 test_adoption_and_followup 通过。失败、退化、拒绝与不同版本分别留痕。复问区分不变对照、数值、实际引用与原句或算式，保留引用正确但结论错误的反例。冲突与补证均在生成前固定试验。补证后四个分支从同一导出恢复，48 次核对未观察到结论、依据和编号同时符合要求。另做[按方案核验](audit.md) 36 对，给定方案和自行核验均为 0/36 完整有据。放宽输出上限的 9 对单列。0.9 另区分抄录、规则、旧答还原与比较，保留无首答、格式失配和有旧值却选错的反例。0.10 [回归](../tests/test_judgment.py)隔离两值与给定关系。单列首行、全文语义、依据和截断，保留错误比较后行动一致的反例。0.11 [接续试验](continuity.md)分开记录本机规则和成员原答，未以程序纠正后的结果给成员计分。 | 尚无可支持整体提速倍数的真实配对实验。 |

## 0.28 · 原件、对照和争议

- C1、C3、A2、B5、B11。工作台与[回执测试](../tests/test_receipt_review.py)覆盖来源争议、发送和会话重复、孤立凭据、已复核后回退、原信与存档分别核对。保留[晚到取回与重发防护](../tests/test_orca_handoff.py)，外部草稿仍须本人核实平台。
- C6、B8、B12、X2。[离线比较](receipt-review.md)只用已有原件，同人同输入之外单列，缺失不消失。即使总分相同，单项退化也保留原方法。时间、成本、本人表现和评审独立性各自取证。全部历史负例和原有 25 项及单列 6 项继续适用。

## 0.27 · 从反例归纳、复查和停用

- A2、A4、A6、B6、B12、C6、X1、X2。[程序测试](../tests/test_evidence_lab.py)验证新字符对、最少必要邻位、冲突、隔离故障、反例修订、换绑与备份恢复。方法不自动启用，误报时停止。合成对照不计入技能 S4。
- A5、B5、B8、C1、C2、C3、X5。[交互](../scripts/e2e_evolution.py)覆盖提示与停用。作者不能自评，同编号换序、全角改写和以往复查样本不得计入跨域结果。平台和项目边界、非已用用途、无改进的领域均有负例。保留 25 项与单列六项，真实成员、现场迁移收益和本人掌握待证。

## 0.26 · 多版本共存

- C5、C1、C3。[迁移验证](../scripts/check_upgrade.py)逐个验证 [24 个历史起点](integration.md) 的祖先关系、原库未变和独立回退。[反例](../tests/test_integration.py)覆盖旧安装误开、不同目录、损坏输入、同目录重入、预绑定时代的成员和普通恢复。保留旧授权失效与跨项目隔离用例。
- [浏览器](../scripts/e2e.py)检查不同安装同名草稿不串用。实际更换设备、完整个人库、真实平台授权和使用者成长仍未验证。既有 25 项、六项单列增强及其负例不变。

## 0.25 · 重复凭据与跨场景复查

- C1、C3、B5、B11、C6。[渠道](../tests/test_channels.py)与[原投递](../tests/test_orca_handoff.py)验证跨阶段相同重传、撤回后禁止查询、状态与网址误入、合法前缀、恢复与轮询竞争。对话末行、单份手填记录与自动来源匹配仍分别处理。
- A5、B8、C2、X5。[成本](../tests/test_team_review.py)、[用途](../tests/test_learning_evidence.py)、[浏览器](../scripts/e2e_evolution.py)覆盖同一观察不得重复计时、同一产物可有多个不同依据、旧记录争议保留而不累计，以及不同大小写和未采用说明的正常对照。
- A2、A4、A6、B6、B12、X1、X2。[离线试验](../tests/test_locator_trial.py)从已知失误选取有限变换，保留其他领域样本，反向重复、预算不足、方案更换、误合并与退化均有负例。未验证真实成员收益或本人掌握。其余验收条件及原负例继续有效。

## 0.24 · P4 回验 · 从工程缺陷选择检查步骤

A2、A4、A6、B6、B12、C6、X1、X2。[工程对照](recovery-trial.md)从原反例自动选择补充检查，在未参与选择的变式上复查。保留完整判据，重试不可省略。[反例](../tests/test_recovery_trial.py)包括工具变化、重复观察、保留变式退化和运行故障。程序只提出建议，S4、实际收益及独立迁移仍未验证。原 25 项和单列六项继续沿用[逐项复核](review-0.22.md)和后续增量。

## 0.23 · P1 回验 · 已有助手的人工交接

C1、C3、C6、B5。[手动接入](profiles.md)和[渠道测试](../tests/test_channels.py)区分本机确认、应用打开请求、受理、运行、回信和复核。本人勾选不能成为自动身份验证。验证绑定、单次请求、空白与越界目标、错误来源、凭据重放、缺步、角色自签、撤权、恢复与超时。旧版[逐项复核](review-0.22.md)的 25 项和六项增强继续保留。实际收发、成果质量、跨成员贡献与长期收益待验。

## 0.22 · P7 模板迁移与恢复重试

C1、C5。[迁移检查](../tests/test_portable.py)要求六种模板均能重新导入，带入的技能限内置引用，越权字段和重复输出受阻。校验失败即使被捕获也不能留下成员，重试后能重开核对。[浏览器](../scripts/e2e_profiles.py)复核下载内容。逐条证据、反例和未验范围见[原始 25 项与单列增强](review-0.22.md)。不据此推断真实协作或学习有效。

## 0.21 · P6 成长回看与成果用途

[记录](../tests/test_learning_evidence.py)、[工作台](../scripts/e2e.py)和[模拟八天](../scripts/e2e_evolution.py)覆盖 B9、B10、C2、X6。保留普通练习，禁止同题、重复凭据、跨成员、错级、提前或带提示的复测关联。课程、科研、工程与开源、竞赛各自记录已用、可能或不适合及依据。四种用途和项目交付都不直接改变独立能力。真实未见题、跨学期使用与本人变化仍需独立举证。

## 0.20 · P5 独立分工与跨成员复用

[程序](../tests/test_team_review.py)、[圆桌](../scripts/e2e.py)和[试用](../scripts/e2e_evolution.py)覆盖 A5、A7、B3、B4、B5、B7、B8、X3、X4、X5。贡献者、不可复核的执行方式、超预算人数不推荐。旧预设只作手工候选。反证提示沿用原始意见，依据文本相近只提示同源风险。不同成员复用需要可比的原任务、第三方签回和本人验收。未做自动招聘、跨项目授权或新增真实投递。仍需独立实测专业贡献、重复缺口的长期成本、未知任务适用性与探索收益。

## 0.19 · P4 技能申报与本机试验

[本机试验](skill-check.md)、[程序](../tests/test_bench.py)与[浏览器](../scripts/e2e_evolution.py)覆盖 A4、B6、B12、X1、X2。只改标点或未验收不能独自触发建议。手工记录只作申报。内置字段检查器能将单一失败转为可重放对照，保留原样本和退化，不能运行输入中的命令。保留变式与训练规则同源，无法证明未知任务迁移。仍缺可信的多份现场原件、专业异题盲测和独立采纳证据。

## 0.18 · P3 失败分母与保留题

[失败尝试](../tests/test_attempts.py)、[出题和巡检](../tests/test_custody.py)、[提示复用](../scripts/e2e_evolution.py)和[工作台](../scripts/e2e.py)复核 A2、A6、B1、B11、B12、C3、C4、C6。失败按派工编号去重，复核执行故障、未知、方法未通过与本人验收分别记录。全角、空白、大小写或标点变化不会被当成独立新题。常规题与保留题分开计数，故障保留用时和费用，不虚构正确率。模拟时钟与实际触发分开。仍缺真实专业保留集、题族独立性、长期巡检漏报率和端到端成本。

## 0.17 · P2 项目结论与证据撤回

[项目结论](../tests/test_project_knowledge.py)与[浏览器](../scripts/e2e_knowledge.py)覆盖 A1、A3、B2、B5、B11。需要显式确认，拒绝错项目、错类型、错误版本、空引用、撤回后二次使用和丢弃原作用域。依赖中任一份被更正或撤回，会暂停关联结论。本人可见项目、原文、来源版本、需复查的成员与结论编号。未绑定的旧知识维持原范围。A3 的外部来源监测、替代方案和迁移成本，B2 的授权删除及备份边界仍需验证。真实 Bot 和本人均无新增样本。

## 0.16 · P1 执行范围与换绑

C1、B2、B5、B7、C3、C5。见[两个工作台与权限测试](../tests/test_binding_scope.py)、[命令行与浏览器](../scripts/e2e_profiles.py)。旧预设首次选择执行方式后只保留派工命令。本人工作台仍能查记录，按项目和当前绑定筛选本次可选资料。换绑时核对未完成任务编号和状态。并发改绑只接受一份确认。先撤回不能再领，先领取可拒收晚到的答复。已读内容无法收回。单机事务测试不能证明真实宿主、跨机并发或身份认证。

## 0.15 · P1 增量验收

| 目标 | 正反测试与实现 | 仍缺证据 |
| --- | --- | --- |
| A1、B10 | [每日计划和复测](../tests/test_p1_boundaries.py)核对[原文](../nivri/budget_review.py)中的钟头、跨日与超支拦截。[复测](../nivri/drills.py)按作答日程出独立新题，不能使用已过期预算或提升等级。 | 未见口语、真人隔周作答及长期独立迁移。 |
| C1、B5、B7、B11、C5 | [档案及绑定](../nivri/profiles.py)接入本人预览。用[合成契约](../tests/test_profiles.py)验证撤销、编号不重用、拒绝越权模板、模型和项目版本变化、复核人、错误接收人、旧题与恢复失效。 | 本机协作接口不提供账户隔离。未实测真实成员、模型换版能力或跨机恢复。 |

[浏览器与本机命令](../scripts/e2e_profiles.py)分别核对导入、撤销、可领取的原文与独立复核。此版本仅更新上表涉及的项目，原 25 项的其他条件及既有负例继续有效。程序、真实成员和本人证据分别见[续建记录](../STATUS.md)。

### 单列增强的验收边界

以下增强均未在本版验收，不增加原 25 项分母。

| 增强 | 对应阶段和目标 | 将来必须排除的误判 |
| --- | --- | --- |
| X1 反事实对照 | P4 · A2、B8、B12 | 固定当时可用的信息和成本。离线重试不能写成真实历史。 |
| X2 静默比较 | P4 · B6、B11、B12、C6 | 同输入与评分，不二次投递。质量下降可退回旧版。 |
| X3 主动质疑 | P5 · B1、B5、B8 | 保留能改变结论的反例与本人取舍，不能只统计反对次数。 |
| X4 角色缺口 | P5 · A6、A7、C1 | 与调整职责、补技能对照，仅可提出建议，不自动增员或扩权。 |
| X5 跨域迁移 | P5 · A4、A5、B4、B11 | 用独立新任务比较，保留一个不适用的反例。 |
| X6 回看成长 | P6 · A1、B9、B10、C2、C6 | 由有日期的独立表现支撑，缺证时保持未知。 |

## 0.14 交叉验证

| 对应目标 | 可重复核对 | 仍需现场证据 |
| --- | --- | --- |
| A1、B1、B2 | [口语、分数和技术单位](../tests/test_budget_language.py)核对日期、剩余时间、上限修改和无需预算的普通任务。含糊的跨日表达不直接通过。 | 未见口语、真实误判率与更长的计划。 |
| A2、A4、A5、A6、B5、B6、B12 | [同题对照](../tests/test_pairs.py)只取一次已完成的无提示执行作为对照。同项目成员、任务原文、资料和格式要相同。试用后出现另一种明确失败也会暂停，恢复要本人确认。 | 不自动采纳方法或授予技能等级。尚需独立变式、复核条件一致的试验和复发率。 |
| B7、C3、C4、C5 | [交付与只读取回](../tests/test_delivery.py)保留历史提示摘要。会话未完成、回信无效、重复取回都不能触发重发。[浏览器](../scripts/e2e_evolution.py)检查修改字段、预览、等待、失败解释、暂停与取消。 | 需跨机、长时间和更多宿主验证。 |
| B11、C6 | [语法与类型](../nivri/output.py)检查原回信，不补引号。六对公开源码行为核对见[续建记录](../STATUS.md)。格式合格仍需独立核实内容。 | 暂无整体提速、成员学习或个人进步证据。其余目标及原有负例继续按上表验收。 |

## 0.13 交叉验证

| 对应目标 | 实现和重复检查 | 仍需现场证据 |
| --- | --- | --- |
| A1、B1、B2、B5 | [原文核对](../nivri/budget_review.py)与[语义测试](../tests/test_budget_review.py)、[复核回执](../tests/test_review_budget.py)覆盖上限、用时、否决、例子、跨日、补充复核和旧验收。 | 自然表达的覆盖率与误判率仍待测。 |
| A2、A4、A5、A6、B6、B12 | [复核经验](../nivri/evolution.py)及[试用测试](../tests/test_evolution.py)按项目与原因合并，暂停或撤回后停止新试用。原题修复、其他题面验收和复发分别展示。 | 通用提示仅是候选方法。尚需同难度对照与真实回退记录。 |
| B9、B10 | [变式](../nivri/drills.py)及[答题与到期测试](../tests/test_lesson_drills.py)覆盖首次作答、辅助标记、再测与原依据失效。 | 没有本人跨周的无辅助测验。 |
| B7、C3、C4、C5 | [草稿](../nivri/dispatch.py)、[原任务恢复](../scripts/orca_handoff.py)和[只读取回测试](../tests/test_orca_handoff.py)核对任务内容、目标、会话、期限及重复回执。[桌面手机流程](../scripts/e2e_evolution.py)贯穿派工、失败、试用、练习与验收。 | 需要连续运行观察静默、延迟和未送达。 |
| B11、C6 | [输出检查](../nivri/output.py)和[格式负例](../tests/test_output_contract.py)覆盖未加引号、重复键、多行和非法数字。 | JSON 语法与事实正确性分开评价。其余目标按上表继续验证。 |

## 0.12 派工补充验证

- A1、B2。对指定成员预览一次实际正文。本人未选记录时不夹带预算，更正、过期、撤回、改版、换成员后不能再领取或接收失效答复。[实测](../STATUS.md)四个新会话使用新预算，另两个未获预算并保留未知。仅检验给定材料的使用。真实自然表达的误写率和长期变化仍待测。
- A5、B5、C3。[本机派工](../nivri/handoff.py)将领取、执行回报和非作者复核分开。复核默认仅附任务和答复。另选[时间依据](../tests/test_review_budget.py)后，按复核人的标注分别核对声称的上限和计划用时，缺依据时暂缓。复制旧回执、签署自己的结果、绕过本人验收均不能产生新验收。测试包含并发领取与失联。真实跨成员专业复核、费用和返工仍未验证。
- B7、C4、C5。可选[单次转交](handoff.md)核对指定 Bot 与新会话，已领取的任务不自动重投。恢复导出不会重新开放未完成派工。长期运行、跨机恢复和自动调度未获验证。

## 本机提问的补充验证

[执行引擎](../nivri/engine.py) 的预览不会启动模型。重复确认、预览后更改内容、超时、截断、取消、跨项目引用与改版期间到达的答复分别测试。普通笔记不会触发执行。模型答复不能自动签署验收或证明人已经掌握。浏览器默认用合成服务做回归，真实模型另行按 [本机模型指南](model.md) 复现。当前仍需检验复杂判断、专业知识更新与不同时间尺度上的迁移。

[补证回归](../tests/test_inquiry.py)分别检查两种问法、凭据失效、补证前后顺序、无新增材料、引用回显和跨会话核对。[浏览器](../scripts/e2e_inquiry.py)另测取消、空选与明确无材料的区别、重开和截断。可从普通回答、复问或比较开始。未完成、无效或其他项目的答复不能作为依据。显示编号不代表内容正确，模型不会自动获取材料或写入事实。

[判断回归](../tests/test_judgment_pilot.py)检查三类关系、三种规则顺序、分项隔离、首行判分和恢复漂移。[浏览器检查](../scripts/e2e_judgment.py)覆盖取消、清空、切换、再核查与历史。只给选项命中不能证明理解，给定正确关系后仍要检查选择和依据。实测数字见[比较与决策](judgment.md)。

## 如何检验是否真的更好

在本人同意的模型、时间与费用范围内，预先固定同难度任务、成功标准、停止条件和未公开变式。新旧流程分开运行，轮换顺序。先统计通过验收的数量、事实错漏、失败和复做，再看人投入的分钟数、端到端耗时中位数和高分位、调用成本。不同专业分列。失败与超时都保留，质量下降时不能以提速判优。

人的进步另测。本人先独立解释与排错，隔一周、一个月再换输入重测。记录求助次数、发现助手错误的能力与迁移表现。所有成绩仅凭真实作答计入。
