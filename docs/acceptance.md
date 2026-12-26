# Nivri 的 25 项验收表

适用版本 0.113。运行方法见 [README](../README.md)。程序回归在隔离的合成数据上执行，实测另列。表内最后一列是开放的验收条件，不能因程序测试通过而勾销。个人安装记录和身份回执留在本地。

## 0.113 的新增验收与反例

见[团队交付](autonomous-team.md)、[本机回归](../tests/test_missions.py)、[浏览器流程](../scripts/e2e_missions.py)。原表及此前版本的反例全部保留。

| 项 | 可复现行为 | 否决与仍待验收 |
| --- | --- | --- |
| B4、B5、B12、C3、X3 | 一个目标触发动态拆分、自动分配和依赖交接，复核人只读目标和本版正文。定位唯一时退回原作者，重算依赖者，保留无关回件。 | 拒绝重复、前向依赖、指定额外服务、同名模型或同一端口自审。中间回件不能冒充成稿。未证明真实成员会独立发现推理错误。 |
| B7、B8、B10、C4、C5 | 本机项目按用户设定次数和总时限执行。停用、停止、刷新、旧表单和超时均有边界。恢复后只读历史。 | 核心练习不可代办，迟到或不明结果不重投。没有无人值守的跨日恢复或第三方执行权限。 |
| A6、B5、C6 | 最终复核指向确切稿件。初审错行时短文可改选原句，程序核对出处。必要项缺失、明确句数不符可推翻模型通过。 | 复制正文、复述目标、含糊通过、合并后未经新复核、原地重复、证据不足均不可交付。局部引用不能证明通篇事实正确。不得代签或记为成员成长。 |

## 0.112 的新增验收与反例

见[团队学习](team-learning.md)、[本机回归](../tests/test_team_rules.py)和[浏览器验收](../scripts/e2e_handoff.py)。原表和 0.111 的全部反例仍适用。

| 项 | 可复现行为 | 否决与仍待验收 |
| --- | --- | --- |
| A2、A4、A6、X1、X2 | 同范围的本机结构化任务用两份签收和一份退回推导候选，派工前固定，回件后在复核前记录判断。 | 重复样本、超范围数值、迟到的旧复核、未签收的通过、暂缓不能作为验证。两类新样本吻合只允许试用，真实收益仍缺对照。 |
| A5、B5、C3、X3 | 换人时主动提供有来源的可选自查，加入和移除都重新预览。复核人看不到提示。 | 不传旧答和私有记忆，不改变锁定任务。提示后的成功不能支持晋级，反例停止借用。真实身份隔离和无提示独立完成仍待验证。 |
| B2、C5 | 同项目正常推进和恢复后，已结束复核可作为方法依据，旧领取权和直接复用权仍失效。 | 来源争议、预测被替换、越界、暂停、反例均阻止借用。另机恢复、换真模型后连续性未验证。 |

## 0.111 的新增验收与反例

下面是对原表的补充。原 25 项和六项增强的开放条件及负例全部保留。可执行用例见 [回归](../tests/test_commitments.py)、[本人确认](../scripts/e2e_owner.py) 和 [派工](../scripts/e2e_handoff.py)。

| 项 | 可复现行为 | 否决与仍待验收 |
| --- | --- | --- |
| A1、B2 | 本人主动从项目原句提取每日时长，建议只读，填写与保存分开。修改原句清空自动填入的旧值，手填冲突单独提示。 | 举例、明确拒存、假设和疑问的已知表达不能保存。未知句型仍靠本人确认，不据此推断开放语言准确率。 |
| A2、A6、C3 | 普通派工草稿与已有待办共用检查。上次未定位条目在下次同范围新任务中提示，提示无效停用。原文锁定时不追加提示。 | 手工登记渠道也只核对一次，迟到重复回执不能重计。预览后新出现的漏项使旧预览失效。独立定位并经本人验收的同义表述不再触发该次漏项提醒。 |
| B5、X3 | 复述、空标题和常见占位符不能凭笼统通过结论进入验收。可逐项标出答复原文再核。 | 不在答复中的引文、跨项重叠引文不能补足缺口。文本定位不验证语义、真实性、来源独立性或真实成员主动质疑。 |
| C3、C4 | 同一待办只认最新派工，按现有项目版本和原待办定位。本人验收优先于新到的等待任务。 | 不为刷新写入新通知，不因领取、撤回、改版或再次打开而复活旧答。真实遗漏率、等待时长和长期使用负担仍待量测。 |

