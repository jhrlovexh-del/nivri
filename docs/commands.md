# 接口与验证

所有示例都在项目根目录执行。先用独立的 NIVRI_HOME 做测试。系统 Python 可运行核心命令。界面需要 README 中的虚拟环境和前端构建。首次打开个人区会建立空团队，想用 init 预置成员须先初始化。

```powershell
$env:NIVRI_HOME = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
python -I -B -X utf8 nivri.py init --names Ada Lin --goal "交付可复现的程序"
python -I -B -X utf8 nivri.py context 1
python -I -B -X utf8 nivri.py agent 1 examples/plan.json
python -I -B -X utf8 nivri.py run examples/fact.json
python -I -B -X utf8 nivri.py context 2
python -I -B -X utf8 nivri.py tick
```

## 数据约定

run 接收一个 UTF-8 JSON 文件或标准输入，返回一份 JSON。成功写入时的 id 是追加记录编号。失败时整次命令回滚。key 是同一对象跨版本稳定的短标识，role 是成员编号。日期按带时区的时间戳记录。字符串须非空，单字段上限 1000 字，key 上限 100 字，长材料用本机定位符。验收和来源由人核实，切勿粘贴口令、令牌或未授权内容。下面为一条本地命令的输入。

```json
{"op":"plan","role":1,"kind":"critical","mode":"collab","contributors":[1]}
```

成员走 agent 1 文件名 或相同格式的标准输入。role 可省，填了必须匹配。这个入口按 nivri/connect.py 限制操作。没有代替用户做决定、标记本人能力、发考试、改成员、改变共享范围和确认工具成熟度的权限。已有宿主的只读或授权限制仍然有效。run、网页和数据库文件属于本人操作面，使用同一系统账号的程序能直接访问它们。严格盲测请在隔离账号或独立机器只传题面，收齐答案后再由本人评分。

## 本机执行

[模型接入](model.md)为可选功能。运行时的预览、确认、取消只在工作台的本人操作面提供。通用 run、agent、plan 和后台复盘都不会自动发送问题。对话回执独立于项目证据与验收。

## 日常使用

| op | 需要的字段和效果 |
| --- | --- |
| member | name、lens（1 至 6 为视角模板，可重复）。改已有成员时加 role、expected、authority、why，并传完整 mission、question、test 以保留自定义内容。 |
| goal / weights | goal 与 authority。比例用 values 数组如 [60,25,15] 与 evidence，每项是 5 的倍数，和为 100。每 20 次机会给未知方向至少保留一次。 |
| context / soul | role。查看有效记录、待查编号、到期项、建议探索方向与本人练习，或导出该角色的通用职责。 |
| plan | role、kind 取 routine / explain / project / critical / strategy。dispute、consequential 可提高级别，contributors 排除实施者。mode 取 core / collab / routine。返回建议，不派发。附 project（项目键）时仅为本版项目主责返回唯一有效的本人时间预算 available_minutes。可选 max_reviewers 限人数。总时长 max_minutes 和单人预估 review_minutes、总费用 max_cost_milli 和单人预估 review_cost_milli 分别成对传入，费用用统一币种的千分单位。保留原风险等级和缺口，不自动投递。 |
| check_values | 例如 `{"op":"check_values","exercise":{"stage":"both","old":"37","new":"37","mismatch":true}}` 返回无法确定、暂缓。缺值填 null。两值都齐全时，用 mismatch 为 true 标记不可比，只有已确认可比时才省略该标记。按原文逐字核对，不调用模型，不改项目。 |
| signal / resolve | 通知用 role、key、revision、message，可选 urgent 布尔值。结清用 role、ticket、proof。重复版本不再提醒。 |
| reflect | role、period 取 daily / weekly / monthly / term，observation、evidence、next_check。非 daily 补 gap、change、test。 |
| explore | role、key、lane 取 core / adjacent / open，source、version、observation、impact、check。urgent 只在本机提醒。同 key、来源和版本只计一份材料。观察、影响或核查方法不同会返回 explore_note，原样重放去重。通过 history 的 explore_note 查看自己的补充。只有原探索编号能登记 outcome。 |
| outcome | role、key、entry 关联探索编号，used 为是否实际改变行动，spent 为实际分钟，proof 填实际使用或未采用的记录位置。申报已采用但只重复本条 source 时保留原件，暂不参与分配。不同成果可以引用同一出处。每项取最后一次核对。工作台提交时用 previous 标明当前结果编号（首次为 0），过时则拒绝。命令行可选。核对窗口能展开同 key、同 source 的其他版本，工作台还会提交 source_revision（这组 explore 与 explore_note 的最大整数编号）。若打开后有新观察，刷新重核，不改旧记录。命令行可省略这个跨版本检查。对照不会自动合并版本或认定采用。若有补充观察，须阅读原探索与全部补充，在 reviewed_note 填入该探索最后一条补充的整数编号。无补充时省略。旧结果未关联最新补充时保留历史，暂不纳入建议。统计上次调整后近 180 天的结果，三类各至少 3 项时按每分钟采用数建议挪动 5 个百分点，仍由本人确认。 |
| history | role、key，查该成员相关的项目、复核、技能、试验、练习或成绩记录。成员入口只返回能追溯到可见非项目记忆的复用记录。本人通过 run 可查完整复用历史。 |
| state / tick | 查看本人概况，或运行到期检查。独立命令 status、tick 也可用。 |

