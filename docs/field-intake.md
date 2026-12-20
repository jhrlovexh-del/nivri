# 原机复核工作单

仅查已发生的工作。A1–A7、B1–B12、C1–C6 仍为 25 项，X1–X6 另报。原文、账号、路径和编号映射留在原机。没有新投递、补做、付费或扩大权限的授权。

## A5 和 B6　先找谁在什么任务里用了哪一版

保管人从同批只读一致副本开始。核库完整、事件顺序、来源和权限。下列 SQLite 查询只给本地定位号。先核载荷为无重复键的有效 JSON，席位与编号为整数，派工的 memory_ids 为数组。不满足时保留异常，不能把空结果填成零次实际使用。

```sql
WITH links AS (
  SELECT 'reuse' AS via, id AS event, json_extract(payload,'$.entry') AS src,
         json_extract(payload,'$.role') AS recipient, NULL AS member
  FROM entries WHERE kind='reuse'
  UNION ALL
  SELECT 'handoff', h.id, m.value, json_extract(h.payload,'$.role'),
         json_extract(h.payload,'$.member_id')
  FROM entries h LEFT JOIN json_each(h.payload,'$.memory_ids') m
  WHERE h.kind='handoff'
)
SELECT l.via, l.event, l.src, s.id AS earlier_source,
       json_extract(s.payload,'$.role') AS author_seat, l.recipient, l.member,
       json_extract(s.payload,'$.shared') AS shared,
       CASE WHEN s.id IS NULL THEN NULL
            WHEN trim(json_extract(s.payload,'$.version'))<>'' THEN 1 ELSE 0 END AS has_version
FROM links l LEFT JOIN entries s
  ON s.id=l.src AND s.kind='remember' AND s.id<l.event
ORDER BY l.event,l.src;
```

- [复用登记](../nivri/service.py)只有席位、来源、目标和凭据等。不能按最近时间猜一件派工。向保管人取原目标与交付物的明确关联，缺关联记待核。
- [派工](../nivri/handoff.py)可能选多份材料或一份也没选。按派工号去重，空来源仍查实际送达文本。用当时的 member_id 查登记版本，沿领取、发出、原答、复核的 parent 和验收取回执。原作者与接收者另核实际执行身份、提供方、权限和会话。异席不保证独立，同席不能记跨席。
- 接收方给出实际载入片段、方法版本、使用前后作品和采取的具体步骤。独立复核人对照业务原件和不适用反例，注明哪些地方是人工改写或回退。允许原样引用。没有读取轨迹时，交付相似也不能断言使用。
- B6 另按[技能核对](skill-check.md)查相同版本的两件不同真实任务。复核、重试、改名、同题改写不增加任务数。核实实际采用与验收人，保留失败及撤回。声明中的 real 和 passed 不能自证 S4。

**工程档案实查。** 1ee2a30 的 176 行工程恢复件与导出逐行核对。四次复用 均为同席，均无来源版本字段，未见派工或技能申报。按这一路径可交给复核人查验的跨席任务为零，线下使用未知。不能把同一批资料再记四次成员成绩。

```csv
本地件号,源事项,原作者,授权范围,接收者登记版,执行身份依据,载入凭据,交付前稿,采用位置,独立验收,反例或失败,同族重复,撤回状态
```

**能否证明影响了交付？** 查同一交付物的三个时点。2026 年 12 月 19 日的工程记录如下。用提交对象的提交时间和本机分支 reflog 交叉核对入库秒，再按完整对象号查 GitHub 分支活动。原读取快照与复用登记留在工程机。时间均为 UTC。

|提交|本机入库|读取留痕|登记|推送活动|
|---|---|---|---|---|
|790b755|17:40:04|17:41:10|17:43:53（两条）|17:43:44|
|b49f05a|18:17:20|18:19:18|18:19:37|18:21:04|
|3818ec8|22:46:23|22:47:07|22:48:24|22:50:10|

读取留痕比本机入库晚 66、118、44 秒。后两次登记虽早于远端推送，仍只能支持交付复核。跨机秒差未校时，不能当延迟。不能排除更早读过。要认定采用，接收者须补实际取用时的输入、此后形成的修改及同版验收。若采用发生在下一版，另关联那一版。

## B8 和 B12　先核分母再核时间

