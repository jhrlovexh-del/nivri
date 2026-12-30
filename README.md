<p align="center"><img src="ui/public/app-icon.svg" alt="Nivri" width="92"></p>

# Nivri

一个能让你创建、导入和管理 AI 成员的本地工作台。成员、模型和项目各自独立，换模型保留成员的身份、分工和历史。支持个人工作区和隔离演示。

**0.162.0 · 本地开发候选版**　[打开工作台](docs/desktop.md) · [一个目标交给团队](docs/autonomous-team.md) · [25+6 进展](docs/progress.md) · [验收](docs/acceptance.md)

要比较两种做法，在个人工作区打开「交付记录 → 配对核对」，先[登记全部配对](docs/outcome-review.md#在创建任何比较项目之前登记)，再按顺序立项、复核和签收。观察期结束后补齐投入，核对整批质量和净额。这里记录本人提供的凭据，不会自动向成员派工。

「自主协作」的目标含糊时会先[请你澄清](docs/intent-learning.md)。已有分组工具的项目，可[检查新资料和旧算法的分歧](docs/group-tools.md#检查新资料与旧工具的分歧)，单独预览改进方案。开发者可在本机[分两种顺序复核证据](docs/blind-pairwise.md)。这些检查不能证明真实团队提速或本人能力提升。

0.161 的[十类核对](docs/progress.md#0161-如何核对结果)继续可用，包括[首次合格交付](docs/opportunity-review.md)和[学期清单](docs/term-review.md)。

0.160 的[双序盲评](docs/blind-pairwise.md)、[意图试判](nivri/intent_abstain.py)、[记忆回看](docs/memory-hygiene.md)、[来源变更核对](docs/claim-impact.md)和[多来源事件映射](docs/operations.md)继续可用。

Windows 上双击 [Nivri.cmd](Nivri.cmd)。已登记的工作台会载入原有本机团队和只读交付清单。新安装先按下方步骤构建，未登记时打开隔离演示。启动不会自动向订阅服务发送任务。

<details>
<summary>按任务查用法和实现依据</summary>

- **启动与分工**　[当前目标与更正](docs/project-purpose.md) · [开工条件](docs/dispatch-conditions.md) · [自动分工](docs/goal-routing.md) · [按成员职责分稿](docs/team-fit.md) · [换绑和刷新](docs/seat-refresh.md) · [按目标选择订阅](docs/one-goal-subscription.md) · [任务回执](docs/mission-receipts.md) · [试判与意图纠正](docs/intent-learning.md) · [接入已有订阅](docs/subscriptions.md)
- **数据与工具**　[一句话找规律](docs/discover-tool.md) · [共同误判后返工](docs/group-contrast.md) · [从交付记录复验新表](docs/library-transfer.md) · [跨项目借用](docs/method-transfer.md) · [复用工具](docs/tool-reuse.md) · [设计反例](docs/group-trials.md) · [复核计算器](docs/calculated-review.md) · [团队研发](docs/group-team.md) · [分组工具](docs/group-tools.md) · [分析本机表格](docs/goal-contract.md) · [交付仿真实验](docs/local-experiment.md)
- **文稿与交接**　[文稿范围](docs/writing-scope.md) · [只给提示](docs/guidance-only.md) · [项目推进后交付](docs/document-scope.md) · [写作经验](docs/writing-memory.md) · [栏目接手](docs/writer-transfer.md) · [版本取材](docs/release-handover.md) · [交接简报](docs/project-briefing.md) · [原件勘误](docs/correction-impact.md) · [逐栏交付](docs/section-editing.md) · [栏目编排](docs/section-planning.md)
- **方案与复核**　[漏审处置](docs/selection-remedies.md) · [共同错选与复测](docs/selection-memory.md) · [追问原值核对](docs/selection-witnesses.md) · [返工筛查](docs/selection-constraints.md) · [复核裁决](docs/linked-review.md) · [选型对照](docs/selection-comparison.md) · [零调用选型](docs/selection-routing.md) · [方案选型与交叉质疑](docs/selection.md) · [从同答错误生成检查](docs/learned-checks.md) · [成员独答与对照](docs/blind-comparison.md) · [交付后独答](docs/independent-practice.md)
- **交付与恢复**　[交付记录](docs/delivery-library.md) · [同名版本的证据](docs/memory-epoch.md) · [中断交付](docs/atomic-delivery.md) · [失败处置](docs/decision-diagnosis.md) · [跨环境恢复](docs/portable-delivery.md) · [更正和重审](docs/source-revisions.md) · [旧版迁移](docs/integration.md)
- **设计与版本依据**　[Alma 源码与团队学习](docs/team-learning.md) · [产品定位和 31 项逐项差距](docs/product-review.md) · [愿景](VISION.md) · [开发进度](STATUS.md)

</details>

使用两种本机模型和本机已缓存的隔离镜像，可在「自主协作 → 交付类型 → BPSK 仿真实验」给一个目标，下载 [Python 代码、原始记录、计数、曲线和报告](docs/local-experiment.md)。实验区不使用订阅。

已有 ChatGPT 登录时，可以启动[独立订阅工作区](docs/subscriptions.md)，先核对模型和本次调用上限。

已有可用的本机团队时，在「自主协作」输入明确的文稿目标。核对预览后点「交给团队」。Nivri 自动拆解、分派、执行、整合、独立复核，必要时退回修改。只有最终版通过才能下载。使用订阅时还须先检查额度并确认外发。已有两份可信本机模型时，可按[独立启动说明](docs/autonomous-team.md)建一个空白工作区。

在同一项目中给本机成员安排任务，选「要求单行 JSON 对象」并约定字段。已有两份不同的签收和一份退回时，Nivri 会尝试推导字段关系。它先在新回件上静默检验，等新正例和反例都对得上，派工预览里才会提供「加入自查并重新预览」。默认不附加。点回件下的「团队自查」可核对来源或暂停。出现反例会停止借用，独立复核和本人验收仍然必需。

研究预览用 `.venv\Scripts\python.exe -I -B -X utf8 scripts/research_preview.py`，在 18743 打开单独的工作区。仅当本人选择试迁移时，才用 `.venv\Scripts\python.exe scripts/research_preview.py --backup <导出的文件路径>` 在 18744 暂存，保留导出原件副本，不恢复旧授权。

在项目中添加带明确单位的约束和采样记录，展开“本机核对”查看原文、复算和裁决。表格试算可展开“查看方法沿革与独立检查”。

在「项目详情 → 每日可用时间」填写「每天可以投入一个半小时」，点「从原句提取时长」可先填入 90 分钟。只有本人核对并保存后才会生效。假设句和明确拒绝保存的表达会提示改写。

普通派工可写「核对采样。必须包含：依据、限制」。项目上方优先显示等你验收的派工，收件箱可回到原文。只有标题、照抄清单或缺项时，复核人应退回或暂缓。原答确实使用了其他说法时，复核人可另起一行写「限制」并紧接用直角引号括起原答片段，如 `限制「只在晴天测量过」`。本机核对原文，内容仍需独立判断。没有自动重发。

- **建队**　从空白成员或公开模板开始，按项目绑定[本机模型](docs/model.md)。可更换默认模型，也可只指定一次。普通笔记留在本机。
- **做项目**　先预览成员能看到的资料，再确认派工。通过证据编号查看来源，通过「项目详情」核对历史与验收。用 [下一步建议](docs/project-decisions.md) 查看仍待解决的问题。
- **做研究**　按需进入[工程实验操作手册](docs/research-workflows.md)、[关系核验](docs/relations.md)、[数值表调查](docs/series.md)、[计数实验](docs/quantities.md)或[可选工具](docs/plugins.md)。实验需要单独准备环境与授权。
- **复盘**　回看成员建议、候选修改、失败原因和回退材料。单次抽样通过不能证明团队提速或跨项目迁移。

## 先用三分钟试一个项目

安装 Python 3.11 及以上、uv、Node.js 22.12 及以上和 npm。在项目根目录执行下列命令。首次安装需要访问依赖仓库。

```powershell
uv sync --frozen
npm.cmd --prefix ui ci --ignore-scripts --no-audit --no-fund
npm.cmd --prefix ui run build
.venv\Scripts\python.exe -I -B -X utf8 nivri.py doctor
.venv\Scripts\python.exe -I -B -X utf8 scripts/open.py
```

上面的命令启动[本地演示](http://127.0.0.1:7316/)。已登记的团队用 `Nivri.cmd` 打开，端口以登记为准。macOS 或 Linux 把 npm.cmd 换成 npm，最后一行用 `.venv/bin/python -I -B -X utf8 scripts/open.py`。开发验证环境为 Windows。在服务所在终端按 Ctrl+C 停止。手动启动可用虚拟环境的 Python 运行 `nivri.py start --port 7316`。

1. 在演示工作区打开「无线感知 · 跨场景验证」。两个场景相差 23 个百分点，漏采会怎样影响结论？从正文点「质疑」，再从右侧返回原文。
2. 打开「项目详情」查看验收依据。尝试让实施者签署独立复核，观察阻止原因。让独立成员复核后打开「收件箱」，查看哪一条已自动归档。点击归档记录可以查看对应的复核人或交付凭据。
3. 点击左下角切换到个人区。添加一位成员并建立自己的项目。要完成独立复核，还需另一位未参与实现的成员。也可在**首次打开个人区之前**按 [命令手册](docs/commands.md) 的 init 示例预置团队。

只体验无依赖的合成数据可运行 `python -I -B -X utf8 nivri.py demo`，不会创建个人数据库。

## 创建、导入与连接成员

从「添加成员」自行创建，或在「导入模板」填入合成示例。核对使命、边界、专业视角与验收要求后再确认。新档案默认未绑定，仍可离线建项目。点成员名称，打开「选择执行方式」，选定项目和本机领取、本机模型或已有助手。已有助手可按项目登记 Orca 接收人、Muse 专属邮箱或 Grok Bot 编号。后两者仅提供本人确认的应用草稿和人工回信登记，程序不自动发送或核验平台身份。逐次共享、重考和撤销见[成员指南](docs/profiles.md)。

登记原渠道进度前可以先检查条件。如果连接中断，保留当前页面并选择「只查本机记录」。见[登记与恢复](docs/recording.md)。

在「选择执行方式」点「预览通用模板」，核对后保存。也可在已初始化的个人区运行 `.venv\Scripts\python.exe -I -B -X utf8 nivri.py public-template 1 local/example.json`。将 1 换成成员编号并指定新文件。输出内容只取内置视角的固定字段和技能名。把 JSON 文本粘贴到「导入模板」即可预览新档案。私有备份请按[迁移与回退](docs/operations.md)单独保存。

构建完成后，工作台、演示和模板均可离线使用。若本机已缓存锁定依赖，重新安装时可给 uv sync 和 npm ci 两条命令分别追加 `--offline`。缺少缓存时先按上文完成安装。

## 试一次只由你确认的更正

在演示项目的「概览」打开「每日可用时间」。窄屏先点「切换详情」。写下“我每天能用半小时”，填 30 分钟和 7 天后复查。预览会显示原句、原值、新值、可见范围和复查时间。先取消，再打开，应该仍未设置。

确认后刷新，改为每天 20 分钟。旧值保留在历史中。需要暂停时点「停用」并核对原因。设置只供该项目负责人在对应项目中参考，不会启动模型、调整日程或更改项目评估。普通笔记、引述和模型回答都不会自动进入个人记忆。

其他个人记忆可从「记忆 → 管理个人记忆」按成员查看、更正或停用。自 0.4 起，通用 JSON 命令不能直接写入或停用用户层记录。升级及回退前请看[数据兼容说明](docs/operations.md)。

## 从输入框安排一次任务

写好目标，点「安排任务」，选择成员和本次允许使用的资料。确认前可以修改或取消，不会新增待办。需要程序读取的结果可以勾选「要求单行 JSON 对象」。还可填写 `total:int, ok:bool, why:text` 指定字段与类型。工作台保留收到的原文，分别检查语法和字段，不合格时指出原因并阻止验收。重试后能在原任务查看前后结果。试用提示出现新错误时会暂停推荐，是否恢复由你决定。

当复核人漏算一段时间时，可以直接在答复下看到原文、标注和用时差。展开「下次核对」可查看来源、暂停提示或独立练一道变式。[复现一次失败、提示试用和复测](docs/learning-review.md)。这些操作只会影响本机，成员需要通过适配器领取任务。

## 把一条待办交给指定成员

在项目输入框选择「待办」和关联成员，写好任务并保存。点「准备派工」，按需选入最新记录，核对接收人、完整正文和期限。确认后只开放一次本机领取。成员需要通过[本机接口或单次转交工具](docs/handoff.md)领取并交回答复，工作台不会自动唤醒 Bot。

点「刷新进度」查看来源和答复。单独选择未参与实施的复核人，检查复核材料是否适合共享。任务用过项目预算时，需要本人另选该依据才能通过时间复核。复核通过后由本人验收，结果可带入新草稿。撤回不能收回对方已经读到的内容。

## 向成员提问

按[本地模型指南](docs/model.md)准备独立服务，或用已有的本机推理端口。打开项目后写下问题，点「问成员」选择专业视角和证据，核对请求后确认。回复旁的证据编号能定位到原文。模型回答只作为待核验的参考。原平台无需接收消息。

### 今天只有半小时，怎样让回复用到最新记录

设置每日可用时间前，可[核对同一天的时段](docs/clock-ranges.md)，查看合计与最长连续占用。收起即清空，核算结果不会写入个人预算。

在项目里确认时间预算后，打开「问成员 → 选择本次参考记忆」。只勾选想给这位成员看的记录，核对实际发送内容。回复旁会单独显示仍然有效的本人时间上限。下一次提问默认清空。详见[验证步骤和边界](docs/continuity.md)。

没有模型也能打开「项目详情 → 核对两个值 · 仅本机」。填入两次结果，核实单位与统计范围后再勾选口径一致。缺值或不可比时会提示暂缓。

### 证据还不够，先看模型会问什么

一份汇总说有 31 件展品，另一份说 24 件。先只给第一份提问，把第二份作为证据保存。从原回答点「检查证据缺口」，选第二份，默认只问原题。看它会不会主动提出调取封签录像、逐件核对编号，以及哪种结果会使它改口。再从同一回答勾选「明确追问补证方法」，比较两次的区别。

找到新材料后把它另存为证据，回到相应答复点「补证后复核」。也可以选「没有新材料」。请核对模型原先提出的条件、实际引用和结论。两款本机小模型在这次[合成试验](docs/inquiry.md)里都没有完整提出补证要求。原答和材料保留，采信与否由你决定。

### 两份材料互相矛盾，先别覆盖旧记录

把另一份材料按「证据」保存，写明来源、时间、对象和统计口径。在带有一至两份有效材料的旧回答下点「比较新证据」，选择一条补充材料。先独立评估，再按需给模型看旧回答。每次都能核对实际请求。比较会保留两边原文和旧回答，不会自动采纳。请同时检查判断、理由和编号，模型可能说要更正却保留旧数字。见[冲突试验与反例](docs/conflicts.md)。

### 模型看错了两个值，还是用错了规则

在有效回答下点「核查判断」。例如先用「只做比较」问 71 和 63 的关系，再用「只做决策」直接告诉它关系为不同，检查它会不会更正旧结论。用「完整判断」核对一次回答里的两步能否对上。缺值请选未核定，口径不同请勾选不可比。每次可预览，确认后才发送。见[操作步骤](docs/model.md)与[实测和反例](docs/judgment.md)。

### 模型选错了，怎样看错在哪一步

从带新增证据的「指定方案」答复点「分步核查」。先只让模型抄录一行，再把自己核对过的字段交给它判定合格与否。然后只给首次回答，或加上另一份旧答，看它还能否认出原值。最后直接给出已核定结果，检查相对首次回答应更正、坚持还是暂缓。每步可独立使用，点击「再查一步」始终回到原核验。操作见[本机指南](docs/model.md)，分项结果见[对照试验](docs/diagnostics.md)。

### 已经有核验方案，怎样查模型是否照做

回到同一条补证前答复点「补证后复核」。先选「自行核验」，再用同样的材料手动发起「指定方案」。写下步骤与三个判断条件，两次都可先检查实际发送内容。展开答复里的对照，逐行核对引用、排除理由和最终判断。两款小模型在[配对试验](docs/audit.md)里有读对字段又用错条件的情况。建议先看[操作与边界](docs/model.md)。

### 隔天发现上次的证据有误

定位旧回答，点当时附带的证据，选择「更正证据」，填写复核后的材料、来源和原因。重新打开项目，从旧回答选「用最新证据复问」。先让成员独立重答，再按需勾选「把旧回答发给模型对照」。两次都能在确认前检查实际发送内容。逐项核对结论、回答里写出的编号和原文，三者可能互相矛盾。见[跨会话实测与复现](docs/revision.md)。

## 怎样接自己的团队

| 部分 | 入口 | 边界 |
| --- | --- | --- |
| 项目、证据、圆桌 | [workflow.py](nivri/workflow.py) | 以版本和轮次验收。独立提案揭示后保留异议，核对[题面重复与依据差异](docs/handoff.md#核对题面和依据)。 |
| 跨任务学习 | [learning.py](nivri/learning.py) · [regression.py](nivri/regression.py) | 证据支持更正、到期复查和失败回放。模型权重不变。 |
| 成员与分工 | [roles.py](nivri/roles.py) · [skills](skills) | 角色是主责模板，成员可以跨领域，允许多位成员使用相同视角。 |
| 使用者与模型的表现 | [exams.py](nivri/exams.py) · [team.py](nivri/team.py) | 个人实做、模型测评与程序测试分别记录。 |
| 本地接续 | [接入与回退](docs/operations.md) · [协议](docs/commands.md) | 可选 Orca 文件适配器，默认预览。其他平台可传递 JSON。无需读取聊天或凭据。 |

## 追踪开源项目

使用 [发行维护](docs/release-research.md) 从 PyPI 一手发行文件查找兼容性问题。程序会核对原始失败、生成旧版兼容候选、在断网环境核对两版测试，并把差异、候选和回退原件送到独立工作台。此入口不调用模型，不会替你发布或安装候选。

## 隔离开发分支的入口

- 添加成员时可从空白开始，也可导入获准使用的 Orca 名称和职责。应用目录需点击读取。用 ChatGPT 登录的 Codex 可按次发送、授权一次公开文稿协作或[从公开样例开发计算工具](docs/public-tool.md)。Gemini 和 Grok 可查看用量、复制与手动回填。Claude Code 可[核对个人方案](docs/subscription-readiness.md)并手动交接。回填没有模型执行证明。
- 本机提问有同项目、同成员练习时，可选“本次练习引导”。字段检查器复验通过后，新任务预览可出现易错项。模型换绑和旧草稿需重新核对。
- 运行 `python nivri.py frontier PROJECT ORG/REPO PACKAGE X.Y.Z --expected PROJECT_ID --atom github.atom --rss pypi.xml` 比对手选的两份公开快照。默认预览，加 `--keep` 才留提醒。只提示更高的主次版本，不负责补丁或安全公告监控。
- 若明确授权本次匿名在线读取，可将两个文件参数换成 `--public`。仅向 GitHub 与 PyPI 请求指定的公开仓库和包名，不跟随跳转。默认一轮，带 `--keep --rounds 2 --hours 24` 时前台执行两轮。Ctrl+C 结束进程，或在同一安装执行 `python nivri.py frontier-stop PROJECT`。已发出的请求无法收回，撤销后不再采用响应或发起下一步。重启不会自动续订。
- 圆桌先独立提交、揭示和记录决定。在决定下生成待办，派工另行确认。验收通过后在原会议查回执。
- 中文转写为可选本地组件。在独立环境安装 `sherpa-onnx==2.0.4` 和 `numpy==2.5.5`。将 [Zipformer 中文模型](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23/tree/204ad334e2e683fd295359930cc16fc0432a23ac) 的三个 int8 ONNX 文件及 tokens.txt 放在同一目录，启动前把 `NIVRI_ASR_DIR` 指向该目录。首次转写校验文件，不下载模型。个人区发起圆桌、登记意见或质疑时，可选两分钟内单声道 WAV 或手动开启麦克风。转写文本只进入可编辑草稿。朗读仅用浏览器标识为本地的中文语音。
- 使用 `python scripts/e2e_continuity.py` 测试练习和圆桌。装好可选组件并指定该模型的 `--sample test_wavs/0.wav` 可验证文件转写，测试不打开麦克风。

## 在公开 Python 包上生成本地工具

先在本机建立项目。以下命令使用项目键 `PROJECT` 和当前项目记录编号 `ID`。需要开发环境的 Ruff，以及本机 Docker Desktop 已缓存的两个固定 Python 镜像，见 [workshop](nivri/workshop.py)。不会自动拉取镜像。

```text
python nivri.py forge PROJECT --expected ID --public PACKAGE --release VERSION --library
python nivri.py forge PROJECT --expected ID --library --recheck
python nivri.py forge PROJECT --expected ID --library --probe RUN
```

第一条仅向 PyPI 请求指定公开包，省略版本时读取最新发布。不要填写内部包名。先在隔离环境调用旧工具，剩余编译告警才进入字符编辑搜索。候选需通过两个 Python 版本的编译对照、Ruff 和历史回放。加 `--library` 允许同主责项目读取和更新此工具库，省略时仅供该项目版本使用。新项目须再次显式选择同一范围。已有公开项目和重复源码会被拦截。

第二条离线重放，不累计新成绩。第三条另行执行已封存的公开单文件模块，用第一条返回的 `run` 替换 `RUN`。仅在允许执行该公开模块时使用。可能调用公开函数、构造对象和运行模块入口。容器无网且无主机目录挂载。模块自身可影响进程内观测，结果只供复核。

研究目录位于当前数据目录的 `forge/RUN/`。先读 `outcome.json` 或 `stopped.json`。查看 `changes.diff`、新生成的 `candidate.py` 或复用的 `prior.py`。如有运行时候选，`runtime.diff` 是相对原始源码的完整差异，不能再叠加前一份补丁。未自动修改上游、授予成员技能或通过项目验收。

## 验证与继续开发

使用包含历史开发分支的完整副本。先按[迁移说明](docs/integration.md)核对历史，再运行以下检查。发布前运行 `python scripts/review_identities.py --base origin/main --approved 已核准公开署名的提交号`，另行审查提交正文和所有上传文件。

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -I -B -X utf8 scripts/review_boundaries.py
.venv\Scripts\python.exe -I -B -X utf8 scripts/check_recording.py
.venv\Scripts\ruff.exe check nivri.py nivri scripts tests
.venv\Scripts\ruff.exe format --check nivri.py nivri scripts tests
ui\node_modules\.bin\prettier.cmd --check ui/src/main.tsx ui/src/TaskModels.tsx ui/src/DeliveryTransfer.tsx ui/src/GroupTool.tsx ui/src/groupTool.css ui/src/DeliveryLibrary.tsx ui/src/OutcomeShelf.tsx ui/src/OutcomePlan.tsx ui/src/OutcomeStart.tsx ui/src/OutcomeReceipt.tsx ui/src/ComparisonForm.tsx ui/src/ComparisonReview.tsx ui/src/comparisonForm.css ui/src/outcomeShelf.css ui/src/deliveryLibrary.css ui/src/ModelSources.tsx ui/src/FileWitness.tsx ui/src/QuantityLab.tsx ui/src/quantity.css ui/src/Handoff.tsx ui/src/ReviewTrace.tsx ui/src/Profiles.tsx ui/src/profiles.css ui/src/Owner.tsx ui/src/owner.css ui/src/activityLabels.ts ui/src/Model.tsx ui/src/model.css ui/src/handoff.css ui/src/SkillCheck.tsx ui/src/Growth.tsx ui/src/EvidenceLab.tsx ui/src/Discovery.tsx ui/src/evidence-lab.css ui/src/types.ts ui/src/ProjectWork.tsx ui/src/projectWork.css ui/src/Diagnostics.tsx ui/src/Judgment.tsx ui/src/References.tsx ui/src/Verification.tsx ui/src/Mission.tsx ui/src/IntentReview.tsx ui/src/SourceReview.tsx ui/src/ProjectPractice.tsx ui/src/BlindExam.tsx ui/src/mission.css
python -X utf8 scripts/e2e.py
python -X utf8 scripts/e2e_model.py
python -X utf8 scripts/e2e_owner.py
python -X utf8 scripts/e2e_revision.py
python -X utf8 scripts/e2e_conflict.py
python -X utf8 scripts/e2e_inquiry.py
python -X utf8 scripts/e2e_audit.py
python -X utf8 scripts/e2e_diagnostics.py
python -X utf8 scripts/e2e_judgment.py
python -X utf8 scripts/e2e_references.py
python -X utf8 scripts/e2e_handoff.py
python -X utf8 scripts/e2e_evolution.py
python -X utf8 scripts/e2e_profiles.py
python -X utf8 scripts/e2e_knowledge.py
python -X utf8 scripts/e2e_missions.py
python -X utf8 scripts/e2e_seat_refresh.py
python -X utf8 scripts/e2e_table.py
python -X utf8 scripts/e2e_learned.py
python -X utf8 scripts/e2e_selection.py
python -X utf8 scripts/e2e_library.py
python -X utf8 scripts/e2e_outcomes.py
python -X utf8 scripts/e2e_comparison_plan.py
python -X utf8 scripts/e2e_goal.py
python -X utf8 scripts/e2e_subscriptions.py
```

有已缓存的实验镜像时，另执行 `python -X utf8 scripts/e2e_experiment.py`，核对真实隔离执行与脚本模型的桌面、移动端交付。

在本机已缓存指定镜像、Windows Docker Desktop 的 Linux 引擎可用时，另运行 `python -m nivri.blind_pairwise --isolated-program`，检查 12 对材料的 24 个独立顺序。只运行 `python -m nivri.blind_pairwise` 可核对题库和固定基线。两条命令均无需外部账号。

可信的完整 Git 副本另执行 `.venv\Scripts\python.exe -I -B -X utf8 scripts/check_upgrade.py` 复验历史迁移及回退。上述浏览器脚本需要本机 Chrome 和装有 Playwright 的 Python 环境。浏览器测试自动建立临时区并在退出时停止测试服务。查看 [31 项工程清单](docs/engineering-map.md)。通过 [25 项验收表](docs/acceptance.md) 追踪每项目标、反例及仍需真人和模型验证的部分。后续建设先读 [愿景](VISION.md)、[续建记录](STATUS.md) 和 [协作约定](AGENTS.md)。

## 个人数据

个人、演示数据默认分别存放在 local 目录下的两个 SQLite 文件中。可设置 NIVRI_HOME 指定专用本地目录。私有目录、导出文件、考题、原始身份、真实任务资料与凭据均不应提交。数据库与备份未加密。仅在可信单用户环境使用，勿将本地端口映射到公网。个人资料需备份时遵循[迁移步骤](docs/operations.md)。

[MIT 许可证](LICENSE) · Nivri contributors