## 记忆与能力

以下均需要 role 和 key，recall 可省 key。

- remember 使用 layer、scope、fact、source、confidence（low / medium / high）、recheck、days（1 至 730）。通用命令的 layer 取 identity / project / knowledge / experience / skill。身份需 intent 为 confirmed，并说明 authority。讨论与举例不写。默认私有，shared 为 true 要注明 authority。知识另加 version、limitation。经验另加 cause、correction、regression。纠正同一条时传 replaces 旧编号和 why。retire 同样提供 replaces、why。recall 的 history 为 true 可查旧记录。reuse 带 entry、target、proof，知识记录的 version 必须一致。
- 本机记录关联证据的知识时，在 remember 中同时传 project（项目键）、project_version、evidence_ids（同版本有效证据编号一至八个，不能重复）、intent 为 confirmed、shared 为 false。version 为来源版本。更正时保留项目和范围，重新指定有效依据，并提供 replaces 和 why。recall 和 reuse 要显式给出 project。旧成员命令不读取或修改这些记录。本人可在证据卡打开结论，单份依据可直接复核，多份依据请逐一核对后用本机命令替换。
- 第六种记忆层 user 从 0.4 起仅接受工作台内的本人确认。用「记忆 → 添加记忆」选择「用户」，核对来源、范围、共享对象和复查条件。相同成员、名称与范围已有一条记录时会预览替换。通过「管理个人记忆」可指定原记录更正或停用。导入 JSON、成员命令、项目证据和模型输出中的 confirmed 都不能授权。
- 项目「每日可用时间」单独填写原句、分钟数（1 至 1440）与复查间隔，默认 7 天。按预览时刻计算复查时间。仅负责人查询对应项目的 context 或 recall 时可见，例如 `python -I -B -X utf8 nivri.py context 1 --project p1`。JSON 查询传 `project` 项目标识。到期后转为待复查。旧值可通过带 project 和 history 的 recall 查询。同一版本内跨阶段保留。项目版本不同则暂停使用，不按旧分钟数估算天数。可重新填写并确认，或停用旧记录。按项目事件顺序核对。中途切到其他版本再切回同名版本，即使旧时间未过期也需重新确认。未记录的外部变动无法识别。不能通过 reuse 转到其他项目。
- 工作台的 owner_preview 返回五分钟内有效的单次凭据。owner_confirm 需原变更和凭据，owner_cancel 会使凭据失效。服务只暂存校验摘要和时间，重启即失效。收到确认时重新检查工作区、字段、成员版本、原记录和关联项目版本。未收到保存结果时先查当前记录，避免重复更正。网页只适合可信的本机单用户环境，同一账号下能直接访问应用或数据库的程序仍有操作能力。
- case 由本人给出错误经验编号 entry、prompt、expected、basis。check_case 省略答案可取题，另带 answer、version、proof 可重复判定并留存每次失败。只比较去掉首尾空格的文本，不运行任意脚本。取题与交卷均会重新检查原经验。更正、过期或冲突后，原成绩标为 historical，新依据需要用另一个 key 建题。
- practice 带 actor 为 human、level（0 至 5）、exercise、proof、help、bottleneck、method，可选复习间隔 days 和关联项目 project。独立解释 L2 和 L4 以上要求 help 为 none。L4 另带 counterexample、fix。L5 再加 improvement、teaching。只存实际练习，不拿代理的产物代替个人成绩。成员 context 中，项目练习与对应的复测提醒仅在指定对应项目且版本一致时出现。旧练习仍留在本人历史，缺少项目版本的项目练习不自动带入。指定项目时，同名练习优先显示当前项目版本的最新一条，缺少适用记录才显示通用练习。未指定项目只显示该成员的通用练习。按名称选择不表示判定方法正确。巡检按成员、项目和练习名分别检查当前版本的最新记录。通用练习单列。收件箱注明练习编号和适用项目，历史提醒不会自动结项。
- skill 的每一版都从 stage 0 开始，带 version、proof。1 增加 method，2 增加 procedure、limits，3 增加 tool、tests、rollback、passed 为 true。4 带 receipts 数组，至少两项，每项 task 与 evidence 需分别不同，real 与 passed 均为 true。降级带 reason。所有这些字段仅构成申报。仅内置字段检查器可按[本机对照步骤](skill-check.md)单独核验。其他工具只存定位，不执行提供的命令。
- experiment 带 candidate、baseline、sample、metric、source、risk、rollback、old_ms、new_ms、old_errors、new_errors、cases、safe。可附 old_failed_cases、new_failed_cases 两个整数数组。按同一份固定样本从 1 编号，每份不得重复，长度等于对应错误件数。零错误可省略清单。双方都有错误却缺清单时不能试点，发现新增错项即拒绝。旧记录仍保留，工作台会标出须复查的旧建议，不能直接采用。只有相同样本下至少 3 例、安全确认、无退步且至少一项改善才建议试点。adoption 必须带最新 experiment 编号、choice（adopt / decline / revert）、authority、evidence、followup。复用后再测同 key 新一轮，不自动安装。