原始 25 项由 A1–A7、B1–B12、C1–C6 组成。保管人从[原机复核工作单](field-intake.md)进入。先看[现场证据索引](#现场证据索引)和[单列的 X1–X6](#增强-6-项单列)。增强项不补原始分母。真实工作请查[逐项取证与判分](field-evidence.md)和[B8、B12 原机复算](field-timing.md)。

本机开发补充见[个人项目 25＋6 复核](goal-review.md)。覆盖证据试算、独立待办草拟和本人练习范围。另见[两个真实上游项目的处理和局限](release-research.md)。程序生成的兼容补丁、维护者提供的修复逻辑和模型贡献分开记录。未变更现场判分。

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
| A3 专业知识更新 | [service](../nivri/service.py) 的 explore、reuse · [learning.current](../nivri/learning.py) · [项目证据](../nivri/evidence.py) | 协作 test_knowledge_and_reuse 与学习 test_memory 通过。同一来源同版只计一份材料，保留不同观察，旧版或过期事实不直接复用。[本机比较](../nivri/judgment.py)在缺值或口径不同时暂缓，模型意见不覆盖规则。复问覆盖连续修订、跨会话恢复、失效预览、迟到答复及无效引文。 | 获取一手资料和判断哪些旧说法需要修正仍依赖实际成员，核心没有自动抓取器。引用编号匹配不能保证结论有依据。并列材料的可信度交由模型建议，原材料和旧回答可追溯，是否采信仍由人决定。[补证](inquiry.md)保留模型在新增材料出现前的原答。两款模型只问原题与明确追问时，各自均为 0/3 完整提出。[给定核验方案](../tests/test_audit.py)与自行核验已分开记录，实测出现读出审批为空又当成满足条件的错误。只有步骤、依据和判断相互吻合才算完整执行。0.9 指定行后 1.5B 读对 18/18 组字段，给定标准字段后合格与否只判对 14/18。浏览器中还出现复述原值正确却判断错误。0.10 [独立判断](judgment.md)中 1.5B 能比较可比值，仍会忽略不可比条件，也会在已明确给出不同的情况下坚持。 |
| A4 沉淀技能 | [skills](../skills) · [learning.skill](../nivri/learning.py) | 学习 test_skill 通过。提供六份按任务选用的指南，支持方法、流程、工具及降级。 | 内置字段检查器可本机复验。其他工具和真实 S4 仍待核对。 |
| A5 相互学习 | [team.context](../nivri/team.py) · [service](../nivri/service.py) | 学习 test_memory、协作 test_knowledge_and_reuse 通过。成员私有记录隔离，复用检查版本、目标和凭据。选用记忆时重新核查成员、项目与有效期，不能通过复问自动转发。 | 需在真实交接中抽验是否节省工作且没有过度共享。同账号不能提供强隔离。 |
| A6 发现不足 | [team.metrics](../nivri/team.py) · [learning.reflect](../nivri/learning.py) | 契约 test_role_review_and_diagnostics 通过。非日常复盘缺能力差距、拟改动或测试会被拒绝。汇总复核失败与重复反例。 | 仅精确匹配重复描述。真实漏项、工具过时与误判率要靠人工抽查。 |
| A7 重审定位 | [team.configure](../nivri/team.py) · [connect.agent](../nivri/connect.py) | 契约 test_role_review_and_diagnostics 和接续 test_agent_scope 通过。角色更新记录本人授权、原因和原版本。成员入口不能改身份。 | 每月由本人决定是否调整。角色改变后还要重新预览宿主文件，权限不自动变化。 |

## 二、B1–B12 属于原始 25 项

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
| C6 按结果评价 | [exams](../nivri/exams.py) · [team.metrics](../nivri/team.py) · [STATUS](../STATUS.md) | 协作 test_grade 与契约 test_adoption_and_followup 通过。失败、退化、拒绝与不同版本分别留痕。复问区分不变对照、数值、实际引用与原句或算式，保留引用正确但结论错误的反例。冲突与补证均在生成前固定试验。0.9 另区分抄录、规则、旧答还原与比较，保留无首答、格式失配和有旧值却选错的反例。0.10 [回归](../tests/test_judgment.py)隔离两值与给定关系。单列首行、全文语义、依据和截断，保留错误比较后行动一致的反例。0.11 [接续试验](continuity.md)分开记录本机规则和成员原答，未以程序纠正后的结果给成员计分。 | 尚无可支持整体提速倍数的真实配对实验。 |

## 集中研发的附加核对

- boltons 属历史同源，不能计作独立项目或 X5 增益。迁移须固定历史索引，筛除旧来源并在验收时按实际函数复核。已知别名、分叉、改名复制、仅换路径或版本均不得获得独立性信用。来源不明、通用短片段相同须单列。独立留出、模型归因、人工与团队对照仍须另验。

原 25 项和增强 6 项的门槛不变。以下检查只针对新增入口。

- A2、B7、C4 见 `tests/test_portfolio.py` 与 `tests/test_checkpoint.py`。无候选不得启动模型。低内存、失去隔离、旧版本、损坏原件、并发或回执不明时不得重新领取。检查分配前后、研究中断和独立判定中断。
- A4、B12、X3、X5 见 `tests/test_backport.py`。生成端不能见到留出面板。正式判定排除备选自测输入。源码改写必须保持签名与文件边界，验证进程独立重建。冲突样例、被改写的差异和未达目标的修订不能晋级。方法复用仍须在另一真实项目中证明行动改变及结果。
- B5、C3、C6、X4 见项目绑定与派工预览测试。旧版项目、缺主责、重复写入、作者自签、未授权外发均不可接受。程序检查不授予成员复核或本人验收。独立成员原件、同质量对照和实际投入另验。

- 回归测试补丁见 `tests/test_regression_study.py`。原始公开样例须可重现，新增断言不能只是重复输入。未公开的变体应能通过已抽取样例，且新测试在原程序上反复通过并能稳定检出变体。运行错误、无断言或替换导出均不能代替通过。变体检出不代表发现真实缺陷。

## 开发中 · B5、B7、C3、C5、C6

[项目执行与交付检查](project-operations.md)列出进程接手、回执丢失、成员影响、候选复核和回退规则。用[执行恢复](../tests/test_project_recovery.py)核对跨进程互斥、停用模型的影响范围和重复尝试。用[交付检查](../tests/test_project_delivery.py)核对跨轮次引用、实施人自审、文件变更和退回。浏览器通过[成员与交付流程](../scripts/e2e_profiles.py)复核。仅对显式关联的项目候选进行文件与成员检查。人工登记的答卷、真实签署人身份、异机恢复和实际团队效率仍需单列。

## 开发中 · A2、A6、B7、C3、C6

派工前的原包检查见 [Jobs.preflight](../nivri/project_run.py) 和[断网安装](../nivri/import_cost.py)。共用的原包故障在分组前阻止请求，检查时间与候选验证用时分列。保留缺依赖、测试失败、容器中断和无用例的[反例](../tests/test_project_run.py)。断网合成检查只能验证程序能否阻止无效派工，真实节省仍待测量。

## 0.110 · A2、A4、B7、B12、C3、C5、C6、X1、X5

- [项目执行](../nivri/project_run.py)与[成员记录](../ui/src/Profiles.tsx)按长期成员关联模型和项目。项目页只展示当前可执行的恢复和停用操作。原始过程保留。禁止将已被替代的方法或仅改善格式的答复算成新技能。
- [候选生成](../nivri/import_cost.py)保留调用方已替换的全局对象。验证[反例与恢复](../tests/test_project_run.py)时同时覆盖首次加载、参数遮蔽、同一行多语句、缺少步骤和方法被替代。旧实验使用旧生成器，不能据此声称新版本在真实任务上已有收益。
- [迁移计划](../scripts/migration_plan.py)连接已核对历史与统一提交。[反例](../tests/test_migration_plan.py)检查拆分路径和名单。原版失败、依赖不全、同源或共用模型须保留限制。仍需独立的新项目、同预算常规团队与完整质量、成本证据。

## 本机多模型增量 · B7、C1、C5

见 [模型中心回归](../tests/test_model_center.py)。空团队可分别绑定两种配置，换绑后旧预览不能发送，单次指定不能携带私人记忆。重启保留配置与旧回执。模型自报、加载权重、实际答复质量和独立性分别取证。不得将同一模型的两个别名计为双模型。

## 历史模型观察

以下是合成材料上既有本机模型报告的复算，未重新发题。程序能核编号、输出是否截断等条件。模型能否给出有依据的结论须另看原答。这些记录没有测量本人能力，也没有补上真实外部验收。

|原项与旧报告|原分母和结果|保留的失败与边界|
|---|---|---|
|A3 [自然问法复问](revision.md)|1.5B 独立重答四道变化题。数值均对 4/4，再要求新编号 3/4，再要求原句或算式 2/4。给旧答时依次为 2/4、1/4、0/4。两种条件下不变对照各 2/2 数值均对|独立重答时未见旧答，不能证明主动纠正旧判断|
|C6 [补证](inquiry.md)|四个分支从同一导出恢复。按模型和问法分四组，指定编号出现且无错号共 10 + 10 + 2 + 0 = 22/48。结论、依据和编号同时符合要求为 0/48|保留提到编号却没解释可信度的原例。48 次核对共享材料|
|C6 [按方案核验](audit.md)|36 对中自行正常结束 11 + 15 = 26，指定正常结束 17 + 10 = 27。两边均正常 20 对，仅自行 6 对，仅指定 7 对，两边均未正常 3 对。两种方式各 0/36 完整有据。放宽上限的 9 对另计，各 0/9|保留读出审批为空却判满足的错误。正常结束不保证完整有据，不能与原四对时效混算|

## 现场证据索引

原始分母为 25。点项目名可查固定版本的依据。这里逐项列出证据所及，未给整项签发通过。工程记录只证明实际发生过的维护和交接。程序行为、成员原答、本人作品分别记账。外部案例用于检查判据。原机保留的私件无法仅凭仓库复验。

### 原始 25 项

|项目与复核入口|现有依据的边界|下一件要核实的原件或行动|
|---|---|---|
|[A1 理解使用者](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/STATUS.md#L537)|[实查](field-evidence.md)取消可由卸载触发，结清席位也不能代替操作者。合成题曾误认授权。[草稿保留时](field-evidence.md#草稿保留时谁作了决定)仍可能发生自动回合|本人原请求、预览、确认或取消与最终写入逐件相连|
|[A2 从错误学习](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L918)|旧件可读，另一批仍漏带。[追查并重建原包](field-timing.md)。[两份外部原卷](field-evidence.md#通过的两项到底核了什么)重现操作错误，未见前次纠正送达。[附包脱离原目录后缺件](field-evidence.md#主档恢复成功后附包能否独立复算)|新任务是否主动沿用纠正，独立查还有无漏件|
|[A3 专业知识更新](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L411)|核过两个发行系列，另据[勘误与逐题表](field-timing.md)核清允许组编码。[重议用量统计](field-evidence.md#重议用量统计时哪些判断要改)分清被撤提案与已发行实现。[下游确认与正式包](field-evidence.md#向下游确认后究竟发了哪一份)逐件比对。[核对实物](field-timing.md#一份表少了四个字节核对花了多久)后再定位受影响的引文。[日记录与月报](field-evidence.md#零个达标日能否写成整月无雨)先核汇总顺序|成员发现变化、核源和修订交付的前后原件|
|[A4 沉淀技能](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L166-L237)|已追查材料重合，另有同版研究指南两次工程应用。[工程指南](field-evidence.md#同名指南的版本)路径不变而内容改变。[接收方拿到哪些文件](field-evidence.md#交接后能读到几份角色指南)区分仓库、源码包和安装包|成员与执行版本的绑定、两件产物各自的独立验收|
|[A5 相互学习](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1329-L1336)|[工程实录](field-evidence.md#复用与接手)四次同席复用，四份经验均无版本，不能用相邻知识补版。[接收方有选择地采用](field-evidence.md#接收方采用方法后改了哪两处)并保留局部例外|不同成员获准接收的片段、采用前后作品与净工时|
|[A6 发现不足](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L688-L698)|反查清单发现缺件，[核原榜纠正跨午夜权重](field-evidence.md)|独立抽样的应带全集、复盘前后漏检与误报|
|[A7 重审定位](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1050)|[实查](field-evidence.md#职责变更后谁实际履职)同视角三项职责字段与预设不同。另核公示、配置与实际审批|本人月度复审决定，改责时另查权限和实际履职|
|[B1 元认知](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1338-L1348)|工程反例推翻按字节比例估计外层耗时|成员事前假设、自查反例及改判理由|
|[B2 分层记忆与遗忘](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1273-L1280)|工程两次读到旧项，暂缓引用后核到替换|本人保留期限复审和到期后的真实停用|
|[B3 主动探索](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1323-L1327)|工程实读跨过 UTC 零点，当地日和建议不变|成员自主发现、投入、采纳与后续价值|
|[B4 不同思维方式](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/acceptance.md#L47)|[实物复算](field-evidence.md#不同成员提出过哪些可行方案)显示多数任务和平均误差可选出不同方法。工程双案同源|本人原备选及各视角互见前提出的新方案|
|[B5 独立判断与交叉质疑](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1216-L1218)|工程草稿缺独立签署。[外部换审](field-evidence.md)核准人也共同署名。[同版两条异议](field-evidence.md#决定前看到了哪些质疑)仅一条修法保留。[复核请求](field-evidence.md#从本人选择查到首交付)须对回实收内容。[改稿与签署](field-evidence.md#相邻问题是谁先改的)按实际变更查。[质疑指向](field-evidence.md#质疑和批准指的是同一稿吗)须分旧稿、新稿和项目节点。[不同账号复查](field-evidence.md#同是已验证却只查到一份分步反馈)注明没有执行的动作|各方揭示前原答、可见内容、质疑和裁定|
|[B6 技能 S0–S4](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L239-L253)|外部四次合并仅追到两项原需求。同版指南的两份复算未获独立签认。[核回原登记](field-evidence.md#模板里的技能名是谁填的)|逐件核对执行成员、原需求、产物及验收决定，未授 S4|
|[B7 资源 T0–T4](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/acceptance.md#L50)|[原机核对](field-timing.md)分开查通知、实施、核准与实付。[跨窗用量](field-evidence.md)不可合并计费|宿主核对预算、许可、模型、限额及逐件计量与账单|
|[B8 机会成本](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-timing.md#L697-L710)|[分段复核](field-timing.md)仍缺原件。宿主可在无人操作时结束等待，旧通知时间也可能早于真实答复。先核各臂首次保存窗口及[停派前后](field-timing.md#停派前后发生了什么)实际发起时间。[完整展示序列](field-timing.md#查询记录里哪些能算出展示前的等待)另计。[预览与请审](field-timing.md#预览评论有两个时点)按版本拆开。[两件同长任务](field-timing.md#两件任务的时间相同而结果不同)成败相反，须对回请求。[断线重试](field-timing.md#两次报错和三名执行者)分查收据、执行和成本。[未完成尝试的时间](field-timing.md#只统计完成件会漏掉多少启动时间)不能从全批成本中消失。[逐件比例与单段极限](field-timing.md#原四对只剩起止界时怎么核对慢幅)。[无判分时取时](field-timing.md#没有六项判分能否先核时间)|同范围实际人时、被挤任务和替代成本|
|[B9 本人画像 L0–L5](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L573-L585)|[变式备份与对照](field-evidence.md)可查潜在接触。外部资料两算法各 21 份保持满分，仅 20 份重合。[首答与改错](field-evidence.md#复习提醒与独立首答)按题分开。[公开写作回放](field-evidence.md#两份回放短号相同)有两人同题同短号。[首选与交卷](field-evidence.md#末次选择能当作第一次作答吗)分别查，保留选项疑点。[覆盖人数与未展示的类别](field-evidence.md#同为百分之八十九能否算复测保持)|先定到期名单，再查本人原作、辅助史与无提示延迟新作|
|[B10 保护独立能力](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L764-L805)|工程档案缺本人选择。[撤去 AI 后的即时测验](field-evidence.md)未测独立编程交付。[事前约定](field-evidence.md#复习提醒与独立首答)须对回原作具体判断。[决定登记顺序](field-evidence.md#从本人选择查到首交付)只证本库先后。[建议重开](field-evidence.md#为何十次查询可以选择十一次)可导致多次选择，末稿保留另计。[发送前的提示](field-evidence.md#没点选建议能否说明本人独立完成)须核首稿时点。[讲解打开时点](field-evidence.md#末次选择能当作第一次作答吗)晚于改答|本人事前选择、约定截止、实际交付和保留决策|
|[B11 成员考试](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L297-L312)|历史六对缺原信。[外部摘要](field-evidence.md)中比分正确，另加的垫底断言与源文和当日赛果不符。[原表](field-evidence.md#总体领先和多数场景领先可以同时指向不同方法)与原始预测精度须分开。[公开原卷](field-evidence.md#题面给对了答案但新增断言写反了)可分清给定示例与新增错误。[同为 10/12](field-evidence.md#相同引用通过率下的两种失分)有截断和正常未过两种成因。[小写命令原卷](field-evidence.md#小写命令能匹配就能读完整张表吗)局部匹配，整表在缺失值处失败。[同一原答](field-evidence.md#同一段回答的总分相同就没有分歧吗)的语境和评分须分核。[未观察到开轮](field-evidence.md#仍然丢任务时回执有何变化)不能凭回执判成员答对或答错。[逐格留底](field-evidence.md#逐项复核时如何留底)。[微量与达标日](field-evidence.md#零个达标日能否写成整月无雨)分判原文、单位和门槛。[旧规范原引与当前日期](field-evidence.md#同一份提交的两个日期)|未见任务的隔离原答、独立依据、复核所用版本及逐格裁定|
|[B12 团队研发](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-timing.md#L5-L23)|原四对交接称新流程慢约 22.5%，保留通常流程。[耗时分母](field-timing.md#同一变化的耗时与吞吐量)须取原记录。[缓存用量](field-timing.md#身份重发与唤醒成本)及[前缀去重](field-timing.md#四个分支里的前段只能算一次)另查。[单组可省上界](field-timing.md#只改一组能否追平)须查同批两臂与分组余量。[调用与回件](field-timing.md#未读到表时花掉了多少时间)须在同一时钟复算。[旧六对](field-timing.md#哪些原答能进入正式复核)从全体派工核筛选。[拒收窗口](field-timing.md#十二次拒收能解释多少等待)只按实有区间定界。[按原答生成次数核对计时](field-timing.md#两种复核各用哪段时间)|原机配对、宿主时间、质量及费用原件。[工程返工](field-timing.md#失败前已经花了多久)另报|
|[C1 身份重构](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1064)|[身份重发](field-evidence.md#身份通知出现了多少次)不证明发生修改，缺本项目新会话履职|授权版本、实际载入、权限和新会话履职|
|[C2 两年路线](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/acceptance.md#L62)|[一份工程实现有两处用途](field-evidence.md)。交付后旧用途不再提醒|本人事前目标、期末按成果去重的实际采用与取舍|
|[C3 接通既有工作](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L674-L684)|[工程原件](field-evidence.md)核到 45 次旧依据停用，原待办仍在。主事项结清会影响所有收件人。[双机路由](field-evidence.md#五封回信分别回答哪个问题)分清到达、归属与实际收件。[断线后远端已开工](field-evidence.md#启动报错能否说明没有开工)仍可能缺发起端派工号|另一宿主真实事件、负责人、结清的对应关系|
|[C4 持续运行](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1323-L1327)|[UTC 换日后的接续](field-evidence.md#巡检只留一行时如何核对中间的接续)与[当地换日](field-evidence.md#当地零点两侧是否接上同一件工作)分别核过。探索建议变化，同一待办保留，复盘未到期|首次实际到期、退出、空窗恢复和跨学期连续记录|
|[C5 可迁移与回退](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L931-L940)|同机从空目录重开两批记录。另从初包[离线恢复四个路径](field-evidence.md#离线恢复四个路径)，九件与 Git 一致。未验证异机。[可解析的异本](field-evidence.md#能打开的两份表是否都是原件)与原件有差异，交接包内原件与上游对象一致。[六份指南交接范围](field-evidence.md#交接后能读到几份角色指南)从实际入口倒查|异机异系统恢复、重开与回传复核|
|[C6 按结果评价](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L299-L310)|[历史模型观察](#历史模型观察)与程序分列。[外部实案](field-evidence.md)分开核助手稿、他人修订、合入、发布与验收。[同名题复核](field-evidence.md#同名题换了答题顺序后哪些判断确实改变)按批次回溯两轮原答与参照登记。[审批时点](field-timing.md#条件批准时执行到哪一步)早于失败记录。[烤箱设定](field-evidence.md#同一个温度能否同时有依据和缺依据)分清原引、近似和精确换算。[关单和现场反馈](field-timing.md#关单后才有实际使用者反馈)按发生时间分开|同一请求未裁剪原信、截止时点和逐件裁决|

### 增强 6 项单列

本项目六项实分均未知。按[逐项判据](field-evidence.md)分别取证，不折入上表。外部结果不能给本项目填分。

|项目与复核入口|现有依据的边界|下一件要核实的原件或行动|
|---|---|---|
|[X1 反事实对照](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1150-L1161)|外部评审价差不能证明实际节省。[清单分页的实际取舍](field-timing.md#查一次跨日接续用了多少次读取)缺同期对照及独立复核|事前可行替代、质量、挤占和同口径成本|
|[X2 静默比较](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1163-L1179)|[外部双评](field-evidence.md)查到人评分沿用和解析填零。逐字配对仍缺人评端源文及静默凭据。[同文异分](field-evidence.md#同一段回答的总分相同就没有分歧吗)须查逐句与逐引文原判。[跨版回答号](field-timing.md#两份归档包含多少重复工作)不能直接配对。[分开派发与同答双评](field-evidence.md#两臂配对能直接算作静默比较吗)|同一原答两版输出、隔离盲判、耗时和账单|
|[X3 主动质疑](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1148)|[外部原件](field-evidence.md)有受邀和双方自述未受邀两类，均缺本项目原指令。[历史构造题](field-evidence.md#相同引用通过率下的两种失分)中独立标记仍可带补证要求|决定前未受命的异议、可核反证与本人取舍|
|[X4 角色缺口](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L1061-L1064)|[外部交接](field-evidence.md)有实物和补漏，未证长期解决。工程副本无应复核任务。[权限与实际审批](field-evidence.md#什么时候才算实际行使新职责)分查|排除权限与交接故障，再比调责、补技能和增员成本|
|[X5 跨域迁移](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L78-L108)|[外部实例](field-evidence.md)含旧投影单位及体育积分的淘汰轮例外，均不计成员成绩|接收者事前选法、未见目标域原作与停用反例|
|[X6 回看成长](https://github.com/jhrlovexh-del/nivri/blob/36b29962225f2cd6608835d2fcb7e66eab5a36b7/docs/field-evidence.md#L339-L340)|[外部延迟资料](field-evidence.md)有三份保持满分而应用下降。一年随访的复测材料沿用原题。本人保持待核。[日历差满七天](field-evidence.md#相邻两次机会是否跨满七天)多收 1,348 对。[旧版跟做](field-evidence.md#同一道写作题怎样区分协助和独立完成)需另查辅助。[复测卡](field-evidence.md#没点选建议能否说明本人独立完成)可列出旧方法。[前后九格复算](field-evidence.md#b9-和单列-x6-的前后配对)。[区分沿用与复作](field-timing.md#后一期有成绩时能确定实际间隔吗)|先核到期和缺件，再核前后无提示原作、实际间隔、辅助史和独立评分|

## 0.109 · A2、B3、B7、X3、X5

[研究分配](../nivri/portfolio.py)要求先封存资料，再分配项目预算。篡改未获选项目也应停止，空候选不得启动模型。候选程序只有在公开材料提供足够独立输入时才可用多余的样本修订，修订用过的输入不得再当作独立成绩。单条错误与批量异常需相符且再次复现，资源不足和不稳定行为不充当有效反例。组合键和多列转换用独立留出及各输入列原样复制对照。参见 [分配回归](../tests/test_portfolio.py)、[修订](../tests/test_investigate.py) 和 [对齐](../tests/test_field_intake.py)。

## 0.108 · A2、B3、B7、X1、X5

[对齐和转换](../nivri/alignment.py)要求独立判定重建原版本配对。只用可见记录评估字段变化。留出结果必须全部正确，原样复制至少错三次。出现矛盾键、材料变化、工具停用或新值顺序不稳定时不得交付。[检索和接入回归](../tests/test_field_intake.py)验证检索可改变决策所见信息，未能启动模型时保留研究机会。新增真值核对见 [观察回归](../tests/test_table_watch.py)。旧标签不重复计算，单个项目上的退化不取消其他项目的适用性。

观察到的一致性不能单独证明格式变更意图或未知记录真值。独立成员复核、自然变更、跨域迁移和长期成本需另验。

## 0.107 · A2、B3、X3、X5

[表格观察](../nivri/table_watch.py)在选题前按记录内容划分材料，重复行保持同组。合成回归 [test_table_watch](../tests/test_table_watch.py) 检查盲验与研究隔离。已出现的输入、文档泄露的配对和旧验收题不能充当新证据。首次判断至少需要八个新输入及三种输出，正反顺序和可见对照都要通过。修订后另需新题并复查原错。后来补齐的记录必须唯一匹配，冲突暂停对应自动复用。原始表不写回。

留出成功只能说明程序解释了部分已有记录。未填值的真伪、自然发生的任务变化、陌生项目迁移收益和真实团队独立复核都需另证。

## 0.106 · A2、B3、B7、X5

[运行环境](../tests/test_runtime_recovery.py) 与 [研究接续](../tests/test_checkpoint.py) 核对双超时、残留容器、材料变化、乱序、重复恢复和独立判分。中断不得当作程序失败或没有机会，恢复不能改变旧名额或以旧结果代替新验收。尚需真实长期运行、交付质量和人工成本对照。

## 0.105 · A2、A3、A4、B3、X3、X5

[公开导出和程序审查](../tests/test_exports.py) 覆盖别名链、隐藏入口、动态覆盖、循环与歧义拒绝，以及候选通过样例后被新实测反例推翻。合成回归无法证明真实研发效率。需在新来源上检验独立样本、真实反例、修订和迁移质量。

## 0.104 · A2、A3、A4、B3、X3

[历史资料与独立探针](../tests/test_historical.py) 验证资料替换拒绝、旧版文档与真实消费方隔离、表格断言、稀疏样本全部留出、探针重叠排除。模型预测不能充当独立真值。来源变化、证据过少、两版行为一致均不得当作修正成功。新增证据仍须真实交付、陌生消费方验证和成本对照。

## 0.103 · A2、B3、B6、X4

[test_consumer_source](../tests/test_consumer_source.py) 检查静态消费方证据和两版来源；[test_official_channels](../tests/test_official_channels.py) 覆盖原文不符、发件域冒用、目标变化、错误回信与超时占槽。真实验收仍需独立上下文、零增费、真实任务结果、独立评审及新项目上的自主修订。停用新入口不释放名额。

## 0.102 · A2、A4、A6、B3、B12、X1、X3、X5

[消费方验证](../tests/test_consumer.py) 要求无可核实影响时不使用模型，保留预期值封存，测试归档变化、验收输入重用、缺少正常对照时不采用。[文件观察](../tests/test_intake.py) 限定测试归档的单包范围，开始下载后源文件改动不改变已冻结的研究。真实升级交付及增益仍待验证。

## 0.101 · A2、A4、A6、B12、X1、X3、X5

[观察](../tests/test_intake.py) 检查项目去重、预留、中断与停用，版本原件变化不得静默重试。[独立复核](../tests/test_published.py) 检查跨接口复用不能沿用旧评判、切换工具库和停用后不得通过。[版本选择](../tests/test_tool_library.py) 检查同组输入无收益不采用，单一接口被推翻时不全局停用。[区分实验](../tests/test_investigate.py) 检查相同结果后的独立新输入、预留样本排除和旧版不稳定时的拒绝。真实跨项目迁移与长期收益仍需另验。

## 0.100 · A2、A4、A6、B12、X1、X3、X5

[公开取件](../tests/test_intake.py) 拒绝非预期地址和被替换的文件，归档路径不写入磁盘。[上游测试留出](../tests/test_published.py) 检查未运行测试模块、冲突拒绝、保留输入与开发反例不重叠、实测纠错及换件拒绝。避免将同名异源、循环引用或单个列表误作可用的多参数调用。仅适用于支持的代码和资料，不证明真实项目已通过或用户已独立掌握。

## 0.99 · A2、A4、A6、B12、X1、X3、X5

[选题](../tests/test_priority.py) 检查固定文本不得产生额外解释力，重复方向降权且跳过不占预测名额。[资料检索](../tests/test_fieldwork.py) 需记录新的证据片段，并换输入复查。[快照变化](../tests/test_observer.py) 要求区分历史冲突、运行异常和新输入失配，基线损坏或未能证实修订增益时不得自动采用。开放问题包括线上调查、未知领域迁移、效率和长期退化。

## 0.98 · A2、A4、A6、B12、X1、X3、X5

[错误诊断](../tests/test_repair.py) 要求不一致的回放不得进入提示，重复错误后不得再带入旧程序。[观察与迁移](../tests/test_observer.py) 要求批次残缺时不得作为修订依据，旧版保持不变，封存输入不得进入生成，修订须独立复查。[留出复查](../tests/test_fieldwork.py) 要求后续批次失败或与公开值冲突时拒绝采用。合成通过不代表真实改善、用户掌握、团队效率或跨领域迁移。

## 0.97 · A2、A4、A6、B12、X1、X3、X5

[先预测](../nivri/fieldwork.py)和[短期反例记录](../nivri/observer.py)改变当前与后续任务的投入。[修订测试](../tests/test_fieldwork.py)和[过期测试](../tests/test_observer.py)仅为程序回归。必须独立衡量预测筛选漏掉的可行任务及真实总成本。未声称模型权重更新、长期迁移或团队效率。

## 0.96 · A2、A4、A6、B12、C5、X3、X5

[观察入口](../nivri/observer.py) 将文件变化、选用、研发和独立抽查串联。[负例](../tests/test_observer.py) 验证改名不产生新输入、关闭会影响相同源码、任务异常后不重复执行。可信本机目录内共享，不能证明跨域增益、长期稳定、用户签收或外部协作。

## 0.95 · A2、A4、A6、B12、X1、X3、X5

[字段研究](../nivri/fieldwork.py) 将候选关系、说明定位和隔离试验接入现有编程引擎。[回归](../tests/test_fieldwork.py) 包含输入冲突、已见输入、只重试失败提案、错误修订及复查范围变化。验收只代表所抽记录，抽查发现的差异不能证明数据错。无自动修改权限。真实跨项目迁移、长时稳定性和本人独立效果未验。

## 0.94 · A2、A4、A6、B12、X1、X3、X5

[调查入口](../nivri/investigate.py) 将发行变化关联到原文、观测和工具。未复现差异时停止。[负例](../tests/test_investigate.py) 包含依赖阻塞、伪装成示例的代码、已见输入、原件变化和后置反例修订。仅覆盖部分纯 Python 契约。独立验收进程不回传答案，仍需外部独立原件、真实跨项目采用和长期对照。原 25+6 门槛与负例保留。

## 0.93 · A2、A6、B12、C5、X1、X3、X5

[工具库](../nivri/tool_library.py) 按新的公开样例复试已验收源码，独立反例可使后续选择改变。[负例](../tests/test_tool_library.py) 覆盖重复输入、执行设施故障、撤下版本再次入库及无模型复用。仅验证本地行为，库的适用范围由本人选择。跨项目自主发现、独立性、长期净收益和团队验收仍待验证。

## 0.92 · A2、A4、A6、B12、X3、X5

[nivri.workshop](../nivri/workshop.py) 按显式需求生成 Python 源码。公开反例可触发重写。自拟检验与独立留出检验分开。[负例](../tests/test_workshop.py) 覆盖假设错误、修订退化、复用输入和布尔值误判。仅合成开发验证。没有独立项目效果、真实团队或自动采用证据。原 25+6 项门槛不变。

## 0.91 · 回执如何影响下一次决定

| 目标 | 这次增加的行为 | 尚缺的证据 |
| --- | --- | --- |
| A2、A4、A6、B1、B12、X3 | [程序合成](../nivri/induction.py)只读取早于本次派工的合格案例推导检查关系。无法解释失败或存在等价选择时放弃选择。新结果与旧关系冲突时提出质疑。 | 真实项目中的决策变化、反例复发、错误提醒和跨域迁移。一个候选工具没有 S4 资格。 |
| B5、B7、C3、X4 | [协调器](../nivri/coordinator.py)排除作者、实施人及不符绑定范围的人员。复用或等待当前回执。空缺与资源不足时停止派工建议。[复核弹窗](../ui/src/Handoff.tsx)只向本人展示，实际授权仍经原流程。 | 真实外部身份、隔离、投递、费用、完成时间与协作收益。 |
| A1、B8、B9、B10、C6 | 下一步查询尊重已确认的时间、记忆状态和独立练习。本人交付后的无提示证据与项目通过分开。技能快照在来源和代码仍有效时可复用已算结果。 | 本人长期进步和团队效率不能从快照读取或合成演练推断。 |
| **C5** | [署名检查](../scripts/review_identities.py)以明确核准的提交为基准，只读对比待发布范围的作者和提交者。 | 需确认基准、其他贡献者身份和内容是否获准公开。工具不改历史。 |

可复现入口见[说明](project-decisions.md)、[专项用例](../tests/test_coordinator.py)及[浏览器流程](../scripts/e2e_handoff.py)。其他目标和既有负例继续适用。

## 0.90 · 本地文档试读

A2、A4、A6、B12 与 X3 增加 [离线检查](../nivri/project_trial.py) 和 [负例](../tests/test_project_trial.py)。同名歧义须停止建议，示例与真实链接分开，原文改变时拒绝重用。生成测试只验证输入保护，逐行与原始归档核对后仍须独立判断目的地语义。未知渲染位置、未覆盖格式和跨项目复现仍待验。原表各项及负例继续适用。

## 0.89 · 组合错误与自动修订

A2、A4、A6、B12、X1、X3 新增[自检](series.md)与[换批及漏报回归](../tests/test_series_challenge.py)。检测单次两列相互抵消，保留整段平移失败。仅检验受限数表中的工具生成，尚无通用自主研发、在线团队或成长证据。其余 25 项沿用原证据和负例。

## 0.88 · 有序观测的反证与修订

A2、A4、A6、B3、B12、X1、X3、X5 增加[数表推导与反例](series.md)。[程序测试](../tests/test_series_lab.py)保留跨批失效、重复材料、无规律静默与外来文本边界。跨域只验证相同搜索过程能产生不同程序。未验证独立真值、长期保留、自动晋级或真实团队收益。其余 23 项沿用原证据与负例。

## 0.87 · 计数实验中断

A2、A6、B12、C6。预测超时、工作进程无有效返回和运算越界均停用。只有明确的范围错误显示越界。不得展示未复核的预测、重用已见材料或把超时当成方法退化。见 tests/test_quantity.py、scripts/e2e_evolution.py。仍需独立的真实任务跟踪。

## 0.86 · 版本覆盖和迁移

A2、A6、B12、C5 增补 tests/test_migration_plan.py。要求被后续版本覆盖的中间版本仍能触发缺口，多个同版凭据不重复报警，缺批准不得自动运行。需在可信副本执行完整历史回退。仍需异机和真实长期数据验证。

## 0.85 · 复算先核对时区偏移

B8、C6、B12 的[时间核对](receipt-review.md#时区偏移中的进位)与[离线回归](../tests/test_receipt_review.py)。用 IANA 时区历史验证真实跳时，另用合成回执复现无效偏移导致候选进入复核。偏移分量越界时拒绝整批，合法的非整小时偏移保留。未核实设备同步、真实费用、返工或使用者成长。X2 无新增真实成员成绩。原四对慢约 22.5%，保留通常流程。

## 0.84 · 来源结清早于通知

C3、C4、C5、B8 的[镜像检查](../tests/test_late_delivery.py)。GitHub [说明送达先后可能不同于发生先后](https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/troubleshooting-webhooks#webhooks-deliveries-are-out-of-order)。只读核对公开的 [PyPA 作业](https://github.com/pypa/packaging/actions/runs/49852214347/job/153614295494)，作业状态 completed，结论 success。此处将一次具体作业结束映射为该作业提醒的最终结清。不能按同一规则处理可重开的事项或仅依据运行编号判定所有重跑。

在隔离库先传该作业编号作为 closed，再依次传两名本地成员的迟到行。0.83 新增两条待办，修复后为零。另核查重开数据库、导出恢复、重复结清、无效角色整批回退、本地手动处理和同名本地事项。只存来源编号及本机记录元数据，不接收正文。十条合成通知批量结清再重放，完整读取通知表的次数从 12 降到 1，未测真人节时。

同一台 Linux 主机用 Python 3.13.5 / SQLite 3.46.1 和 Python 3.12.14 / SQLite 3.53.1 双向检查。第一进程在新库建两名本地成员，仅登记上述来源结清号，用 export_file 导出。另一进程用 restore_file 恢复到空库，再给两人各传一条同号迟到通知。两个方向的导出与恢复校验值均相符，新增和待办都为零。只验证同机跨运行时，不能推断异机效果。

作业状态来自公开记录，通知次序与成员映射由本机构造。没有接入实际收件箱、订阅推送或触发外部作业。仍需真实宿主、长周期与异机验证。X1–X6 无新增真实成绩。四对慢约 22.5%，继续通常流程。

## 0.83 · 普通练习与封存题共同去重

B11、B8、C6 的[出题检查](../tests/test_question_pool.py)。空库中仅调用本机生成器，曾观察到第 3 份普通边界题重复第 2 份。固定抽取位置可复现重复和连续 32 次碰撞误报耗尽。按 [Python 抽样文档](https://docs.python.org/3.12/library/random.html#random.sample)，输入中同值的不同位置仍可被分别抽中。边界题只有数组长度影响题面，长度范围是 10 + 1 到 77 + 20。1360 组参数只对应 87 个题面。逐一枚举核对其余五类各有 1360 个题面。

现在一次生成中不重复抽参数，并与整库已出题面逐字比较。普通和封存交替发放时，87 个边界题面用完才停。历史重复保留原分组与耗时，单列重复数。仅在本库有效，换数字不证明题族独立。没有向成员发题、登记模型或本人成绩。X2 等增强项无新增真实成绩。

六名合成成员、十份普通待交题的工作台刷新，SQLite 跟踪中成绩、故障、开题查询分别从 17、10、0 次变为 1、1、1 次。只统计这三类查询，未测人工时间。四对慢约 22.5%，继续通常流程。

## 0.82 · 跨成员复用的质量与净用时

A5、B8、C6 的[成本对照](../tests/test_team_review.py)采用 [W3C XML Schema 3.2.2.1](https://www.w3.org/TR/xmlschema-2/#boolean-lexical-representation) 的四个布尔字面量作为独立判据。按顺序核查 `true false 1 0 yes off on` 七个单独输入。用 Python 3.12.14 的 ConfigParser 逐个设为配置值，调用 getboolean，再换成 json.loads 并要求返回值类型为 bool，解析异常算拒绝。前者额外接受第 5、6、7 项，后者漏掉第 3、4 项。各解析器有各自的规范，不能直接当 XML Schema 校验器。

用上述错项构造合成的复用成本，12 分钟减去 5 分钟复用和 4 分钟适配，净省 3 分钟。0.81 凭 3 → 2 的总数判为改进。现在缺明细时保留净用时，改善未知。按同一清单补齐再登记时能指出两处新错，不推荐据此认定改进。登记后不能重用同一凭据。SQLite 跟踪显示一组对照的成本读取从两条查询降到一条，历史凭据仍查重。

X5 单列。这里只核对同一任务，没有独立跨域新任务、真实成员表现或使用者成长证据。分钟数为合成反例，四对慢约 22.5% 的结论不变，继续通常流程。

## 0.81 · 同批样本的新增错项

B12、B8、C6 增加[程序检查](../tests/test_paired_failures.py)。用 [PyPA 版本排序示例](https://packaging.python.org/en/latest/specifications/version-specifiers/#summary-of-permitted-suffixes-and-relative-ordering) 的先后顺序作目标。每行把右项再左项各占一行送入 GNU coreutils 9.7，分别执行 `LC_ALL=C sort`、`LC_ALL=C sort -V`。可用 `packaging.version.Version(left) < packaging.version.Version(right)` 逐行核对。

| 序号 | 应在前 | 应在后 | 普通排序符合 | 版本排序符合 |
| --- | --- | --- | --- | --- |
| 1 | 1.0a2.dev456 | 1.0a12.dev456 | 否 | 是 |
| 2 | 1.0+abc.7 | 1.0.post456 | 是 | 否 |
| 3 | 1.0a1 | 1.0b2 | 是 | 是 |

两种排序各有一处不符合 Python 的要求。这仅说明排序语义不同。把实测错项和假设的 20 → 10 毫秒送入对照，0.80 建议小试，现指出第 2 组新增错误并拒绝。没有测量这两种排序的速度。复核仍需确认输入相同、编号稳定、结果真实，同一组内错误类型改变仍需人工查阅。X2 单列，未取得真实成员静默对照或使用者成长证据。四对慢约 22.5%，维持通常流程。

## 0.80 · 日历引文的用途

[RFC 5545 §3.6.6](https://www.rfc-editor.org/rfc/rfc5545#section-3.6.6) 的显示提醒在开始前 30 分钟触发，之后间隔 15 分钟重复两次。[§3.8.2.5](https://www.rfc-editor.org/rfc/rfc5545#section-3.8.2.5) 说明 DURATION 在活动、待办和提醒中的含义不同。旧版读到 DURATION:PT15M 再加“今天整理20分钟”时，只凭 20 分钟标注即可判相符，未核实该字段用途。日历例来自标准，组合计划和嵌套活动为合成对照。

A1、A2、A3、B8、C6 的[程序检查](../tests/test_calendar_budget.py)。19 项初始对照有 12 项失败。现在疑似日历时长暂缓判断，完整引文可切换各处的原题行，提示配对组件内独立 DURATION 行的用途。引文外计划仍单独检查。只做文本核对，不导入日历、不触发提醒，不验证整个日历是否有效。折行、参数、缺少边界等复杂属性可能没有用途提示。

20 次相同引文、题面 20 处匹配，原先查找 20 次，现仅在本次复核内查一次，各处原始位置保留，换题重新查找。四对流程慢约 22.5%，仍用通常流程。未实测成员自行识别场景或本人节时，X1–X6 无新增成绩。

## 0.79 · 可选断词与延迟复测

[MDN hyphens 示例](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/hyphens) 在 extraordinarily 的 extra 和 ordinarily 之间插入 U+00AD。[Unicode UAX 14 §5.4](https://www.unicode.org/reports/tr14/#SoftHyphen) 解释它如何标记可选断词点。用原句和仅删去这一字符的副本登记，0.78 可当作两个变式。输入、日期、本人身份和作答均属隔离库合成对照，真实材料只有一条。

B9、B10、C6 程序证据。题目与作答依据分别去掉软连字符后，沿用既有相似性检查，按原文保存。只含软连字符和空白时不能登记。普通练习允许重复，延迟变式需要不同输入和单独凭据。如果要研究断词本身，明确写出不同条件和独立作答位置。原有关联不拆除，回顾中提示可能相同的字段，暂不判断保持。引文定位仍按原字符核对，不改写外部试验、模型成绩或 104 对数字。

B8 程序开销。100 条隔离练习后登记一条不同的延迟变式，跟踪比较时的 family 调用。新题目和凭据各处理一次，400 次降至 202 次。没有测真实用户用时，原四对慢约 22.5%，保留通常流程。X6 未取得本人独立作答或实质成长证据。

## 0.78 · 已复测提醒与凭据

[美国海军天文台闰年规则](https://aa.usno.navy.mil/faq/leap_years) 可与 GNU date 的 `date -u -d '2000-02-28 +1 day' +%F` 和 `date -u -d '2100-02-28 +1 day' +%F` 独立核对，结果分别为 2000-02-29、2100-03-01。用这两个日期问题模拟前后两次练习。旧版即使明确关联了复测，原提醒仍挂在收件箱。不是用户真实答题。

B9、B10、C4、C5、C6 程序依据。[四个反例](../tests/test_learning_evidence.py) 旧版均失败。只对能追溯到巡检或明确标注来源的提醒，按复测编号、成员、项目版本、等级、日期等条件推导归档。普通消息逐字引用提醒仍独立保留。未关联的新练习不能代替复测。收件箱只展示关联编号与登记性质，不带回原答。原始事件不重写。旧消息缺来源时保留，可能需人工核对。

B8 程序开销。20 条合成旧提醒加 30 次静默巡检，再重复巡检一次。初版修复读取巡检表 21 次，共用当轮记录后降为 2 次。未验证真实长期开销，四对慢约 22.5%，仍用通常流程。X6 单列，不能由归档推断本人掌握或迁移。

## 0.77 · 复测日期晚于回顾窗口

[Cepeda 等，2008，摘要](https://europepmc.org/article/MED/19076480) 报告复习后最长一年的延迟测试。这里只据此核查长期安排的可用性。项目允许本人选择最多 365 天后复查，近期回顾为 180 天。旧版第 365 天已列为到期，成长页却没有入口。四项时间和范围反例修复前均失败。

B9、B10、C4、C6 程序证据。[学习记录测试](../tests/test_learning_evidence.py) 在隔离库模拟第 180、181、365 天前后一秒并重新打开。早期到期入口不扩大近期回顾。登记后回指旧编号，只能从最新一次继续，跟做、换版和未到期练习不借用该入口。仅表示本人登记，verified_gain 仍为假。

B8 程序开销。空库建两名成员和两个项目，生成十条通用练习，模拟 365 天后再建十条不同名的通用练习。SQLite 跟踪一次 state，0.76 为 117 条语句，现为 98 条，练习表读取从两次减为一次。四对真实流程慢约 22.5%，保留通常流程。

X6 单列。未得到本人跨年作答、独立性或能力变化证据，不能由文献或模拟时间推算成长。未新增外部试验。

## 0.76 · 分组数字的引用边界

[法语光速条目](https://fr.wikipedia.org/wiki/Vitesse_de_la_lumi%C3%A8re) 原文有 `299 792 458 m/s`，数字间为 U+00A0。[NIST 光速常数表](https://physics.nist.gov/cgi-bin/cuu/Value?c) 独立列出完整真空光速。旧版能将 `458 m/s`、`792 458 m/s`、`299 792` 都标为同一行的独立引用。现在只定位完整原文。若短写法也确实出现在另一行，仍标出那一处。对照只检查文本位置，不判断成员的意图、答案或引文合法性。

[Unicode CLDR 47](https://github.com/unicode-org/cldr/tree/release-47/common/main) 的 de_CH.xml、fr.xml 与 root.xml 分别记录弯撇号、窄不换行空格及阿拉伯数字的分组符。另用本机 Intl.NumberFormat.formatToParts(10020) 看分组，本机 de-CH 输出直撇号，与上述版本的弯撇号不同。fr-CA、fr-FR、ar-EG 分别得到 U+00A0、U+202F、U+066C。各写法逐一保留，不据此替换任何原数。

A1、A2、A3、B8、C6 的[程序反例](../tests/test_grouped_numbers.py)。旧版会把合成的 `10’020 minutes` 当作 20 分钟，错误地支持复核标注。遇到这些分组符、普通空格或细空格后紧跟三位数字时，暂缓核算，按整段定位题面引文，另行检查引文外计划。只覆盖常见三位分组，不能推断其他地区或表格列的含义。未验证真实成员主动质疑或跨领域迁移，X1–X6 未新增真实成绩。104 对仍待逐一核实，四对慢约 22.5%，保留通常流程。

## 0.75 · 计时先后与纳秒尾数

B8、C6 的[离线回执](receipt-review.md#纳秒时间与时序)复核。云端时钟相邻两次读数相差 751 纳秒，经 GNU date 还原核对，旧版得到零。第一批八项对照中七项失败。改用整数纳秒读时序，逐件、分段及重叠保持同一精度。另将四种时区下 1 至 9 位小数秒的 36 个合成时间交给 GNU date 和本工具核对，结果逐个一致。命令只输出汇总，不能按现有数值格式保留的差额不出报告。

在合成对照里，旧版截断导致 850 纳秒候选看似快于 200 纳秒的通常流程。原四对没有重算。单独截断到微秒对八件累计差额的影响小于 8 微秒。仍按四对慢约 22.5% 保留通常流程。没取得真实人工返工、节时、模型或成长证据。X1、X2 等增强项没有新增真实验证。

## 0.74 · 日复盘不能结清独立复核

[GitHub 的评审说明](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/about-pull-request-reviews) 将评论、批准和要求修改分开。[本项目的复核约定](commands.md#复核提醒的去向) 明确哪些凭据可以归档。两套流程的状态不互换。没有在真实 PR 上登记任何评审。

A6、C3、C4、C5 程序证据。[回归](../tests/test_reflection_receipts.py) 用合成项目 review.daily 逐步推进到独立复核，旧版登记日复盘后申请消失，队列与项目不一致，交付仍有门槛。新版保留申请和不通过的结果，能只读重建有项目依据的待办。按旧格式生成的首轮和后续提醒均不重发。即使本地请求逐字引用提示，也不代替复盘。工作台按来源进入对应处理页面。

B8 程序开销。六成员、四周期均已提醒时，用 SQLite 跟踪同一次重复巡检对 signal 的查询，0.73 为 24 次，初改为 48 次，调整后为 24 次。首次创建和旧格式回查可能额外读取，未证明节时。真实四对仍慢约 22.5%，保留通常流程。未验证真实成员能否主动发现不足、独立质疑或改善本人能力。X1–X6 无新增成绩。

## 0.73 · 电气规格与本人用时

[Hammond 159Q](https://www.hammfg.com/part/159Q) 产品说明含有 inductance 7H。[NIST SP 811 第四章](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-4-two-classes-si-units-and-si-prefixes) 列明电感的单位 H 是亨利，电导的单位 S 是西门子。厂家原文独立输入时旧程序报 420 分钟。另加合成的 20 分钟登记计划时旧程序报 440 分钟。新的计算只计 20 分钟。单独输入规格没有本人用时可核实。

A1、A2、A3、B8 程序证据。[回归](../tests/test_electrical_budget.py) 第一组 18 项在 0.72 有 11 项失败。厂家原句只算一条公开材料。其余中文、单位、大小写及计划均为合成对照。初改后加测三处动作描述和一处题面定位，四项均暴露问题。现在仅按明确字段名和匹配的单位排除。仅写 7H、测电感 7H 或名称与符号不符时需复核，不能据此放行。小写 h、s 与英文时间词仍按时长计算。题面标明的引文之外，单独计划超限仍报错。

未验证真实成员能否自行识别单位或本人迁移，X1–X6 单列且无新增成绩。没有重判既有试验，104 对数字仍须分别查语境。四对慢约 22.5%，继续使用通常流程。

## 0.72 · 同号的本地事项和外部记录

只读核对 [本仓库 #68](https://github.com/jhrlovexh-del/nivri/pull/68) 当时为开放草稿，提交 7bd351c。只取编号映射到临时库，另建同名本地探索 external.68、版本 68。旧版新增外部提醒为零，输入合成关闭回执后本地探索提醒消失。真实 PR 未关闭。编号来自仓库，冲突、角色映射和回执均为合成对照，不能据此推断真实误结清频率。

C3、C4、C5 程序证据。test_connect 的四个反例修复前全部失败。检查本地先到、外部先到、旧镜像先到及请求逐字引用固定文案。外部只能由来源结清，本地仍走原路径，已结清的旧镜像不因重放而重开。只读兼容不修订历史。未连接个人收件箱，未验证异机长期运行。X1–X6 无新增真实证据。原四对慢约 22.5%，仍用通常流程。

## 0.71 · 跨时区恢复和巡检开销

[RFC 3339 §5.8](https://www.rfc-editor.org/rfc/rfc3339#section-5.8) 给出的 1996-12-19T16:39:57-08:00 与 1996-12-20T00:39:57Z 是同一时刻。旧版将两端的当地日期相减，同一时刻恢复后会重复留档。五项对照中四项失败。现在按两个 UTC 日期计算，经过 UTC 午夜但本地仍是同一天也能留档。原始时间戳不改。缺少时区时在写入前报错，不采用宿主默认时区。见 test_custody。

B8、C4、C5 程序与本地计时。运行 `python -I -B scripts/inspection_cost.py` 在内存库生成 730 个模拟巡检日。与按事件号读取最后一条的实现对比，旧实现取最近一条要解析 730 条巡检，现只解析一条。查询完整历史仍返回全部记录。两种方法在同一库交替先后，每种预热两次并各测 24 次无写入的静默巡检。此次云端中位数分别为 3241.2 和 195.3 微秒。只替换最近记录读取方法，结果随负载而变。不能代表真实两年运行、异机恢复、成员速度或本人节时。

X2 单列，未取得真实静默比较成绩。原四对外部流程慢约 22.5%，保留通常流程。

## 0.70 · 外部收件箱的长编号

[Google 官方 IMAP 扩展示例](https://developers.google.com/workspace/gmail/imap/imap-extensions?hl=en)给出 X-GM-MSGID 为无符号 64 位整数，公开示例为 1278455344230334865。它是消息编号，不承诺递增。未连接邮箱。旧版按本机编号上限拒绝该值。在 Node 中分别对它与加一的合成对照转 Number，两者都显示 1278455344230335000。现在从 Python 整数转十进制文本，跨导出恢复仍可分别结清。没有根据相似写法改写编号。

C3、C4、C5 程序检查见 test_connect。无效行不能留下前半批待办，后续负责人不存在时本批巡检和通知一并回退。保留原事务已成功部分。仍需真实宿主映射、长时间送达记录和异机复核。未新增模型或个人成绩。X2 未取得真实静默比较结果。

B8 本地开销对照。在 0.69 与 0.70 分别对空库 setup 两位成员后开启 SQLite set_trace_callback，调用一次 sync，输入为编号 42、两位负责人交替各出现 50 次。仅统计调用期间语句，两版均新建 2 项，结清 0 项。SELECT 从 331 次降到 37 次，全部语句从 334 条降至 42 条。此为重复输入的程序开销，批次暂存消耗内存，不能推算真实端到端耗时。历史四对慢约 22.5%，保留通常流程。

## 0.69 · 同一个版本名再次出现

[Debian 12 公告](https://www.debian.org/News/2023/20230610.en.html)和[Debian 13 公告](https://www.debian.org/News/2025/20250809.en.html)分别写明稳定版为 bookworm 和 trixie。两次 stable 标签相同，不能证明工作范围相同。公告只支撑版本别名的变化，下面的预算和项目切换是合成对照。

A1、B2、B8。在隔离库为 stable 确认每天 23 分钟，同版推进阶段仍适用。切至 testing 再回到 stable，导出再恢复。旧版重新带入 23 分钟。现在按项目事件编号区分连续的版本记录，成员摘要转为待复查，计划和提问不能选旧值。本人另行确认 11 分钟后才采用新值。见 test_owner 和 e2e_owner。相比 0.53，回到旧名不再自动恢复。即使确实回到相同内容，仍须核对一次。没有在项目内记录的变动无法区分。

仅覆盖项目时间预算。X1、X6 未获得真实对照或个人成长证据，未实测节时，四对慢约 22.5%，继续通常流程。

## 0.68 · 先归档结论再撤回出处

[PEP 558 的撤回说明](https://peps.python.org/pep-0558/#pep-withdrawal)与[最终版 PEP 667](https://peps.python.org/pep-0667/)都记录了替代关系。旧提案可以说明历史设计缘由，不能用来证明现行行为。以此构造隔离库，登记一次复用与一次派工，归档结论，导出再恢复，然后预览撤回旧材料。旧版返回空列表，现显示两项使用的编号与已归档路径，不计作在用结论，不恢复权限。

A3、B2、C5、C6 增程序证据。test_withdrawal_impact 另核对结论替换、旧授权失效、撤回后禁用和隐私。e2e_knowledge 检查三种宽度、取消和重开。X5 单列，未验证成员独立判断新旧规范的适用范围。没有真实个人成长或节时数据，保留通常流程。

## 0.67 · 会商依据开头的单位

[NIST 前缀表](https://www.nist.gov/pml/owm/metric-si-prefixes)给出 M 为 10 的 6 次方，m 为 10 的负 3 次方。[单位表](https://www.nist.gov/pml/owm/metric-si/si-units)列出摩尔符号 mol。两个前缀相差十亿倍，可另在有 SymPy 的环境中用下式核实。产品不依赖该库。

```sh
python -c "from sympy.physics.units.prefixes import PREFIXES as p; print(p['M'].scale_factor / p['m'].scale_factor)"
```

在三席会商中分别给出 `Mmol/L = 2`、`mmol/L = 2`、`mmol/L = 2`。旧版按普通句首大写处理，八个符号对照均误合并。现在揭示前不展示，揭示后保留第一席与第二席原文差异，仍提示后两席可能同源。不同判断共引一页仍保留链接行号，差异短摘录不再带出相邻行的网址。普通单词和句末句号按原规则。见 test_response_evidence。仅覆盖指定符号，不作单位换算或事实判定。原有 104 对写法仍须逐一核实。

B1、B5、C6 新增程序对照。X3 缺成员主动提出质疑及后续取舍，X5 缺真实迁移。没有新增模型或个人成绩，仍用通常流程。

## 0.66 · 连续三次登记后的延迟复测

独立题材取自 [IANA 时区数据库](https://www.iana.org/time-zones)，云端 tzdata 2026c。执行以下命令查看跳变前后一秒。按当地日期，伦敦 2024-03-31 前拨一小时，豪勋爵岛 04-07 回拨半小时，卡萨布兰卡 04-14 前拨一小时且 isdst 从 1 变成 0。UTC 日期可能与当地不同。不能用夏令时标志直接推算位移。

```sh
zdump -v -c 2024,2025 Europe/London Australia/Lord_Howe Africa/Casablanca
```

B9、B10、C6 程序检查。以三个不同边界为题，在隔离库模拟同一时刻每隔七天登记一次。原来第三次刚登记，第一组仍提示从第二次复测，提交会被拒绝。现在保留两组历史，七天后只有第三次能继续。test_learning_evidence 还检查前两次先后超出 180 天时最近记录仍可用。e2e_evolution 检查历史入口、最新入口和取消不写入。

X6 单列。真实时区事实可以复核，练习时间和作答凭据为合成，未证明见题独立性、保持或能力提升。四对效率结论不变。

## 0.65 · 同一接口在不同版本的适用范围

[Python 3.13 os.path.isabs 变更](https://docs.python.org/3.13/library/os.path.html#os.path.isabs)明确 Windows 下单个起始斜线的处理改变。分别使用两版解释器执行以下命令，明确使用 Windows 路径模块，无需读磁盘或更改系统。

```sh
python -c "import ntpath,sys; print(sys.version.split()[0], [ntpath.isabs(x) for x in ['/records','C:/records','records']])"
```

云端 Linux 原生解释器实测 3.12.14 返回 True、True、False，3.13.5 返回 False、True、False。后两项是未变化的对照。未在 Windows 实机运行。

A3、B1、B3、C6 增加程序依据。旧版核对 3.12 时收到 3.13 观察仍可按过期页面保存。现在核对窗口可展开各版的观察、核查方式和影响，新观察到达后须重新打开核对。不同主题或来源不干扰。原版结论仍可能适用，不按版本号替换，不更改已有计分。见 test_allocation 及 e2e_evolution。X3、X5 仍缺真实质疑和迁移。两版运行结果只能说明接口变化，不能证明成员会自行发现变化或本人已掌握。四对慢约 22.5%，继续通常流程。

## 0.64 · 引文中的方括号

[RFC 1952 第 3 节](https://www.rfc-editor.org/rfc/rfc1952#section-3) 的 `[2] ISO 3309` 为书目，[第 8 节](https://www.rfc-editor.org/rfc/rfc1952#section-8) 的 `unsigned long crc_table[256];` 是数组声明。把这两行作为问题或一条编号恰为 2 的材料，再按原行加引用标记。旧版误报引用了材料 2 且缺材料 256，两种来源均复现。现在分开显示原文标记。引文外若另写 [2] 和 [256]，仍分别匹配和提示。改数、只引片段、未选择的材料、单独编号、独立诊断提示均不能借此豁免。见 test_revision 与 e2e_revision。

A3、B1、B5 只增程序辨别依据。X3、X5 仍需独立质疑与跨域迁移表现。页面展示使用合成回复，不计模型或使用者成绩。未标记和转述仍可能误判。没有四对原始时间线，不改变效率结论。

## 0.63 · 逐件耗时与并行等待

B8、C6 的[离线复核](receipt-review.md)增加真实本地并行窗口与程序反例。旧版面对累计 20 → 16 秒、在途 10 → 16 秒的合成对照仍建议进入复核。现在保留两种口径，方向不一致继续通常流程。以 5 个刻度的全部三段组合逐刻枚举作独立对照，包括空段、嵌套、相接与空档。四对慢约 22.5% 仍有效，无法断言并发、返工或模型造成。X1、X2 单列，未新增真实反事实或静默比较成绩。未测个人成长。

## 0.62 · 相同延误时长的不同适用条件

[欧盟铁路旅客权益指南](https://europa.eu/youreurope/citizens/travel/passenger-rights/rail/index_en.htm) 中 “60 minutes or more” 出现在到达延误、出发或到达延误、错失接续等不同段落。可在页面内查找并对照各段主语。0.61 仅给首行和次数，无法直接区分每处条件。现在用原题行号和行内位置逐处查看，不据此判断权益或用户安排。同行多次、表情字符和换行见 test_budget_review，切换与高亮见 e2e_evolution。

另用 Intl.NumberFormat 将已知输入 1.6 保留两位小数，法语和阿拉伯语环境可分别写成 1,60 和 ١٫٦٠。旧版在含分隔符的时长及尾数匹配对照中有六处失败。现在遇到这类歧义保留写法，暂缓计时，不能用尾段证明引文。未逐项核实的 104 对仍不得替换。

A1、A2、B1、B8、C6 增加程序复核依据。X3、X5 单列，仍缺成员主动质疑、真实迁移与反例。没有真人独立判读或节时数据，不能计人成长或模型成绩。保留通常流程。

## 0.61 · 无障碍规范中的行引用

A1、A2、B1、B8。[WCAG 2.2 第 2.2.1 条](https://www.w3.org/TR/WCAG22/#timing-adjustable)中，延长时限选项要求至少留 20 秒供操作，另一项例外适用于时限超过 20 小时。对象不同，不能互换。参照 [CommonMark 0.31.2 §5.1](https://spec.commonmark.org/0.31.2/#block-quotes) 对照带标记的单行引文。

在隔离派工里分别把这两句放入题面第二行。答复用大于号逐字引用一行，另写当天校对 12 分钟，假设每日上限 30 分钟。0.60 分别算出 12.333333 和 1212 分钟，前者产生标注不一致的经验，后者误报超时。现在定位到原句并保留标注，待核对，不自动生成失败经验或判通过。另测重复行、改变数字、行内比较、缩进、引文外超额和混合引文。[派工](../tests/test_evolution.py) · [反例](../tests/test_budget_review.py) · [浏览器](../scripts/e2e_evolution.py)。X5 单列，仅有跨领域程序对照，未测真实成员独立迁移。没有真人成长结论。

## 0.60 · 引用比赛时间的练习计划

A1、A2、B1、B8。[IFAB 比赛规则第 7 条](https://www.theifab.com/laws/latest/the-duration-of-the-match/)的 7.1 规定常规两半场各 45 分钟并列有缩短条件，7.2 规定中场休息不超过 15 分钟。两段规定的对象不同，不能相互替换，也不能直接推算个人练习用时。

[派工对照](../tests/test_evolution.py)把 7.1 的短引放在题面第 2 行，虚构当天练习 20 分钟、本人上限 30 分钟。0.59 把两数相加得到 65，判超时。现在给出第 2 行并保留复核标注，暂缓判断。7.2 的中文摘述另查未定位分支。引文未生成失败经验，不自动通过。引文外另有真实超额或上限不符仍可查出。见[反例](../tests/test_budget_review.py)、[浏览器](../scripts/e2e_evolution.py)和[表达范围](learning-review.md#区分题面引文和本人计划)。未测真人习惯、真实成员表现和迁移能力，X1–X6 不变。

## 0.59 · 副本校验跨过派工期限

C3、C4、C5。[Python 时钟文档](https://docs.python.org/3/library/time.html#time.time)指出系统时间可能往回调。对照[实际恢复代码与隔离时钟用例](../tests/test_handoff.py)。使用本地临时库生成派工备份，不发给任何成员。0.58 在期限前一秒验证、到期时复查同一份文件，会把撤回数量的变化误当成内容改变。另一例恰在到期时恢复，随后测试时钟回拨一秒，任务重新出现在可领列表。选用的时间依据到期也会导致类似问题。

现在独立核对导出内容和本次撤回数。恢复为过期或依据失效的派工留下停用记录。回拨到期限前不把任务显示成已观测的超时，也不再开放领取。跨重开与二次恢复核对停用记录没有重复。仍保留已验收成果的正常复用条件。测试只覆盖隔离恢复路径，未实测设备校时、真实宿主或长期运行。没有真人成长或 X1–X6 的新增验收证据。

## 0.58 · 复制中途换版与回退

C5、B2、B9。[Python os.replace](https://docs.python.org/3/library/os.html#os.replace) 说明同一文件系统替换路径的行为。隔离库实际导出春季、秋季两个项目版本。在首次校验后用第二份原子替换同一路径，0.57 虽拒绝试用，失败目录下仍有秋季数据的 rollback.jsonl。现在先核对临时复制件，内容变化或损坏均不发布。另测不支持硬链接的路径及模拟复制中断，见[失败与重试](../tests/test_integration.py)。不能保证断电或文件系统损坏时的恢复，原始导出仍要另存。

[历史迁移脚本](../scripts/check_upgrade.py)增加 PR #43 原提交的专项对照。完整仓库执行 `python -I -B scripts/check_upgrade.py --handover-python /usr/bin/python3.13`，把参数替换为可信旧解释器路径。省略时同解释器运行。Linux 本机用 3.13.5 调用 0.45，另用 3.12.14 运行本版。两个版本同名练习及手工构造的两条提醒在本人视图保留，项目上下文只含第二版对应项。试用库成员通道关闭。回退到 0.45 后原状态和导出校验一致。只使用合成记录，未触及日常安装，仍缺异机和跨操作系统验证，不证明真人能力成长。X1–X6 单列不变。

## 0.57 · 耗时先累计后显示

B8、C6、B12。[本地 Git 记录、算法反例与误差界限](receipt-review.md#核查亚毫秒差额)。0.56 把 352 和 410 微秒均计作零。现在差额为 58 微秒，逐种剔除材料也保留精度。合成三对曾误建议复核，现保留通常流程。隔离命令行核对原库未变、输出不含私有原件。未获外部原件，无新增真实模型或人成长证据，X1–X6 不变。

## 0.56 · 通用练习与项目练习重名

[GNU 日期转换](https://www.gnu.org/software/coreutils/manual/html_node/Date-conversion-specifiers.html)区分公历年 %Y 和 ISO 周年 %G。[Python 日期文档](https://docs.python.org/3/library/datetime.html#datetime.date.isocalendar)可核对周历规则。分别用 `date --date=2024-12-30 '+%Y %G'` 与 Python 的 `d.year, d.isocalendar().year` 实跑。2024-12-30 依次为 2024 和 2025，2021-01-01 为 2021 和 2020，2024-06-03 均为 2024。两种年份均可合法引用。

B2、B9、A1。在临时 NIVRI_HOME 中建立 weekly 项目，记录名为 year 的周历练习，再记同名通用公历练习。0.55 的 context 1 --project weekly 及 agent 1 输入 `{"op":"context","project":"weekly"}` 都只返回后写入的通用方法。现两入口均显示项目方法，省略项目则仍显示通用方法。核对[两种顺序与提醒](../tests/test_learning_evidence.py)。按显式范围选取，未自动判断文字语义、成绩或使用者成长。X6 仍缺未见变式与真人复测。

B8。隔离演示库 seed 后以 SQLite set_trace_callback 记录第 5 名成员查询 field 项目 context。练习表读取由两次减到一次，SQL 总量由 31 降至 30。无需改写历史。真实四对耗时结论未变。

## 0.55 · 两个项目的同名练习

[Python round](https://docs.python.org/3/library/functions.html#round) 在等距时选偶数，[ECMAScript Math.round](https://tc39.es/ecma262/multipage/numbers-and-dates.html#sec-math.round) 选择靠近正无穷的整数。实跑 Python 的 `[round(x) for x in [2.5, -1.5, 2.25]]` 得到 `[2, -2, 2]`，Node 的 `[2.5, -1.5, 2.25].map(Math.round)` 得到 `[3, -1, 2]`。同名不表示同一规则，不交换答案。

B9、C4。[隔离复现](../tests/test_learning_evidence.py)用同一成员的两个项目分别记名 round。模拟第 8 天，旧版较晚到期的第二项遮住第一项。修复后第 8 天仅第一项提醒，第 15 天两项各一条，重复巡检不增加。通用练习单列，改版后不为旧版新发提醒。已生成的历史待办仍需本人处理。[浏览器](../scripts/e2e_evolution.py)核对项目、版本、编号及窄屏布局。未跟踪真实漏报、使用者复测和 X6 迁移。

B8 程序开销。在 0.54 与本版分别对空库调用 demo.seed，随后用 SQLite set_trace_callback 记录一次 team.tick。六成员样例读取 practice 从 6 次到 1 次，增加一次 project 读取，总语句从 71 到 67。此结果不代表耗时或使用者效率。四对外部比较仍慢约 22.5%，保留通常流程。

## 0.54 · 练习方法与提醒的适用范围

B9、B2、B10。[Python 3.14 的 PurePath.suffix 变更说明](https://docs.python.org/3.14/library/pathlib.html#pathlib.PurePath.suffix)可与两个解释器直接对照。分别运行：

```python
from pathlib import PurePosixPath
print([PurePosixPath(x).suffix for x in ("note.", "note.txt", ".note")])
```

CPython 3.13.5 输出 `['', '.txt', '']`，3.14.10 输出 `['.', '.txt', '']`。仅首例变化，两种结果各有版本依据。相同材料不能再算新题。

[隔离复现](../tests/test_learning_evidence.py)把旧版方法存为虚构练习。0.53 更换版本后仍在成员画像里显示原方法，巡检后的提醒还把练习名带到其他项目。现在按项目和版本筛选画像，按练习名称和原记录编号筛选提醒。本人仍能查原记录。同名前缀的普通通知保留。同一项目重用同一版本名仍无法区分轮次。模拟八天只检查程序行为。X6 单列，仍缺真人延迟复测和未见变式，未判定能力提升。

## 0.53 · 时间记录的版本范围

[PEP 719](https://peps.python.org/pep-0719/) 和 [PEP 745](https://peps.python.org/pep-0745/) 分别给出两个版本的发布日程。另查正式发布页 [3.13.0](https://www.python.org/downloads/release/python-3130/) 为 2024 年 10 月 7 日，[3.14.0](https://www.python.org/downloads/release/python-3140/) 为 2025 年 10 月 7 日。月日相同，年份与版本不同。发布记录可核对日程，不能推算个人投入。两组资料均来自 Python 项目。

A1、B2、B8 的[隔离对照](../tests/test_owner.py)用虚构的每日 30 分钟。0.52 更换版本后，计划与提问不带旧值，成员 context 却仍把它列为有效。现在 context、recall 和时间面板都提示待核对。同版本继续有效。另行确认 15 分钟后，原值归档，回到原版本也不恢复被替代的值。未替代且仍在有效期内的同名版本无法区分不同轮次。[浏览器检查](../scripts/e2e_owner.py)覆盖不预填、不估天数和本人重新确认。仍缺自然表达下的误写率、真实时间收益及长期成长。X1–X6 无新增验收。

## 0.52 · 共同网页

[2025 年 9 月 17 日美联储声明](https://www.federalreserve.gov/newsevents/pressreleases/monetary20250917a.htm)和[会议纪要](https://www.federalreserve.gov/monetarypolicy/fomcminutes20250917.htm)均可查到决定下调 1/4 个百分点，异议希望下调 1/2 个百分点。两文同机构，不能作为两次独立判断。两数适用对象不同，均保留。

隔离圆桌第一席填决定，下一行填声明网址。第二席先填同一网址，再写异议。第三席仅引用纪要。0.51 未提示共同网页。现在揭示前隐藏，揭示后指向第一席第 2 行和第二席第 1 行，未代为决定。整段相同不重复提醒。见 [位置与反例](../tests/test_response_evidence.py) 和[浏览器检查](../scripts/e2e.py)。B5、B1 仅获程序证据。X3 仍缺实际主动质疑与处理结果。未测人的成长，仍沿用通常流程。

## 0.51 · 出处和使用位置

B3、B8、C6。[RFC 3986 §4.3](https://www.rfc-editor.org/rfc/rfc3986#section-4.3)定义 absolute-URI。[RFC 9110 §8.7](https://www.rfc-editor.org/rfc/rfc9110#section-8.7)在 Content-Location 中使用它，[RFC 9112 §3.2.2](https://www.rfc-editor.org/rfc/rfc9112#section-3.2.2)在 absolute-form 中使用它。两份规范各有指向原定义的语法引用。附录重印同一语法不能单独证明另一次应用。

隔离库使用上述公开位置和虚构的投入时间。0.50 仅填原出处也计作采用。0.51 对已采用且凭据逐字等于本条来源的记录暂缓计分，保留历史。分别填写上述两处使用位置可计两条，两次填同一处则均待复查。未采用仍保留失败记录。不同说法、别名、额外说明或有意改写仍可能漏过。即使文字不同，也须人工核对使用事实。系统不推定引用错误，不判定两项工作的作者独立性，不自动调整时间。

[分配检查](../tests/test_allocation.py)覆盖更正、过期表单、重复凭据与重开。[浏览器](../scripts/e2e_evolution.py)核对保存提示与补充位置。没有真实成员或本人的收益结论。

## 0.50 · 标识与来源

A2、A4、B12 的程序证据见[候选复核](../tests/test_locator_trial.py)和[引用提示](../tests/test_plugins.py)。同一完整 DOI 的不同表示不能跨训练与保留材料重复计数。既有计时、采用和成长记录未改变。

X5 单列。[公开资料对照](locator-trial.md)把论文中选出的去前缀方法带到软件和遥感。软件一组识别正确，遥感两组中区分了版本，漏掉了大小写变体。保留失败，未采用。此为程序迁移反例，未验证真实智能体能否独立迁移方法。

## 0.49 · 连续任务的结束状态

B7、C4。[运行时回归](../tests/test_model.py)在事务提交后立即核查任务槽是否仍可被误读为忙，并验证两条获准的合成任务各自留下回执。仅在最终写入时与下一次提交互斥，推理本身不占这把锁。仍需长期真实调度、取消与超时观测。

## 0.49 · 来源修订与复用历史

A3、A5、B2、C3。[NIST 千克沿革](https://www.nist.gov/si-redefinition/kilogram)记载旧定义使用国际千克原器，[BIPM 基本单位](https://www.bipm.org/en/measurement-units/si-base-units)说明新定义固定普朗克常数的数值。历史叙述仍有适用场景。仅当用途为当前定义且依据明确被修订，才停用该旧结论。

将两条资料依次写入隔离项目，使用虚构用途和凭据。更正后无法再次复用旧结论，原先的使用记录仍可追溯。修复前，成员查询历史会看到本人登记的用途和凭据。修复后同库命令行核对，本人可查两条，成员查不到这两条。成员上下文也不列出关联结论的待查编号或对应提醒。授权派工和本人核对保持原样。

[回归](../tests/test_project_knowledge.py)还核对同名同版的普通记忆、已归档的共享来源、来源缺失和恢复后隔离。这是协作接口的范围控制，不提供操作系统级隔离，无法收回过去已读的数据。未实测成员是否会主动更新知识或节省交接时间。

## 0.48 · 不同日期的同一时区

A3、B3、B8。[IANA 2025a 变更说明](https://data.iana.org/time-zones/tzdb-2025a/NEWS)记录巴拉圭在 2024 年 10 月调整后不再季节性拨钟。用系统时区库 2026c 的 Python ZoneInfo 及 Node Intl 2026e 分别换算 America/Asuncion。7 月 1 日 12:00 UTC 在 2024 年是当地 08:00，在 2025 年是 09:00。可用 `TZ=America/Asuncion date --date="2025-07-01 12:00 UTC" "+%F %T %z"` 并换年核对。两个运行时共享时区资料的上游，不能计作两份独立判断。这里仅核查时间换算。

在临时库将两条读数关联到同一时区数据版本。先记录第一条和合成的采用结果，再补第二条。0.47 仍接受旧表单。0.48 暂停用旧结果推荐分配，拒绝缺少或带错补充编号的提交。本人可在团队设置里对照当时的投入、凭据和两条观察，再决定是否仍适用。不同版本分列，版本标签没有替代或撤销的含义。旧副本不执行新检查。

[分配回归](../tests/test_allocation.py)覆盖同秒追加、跨版本、重复凭据、旧记录与再次核对。[桌面与窄屏](../scripts/e2e_evolution.py)使用合成数据。关联编号不能证明实际阅读、成员能力或真实节时。

## 0.47 · 同一版本下的不同观察

A3、A5、B3。独立检查命令 `dpkg-query -W python3` 在本次 Debian 环境得到 3.13.5-1，`/usr/bin/python3 --version` 得到 3.13.5，`python3 --version` 得到 3.12.14。包目录说明系统安装版本，不能证明默认解释器相同。把这两条实际读数写入临时库的两个测试席位，来源和版本固定为这份包记录。0.46 第二次返回重复，第二席历史为空。0.47 保留两种路径的结果，仍仅有一份探索材料。

[回归](../tests/test_allocation.py)覆盖原样重放、不同检查、跨成员历史隔离、重新打开、新版本及拒绝补充编号计分。[浏览器](../scripts/e2e_evolution.py)覆盖本人展开核对。来源按输入文字匹配，不推断同义、事实真假或观察独立性。真实成员能否发现差异并让另一人避免误用仍缺证。X5 仍需要独立跨领域任务。

## 0.46 · 双处引用

B5 程序证据见[回归](../tests/test_response_evidence.py)。在本次 Linux 环境，`type -a git` 显示默认命令优先使用 /usr/local/bin/git。`git --version` 返回 2.56.1，`/usr/bin/git --version` 返回 2.47.3，`dpkg-query -W git` 的包版本为 1:2.47.3-0+deb13u1。包记录只能佐证系统安装，不能替代默认命令的读数。重新核对时以当时路径为准。若题目要求照录系统版本，照录正确也可能与题面相同。真实环境读数与合成圆桌分开，不计成员成绩。

B8、C6 的[回执复核](receipt-review.md)补充分段持平条件，属于程序验证。效率判断仍保留通常流程。若同口径总耗时比为 1.225，新流程须削减自身耗时约 18.37% 才能持平。仅凭汇总无法归因或推算每对节省时间。需原有分段计时、同质量和返工记录才能复核。X1、X3 仍缺实际反事实对照和质疑后取舍，其他验收条件不变。

## 0.45 · 题面与原始依据

B5、B7、C3、X1、X3、X4 追加[原文定位和反例](../tests/test_response_evidence.py)、[圆桌](../scripts/e2e.py)和[派工](../scripts/e2e_handoff.py)。揭示前不得显示共同判断和依据。检查整条答复、引用、相近数字、符号、大小写、原行号以及重开后人工决定。任务仍需独立复核。改写、简单短答和同源信息改序可能漏过。是否减少误采与返工需另对照。

## 0.44 · 检验补充的计量条件

A2、A4、A6、B6、B12、C5、X1、X3、X5 追加[计量回归](../tests/test_quantity_measurements.py)和[交互对照](../scripts/e2e_evolution.py)。零读数须显式开启。未知输入、零除数和旧来源不得作为可用的新证据。出现反例后补充观测可重新猜测适用条件。重复的 A、B 即使改变 C 也不能混入留出检验。新一批有错就停止。需另核对观测是否独立、换域后遗漏的条件、完整成本和真实复用，未验证团队提速或本人学习。

## 0.43 · 起止时间不能从复核里消失

A1、A2、A6、B5、B7、B10、B12、C2、C3、X1、X5。旧答复中的中文起止时刻被漏掉，即使独立复核刚好标对余下的分钟，也须暂停。恢复后再查。只给无重叠、同一天且逐行完整的时段清单计算占用，一项即可。重叠、跨日、空表或混入其他文字不提供部分结果。清单与正式时间依据、历史审批和本人实做分开。[故障与边界](../tests/test_clock_ranges.py) · [交互](../scripts/e2e_handoff.py)。自然语言漏报和误报、实际负荷、跨任务团队表现和长期本人收益仍待验。

## 0.42 · 位置、证据和线索分别核对

A2、A4、A6、B5、B6、B12、C5、X1、X3、X5 加测 [同位置矛盾与错指](../tests/test_witnesses.py)。[对应方法](link-lab.md)须拦下跨行的唯一标识冲突，不用重复编码当作附加凭据，线索另行给判据。错误线索不能获得通过。保留缺失、歧义、训练复用和只换一列的反例。不同字段本身不能证明来源独立、可以执行或需要替换旧方法。仍须在未见任务中验证质量与总投入。

## 0.41 · 从语法结构推导可检查的字段

沿用上述原始要求和反例。A2、A4、B6、B12、C5、X1、X2、X5 增加[可复核对照](relations.md)和[失败测试](../tests/test_import_scan.py)。候选须与常规遍历在源码位置、多重导入、全部边和答案上相符。不完整的语法说明只能回退，缺失一轮、旧方法的预测或只比答案都不能证明通过。个人材料、不同项目与运行时、动态导入、团队效率与独立成长仍待各自验证。

## 0.40 · 有边界的工具推导与复核

- A2、A4、A6、B3、B6、B12 见[程序生成](../nivri/quantity_program.py)、[预测与反例](../nivri/quantity_lab.py)。在有限表达式内搜索。观察到完整单位仍被独立判据拒绝时，提出补充独立读数的实验。输出只用于对照。
- C5、X1、X2、X3、X5 见[反例](../tests/test_quantity.py)和[手动核对](quantities.md)。不能复用旧输入、悄悄改参考、让净收益掩盖退化，或在恢复后复活预测。退回原法保留负例。相同来源的不同编码、判据的真实独立性和新增条件的可得性仍需人工核实。
- 程序核验保持合成数据与真实记录隔离。未凭本项给成员记能力、给本人记练习、提升权限或改变 S、T、L 层级。

## 0.39 · 不同输入、重复观测和事前分歧

[留出与反例](../tests/test_replication.py)覆盖旧输入换成员、旧材料与独立对照重叠、标点与单位变化、重复反证、同题跨成员一起移除、漏报登记冲突及预先冻结的相反预测。结果抢先到达、过期或撤回都不能获益。[工作台](../scripts/e2e_evolution.py)在桌面与窄屏展示现有任务和彼此矛盾的预测，拒绝后没有新派工。收到回信只支持检验派工状态，答复正确性、成员改进和个人成长分别验收。

## 0.38 · 登记与读回的反例

[登记检查](../tests/test_readback.py)区分同一凭据在不同阶段的结果、检查后过期、事务回滚、旧事件冲突和重新打开后的读回。相同摘要不能掩盖原件变化，缺少有效授权不得读取结果。独立数据库核实每种提交结果。[浏览器](../scripts/e2e_profiles.py)验证不同断线位置、手动恢复与不自动重复登记。合成输入只验证本机程序，不证明外部投递、人工判断或真实收益。

## 0.37 · 历史成本、预测与纠错

[回归](../tests/test_forecast.py)覆盖同一报告多次出现、内容重用、时间错位、无指纹、方法切换、超出规模、实际退化和错过机会。只以同一工具同类任务的先前报告判断最新批次，单组反证和质量问题保留否决权。小样本不足时保持安静。只读打开与[窄屏复查](../scripts/e2e_evolution.py)不写入采用或派工。历史摘要来自本机文件，不能自动证明独立性、正式效率提升或个人能力。[实验复现和撤回](relations.md)。

## 0.36 · 从执行路径到行为反例

[路径观察](../tests/test_impact.py)只在完整、无跳过的隔离回归上产生建议，缺失路径和代码范围单列，不跳过任何发布检查。[反例生成](../tests/test_boundaries.py)从可观察决策探索字段依赖，用正常标签挑战过强归一化，故障不能算作有效拒绝。S4 两条任务与两条凭据各须独立，全角 ASCII 变体不能重复使用，大小写、上标和带圈数字不折叠。历史原件保留，[工作台](../scripts/e2e_evolution.py)提示冲突位置。申报、程序核验和真实采用继续分开。语义同源、未见任务的误报、人工成本和外部协作仍需独立评估。

## 0.35 · 探索分配与单条反证

[探索结果](../tests/test_allocation.py)覆盖同一凭据跨条目重复、全半角重复、大小写独立、同一窗口多次核对、跨窗口复用、过期、调整对单条结果敏感、极端配对与保留原件的纠错。原正例仍要求三组独立记录并按最后结果核对。计分仅产生建议，使用率不能代替长期价值或实际节时。 [目录反例](../tests/test_roster.py)覆盖身份、后端、停用、重复与费用缺失。

## 0.34 · 自动发现与工程方法试验

[失败线索](../tests/test_opportunities.py)覆盖重复任务、旧判断、正常对照、过期、漏报和负迁移。[受限程序](../tests/test_relations.py)穷举小图，核对方向、覆盖、重复索引和改图失效。工作台先预览再保留摘要。真实项目计时、静态依赖覆盖、助手在线表现和本人练习分别核实。

## 0.33 · 按需工具与原有流程

[插件反例](../tests/test_plugins.py)覆盖错仓、断页、时间矛盾、误合并、试题泄漏及越权工具。[例行任务](../tests/test_plugin_channels.py)在模拟传输中只占用一次。保留个人区、旧绑定和不运行插件的常规工作流。真实助手、本人进步和端到端效率仍需单列证据。

## 0.32 · 既有对话与应用编号分开

C1、C3、C5 加测[私聊核对](../tests/test_private_chat.py)和[浏览器](../scripts/e2e_profiles.py)。私聊核对模式下，粘贴的原始对话编号不能写入绑定、导出或网络请求。缺少对应凭据时不能取草稿。私聊模式不开放任何深链，不得交给通用取件或自动登记送达。即使指纹相符，权限、私聊参与人、额外费用、任务独立性和真实表现仍要单独核实。

## 0.31 · 乱序核对与独立复测

B6、B8、B12、X5 加测[对应学习](../tests/test_link_lab.py)。字段分布相同但跨列错位、未见换算、训练身份泄漏、错标、重复目标及只剩一个摘要的跨域退化均不得通过放行。独立判据与方法生成分开。时间须包括发现、适配和进程成本，原件与故意错配分开。真实跨域收益与长期采用仍未验收。[浏览器启动](../tests/test_browser_server.py)须等服务端实际就绪。

## 0.30 · 保留预先授权的原文

B5、C1、C3、X2 加测[原文校验](../tests/test_exact_handoff.py)及[手机和桌面派工](../scripts/e2e_profiles.py)。错误摘要、附加内容、重用旧编号、并发确认均须停止，失败不得写入任务。已编号正文必须在可交接的最后一步保持字节一致。私聊对象、实际开销与到达情况必须另证。此能力不授予发送权限。

## 0.29 · 撤回前查看关联使用

- A3、B2、C3。[程序测试](../tests/test_withdrawal_impact.py)从一条项目证据追到结论、模型提问、派工、非作者复核和已登记复用。复核人未直接选择记忆时也列出原任务。直接与间接同时使用只计一次。更正后再撤回会标明失效的复问路径。同文不同项目、无关派工和未建立的文字关联不参与确认。
- B5、C1、C5。[浏览器流程](../scripts/e2e_knowledge.py)检查桌面和窄屏预览、折叠、取消及两次确认间有变动的情形。打开渠道草稿、领取或新增复核后须重看范围。恢复后仍拒绝复用已撤回依据的成果。预览不含外部地址、其他任务正文或答复。仅支持已登记的引用，不能收回已发送的信息、发现私下复制或认定真人已复核。

- [项目结论冲突](../tests/test_claim_conflicts.py)检查两种登记顺序、过期、更正、撤回与停用。冲突依据消失后，保留的结论需要复核，新确认使用新的记录和派工编号。相同事实、使用期未重叠、角色或范围不同均有正常对照。仅在明确绑定项目证据的结论上按字段判断，不能推断文字是否语义等价。

- C5。[启动器](../tests/test_integration.py)实际绑定本机未监听端口，区分拒绝连接、超时和其他安装占用。[工作台检查](../scripts/e2e.py)保留原有浏览器用例，另用空目录运行启动脚本，确认首次打开个人区，再次打开沿用同一服务。测试截获浏览器跳转，交由独立 Chrome 校验两个地址，没有替用户打开页面。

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

### 单项目工程修订的否决条件

原文档和签名须保留。只改测试、只有模型标签、无法复现的故障、空定位器、区间重叠、无正例、留出没有区分力、来源或项目版本变化均不能直接采用。被反例否决的旧补丁不可在新补丁缺失时回退为可采用状态。模型生成的参考不等于独立签收。经验比较须锁定双方来源、不同目标函数、相同初始观察和预算，单独复查发现的差异。即使选择动作改变也可能没有收益。实现见 [工程入口](../nivri/engineering.py)、[修订](../nivri/refine.py)、[接收复核](../nivri/delivery.py) 和 [方法对照](../nivri/paired_research.py)。

### 公开日期时间包的本地交付

[单次运行](../nivri/autonomous.py) 必须把原版、修改、独立材料、完整内置测试和复装回退分开记录。硬编码年份、仅改单个同义格式、吞掉正常输入、放松验收或漏跑内置测试都不能证明完成。程序识别的同类格式需有正例和反例。公开示例、成员推测和实际运行分别归因。使用已确认的旧方法时保留检索依据、改变的动作和没有增益的结果。已结束但无答案的请求保留原位置，不能重试或记作贡献。见[定向检查](../tests/test_autonomous.py)。

### 公开包的严格编译交付与对照

B7、B12、C3、C6 和 X1、X5 追加 [复验路径](maintenance.md) 及 [回归](../tests/test_maintenance_cycle.py)。候选必须来自预先冻结的目录和预算，排除历史来源、无效回退、仅改测试和语义变化。保留原包严格失败、普通对照、修订包、重新安装原版、上游失败与没有模型贡献的记录。纯工具相同产物更快时不得宣称团队加速。传递操作排序不是通用跨领域迁移。模型和独立评审分别取证，历史运行不得重计。

### Project workbench regression

Enable NIVRI_PUBLIC_POOL only for an isolated personal workspace pointing to a directory prepared by python -m nivri.project_pool ROOT --exclude PRIOR (repeat for all prior scan roots). Select ROOT/pool. Create and import members, bind to one project, preview duties, override a model, check correlation and approve. Pause and resume, change a binding, attempt replay, verify missing receipts never cause a resend. Inspect individual replies and the source diff, original and candidate hashes. Reject missing dependencies, unexercised behavior, changed holdout, broken upstream checks or failed rollback. No suite means sample evidence only. Verify a model switch preserves private method provenance, disables rejected methods, and keeps tool findings separate. Compare fresh projects with fixed roles and models. Separate copies cannot establish independent model providers or a conventional human baseline. Keep all earlier negative cases.

### External destination and source checks

In an isolated personal workspace test explicit HTTPS selection both as default and as a one-off override. Use a synthetic transport. Verify removing configuration, switching a recipient, missing external acknowledgment, demo mode, unsolicited evidence, a redirect, a missing credential and a non-public task all fail closed. Restore must revoke bindings. Only local services may participate in automatic work.

Include every staged archive in the function comparison even if its dependencies prevent assignment. Run the comparison before enrollment and display overlap on previous records. A missing or changed audit must prevent new starts. Inspect the per-member history after switching both models and check that contributions and methods stay with their owners. Missing dependencies, failed or absent upstream tests and conflicting evidence must remain visible.


## P0 · B4/C1/C5 本地开发 · continuity-lab

从 35bd64e 隔离集成两份开发草稿，未改日常安装。添加成员 → 导入模板 → Orca，核对 bot.json 名称与获准的 SOUL.md 职责。Cursor 与 Grok Build 分列，订阅无免费额度证据时仅预览与手动回填。原版缺 Cursor、拒绝 Orca 分离输入。test_connections.py 合成用例验证重启、临时切换、换绑后拒绝旧许可及保留回执。Chrome 导入与本机交接 1440/390/320 通过。未连私人账号，未验证真实额度、新模型能力或平台迁移。下一步验证独立账户指纹和离线重考。回退可用原工作树，不向旧安装写入试验库。


## P1 · A2/A4/A5/A6/B6 · continuity-lab

原先复验后下一张派工单缺少方法引用。现将同项目同字段的有效 S3 反例转成预览中的专项检查，领取时重新核对，回填记录运行、任务、接收成员和回执。独立复核且本人验收才计入 accepted。失败停用，回到普通字段约定。合成试验覆盖跨成员和反例，未验证真实返工减少。未授予 S4。下一步补独立项目血缘与实际执行环境证明。回退到 789363e 时隔离新任务库。


## P2 · A3/B3/C4/X3 · continuity-lab

新增 frontier 本地命令。对两份自行选定的公开索引核对稳定版本，冲突时展示两处记录，默认不写入。开发者取回真实 GitHub Atom 和 PyPI RSS，Nivri 在隔离示例项目以假设基线 2.80.0 比对 pydantic-ai，得到共同候选 2.84.0，保留后重试返回同一编号。没有验证依赖关系、上游签名、兼容性、社交授权或研究收益。下一步增加锁文件关联和撤销后的失效检查。原工作树可回退。


## P3 · A1/B9/B10/X6 · continuity-lab

本机新提问可以点选当前成员和项目的练习，自述跟做、独立作答、待复测与延迟复测产生不同引导，仅传策略。合成预览检查了跨成员拒绝、旧记录替换和原文隔离，前端构建通过。未核实用户独立能力或增长。下一步实测到期变式和本人纠错。可取消选择恢复普通提问。


## P4 · B5/C3/X3 · continuity-lab

文字圆桌记录决定后，在决议下选择项目、负责人、执行计划与验收条件。本人确认后生成唯一待办，不开放领取。沿原派工与独立复核流程，本人验收后回显成果。合成 Chrome 1440/390/320 预览及确认通过。麦克风、实时识别、语音打断、真人会议和自然任务效果未验证。下一步接离线音频分段和已播放游标。可返回 9a210cc 原工作树。


## P5 · X1/X2/X5/C6 · continuity-lab

原先换列后丢失已共享的方法。现在只按唯一同名列重排公式，按规范列序防止同一行冒充新证据。至少 22 行时对固定旧方法和从头推导在相同留出集计错。合成用例 6 行均零错，二者持平，未证明迁移收益或团队提速。授权撤回后下游失效。未处理跨域语义与单位映射。下一步用未参与开发的独立自然任务测完整成本。回退到 d051ea7 时使用原试验库副本。


## P4 · 离线中文输入与本地朗读 · continuity-lab

个人区圆桌在配置本机模型后支持分块转写，校对后填入材料、意见或质疑。只朗读已揭示内容，支持取消，不推断已听取。开发者下载并核对固定的 Apache-2.0 中文模型和公开样音。Nivri 实际解码 89784 个 16 kHz 样本，分块输入 0.8 秒出现首段文本。Chrome 文件到编辑框通过，未提交。未启动麦克风，未实测朗读、多人接话、真人首字延迟或词错率。可去掉 NIVRI_ASR_DIR 关闭转写。下一项为获准的新样音与打断测量。


## P0/P2 · C1/B11/X4 二次核对 · continuity-lab

复现并修正临时提问期间暂停再恢复后仍发布旧回复的问题。默认及临时渠道任一版本变化均使迟到的回复过期。考试记录按绑定和连接修订隔离。无复核人时，从项目参与、人数成本上限、绑定范围、渠道类型、暂停状态定位阻碍。只读诊断不增加成员或权限。尚未核验真实账号切换与团队成本。下一步核对首个跨环境实作考题和新配置实测。


## P2 · B3/C4 手动授权的公开巡查 · continuity-lab

增加前台限定轮次的 --public 和 frontier-stop，不携带凭据、不跟随重定向。开发者在临时项目指定 pytest 仓库、包名及假设基线 8.0.0。Nivri 自行读取两处真实公开索引，匹配 pytest 9.2.0，留下一项候选和两份快照摘要。第二次读取前撤销的合成反例通过。未启动后台轮询，未执行新包或调用真实成员。下一步区分同名包与仓库权属、关联项目依赖清单。回退到 a064c9f 可继续仅用离线文件。

## 本地候选 codex/continuity-local · 329c8da

本轮工程状态见[逐项清单](engineering-map.md)。保持 25 项原有否决条件和 6 项增强的证据要求。未发布、未合并，不切换日常安装。退回 35bd64e 的工作树时请使用原有数据库，保持试验库隔离。

- 开发者集成草稿、实现本地投影、检查逻辑和界面，选择样本与划分试验。Nivri 完成公开索引比对、限定公式推导、重排、复用和检查程序生成。没有真实 Bot 派工、订阅推理或本人能力新证据。
- 真实公开材料来自 [UCI Bike Sharing](https://doi.org/10.24432/C5W894)（H. Fanaee-T, 2013，CC BY 4.0）。取日表前 24 条、小时表末 120 条的最后五列，小时表反序排列列名和数值。Nivri 从日表推导出总量约等于两类租赁之和，换列后在首批 24 条小时记录中无错。另留 96 行由开发者执行生成程序并按列含义独立复算，未见误报。故意将副本第 37 行总数加一，程序只报该行。相同 6 行留出集上旧方法与从头推导均为零错。同源、同一数据定义，不能证明跨领域收益、S4 或提速。
- 代码树 b49b9d5ab727bd7ca5bbe3765fd78bc5b61260af 的干净副本执行全套 pytest，附带只读历史发行凭据，1346 通过，无跳过。构建、Ruff、Prettier、review_boundaries、check_recording 通过。15 份浏览器脚本分轮通过，14 份在 a064c9f 等价树，e2e_evolution 在最终树隔离复测。并发负载下出现过隔离进程超时，未放宽时限。111 个历史迁移/回退案例在 807e814 等价树通过。当前代码另验数值研究和公开来源两个试验库的导出恢复。非同一最终提交的完整发布验收。
- 下一处断点为 C1/B11。受控替身已证明换绑及暂停可使旧许可与迟到回复过期。尚需在另行获准的独立账号、免费额度可核实的执行渠道上验证账户切换和新模型盲测，之后再判断真实执行能力。其余开放项包括任意新工具的隔离验证、无预设修法的自主研发、社交权限、主动反证、本人长期作品、自然多人语音与团队全成本对照。


## P1/P2/P5 · 受限程序合成与独立复核 · continuity-lab

本地候选 codex/inductive-research。开发者选择公开包和版本、实现字符编辑搜索空间与验收器，Nivri forge 自行定位编译告警、搜索操作、生成隔离 Python 工具和补丁。25 次公开输入中 6 次因编码、预算或缺少匹配 wheel 中止，16 次未发现可处理告警，3 次交付差异。pydub 0.25.1 搜索 144 次消除 4 条，mistune 0.8.4 旧工具无效，搜索 361 次增加一条规则后消除 1 条。pyparsing 2.1.10 在新项目直接执行已冻结的工具，4→0，无新搜索。复核为隔离 CPython 3.10/3.11 的 AST、编译结果和告警对照及 Ruff F/W 诊断严格减少。离线回放三份补丁一致，pyparsing 去掉第一和第二条规则分别回升 3 和 0 条。只证明历史版本上的受限迁移。未运行上游程序或测试，不代表通用研发、真实成员、用户成长或团队提速。命令 `nivri.py forge PROJECT --expected ID --public PACKAGE [--release VERSION] --library`，同主责显式复用。改用 `--recheck` 替换公开包和版本可离线回放。拒绝升级保留旧版，禁用跨项目复用可省略 --library。下一步验证跨诊断类别的独立收益和真实功能行为。四项合成回归通过。


## P2 · 隔离运行与兼容性候选 · continuity-lab

2492200 干净副本 1350 项通过。新增 `forge PROJECT --expected ID --library --probe RUN` 仅在显式选择时对封存的独立单文件执行原版、修改版、原版对照。mistune 第 435 行在三个入口各一次可比较调用中命中，结果一致。pyparsing 原版和词法修改版均因 AttributeError 无法导入。开发者在看到失败后增加通用标准库子模块检索，Nivri 在隔离环境内枚举并选出 collections.abc，生成独立兼容性候选。3.10 和 3.11 各自跑原入口对照，修改后均完成，标准输出相同，标准错误流分别 0 和 74 字符。两处引用由上游入口覆盖，剩余一处由额外 oneOf 调用覆盖。限定复核，不计新迁移。未执行完整上游测试，未将运行时修复升级为技能。撤回方式为保留原件不采纳差异。下一步在新项目盲测符号迁移，增加独立行为判据。


## 研发候选验收 · 829ed0e · continuity-lab

干净副本全套 1352 项通过，Ruff 检查、格式、离线前端构建通过。最初并行构建和回归发生内存不足，一项 MemoryError 单跑通过后串行全测通过。研究浏览器用例首次填写超时，原样重跑通过，演进与交接 1440/390/320 通过，均为本机测试替身。三份词法补丁与一份运行时完整补丁分别对原件通过 git apply --check。对比旧试验目录的 296 个 wheel 未发现三个同名目标，未排除其他渠道和同源代码。交接目录为相邻 inductive-trials-01/forge，运行时记录 548，mistune 记录 546。公开版本由开发者选定，运行时搜索机制在观察到失败后开发，未证明通用自主选题、任意工具进化、真实成员交互或效率提升。代码未推送，未开 PR。下一次先冻结未见任务的行为判据并在独立来源验证迁移。


## 正式工作流接入 · P0 / P1 / P2 / P3 / P4 / P5 / P6 · continuity-lab

codex/research-workflow 从 2193dd8 接续。项目对话和已确认的会议待办可显式发起公开包研究。通过的差异按实测推进至独立复核，签收前重验产物，复核失败退回并停用方法，团队沉淀独立于个人练习。连续同范围推进保留成员绑定，绑定模型成员可授权本机适配器领取单次复核，未调用订阅。GitHub 与 PyPI 的公开版本巡查可在工作台进程内持续、撤销及重新授权续读。增加独立 18743 入口。1354 项程序检查通过，旧库隔离回放 3 项至待复核，22 项无补丁不推进，原库不变。合成浏览器检查 1440/390/320 及 S4 合成凭据不算真实成长。待修复换绑后 S4 误拒，继续 X3/A6。真实账号、语音、长期运行与完整验收仍开放。


## X3 / A6 · 主张、诊断与受限工具修正 · continuity-lab

面向工作台、成员回件、证据、研究与圆桌接入 scrutiny / incident。数值约束按项目版本、指标、单位和原始来源配对，揭示后比较意见，保留裁决、时间与受邀来源。预测偏差对照偏移与比例假设，旧公式不再自动沿用，study_oracle 独立进程解释生成算式并对照。A6 合成浏览器回归在 observation-rppaz7je，32ms 限制与复算 37ms 在决定前触发；修正后独立检查 7 行、下批复用 28 行、再下批第 28 行反例停用。程序触发和合成输入均非真实 Bot 自发或个人成长。开发者定向修复 S4 换绑误拒，历史依据与领取权限分开，需同一成员、提供方、账号、模型、版本、工具与独立验收，元数据缺失不晋级；不同账号、重复运输回执均不得升级。未连接真实账号、未验证自然语音插话、开放域真伪与真实成员迁移。


## X3、A6、B6/S4 候选核验 · continuity-lab

codex/research-workflow 在 a68f29b、2f397ff 上继续修正。nivri/scrutiny.py 按同版本指标绑定项目决定，排除无关决定，保留事后触发。nivri/handoff.py 和 incident.py 将普通派工的必含项纳入预览、领取、回件核对；清单复述不作回答。同范围另一待办可触发自查，仍漏答后停用。仅检查文字出现，不证明内容正确。合成回归 ../observation-9i3l4jxd 的 conflict.png、incident.png、reuse.png 与 ../observe-final.log 记录决定前复算、替换、复用、反例和第五批仍不恢复。1358 项 Python 回归通过，ruff 和 UI 构建通过，浏览器派工、演进、成员、研究通过，派工覆盖 1440/390/320。Nivri-Research.cmd 对应 18743 独立工作区，回退用 18742 原入口，代码基线 2193dd8。无真实成员签收、私有迁移或实证 S4。下一步用新来源且获准的任务检验开放式漏项、真实成员主动反证、跨项目复用与退化率，不复用旧名额。