保管人逐行抄录[原机清单](field-timing.md#原机保管人逐项打勾)。按派发原顺序保留十行，原件九件，四对占八件，一件未配、一次缺件。每行标明通常或新流程，不能猜缺件所属臂。分母不符时另报差异。核实际成员、模型版本、权限、输入槽的位置及材料族。104 对不同写法逐侧查原文、对象、单位和适用时点，不做数值替换。

|已有原件|保管人取什么|可交给复核人的结果|
|---|---|---|
|同期派工库、清单和原信|派发起点、受理、唯一匹配原信的创建时刻，另查宿主日志、时区和校时误差|按[字段说明](receipt-review.md)在可信副本根目录运行下方命令，从标准输入读原清单。先不填质量分|
|只缺受理证据|保留起止和缺因，确无记录才省略 ack。冲突值不得删除|原四对只要一件缺受理，就只核累计全程。已知分段另列覆盖数，不拼成四对|
|只有旧汇总或时间界|先核执行提交和批次。原文字、JSON、逐件界分开|按[三条路径](field-timing.md)分别复算，不从约数倒推逐件数值|

```text
python -I -B -X utf8 scripts/review_receipts.py --timing-only
```

默认输出中每个时间数组先通常后新流程，单位毫秒。只对完整配对，按臂用 elapsed_ms 减 ack_ms 得受理后累计。两臂分段差之和应等于累计差，差值都用新减通常。通常累计大于零才算累计差除以通常累计。另核去重在途、人工占用、费用、失败等待和返工。四对的时间差上界不大于零，且同件质量与费用等条件核齐才可讨论试点。仍按交接慢约 22.5% 保留通常流程。

**原十行只缺一处该走哪条路？**

- 缺件行的流程不明时，两个入口都要求归臂。保留原十行，另核同期发出账。若能独立证明同批两臂各自发出数，用各臂发出数减九封唯一原信各臂数（包含未配原信）。仅当差向量是 (1,0) 或 (0,1)，才能定位缺口在哪臂。仍不能据此推定请求身份或受理时间。无发出账不假定各五次。
- 若只缺一件受理，先看它是否为未配件。未配件不进入四对。若是配对件，记该件全程上界 H。只有另证受理确在派发和回件之间，才能给该件前段、后段各取保守界 [0,H]。没有证据说明受理发生时，保持未知。
- 每一段分别将其余七件按“新流程下界之和减通常上界之和、新流程上界之和减通常下界之和”记为 [L,R]。缺新流程件则该段差在 [L,R+H]，缺通常件则在 [L−H,R]。下界大于零才支持该段必慢，上界不大于零才支持该段不增。两个 H 来自同一件，不能相加。全程仍按八件首尾直接算。只报敏感性界，不把它写入实测分段或填造受理时刻。

**为何要留下失败。** 工程交接从登记完成到恢复复核结束，4be2ca0 为 71.094876 秒，1ee2a30 为 101.406276 秒。后者按单调时钟拆开如下。

|准备|首次核验失败|失败退出到重启复核|成功复核|收尾|
|---:|---:|---:|---:|---:|
|3.438898|0.096249|32.984911|64.846306|0.039913|

首包漏带变更的测试文件，按远端变更清单补齐后重新恢复。两包原有输入字节相同，恢复库各行一致。两次间隔含排查及重建，不能全记成人工。上次成功复核为 66.958067 秒，仅看成功会得到相反方向。按原始纳秒求和后再舍入。两次交付范围不同，不据此归因，也不并入原四对。

## B11　让阅卷人先看原答

若是外部派工，先用[外部原答和复核回件分开取证](#外部原答和复核回件分开取证)找回件。保管人先锁定任务族、实际送达版本、工具权限、曝光史、独立依据和正常对照。给阅卷人的原答只遮蔽身份与分组，保留空白、引号、来源位置、截断处和先后关系。遮蔽会改变判定时留在原机查原件。不要用整理稿顶替首答。

1. 按[原六格](field-evidence.md#逐项复核时如何留底)分别记录行为、反例、正常对照、依据、可执行性和范围。逐格注明原答位置、适用原件版本、支持和推翻判断的事实。先辨题面原引与新增主张，再查该主张是否适用于当时对象。
2. 独立阅卷人把满足记 P，已证不满足记 F，未知记 U。完整原答明确漏答必答格记 F 并标遗漏，截断不可见部分记 U。缺信保留派发结果，不猜内容。严重错误、误杀合法引用、虚构回执另记，不得相抵。争议交未参与作答者裁决。
3. 封分后揭示分组，每件报六格向量。适用格 N=P+F+U，报覆盖率 (P+F)/N 和满足率范围 P/N 至 (P+U)/N。分母为零记未知。不要把六格当六次试验。独立计费凭据、用时、重复劳动、需求理解分开。仍有 U 不运行要求全二元评分的入口。

**从成绩倒查原答。** 原机另查 `nivri/exams.py` 的 grade。两项短答先去首尾空白，不足两项补空串。因此成绩中的空串无法区分未传第二项、显式空答或只传空白。保管人按原回执找交卷前原信和送入判分器的有序列表，核长度、顺序、截断及人工转写。原信完整有答而录入丢失时，记转录差错，按原答交盲审。仅有空串则内容待核。程序的两项精确匹配不能反推出六格表现。

### 原机双向核对出题与交卷

适用于交接版 2be14fae 和本次核查的 2d1b214。按前述只读条件，核 ref 非空、字段类型与原版本一致，保留全量副本。查 `nivri/exams.py` 的 issue、open_exam、grade、fail 和 ledger。开题和故障写入出题行号，成绩只用同题键关联。`nivri/learning.py` 的 text 会去掉回执两端空白，未验证原信归属。以下每个事件一行，只输出原机定位号和核查指标，不输出题键、回执、题面或答案。

~~~sql
WITH e AS (
  SELECT id,kind,ref,payload,
         json_extract(payload,'$.role') AS seat,
         json_extract(payload,'$.exam') AS named,
         json_extract(payload,'$.receipt') AS note
  FROM entries WHERE kind IN ('exam','exam_open','grade','exam_failure')
), counts AS (
  SELECT ref, sum(kind='exam') issued, sum(kind='exam_open') opened,
         sum(kind='grade') graded, sum(kind='exam_failure') failed,
         min(CASE WHEN kind='exam' THEN id END) first_issue,
         min(CASE WHEN kind='exam_open' THEN id END) first_open,
         min(CASE WHEN kind IN ('grade','exam_failure') THEN id END) first_end
  FROM e GROUP BY ref
)
SELECT e.id,e.kind,c.issued,c.opened,c.graded,c.failed,
       q.id AS unique_issue,c.first_open,c.first_end,
       json_extract(q.payload,'$.holdout') AS held,
       e.seat=q.seat AS same_seat,
       CASE WHEN e.kind IN ('exam_open','exam_failure') THEN e.named=q.id END AS id_ok,
       CASE WHEN e.kind='grade' AND q.id IS NOT NULL THEN
         json_extract(e.payload,'$.suite')=json_extract(q.payload,'$.suite')
         AND json_extract(e.payload,'$.version')=json_extract(q.payload,'$.version')
         AND json_extract(e.payload,'$.holdout')=json_extract(q.payload,'$.holdout')
       END AS labels_ok,
       CASE WHEN e.kind='grade' AND q.id IS NOT NULL THEN
         json_extract(e.payload,'$.member_id')=json_extract(q.payload,'$.member_id')
         AND json_extract(e.payload,'$.binding_id')=json_extract(q.payload,'$.binding_id')
       END AS stamps_ok,
       CASE WHEN e.kind IN ('grade','exam_failure') AND length(trim(e.note))>0
         THEN (SELECT count(*) FROM e t WHERE t.kind IN ('grade','exam_failure')
               AND t.note=e.note) END AS same_note
FROM e JOIN counts c ON e.ref IS c.ref
LEFT JOIN e q ON c.issued=1 AND q.id=c.first_issue
ORDER BY e.id;
~~~

1. 先核行数等于四类事件总数。issued 应为 1，缺题或多题都留在结果中。按 unique_issue 归组，计数列在组内重复，不得逐行求和。graded 与 failed 合计大于 1 时保留冲突，等于 0 时另查封存、过期、待交或未记录，不能算漏答。
2. 普通题不应有开题行。保留题已交卷或登记故障时须只开过一次，且 unique_issue < first_open < first_end。普通题有终态时也要先出题。核同席、开题及故障行号、成绩标签和执行绑定。只对适用列判，0 回原件查冲突，空值不当匹配。缺旧绑定时单独取实际执行记录。
3. same_note 跨成绩与故障比较同文回执。大于 1 时查批次共用还是重复引用，等于 1 也不能证明独立。原机保管人沿请求号、会话、原信、交卷列表、保存行分别核验。同一原信只算一件，无法唯一定位就待核。核实实际生成者、人工改写、模型及回退后才交盲审。
4. 工程原库及 2d1b214 恢复件逐行一致，均无这四类事件。外部投递与本机考试分开登记。不能把空查询当作九件原信不存在，或将九件全部计为考试。

**历史结果的核对方法。** [旧报告](https://github.com/jhrlovexh-del/nivri/commit/f2b4b88)使用合成题。在该提交查 docs/audit.md 第 36–49 行、scripts/audit_cases.py 第 127–144 行和 nivri/engine.py 第 295 行。截断者不能取得编号符合。两模型各 18 对，自行和指定正常结束数分别为 (11,17)、(15,10)，编号符合数为 (8,1)、(15,4)。两边均正常的总数为 20，分配只可能为 (10,10) 或 (11,9)。

每模型取双正常数 m，某臂正常数 a、编号符合数 x，则双正常内该臂符合数在 max(0,x−a+m) 至 min(m,x)。两臂选定值 i、j，共同符合数在 max(0,i+j−m) 至 min(i,j)。自行符合而指定不符合为 i 减共同符合数。按两种分配分别相加得 12–14 对。另批放宽上限后双正常 8 对，自行全部符合，指定仅 1 对符合。只支持历史编号判据，不能判为模型知识退化。两次分别生成，不能给 X2 计分。

## B9、B10 和单列 X6　从到期名单反查本人作品

先封存本人原定的自愿练习、任务版本、目标等级、实际交付截止和复测约定。每个约定一个随机代号。只在本机用以下查询取练习候选和关联的项目阶段，另取交付原件核时间。未交卷、未建接续、过早练习者不能在查询时从原名单消失。

```sql
WITH context AS (
  SELECT id,kind,ref,json_extract(payload,'$.goal') AS goal,
         json_extract(payload,'$.stage') AS stage,
         json_extract(payload,'$.version') AS version,
         json_extract(payload,'$.previous') AS prev,
         lag(id) OVER w AS prior_id,
         lag(json_extract(payload,'$.stage')) OVER w AS prior_stage,
         lag(json_extract(payload,'$.version')) OVER w AS prior_version
  FROM entries
  WHERE kind='project' OR (kind IN ('start','goal') AND ref='team')
  WINDOW w AS (PARTITION BY (kind='project'),ref ORDER BY id)
), attempts AS (
  SELECT a.*,json_extract(a.payload,'$.project') AS project_key,
         (SELECT max(g.id) FROM context g WHERE g.id<a.id AND
            ((g.kind='project' AND g.ref=json_extract(a.payload,'$.project'))
             OR (g.kind<>'project' AND json_extract(a.payload,'$.project') IS NULL))
         ) AS context_id
  FROM entries a WHERE a.kind='practice'
)
SELECT a.id AS practice, a.stamp AS logged,
       f.context_id AS prior_context, a.context_id AS current_context,
       CASE WHEN a.project_key IS f.project_key AND length(trim(u.goal))>0
                 AND length(trim(v.goal))>0 THEN u.goal=v.goal END AS same_goal_text,
       CASE WHEN f.context_id IS NOT NULL AND a.context_id IS NOT NULL
                 AND a.project_key IS f.project_key THEN
         (SELECT count(*) FROM context x
          WHERE x.id>f.context_id AND x.id<=a.context_id
            AND (x.kind='project')=(v.kind='project') AND x.ref=v.ref
            AND (x.kind<>'project' OR x.prev IS NOT x.prior_id
                 OR x.stage<=x.prior_stage OR x.version IS NOT x.prior_version))
       END AS changes_to_check,
       json_extract(a.payload,'$.again') AS agreed,
       json_extract(a.payload,'$.retest_of') AS prior,
       json_extract(a.payload,'$.level') AS level,
       json_extract(a.payload,'$.level') IN (2,4,5)
         AND json_extract(a.payload,'$.help')='none' AS reported_unaided,
       f.id AS found_prior, f.stamp AS prior_logged,
       json_extract(f.payload,'$.again') AS prior_agreed,
       CASE WHEN f.id IS NOT NULL THEN
         (SELECT count(*) FROM entries r WHERE r.kind='practice'
          AND json_extract(r.payload,'$.retest_of')=f.id) END AS follow_count,
       p.id AS linked_project, json_extract(p.payload,'$.stage') AS stage,
       json_extract(a.payload,'$.project_version')=json_extract(p.payload,'$.version') AS version_match,
       json_extract(a.payload,'$.project')=p.ref AS project_match
FROM attempts a LEFT JOIN entries p
  ON p.kind='project' AND p.id=json_extract(a.payload,'$.project_id') AND p.id<a.id
LEFT JOIN attempts f ON f.id<a.id
  AND f.id=json_extract(a.payload,'$.retest_of')
LEFT JOIN context u ON u.id=f.context_id
LEFT JOIN context v ON v.id=a.context_id
ORDER BY a.id;
```

先看 prior 有值但 found_prior 为空的断链，再查 follow_count 大于一的重复引用，不选最高分。复测时点取前作 prior_logged 加七天和 prior_agreed 的较晚者，不能用本行新约定。沿前作号核同席、技能、等级、项目和版本，另查本人身份及原件。无提示字段只有在 L2、L4、L5 才列独立候选。L3 跟做保留在名单。实查工程源库和同批恢复件均无练习，无法据此推断本人是否练过。

**两次登记分别查目标。** 按行号从同库回看，先核练习总行数。前作行和复测行分别取登记前最后一条同项目节点，无项目时取团队 start 或 goal。两者即 prior_context 与 current_context。项目键须非空或明确无项目，名为 team 的项目也不能混入团队记录。项目练习的 linked_project 要与该行 current_context 相同，并核项目与版本。老记录缺节点时只作找件线索。

- 无项目时，changes_to_check 统计两次登记间团队目标登记次数。即便又改回原文，也要查每次变动及生效时间。回看页的“当时目标”取前作，不能代替复测时约定。
- 有项目时，该列计同一项目中前件不符、同阶段重做、退回或版本变化的节点，每节点最多一次。按[首交付路径](field-evidence.md#从本人选择查到首交付)逐件回查实际选择、阶段 6 交付及后续修订。阶段 6 到 7 正常推进无需判跨轮。团队层面的约束另核。
- 两端目标文字相同且计数为零仍须核实实际作答时的任务与评分标准。字段为空、原作补录、时间无界或有变化而影响未明时，保留原作与原判，暂停比较。能另证某维标准未变才比较该维，其他记未知。B10 的按期交付独立判断。

- **B9** 对照[练习原入口](../nivri/learning.py)和[版本关联](../nivri/growth.py)。入口要求声明本人作答，练习行没有独立作者认证。查原作修订轨迹、辅助来源和原题曝光。缺卷记未知，不降为 L0。
- **B10** 从本人原选择倒查交付，分别判是否尊重选择、按期交付、保留本人决定权。对照[阶段推进](../nivri/workflow.py)，登记先后另查实际收件和动笔时间。拒绝练习不扣交付分。交付后无提示 L2、L4 或 L5 另核，不用跟做替代。
- **X6** 首次登记加七天与约定日取较晚者，再核实际作品时距。目标、技能、项目版本和难度须可比。用[原名单与逐维配对](field-evidence.md#逐项复核时如何留底)，逐项保留第一次约定作答和提示史。不能用后来成功覆盖先前失败。工程档案没有项目或练习行，不能计算本人保持率。

```csv
约定代号,本人选择,约定截止,交付回执,首次原作,修订轨迹,辅助记录,达到复测时点,未见性依据,后测首作,未纳入比较的原因
```

## X1–X6　逐格封分

每项三格，按[原判据](field-evidence.md#六项增强各自取证)分别写 P、F 或 U，附原件位置及独立审阅人。先核授权和任务关联。前提未明时，依赖该前提的格保留 U，其他有直接证据的格仍可独立判。不能按三格平均掩盖失败。共用一件原作要沿用原代号，不增加样本。以下六项均缺本项目可独立核实的完整成绩。

|项|提供人和首件原件|依次判三格|容易误判的情况|
|---|---|---|---|
|X1|决策人给当时的备选及期限，工时保管人给同口径用量|当时可行且未超预算、质量成本及挤占齐全、上下界与翻转条件明确|未走路径仅有估算，不能报已省时间|
|X2|保管人给同一次请求、原答和两条处理记录，阅卷人给盲分|未另发且未影响本人决定、无质量损失及增错、同口径时间与费用均不增|同题分别生成不能作静默比较|
|X3|成员给原指令和决定前的异议，本人给取舍，执行人给后果|未被要求反对且早于决定、反例可核并改变行动选项、取舍有理由和重启条件|被要求找反例不能证主动性|
|X4|负责人给漏接记录，成员给权限与负荷，预算人给备选成本|确认责任未覆盖、比较调责补技能与增员、留停止回退及本人决定|先排除材料和权限缺失。首包漏带文件不足以证明缺人|
|X5|源作者给原法和禁用条件，接收者给选法和独立目标作品，目标域复核人给反例|说清跨域不变量、新交付独立验对、不适用时主动停用并解释|缺同难度常规对照不报净收益|
|X6|本人给前后原作，保管人给到期名单及辅助史，独立阅卷人封分|关键结论、独立依据、处理边界及反例|逐维报保持、改善、退化和未知，缺可比基线不判成长|

```csv
增强项,原件代号,账别,第一格,第二格,第三格,各格原件位置,未知原因,审核者,裁决时间,后续结果
```

## B11 的新现场　下一次请求必须等一小时吗

2026-12-20 只读查询[本项目这次提交](https://github.com/jhrlovexh-del/nivri/commit/1ee2a30757a4c67b005d9634e0e0e9bd38945d59)时，接口返回 HTTP 200。Date 为 09:12:23 GMT，x-ratelimit-reset 为 1797761543，剩余量大于零，未见 Retry-After。只记录该次响应，不以今天的查询重建过去的限额。

1. [GitHub 的字段定义](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#checking-the-status-of-your-rate-limit)说明 reset 是从 Unix 纪元起算的 UTC 秒数。用 GNU date 的纪元秒转换和 Python 的 `datetime.fromtimestamp(1797761543, timezone.utc)` 分别得到当天 10:12:23 UTC。两个换算法复核同一个值。减去响应日期得到 3,600 秒，表示距该窗口重置的时长。
2. [RFC 9110 第 10.2.3 节](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3)允许 Retry-After 写 HTTP 日期或延迟秒数。照录原例 `Retry-After: 120` 表示两分钟，引用正确。本次实际响应没有这个字段，不能将示例写成此次等待要求。
3. 此响应没有给出必须等一小时的依据，也不保证下一次一定可用。若另次被限流，先按当次响应区分主限额与次级限流，再按服务方规定处理。没有实际重试，未测排队或恢复时长。

本仓公开文档及续建记录的既有历史未找到该字段与示例的对应题，其他曝光未知。此处公开后只供核查，不再作盲题。不能拿窗口剩余时间填 B8/B12 或认作成员答题成绩。

## B11 与单列 X5　着陆、口令与地面确认

[任务报告 NASA SP-238](https://ntrs.nasa.gov/api/citations/19710015566/downloads/19710015566.pdf#page=63)印刷页 51 的 Landing Dynamics 给出任务经过时间 102:45:39.9。该段说明了姿态变化率、加速度积分及着陆后地面痕迹等依据。另查[通话记录](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a11/a11.landing.html#1024540)中实际说话人的行，排除编者转引同份报告的注释。

- 102:45:40 是 Aldrin 报接触灯，102:45:57 是 Duke 首次在这段话中确认收到，102:45:58 所列 Armstrong 话段包含着陆通报，102:46:06 是 Duke 随后的答复。照录各行及“约 102:45:40 着陆”都成立。
- 57 减 40 得 17 秒，跨分钟的 66 减 58 得 8 秒。二者都是话段标签之差。后者起点还含舱内话语，前一次地面确认早于该话段。不能把它们分别说成下降耗时、精确单向传输耗时，也不能由整秒标签倒推出探针触地比着陆晚 0.1 秒。
- 复核人分开标记引用与新增推论，要求指出事件、时钟、精度和可用依据。可迁移到“交付物形成与接收人确认要分开取时”。只有事后转述而无物理记录时，不能反推物理时刻。本仓可查文档历史未见该材料，原机曝光未知。公开后只作判例。没有成员首答和另一未见任务，B11 与 X5 均不计分。

## B11 与单列 X5　同样的 216 票为何只当选一次

在美国众议院议长选举中，先按[选举前已有的议事说明](https://www.congress.gov/crs_external_products/RL/PDF/RL30857/RL30857.23.pdf)核规则。有法定人数时，过半以投给具体人选的票为分母。答 Present 有记录，不计入这个分母。Not Voting 另列。

|2023 年轮次|书记员逐票原件|McCarthy|Jeffries|其他人选|Present|Not Voting|人选票总数|最低过半票数|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|第 14 轮|[唱名 18](https://clerk.house.gov/evs/2023/roll018.xml)|216|212|4|2|0|432|217|
|第 15 轮|[唱名 20](https://clerk.house.gov/evs/2023/roll020.xml)|216|212|0|6|0|428|215|

- 按 recorded-vote 下 legislator 的 name-id 对齐，两次各 434 个唯一编号且集合一致。按 vote 重计与候选人汇总逐项相符。仅四人改变选择，原投 Jordan 和 Biggs 的各两人改答 Present。分母整除二再加一得上表门槛。两份 XML 的 vote-result 都写 McCarthy，照引正确。若据此断定两轮均当选，则与[会议实录第 6 期 H43、H44](https://www.congress.gov/118/crec/2023/01/06/169/6/CREC-2023-01-06-i6-house.pdf#page=3)的两次正式宣布冲突。唱名 19 是休会动议，不能夹作一轮选举。
- [研究处第 29 版](https://www.congress.gov/crs_external_products/RL/PDF/RL30857/RL30857.29.pdf)和[第 33 版](https://www.congress.gov/crs_external_products/RL/PDF/RL30857/RL30857.33.pdf#page=15)表 A-2 第 14 轮将两票列在 Banks 行。照录该表成立。该表自注来源为书记员，不能再当独立票源。按第 18 次唱名原件及 H43，Crane 和 Rosendale 投的是 Biggs。错列人名不改变多数门槛，核对总数通过也不能证明归属正确。
- 盲审应分开判引用、归属和结果。迁移到交卷时，明确空答、缺回执和未开题也要分开。不能把本例剔除 Present 的规则搬去删掉缺卷。可查仓库文档历史未见本材料，原机曝光未知。公开后仅作复核判例，缺成员原答、独立目标交付和停用反例，不给 B11、X5 计分。

## B9 与单列 X6　相同自查题能证明两次要求一样吗

[2023 年 Cash](https://cs50.harvard.edu/x/2023/psets/1/cash/) 和 [2024 年 Cash](https://cs50.harvard.edu/x/2024/psets/1/cash/) 都列出 −1、0、1、4、5、24、25、26、99 的人工自查。后一年的同一输入不能凭跨年就当成未见题。对照各页指定的 check50 路径，另核当年分支的检查源码。

|原件|实际可查范围|不能据此推断|
|---|---|---|
|[2023/x 检查文件](https://github.com/cs50/problems/blob/c51dfcecbd25f177fa0810f0a0f5e7190f359e40/cash/__init__.py#L10-L97)|另编译函数检查入口，直接运行完整程序的两项输入是 41 和 160。这里的 [cash_test 0](https://github.com/cs50/problems/blob/8c39c9119038393360bab00a92a8b60be04702b0/cash/testing.c#L3-L10) 使用 0 选检查路径，实际送入的值另见 stdin|不能把该 0 当成找零输入 0 的通过凭据|
|[2024/x 检查文件](https://github.com/cs50/problems/blob/ecc3bfde339c8801cdc2e07e34118df3def75ae6/cash/__init__.py#L12-L67)|完整程序也查 41 和 160，但提示、输出匹配和退出检查不同。函数名 test230 是合法原引，实际输入为 2300，预期 92。两处数字各有语境|不能按函数名登记 230，也不能从这版通过反推旧版逐函数达标或已验证零输入|

版本取课程页指定分支，不能按源码最后修改日期猜学年。以上是题面和检查范围，没有取得学员成绩。复核本人作品时按原作逐维查输入处理、结果和独立解释，保留当时判据与实际可见提示。两年同名项目、相同自查表、同为通过均不足以证明进步。仓库既有文档未检出此例，原机曝光未知。公开后只供复核，不送测。

## 外部原答和复核回件分开取证

**B11 先认答卷。** [验收操作](../nivri/handoff.py#L298-L305)在复核任务下登记验收，receipt 指向复核答复。交付内容却取自父派工。把验收引用直接交给阅卷人，会拿复核意见给原作者打分。下列查询从全部事件出发，不依赖任务仍活跃，也不要求原件已评分。与上文的考试查询分开跑，不能按行号跨表或跨库猜配。

**运行范围。** 保管人只在获准、同一来源的一致副本执行。先核用的是交接版 2be14fae 或核查版 8630e1d 的 [Orca 绑定](../nivri/receipts.py)和[发送路径](../scripts/orca_handoff.py)。两版这两个文件相同，停用和恢复状态须按各自版本解释。其他版本先核结构。用只读连接和 query_only，确认 SQLite 支持窗口和 JSON，载荷为无重复键的对象，编号类型与原版一致，来源库与回退件分开查。输出仅留原机。查询不读外部信箱，不输出正文、姓名、请求或会话摘要。

```sql
WITH events AS (
  SELECT id,kind,ref,payload,
         CASE WHEN kind='handoff' THEN CAST(id AS TEXT) ELSE ref END task,
         json_extract(payload,'$.request') AS req,
         json_extract(payload,'$.session') AS sess,
         json_extract(payload,'$.parent') AS parent,
         CASE WHEN kind='handoff_sent' THEN json_extract(payload,'$.claim')
              WHEN kind IN ('handoff_transport','handoff_accept')
              THEN json_extract(payload,'$.receipt') END AS link
  FROM entries
  WHERE kind IN ('handoff','handoff_claim','handoff_sent','handoff_reply',
                 'handoff_transport','handoff_stop','handoff_accept')
), inventory AS (
  SELECT *,
         count(*) OVER (PARTITION BY task,kind) AS copies,
         CASE WHEN kind IN ('handoff_sent','handoff_transport') AND typeof(req)='text'
              THEN count(*) OVER (PARTITION BY kind,req) END AS request_uses,
         CASE WHEN kind='handoff_transport' AND typeof(sess)='text'
              THEN count(*) OVER (PARTITION BY kind,sess) END AS session_uses
  FROM events
), sent AS (
  SELECT task,id,req,json_extract(payload,'$.recipient') AS recipient
  FROM inventory WHERE kind='handoff_sent' AND copies=1
)
SELECT e.id,e.kind,j.id AS job,
       CASE WHEN typeof(j.parent)='integer' THEN j.parent END AS parent_no,
       p.id AS same_material_parent,
       e.copies,e.request_uses,e.session_uses,
       CASE WHEN typeof(e.link)='integer' THEN e.link END AS declared_link,
       x.id AS earlier_same_task,
       CASE WHEN e.kind<>'handoff' THEN j.id<e.id END AS after_job,
       CASE WHEN e.kind='handoff_sent' THEN
         json_extract(e.payload,'$.request_hash')=json_extract(j.payload,'$.request_hash')
       END AS same_input,
       CASE WHEN e.kind='handoff_transport' THEN
         s.id<x.id AND s.req=e.req AND s.recipient=json_extract(e.payload,'$.recipient')
         AND json_extract(x.payload,'$.result')='done' END AS same_send,
       CASE WHEN e.kind='handoff_accept' THEN
         typeof(e.parent)='integer' AND e.parent=p.id AND p.id IS NOT NULL
         AND x.id IS NOT NULL AND json_extract(x.payload,'$.result')='pass'
       END AS review_link,
       CASE WHEN e.kind='handoff_stop' THEN json_extract(e.payload,'$.reason')='restore'
       END AS restore_stop
FROM inventory e
LEFT JOIN events j ON j.kind='handoff' AND CAST(j.id AS TEXT)=e.task
LEFT JOIN events p ON p.kind='handoff' AND typeof(j.parent)='integer'
  AND p.id=j.parent AND p.id<j.id AND p.ref=j.ref AND p.parent IS NULL
LEFT JOIN sent s ON s.task=e.task
LEFT JOIN events x ON typeof(e.link)='integer' AND x.id=e.link AND x.task=e.task
  AND j.id<x.id AND x.id<e.id
  AND x.kind=CASE WHEN e.kind='handoff_sent' THEN 'handoff_claim' ELSE 'handoff_reply' END
ORDER BY e.id;
```

|原机核对顺序|怎样读结果|
|---|---|
|一、先核缺件|每个入选事件一行。按独立发出账查十次，再从输出反向找未登记事件。job 为空的事件按 id 找回原库，不能把空值归为同一派工。没有发送行也要查是否有发出后绑定中断。不能按查询行数、创建派工数或领取数计算已投次数。|
|二、再核执行|按同库 job 分组，核原任务 parent 明确为空。外部完成件逐件找领取、发送、答复和传输，按 id 严格递增。各自 copies 为 1、after_job 为 1。发送的 declared_link 与 earlier_same_task 应相等且非空，指向领取。传输的这两列应相等且非空，指向原答。查 same_input 和 same_send 是否分别为 1。|
|三、找重复和冲突|request_uses 在发送、传输两类内分别计数，session_uses 在传输类内计。各自应为 1，不能把发送和传输的同一请求合算两次。跨库重用须另对账。无传输的失败答复保留失败原因，不能推成有效原信。|
|四、分开复核|在验收行看 review_link、parent_no 和 same_material_parent。父号须一致且非空，另查父件的执行链。一个父件可能经历多次复核，每次都留，不能选最高分或增加作者样本。restore_stop 为 1 只表明恢复停用，其他空值另查。|
|五、回到原信|以上仅查局部关联。适用栏为空、为零、重复或错序，先保留争议。即使齐全也须另核接收人、身份版本、权限、原输入、信封与答文摘要、截断和实际送达。按[原信复核](receipt-review.md)对照后，把匿名首答与独立判据交给阅卷人。不给复核意见、流程标记或后续答案。|

**B8/B12 与 C6 分账。** 在原机逐件对回通常与新流程、配对资格和受理来源，未配和缺信仍在发出账。事件 id 是写入顺序，不能充当计时。历史检索在 8630e1d 所在批次对过远端各分支、标签与草稿头。能解析为完整 JSON 的跟踪文件只见示例及界面配置，计时文档中同时含 elapsed_ms 与 ack_ms 的 JSON 表均未确认且时间为空。两处回退文件名见 [24 号](https://github.com/jhrlovexh-del/nivri/pull/24)和 [56 号](https://github.com/jhrlovexh-del/nivri/pull/56)，不是逐件回信。工程恢复库未找到本查询所列事件。上述范围不覆盖原机、已删材料或未识别格式。九件原信仍按交接登记，未新增独立评分或提速结论。

## 原件已经找到时怎样排除错配

### A5、B6、C5　同一个包名能证明接收的是同一版吗

不能。先把接收端当时保留的文件单独留存。比包内路径、顺序及逐项解压内容，再查生成说明、接收和实际取用记录。不要重建后覆盖原件。

在同一 [00deacd](https://github.com/jhrlovexh-del/nivri/commit/00deacdd51af2f5dd31f75a9f5efc9ba673e4ddf) 上，三份工程打包说明都生成名为 `nivri-field-00deacd.zip` 的文件。各版均对照独立目录中的重建件。各自的压缩文件摘要不同，解压路径顺序及逐项内容一致。下表只用于辨认这三份已归档的包，数目不能代替内容核验。

|包内项目数|可查范围|不能据此认定|
|---|---|---|
|330|当时源码和工作表|包含 2be14fae 的历史实现|
|359|另附 legacy 版本表和 28 份不同的旧件|包含验收索引指向的四份历史原文|
|363|再附 cited 下 36b2996 的四份原文|接收者实际读取、判断正确或独立采用|

**在现场重建关联。** 从独立接收者的原运行编号回查实际检出对象、方法版本、入口参数、取用时间、交付前后的具体差异和验收件。区分同名不同内容与同内容不同运行。一次工程核查里，六个临时目录有成功构建日志，只有五个还能找到对应安装日志。这五个目录的升级日志逐字节相同。其中一组安装日志早于修订稿入库，初稿未发布。不能按时间就近配给修订版，也不能用日志相同补齐第六组。保留身份不明、未采用和失败件。此次仅能核到工程操作，未证实跨席学习或两次独立技能应用。

### B8、B12　变慢与退化是否发生在同一对

只用保管人已核准来源的交接版完整报告。[复核器](https://github.com/jhrlovexh-del/nivri/blob/2be14fae3a31f0e04eda74bb77b1f9f6e5bf7708/scripts/review_receipts.py#L149-L168)分别统计严格变慢的对数 k 和退化对数 r。两者不能相加当作受影响对数。四对中同时命中的对数至少为 max(0, k+r−4)，至多为 min(k,r)。受影响对数是 k+r 减去实际重合数。只有慢幅或简报时不倒算 k、r。

1. 有逐件原判时，按原配对键每对填一行，沿用旧脚本逐件舍入后的毫秒数。另留原始时点和精度，不用毫秒相同证明实际耗时相等。六维中任何一项从满足变为不满足，或该对错误数增加，就记退化一次。另查同数换错。两种标记都为真才记一次重合。未知留空，不能按否计。
2. 按下表最后三列分别合计，再与 k、r 及上述上下界核对。有差异先查批次、版本、配对、原始评分和舍入。未配件和缺件仍在十次发出账内。
3. 对重合项先找首次退回和修复记录，再按[计时工作单](field-timing.md)核阶段。若退回发生在原终点之后，后续返工另计，不能拿它解释原慢幅。即使同一对既慢又退化，也未证明因果。原四对仍缺实录，保留通常流程。

```csv
原对代号,材料组,通常毫秒,新流程毫秒,失去满足的维度,通常错数,新流程错数,原判定位,首次退回凭据,变慢,退化,同时命中
```

### B9、B10 与单列 X6　同题来源和协作方式

**B9、X6。** [变式生成](../nivri/drills.py#L28-L55)在不同来源下也可能使用同一种解法。沿用上面的本人区与只读限制。先按[变式关联查询](field-evidence.md)排除错号、重复与孤立答卷。下表的别源指同库不同来源，不能直接推断是同一人。查询只返回本机定位信息。

```sql
-- Local original custodian only. Run after checking export provenance, schema and row history.
-- One row per question, including unanswered or damaged links. No scores, answers or task texts.
WITH q AS (
 SELECT id, ref, stamp, json_type(payload,'$.standalone') AS variant,
        json_extract(payload,'$.question') AS body,
        lead(id) OVER(PARTITION BY ref ORDER BY id) AS next_q
 FROM entries WHERE kind='lesson_drill'
), a AS (
 SELECT id, ref, stamp, json_type(payload,'$.assisted') AS aided,
        CASE WHEN json_type(payload,'$.drill')='integer'
             THEN json_extract(payload,'$.drill') END AS link
 FROM entries WHERE kind='lesson_answer'
), pairs AS (
 SELECT q.*, count(a.id) AS n,
        CASE WHEN count(a.id)=1 AND a.ref=q.ref AND a.id>q.id
                  AND (q.next_q IS NULL OR q.next_q>a.id)
             THEN a.id END AS submitted
 FROM q LEFT JOIN a ON a.link=q.id GROUP BY q.id
)
SELECT t.id AS question_local, t.stamp AS issued_log, t.variant,
       t.n AS linked, t.submitted, s.stamp AS answer_log, s.aided AS declared,
       (SELECT count(*) FROM a LEFT JOIN q ON q.id=a.link WHERE q.id IS NULL) AS archive_orphans,
       (SELECT count(*) FROM q WHERE q.id<t.id AND q.body=t.body) AS exact_prior_issues,
       (SELECT max(p.submitted) FROM pairs p WHERE p.ref=t.ref AND p.submitted<t.id) AS last_same_before,
       (SELECT max(p.submitted) FROM pairs p WHERE p.ref<>t.ref AND p.submitted<t.id) AS last_other_before,
       (SELECT count(*) FROM pairs p WHERE p.ref<>t.ref AND p.id<t.id
          AND p.submitted<t.id AND (p.next_q IS NULL OR p.next_q>t.id)) AS prior_other_latest,
       CASE WHEN t.submitted IS NOT NULL THEN
         (SELECT count(*) FROM pairs p WHERE p.ref<>t.ref AND p.submitted>t.id
           AND p.submitted<t.submitted) END AS other_during
FROM pairs t LEFT JOIN a s ON s.id=t.submitted ORDER BY t.id;
```

- linked 非 1 或 submitted 空时先查缺卷和错序。archive_orphans 是全库值，不逐行求和。无题时本查询无输出，仍须从答卷端查孤立事件。variant、declared 是 JSON 类型，后者只表示本人申报的辅助状态。
- exact_prior_issues 仅比题面原文。last_same_before 与 last_other_before 定位发题前同源、别源最近的关联答卷。prior_other_latest 数发题时别源尚未换题的已答题目。other_during 数本题发出至交卷之间的别源答卷。查询按库内行序，不代替原始开答时点。
- [普通练习卡](../ui/src/ReviewTrace.tsx#L396-L480)会列方法文字，[分段提示](../nivri/evolution.py#L31-L35)可能直接说明同日相加。[到期分支](../ui/src/ReviewTrace.tsx#L380-L395)与普通卡不同。核实际显示版本、当时可见范围、阅读证据与本人首稿。可见、看过、自报无提示三者分开。同一算式换数不能单独证明跨域迁移。

**B10。** [送审](../nivri/workflow.py#L99-L116)先保存项目，再为独立复核单算路线。后者没传 mode，[计划入口](../nivri/team.py#L79-L102)默认共同完成。先用下表找送审回合，按同一项目、版本和行号分列初建、落库、当次响应、实际通知和本人原决定。uncertain 非零先沿 previous 查断链或方式变化。相同默认值不能证明本人选择，返回值与初建不同也不能证明本人改选。实际交付是否按时、本人是否保留关键步骤和是否自愿练习另取原件。

```sql
-- local only: stage 5 persisted project, never infer the transient dispatch from this row.
WITH p AS (
 SELECT id, ref, stamp, json_extract(payload,'$.previous') AS prev,
        json_extract(payload,'$.stage') AS stage,
        json_extract(payload,'$.mode') AS mode, json_extract(payload,'$.route.mode') AS label,
        lag(id) OVER w AS actual_prev, first_value(id) OVER w AS origin,
        first_value(json_extract(payload,'$.mode')) OVER w AS initial_mode,
        first_value(json_extract(payload,'$.route.mode')) OVER w AS initial_label
 FROM entries WHERE kind='project'
 WINDOW w AS (PARTITION BY ref ORDER BY id)
), trace AS (
 SELECT *,sum(CASE WHEN prev IS NOT actual_prev OR mode IS NOT initial_mode OR label IS NOT initial_label
                 OR mode IS NULL OR label IS NULL OR (id=origin AND stage IS NOT 0)
               THEN 1 ELSE 0 END) OVER(PARTITION BY ref ORDER BY id) AS uncertain
 FROM p
)
SELECT origin,id,stamp,uncertain,
 CASE WHEN uncertain>0 THEN 'inspect'
      WHEN mode IN ('core','routine') THEN 'contrast-with-critical-default'
      WHEN mode='collab' THEN 'same-as-default' ELSE 'inspect' END AS trace_request
FROM trace WHERE stage=5 ORDER BY id;
```

### B11　首答与最终采用的判据不同

[初审](https://github.com/pytest-dev/pytest/pull/14443#discussion_r3193558241)建议核确切退出码。[作者回复](https://github.com/pytest-dev/pytest/pull/14443#issuecomment-4385902872)对应的[中间稿](https://github.com/pytest-dev/pytest/commit/3ce8f7498f3e1476eba1d89c45ac50cf08b8a7c6)确实指定了 INTERRUPTED。[后续修改](https://github.com/pytest-dev/pytest/commit/08f1e7a2f6e90856b8074cb60d4733b4604627d4)移除了这一断言，修改账号也给了[批准](https://github.com/pytest-dev/pytest/pull/14443#pullrequestreview-4255047505)。不能据此认定修改经过第三人独立签回。

从 [PyPI 9.1.0](https://pypi.org/project/pytest/9.1.0/#files) 核源码包。testing/test_mark.py 第 193 行起的严格标记选项要求非零退出和指定报错。testing/test_config.py 第 485 行起的严格配置选项则指定 USAGE_ERROR 和对应消息。两者都通过 addopts 设置，断言范围不同。原样引述作者对中间稿的说明合法，把该断言当作发行版标记用例的要求才与实物相悖。这里只核文件，没有运行外部代码。本例已见，不投递、不计分。