## 项目

普通待办仅生成本机记录和通知。请在工作台单独确认[单次派工](handoff.md)。成员端增加 `handoff_list`、`handoff_claim`、`handoff_reply`，不接受本人确认、撤回、验收或复用命令。

所有写入带 role、key。project 带 title、version、goal、contributors 成员编号数组。note 带 expected 当前项目记录编号、kind（note / request / evidence / question / proposal / decision）和 message。advance 带 expected、目标 stage、version、proof。只能逐步前进，回到早期阶段需 reason，不能跳回复核或交付。

工作台 `model_preview` 与 `model_run` 的证据比较使用 revisit 关联原任务编号，compare 指定补充证据编号。evidence 恰好包含原材料与该补充证据，原有编号的相对顺序保持不变。independent 默认为 true，sources_first 默认为 false。请求仍需原成员、原问题、同一项目版本及当前项目记录编号，任何一方材料被替代都会让旧预览失效。judgment 仅从完成的原答文字中读取，缺少明确标签时为空。此入口不向成员命令开放。

补证同样使用工作台的预览和单次确认。沿用 key、expected、role、message，以 revisit 指向上一条任务。除分步核查和判断核查外，必须显式指定 inquiry 和 addition，不能混用 compare、independent 或 sources_first。

- `inquiry: "open"` 只问原题。`inquiry: "plan"` 要求给出补证方法和改变结论的条件。两者都不传旧答。原任务可为普通回答、复问或比较。原材料加上本次选入的证据最多两条。
- `inquiry: "check"` 从前述任一完成的任务继续。发送首次回答与该次补证前答复。若从比较进入，首次回答取比较所引用的原答。后续复核不能继续嵌套。
- `inquiry: "audit"` 与 check 使用相同的起点。省略 protocol 表示自行核验。指定方案时，protocol 仅含 steps、correct、keep、defer 四项，均为非空文字，每项最多 600 字，总共最多 1200 字。不能给其他请求附带方案。方案附在用户消息中，受确认凭据约束，随回执保存。预览不生成回答。两次核验互不引用。见[核验试验](audit.md)。
- `inquiry: "diagnose"` 使用另一种请求结构。revisit 直接指定带 protocol 与新增材料的 audit 任务。允许成功或截断的核验输入，不传该次回复。不能携带 addition、protocol、independent 或 compare。probe 可为 fields、rule、first、history、hidden、direct、compare。fields 的 evidence 只含新增编号，其余为空。fields、rule、direct、compare 必须提供 detail，分别填写行号和字段、已核对字段或核定结果，最多 1200 字。其他步骤不允许 detail。仅 direct 与 compare 可额外指定 choice_only 为 true。
- 分步的 prior_receipt 指向核验，anchor_receipt 和 pre_receipt 分别指向首次和补证前回执。dependencies 用来追踪原材料更正，evidence 只列实际发送的材料。分步记录不能作为下一次分步核查的起点。界面「再查一步」重新引用原核验。详见[对照设计](diagnostics.md)。
- `inquiry: "judgment"` 用 revisit 指定当前项目、版本、成员与模型的一条有效非 judgment 回答。message 传原问题校验关联。evidence 为空，不能夹带其他复问和分步参数。exercise 指定下列任务。只把成员专业提示和本次判断内容发给模型。dependencies 沿用来源回执的依赖，便于追踪间接更正。
  - `{"stage":"relation","old":"71","new":"63"}` 只比较。两值各为不超过 120 字、无首尾空白的非空单行可打印文本，未核定用 null。只有两值均核定时可附加 `mismatch: true` 表示口径不可比。
  - `{"stage":"decision","relation":"不同","order":1}` 只做决策。relation 限相同、不同、无法确定。可选的 order 取 0、1、2，表示决策规则向前轮换几位。
  - `{"stage":"both","old":"71","new":null}` 同时给关系与行动。接受与 relation 任务相同的值和口径字段，还可给 order。不能传入比较结论。
  - 前两项默认先答后解释。可选 `short: true` 或 `reason_first: true`，分别表示只给选项或先解释。两者互斥。任何变动都需重新预览。
- addition 为本轮一条证据的正整数编号，0 表示不增加。evidence 是上一轮完整有序编号列表，若 addition 非零再将其追加到末尾。复核时新增编号必须晚于补证前的回执。发送前仍会检查成员修订、模型标识、项目、版本、问题和材料是否有效。
- 结果里的 anchor 和 anchor_receipt 指向首次回答及回执，revisit 和 prior_receipt 指向上一步。judgment 只读取完成复核的首行。prompt_fragment 提示命中追问模板中的原句或材料标题，可能是合理引用。不会据此自动判分。见[验证办法](inquiry.md)。

更正已采用的项目证据使用 `revise_evidence`。携带原证据的关联成员 role、项目 key、当前项目记录编号 expected、待替代的证据编号 replaces、新正文 message、来源 source 和原因 why。只接受同一项目当前版本内仍有效的证据。新记录用 replaces 指回原文，查询时原记录给出 superseded_by 和 latest。单独写入一条 note 不改变任何旧材料的效力。另见[复问](revision.md)。撤回需在工作台用 owner_preview 预览 withdraw_evidence，给出 key、expected、note 和 why。核对受影响的编号，owner_confirm 会再次检查依赖。取消或过期不写入。旧结论、旧回答仍可追溯。

| 目标阶段 | 额外要求 |
| --- | --- |
| 0 发现 | project 创建 |
| 1 评估 | value、alternative、displaced、why_now、stop、salvage、cost、test、minutes |
| 2 学习 / 3 最小验证 / 4 实现 | 留下证据，改版返回实现或更早阶段 |
| 5 独立复核 | selfcheck、failure_case、assumption、unknowns、artifact。其他非实施者用 review，带 expected、version、claim、counterexample、proof、result（pass / fail / unknown）。 |
| 6 交付 | 仅接受本轮同版本的最新通过记录 |
| 7 能力沉淀 | ability 为交付之后本人为本项目完成的 practice 编号，仅接受 help 为 none 的 L2、L4、L5。L3 跟做保留在练习中。旧记录缺少合格依据时标为 unverified。 |

## 复核提醒的去向

交付后原来的待复核消息曾一直留在队列中。从 0.2 起，state 的 pending 包含仍需处理的事项，archive 按处理凭证倒序展示历史。原通知保留。复核申请在第一份有效回执后归档。最新结果在下一份复核、退回或交付后归档。失败和证据不足仍会拦截交付。提交复核及退回修改要从相应项目入口操作，普通的 resolve 不能替代复核。

归档的 closed_by、closed_at、reason、proof 分别指向对应的凭据编号、时间、原因和依据。归档记录表示提醒已处理，不代表通过验收。对旧版项目，只识别紧邻项目或复核事件、对象和原始消息都匹配的通知。无法确定来源的历史通知保留在队列。不迁移、不重写既有 SQLite 数据。

周期复盘只处理本成员、同周期、来源为 reflection 的提醒。即使项目键为 review.daily，登记日复盘也不会处理独立复核申请或结果。旧提醒按周期、原版提示、紧急标记及上一份复盘的编号和成员识别，第一轮编号为 0。项目已绑定的通知若曾被普通结清记录遮住，升级后在缺少相应项目凭据时会重新显示。原结清记录保留。未绑定项目的既往漏件无法据此恢复。

## 圆桌与评测

- 可在 opinion 的 evidence 中把完整 HTTP(S) 网页地址单列一行。揭示后 shared_links 按相同地址分组，给出各成员首次出现的行号。只比较带非空路径的逐字相同地址，跳过查询、片段和含 @ 的地址。不访问网页，不推断不同网址的来源独立性。

- council 带 role、key、question、material、panel 成员编号数组。opinion 带 role、key、position、evidence、falsifier、unknowns。收齐前 meeting 加 key 只显示题面、已提交者与摘要。本人用 reveal 带 key、chair 为 true 揭示。challenge 带 role、key、target、reason、evidence。本人 decide 带 key、chair 为 true、decision、dissent、reopen 即可保留分歧或暂缓。开会不会执行方案。
- exam 带 role、version。把生成题面交给对应成员，收答案后用 grade 带 role、key、answers 两个短字符串、seconds、cost_milli、repeats、fit（0 至 2）、receipt。前 3 项指标按参考答案计算，后 4 项人工录入。费用按同一币种的千分之一计。只与同成员、同类题、不同版本的上一次记录比较。两道题只作冒烟检查。
- exam 可加 holdout 为 true，单独封存一题。工作台和本机命令用 exam_open、role、key 首次开题。普通题和封存题都排除本库所有已出题面，跨成员、版本和开题状态生效。模板用尽时不再出题。exam_counts 的 repeated 记录历史上与更早题面逐字相同的出题次数，仍计入原组，不作为新材料。生成器为本地合成模板，不保证题族独立或在库外未见。未开题不能评分。执行失败用 exam_failure、role、key、receipt、seconds、cost_milli 登记，结束本次尝试。exam_counts 按成员、绑定、版本、题型及用途分开。登记数据未经独立核验。开题、登记均不投递。
- 项目提示的 attempts 提供任务、回执、复核编号及原题或近似改写标记。counts 分列发起、领取、执行失败、可判定、方法未通过、复核和验收。部分计数重叠。例如已验收的试用也属于已复核。仅同条件原文配对，常规试用不提供盲测迁移成绩。
- tick 留下最近巡检日期、无记录天数与提醒编号。每日首次静默检查留档，新增提醒另存。原时间戳保留偏移量，计算前把两端都换到 UTC，按日期差减一计算中间无留档的天数，最低为零。跨时区打开不补记虚构巡检。此数不代表已观测到真实漏报。工作台与手动命令才触发检查。
- 可执行样例见 tests/test_flow.py、tests/test_learning.py、tests/test_connect.py。对外公开的合成试题只用于验证评分代码。

## 跨成员核对

同一项目中，一位成员的错误可生成通用提示。本人给另一种视角的成员同一份任务，先留无提示结果，再明确选择提示试用。输入、资料、执行版本与字段格式须一致。来源成员和实施者均不能充当这份对照的独立复核人。完成复核和本人验收后，可在实验室查看原任务、试用、来源和复核编号。

本人用 reuse_cost 填写项目 key、试用成员 role、trial 与 control 编号、原耗时 minutes_before、复用耗时 minutes_after、适配耗时 adaptation、原错误数 errors_before、复用后错误数 errors_after、依据 proof 和不适用条件 limits。可同时填写 cases、old_failed_cases、new_failed_cases，用同一份核对清单从 1 开始的序号记录两边错项。三项须同时提供或同时省略，每个序号只能在同一份清单中出现一次。总节时为原耗时减复用耗时再减适配时间，重复登记会被拒绝。节时且错误数未增加时，若复用后仍有错误而没有逐项证据，improvement 保持未知。若出现新增错项则为 false。旧记录不改写。只观察同一任务的差异，不能据此证明跨领域迁移。后续授权失效时，配对不再出现在当前对照中。历史仍在本机。

## 自愿复测与学期复盘

practice 的 retest_of 指向上一次无提示练习。沿用技能名、成员、同一项目版本和等级，间隔至少七天并达到原复查日。输入与作答依据需另录，仅改标点或可选断词位置不可用。若研究断词，请把不同问题和作答位置写清楚。旧记录若疑似重复，回顾中会提示核对，保留原文。只有软连字符和空白的题目或依据不能证明独立完成。普通练习仍可单独登记。工作台显示近 180 天的独立练习，日期按本机显示。连续复测时，相邻两次保留为一组历史对照，已有后续的记录不再开放重复入口。只有链尾在到期且项目版本仍匹配时可继续。旧对照超出窗口后，窗口内的最近记录仍可继续。每个关联只表示本人登记，不能验证是否首次见题。

若已超过 180 天且达到本人约定日期，个人成长页另列可自愿复测的早期练习。state 的 older_retests 只列编号，沿用到期提醒的范围，按成员、项目、练习名取当前版本的最近记录。通用练习独立处理。跟做、已接续或未到期均不在此列。点击后换题，保留独立作答依据，填写实际求助情况。未独立完成时另存普通练习。新记录能回指窗口外的上一条，原练习不会因此算进近 180 天。

登记有效的延迟变式后，有来源的原提醒按复测编号归档。收件箱不附作答内容。旧版没有明确来源时须能在巡检记录中找到提醒编号，缺失时保留原消息，可能与后续新提醒并存。同名普通练习、临时消息或手动结清都不能证明完成复测。

本人在个人成长页选有产物的项目，关联负责成长规划的成员。route_review 包含 role、key、expected（项目记录号）、previous（前次复盘号，首次为 0）、displaced、next_check。course、research、engineering、competition 分别填 used、possible 或 unsuitable，并给每项补上同名加 _basis 的依据。学期复查间隔按 180 天提示。保留旧产物版本，不发送资料，不更改原路线。
