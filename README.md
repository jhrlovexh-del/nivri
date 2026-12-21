<p align="center"><img src="ui/public/app-icon.svg" alt="Nivri" width="92"></p>

# Nivri

一个让人带着 AI 团队持续工作的本地工作台。项目换了版本，能查到哪条证据还有效。成员意见相左，能先独立回答，再面对同一个反例。助手交付了作品，还能单独检验使用者自己掌握了多少。

**0.109.0 · 开发候选版**。Python 负责验收、记录和复查，React 提供工作区。内置六种专业视角，人数可调。核心不依赖特定助手、模型或 API 密钥。普通笔记保存在本机。可选的[本机模型](docs/model.md)支持在项目内向指定成员提问，预览后再发送。回答会留下来源与回执。

拿到答复后，在「选择复核人」弹窗里点「根据已有回执建议复核人和疑点」。Nivri 会筛选符合当前项目限制的复核人。证据足够时，还会从此前签收及被驳回的结构化答复中推导候选检查规则。也可以用 [next 命令](docs/project-decisions.md) 查看项目下一步。查询不会发出任务。

发布前可以运行 `python scripts/review_identities.py --base origin/main --approved 已核准公开署名的提交号`，对比待发布历史的原始作者和提交者。输出只显示提交号和差异位置。身份变更需逐条核对，此项不能代替对正文、文件和全部待推历史的隐私审查。

在[实验室](docs/relations.md)核对重复失败和工程对照。检查整库测试依赖时，可同时比对导入位置、依赖边和逐题结果。遇到读数对不上时，可[推导计数方法](docs/quantities.md)，在未见输入上先封存预测，再独立核对。若确实测得零，可选计量模式。出现反例后可补充独立观测，再用新材料验证适用条件。仅处理本机材料，保留原有验收与发布要求。旧技能申报若有重复编号，可在技能页对照有疑问的两条记录。[开发者复查](docs/relations.md)可以从同一接口的决策变化生成反例。多次保留同类工程对照后，可以在实验室看到下一次值得复查的范围和此前可能错过的机会。

[可选工具与已有例行任务](docs/plugins.md)支持本机核对版本、来源和时间冲突。常规协作无需启动插件。

工作区默认把空间留给项目正文。点正文中的证据编号可查看出处，点「项目详情」可核对历史和验收。手机上按需打开侧栏。可在证据卡上「记录结论」，通过编号追溯依据。更正或撤回证据会暂停关联结论。撤回前可查看哪些提问、派工、复核和复用用了这份材料。核对期间发生变化时，原确认失效。同一成员在同一项目版本、记录名称和范围下的结论发生冲突后，停用其中一条不会恢复另一条的旧授权。点击待复查的结论，核对依据并另存新版本。

收到 Orca 回信后，可[复核原件并比较两种工作方式](docs/receipt-review.md)，不会重新投递。加上 `--explain` 可查看中文简报。同题换成员仍会一并检查。遇到易混淆的凭据，可以在实验室[从正反例生成检查工具](docs/evidence-lab.md)。用其他领域复查，决定是否启用提示。

已有工作区可[从旧导出建立试用副本](docs/integration.md)，核对数据再决定是否切换。用同一个端口打开其他安装会被启动器拒绝。

有两次独立实验的数值表时，用[本机检查工具](docs/series.md)自动寻找列间和跨时刻的关系，遇到反例后更换解释并另取新表复测。程序会主动改变同一时刻的两列，寻找能绕过已有公式的错误，并尝试用历史值补查。

实验室的[计数实验](docs/quantities.md)遇到超时会单独说明。停用后仍须换新材料核验。

在完整开发副本执行 `python -m scripts.migration_plan`，从提交中的包版本[查找漏测的迁移起点](docs/integration.md)。只生成并运行名单删项对照，不运行历史程序。

## 先用三分钟试一个项目

安装 Python 3.11 及以上、uv、Node.js 22.12 及以上和 npm。在项目根目录执行下列命令。首次安装需要访问依赖仓库。

```powershell
uv sync --frozen
npm.cmd --prefix ui ci --ignore-scripts --no-audit --no-fund
npm.cmd --prefix ui run build
.venv\Scripts\python.exe -I -B -X utf8 nivri.py doctor
.venv\Scripts\python.exe -I -B -X utf8 scripts/open.py
```

Windows 再次使用可双击 `Nivri.cmd`。macOS 或 Linux 把 npm.cmd 换成 npm，最后一行用 `.venv/bin/python -I -B -X utf8 scripts/open.py`。开发验证环境为 Windows。启动后打开 [本地工作台](http://127.0.0.1:7316/)。在服务所在终端按 Ctrl+C 停止。手动启动可用虚拟环境的 Python 运行 `nivri.py start --port 7316`。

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

## 复跑一次真实工程缺陷

[恢复对照](docs/recovery-trial.md)展示如何从旧版校验失败后残留数据的反例，选出额外检查并核对新变式。只使用合成备份和独立临时库。运行结果待复核，不会修改正式策略。

## 核对重复凭据

如果 Grok Bot 只显示「复制对话 ID」，用[私聊核对](docs/handoff.md)在本机确认同一段对话，全程不需要发布助手或变更权限。

两份材料的编号、用量单位或摘要写法不一致时，可以用 `python -I nivri.py link-evidence` 从既有配对证据中学习核对方法，换一批材料独立检查。见[离线对应实验与已知退化](docs/link-lab.md)。换一项读数仍然命中同一位置时，可用 `challenge` 检查冲突，附加 `--explain` 按行查看待核对的列。命令行无需启动服务。直接检查两份文件时，可打开实验室的「核对两份文件的内容」，浏览器内逐字节比较，合上即清除。结果仅供复核。

有些来源只差全角和半角，另一些编号的大小写有实际含义。工作台保留原文，提示重复计时和重复成果依据。用 `python -m scripts.locator_trial` 复跑[本机对照](docs/locator-trial.md)，查看候选规则在哪些输入上会误判。试验只输出建议，不启用规则。

## 离线试读项目文档

用 `python -I nivri/project_trial.py snapshot` 扫描已安全解包的静态隔离副本，不在项目内执行代码。附加一个不存在的同级输出目录作为第二参数，可为根 README.md 中有唯一同名候选的缺失文件生成试读工具、测试、报告和 HOWTO.txt。工具输出到标准输出。保留原件并核对目标与章节，放弃试读时切回原件。输出可能含私有路径，仅限本地。

只检查简单 Markdown 相对文件引用和部分 RST 指令，最多两万个文件和 16 MB 文档。无命中不能证明项目正确。同名文件可能无关，生成页面、代码示例、嵌入片段和大小写规则都需要人工复核。没有进程沙箱功能。传入 JSONL 清单文件时按关注人数降序筛选，每行为数组，依次为仓库、许可、是否分叉、是否归档、星数、大小 KiB 和分支。接触史和内容去重另查。

## 本机工具研发（实验）

仅限可公开的小型 JSON 任务。在 Windows 上使用可信的本机离线模型，按 docs/model.md 设置 NIVRI_MODEL、NIVRI_MODEL_PORT，建议 NIVRI_MAX_TOKENS=768。需已有 Docker Desktop Linux 引擎及 nivri/workshop.py 中固定摘要的 Python 镜像。不会自动拉取镜像。容器共享内核，只在可信、已更新的开发环境中试用。生成源码只经容器执行，不要直接导入。结果文件包含原始输入、源码、错误，留在 local/。

需求文件只含 goal 字符串与 examples 数组，每项为 [输入,预期返回值]，最多八项。程序先独立请求一个边界样例，再请求 Python 函数。错误返回给同一模型修改，最多四次代码请求。模型自测有误时可能误导修订，保留通过公开样例的候选供审查。没有合格候选时退出码为 1。

    python -m nivri.workshop develop local/tool.json local/request.json --attempts 3
    python -m nivri.workshop verify local/tool.json local/heldout.json
    python -m nivri.workshop run local/tool.json local/input.json

第二步由验收者另备未见输入与预期值数组。先固定文件摘要，核对输出的工具与题集摘要。拒绝公开或自测输入，答案留在宿主，结果不回灌模型。第三步只需一个 JSON 输入。运行不代表通过验收。无自动安装、晋升、派工或项目写入。停用时停止调用，旧成果原样保留。

### 让通过独立检查的工具参与下一次选择

每个库仅对应一个由本人指定的行为约定。仅用可信本地文件。验收者先冻结候选摘要、全新检查数据和预期值，再明确选择是否加入。验收按输入摘要排除本库已记录的输入。请自行保管不同检查集，库外用过的输入无法全面识别。

    python -m nivri.tool_library local/tools.db admit --artifact local/tool.json --suite local/fresh.json
    python -m nivri.workshop develop local/next.json local/another.json --library local/tools.db
    python -m nivri.tool_library local/tools.db challenge --suite local/new-check.json
    python -m nivri.tool_library local/tools.db list
    python -m nivri.tool_library local/tools.db disable --tool SOURCE_SHA256

最多保留四个可选版本。新请求按新到旧重跑公开样例，首个通过者直接复用，记录来源和请求摘要。未命中才读取本机模型配置，未配置时停止。样例可能不足以表达目标，复用后仍应独立检查。新检查从最新版开始，失败则停用并复查旧版，直至找到通过者或耗尽。新版本入库失败即使回退成功也返回非零。容器设施报错中止事务。停用仅影响库内后续选择，已导出的文件保持独立。数据库含源码与公开样例，只保存在本机。

### 从两个公开发行包开始调查

先准备同一项目的两个可信纯 Python wheel，核对来源和摘要。只给本机模型授权使用的公开材料，不传答案、账号或私有项目。沿用上面的本机模型和容器配置，模型端需支持 JSON Schema 输出。发行包只在容器内导入。宿主会解析归档目录和源文件语法树，不适用于恶意压缩包。缺少依赖时可给两条命令加相同的 --dependency 文件路径，最多三个纯 Python wheel，不安装、不联网。

    python -m nivri.investigate study local/old.whl local/new.whl local/research.json
    python -m nivri.investigate judge local/old.whl local/new.whl local/research.json --digest STUDY_DIGEST --export local/candidate.json

第一步自动比较新增或修改的可用一到四个位置参数调用的公开函数，优先能独立核对的新增功能。默认使用文档中的字面量交互示例，study 和 judge 均可追加同一份 --checks 测试源码 ZIP。最多查十二项、六个模块、三次提案和一轮工具研发。模型读取说明，检索包内相关文档，提出假设、输入与预测。逐版执行并重复测量，发现差异才写兼容工具。最后一条有效探针先不展示给编程模型，失败时作为反例回传。研究记录包含源码、运行结果、定位和未交付原因。返回非零时查看 stop。

第二步使用首步输出的摘要。验收进程重新抽取原示例，核对与开发输入的重叠、原包输出及至少两条稳定的新输入。全部通过才导出，可用 workshop run 调用。不要拿同一组输入重复入库。两步共用一台机器和同一发行包，摘要用于核对一致性，不能证明来源或排除模型训练时见过资料。当前只证明观测范围内的兼容性，不能推断上游有缺陷。停用命令即可停止，不影响既有项目。

### 从一个公开数据集发现可重复检查的字段关系

准备可公开、可信、UTF-8 的 CSV 或 JSON 记录数组和独立的字段说明。只处理小型快照，最多 4 MB、3 万行、48 列。JSON 只取标量，按文本比较。沿用前述本机模型和容器配置。请勿传入私有记录、验收答案或含答案的说明文件。

    python -m nivri.fieldwork partition local/data.json local/trial
    python -m nivri.fieldwork study local/trial/open.csv local/study.json --docs local/description.txt --commitment SEALED_SHA256
    python -m nivri.fieldwork judge local/trial/open.csv local/study.json --digest STUDY_DIGEST --heldout local/trial/sealed.csv --export local/checker.json
    python -m nivri.fieldwork audit local/future.csv local/checker.json

第一步按整行摘要固定分区。将输出的 sealed 摘要传入第二步，再用研究输出的 digest 执行第三步。研究进程不接收封存文件，模型仅收到必要的样例和说明摘录。研究最多尝试三组字段，最多为其中两组生成源码，比较行内相似度与错行对照，寻找同一输入稳定对应一个输出的关系。相关性不能确定因果，偶然对应可能误导提案。程序自行写候选并用公开反例修订。验收要求至少六条未见输入、三个不同输出，最多抽八条，所有结果须逐字一致。只导出抽查通过的工具。摘要核对依赖可信本机文件，不能证明外部独立性。

最后一步会在新文件中抽取最多 64 个非空短字段对，遇到首项分歧停止。分歧需回查来源，无自动写入或采用。候选与原始结果保存在本机，停止调用即可回退。

### 在本机观察公开数据文件

一个观察目录代表一个允许共享候选工具与输入摘要的范围。只在可信单用户环境中使用，指定可公开、允许本机模型读取的 CSV 或 JSON 和纯文本或 HTML 说明。请让数据生产程序完整写入后一次替换文件。使用前述本机模型和容器。下例仅检查指定的两个文件，最多检查十次，最多对两份发生变化的快照启动研发。单次研发可能超过间隔，按完成后再等待计算。

    python -m nivri.observer local/observations watch sample local/data.json local/description.txt --interval 30 --polls 10 --budget 2
    python -m nivri.observer local/observations status
    python -m nivri.observer local/observations disable 1

默认只检查一次。按 Ctrl+C 结束。无定时后台服务，不自行获取新数据。未变快照直接返回已有状态，更新时先对最多三个字段组合试用最近三个不同的已验收工具，命中后跳过推理。否则按字段研究流程研发。最多八条留出抽查须排除库内已登记的旧值，证据不足时不导出。accepted 仅表示本次抽查通过，结果在编号目录的 checker.json，原始记录在 study.json。退化或不适用不等于上游错误。手动停用会排除库内相同源码，独立导出的副本不变。

异常退出的任务不会自动重投。若系统崩溃留下 running，确认原进程已经终止后用 python -m nivri.observer local/observations abandon 1 标记对应编号。历史与快照仅在本机，不加密。不同授权范围不得共用目录。

### 先预测，再决定是否编程

字段研究先拿四条公开记录提出假设。模型须预测另一条记录的输出。预测失败后，系统给出实测反例并要求修订，只有在另一条新输入上预测正确才会进入编程。预测题和开发反例不会被计为独立验收。连续两次生成空白或被截断的源码即停止该轮。预测可能拒绝本来可行的方案，精确字符串比较不适用于容许舍入误差的项目。

在观察目录中，两次有效预测均被推翻时，接下来十次观察任务会跳过模型标识、字段、抽样与说明文件均相同的候选。更换模型权重时请使用新模型名。缺少预测、超时和格式错误不写入这项经验。用 status 查看 last_phase，包含最近的执行阶段、该阶段的尝试序号和从开始到进入该阶段的秒数。正式结果仍以任务状态和复查凭据为准。

### 在本地调查程序错误和迁移旧工具

工作坊和字段研究会把确实失败的开发输入送回同一离线容器，记录执行行和局部值变化。宿主机比对复现结果。只有一致的回放会进入诊断提示。模型提出可能原因、检索词和改法，程序按词查询本机 Python 的内置方法和标准库源码说明。文档版本可能与容器不同。跟踪和建议均不用于判分。两份源码在同一组样本和首个失败上表现相同时，下轮去掉旧代码，保留实测反例。诊断会额外消耗本地推理和容器时间。

观察命令先用最多十二条公开输入比较旧工具。没有全对的工具时，至少一半符合、正确结果有三种且能完整执行的候选可优先进入修订，代替从零预测。只有单条复现失败才把旧代码送给模型。研究记录的 transfer 和 history 记载来源及修改，reused 表示直接复用，adapted_from 表示以旧工具为起点。旧工具保持原样，停用相同源码不会停用源码不同的修订版。

观察器在生成结束后从封存部分抽取最多 64 个合格新键，仍需至少六键、三种结果。前八个逐条隔离，其余分批执行，全部通过才能登记。若发现同一输入在公开与封存数据中对应不同结果，拒绝登记。修订通过后用同一组输入复测旧版本，parent_misses 仅统计可比较的错误，运行异常时为空。通过只证明抽查范围内一致，不能证实原始资料正确。停止观察或按登记编号停用可阻止后续调用。

### 选择调查方向和检查项目变化

观察器通过输入与输出共同变化的文本片段、重复观测和原有对齐分数安排研究。对已调查过的相似方向降权。当前最多检查 32 个候选方向，跳过已否决且证据未变的方向后，仍最多为三个方向发起预测或修订。这种排序偏向文本变换，无法确定因果关系。

预测失败时，模型可以提出检索词，从本地说明中检索新的片段，再用另一条输入复查。程序修订时也可查阅说明。study.json 中的 evidence 包含位置、摘录和摘要，HTML 位置对应提取块起始处。程序不执行文档脚本、不跟随链接。请勿提供敏感文件。

同一项目再次变化时，观察器读取上次仍可用的已验收工具并校验历史分区，在本轮公开分区检查最多 64 个新增或改变的输入输出对。changes.json 会列出原记录、当前记录和工具预测之间的分歧。若原键值冲突、基线损坏或无法评估，needs_review 提醒人工复核。请核查原始资料并在可信上游更正，保留历史记录。新键暴露局部缺陷时，系统会优先针对该工具修订。若修订通过但未在相同封存样本上确认优于旧版，返回 no_confirmed_gain 并保留原工具。抽样可能漏掉变化，未覆盖删除和所有字段。

### 让 Nivri 从公开包中选取资料和研究机会

只对明确允许查询的公开包使用 fetch。此命令把包名发送到 PyPI，从其文件站点获取两个支持的纯 Python wheel 和新版源码归档，按元数据校验大小与 SHA256。包名、版本、下载地址和摘要保存在新目录内。默认选择可支持的最高数字版本和前一不同主次版本中的最高版本，缺少后者时选择上一版本。不自动安装依赖，不执行安装脚本。只使用已确认来源的项目。

    python -m nivri.intake fetch PUBLIC_PACKAGE local/new-study
    python -m nivri.intake run local/new-study --digest FETCH_DIGEST

将第一条输出中的 digest 用于第二条命令。本机研究与独立评判分别启动 Python 进程，仍需前述本地模型和离线容器。程序只静态读取上游测试中的简单等值断言和部分双至五列参数化用例，按明确导入与静态转出路径匹配。多个必需位置参数用一个顺序数组表示，单个列表参数仍原样传入。存在歧义的转出、必需关键字参数或需要执行代码才知道的导入关系不作推断。未覆盖动态夹具、跳过条件或完整测试语义。发生冲突或无法复现时不得以该断言验收。无支持变化时记录停止原因。

生成时保留上游测试，另由模型设计反例，调用新版包两次核对结果后用作开发反馈。独立评判从保留的文档及测试输入中抽取至多八例，要求与上游实测一致，另需至少两个未使用的输入变体通过。见 study.json、judgment.json 和通过后才生成的 verified.json。核对是自动行为比较，未包含独立成员签字。停止本地任务可中止研究，原项目不改。

### 调查没有揭示版本差异的探针

首次运行没有揭示差异时，若两个版本都有可比观测和变化语句，研究端可额外设计一轮区分实验。它在隔离环境重放已有输入，检查哪些变化行被触达，向模型提供变化操作种类和附近条件，请求新的输入和两版不同的预测。未命中某行不代表该行有错误。稳定实测结果才用于研发。编程端不接收这份代码分析。study.json 内的 followup 保留复查证据，判分时排除追加探针。仅更改文档或无法定位到语句时可能无法提出实验。

### 持续观察一组明确允许共享工具的公开包

在本机配置模型和 Docker 后，用同一观察目录维护一组可共享代码与记录的项目。只填允许向 PyPI 查询的公开包名。以下命令每小时查询一次指定项目，共六轮，最多启动两次取件研究。

    python -m nivri.intake watch local/release-watch PUBLIC_PACKAGE_A PUBLIC_PACKAGE_B --polls 6 --interval 3600 --budget 2

首次观察也算一次变化。每次最多列出十二个包，间隔 900 到 86400 秒，最多 24 轮、12 次研究。预算耗尽即退出。运行中在观察目录创建 STOP 文件可取消后续轮次，正在执行的研究可用 Ctrl+C 中断。每个新版在下载前预留独立目录。中断残留显示 reserved，不自动重试。同一版本的文件摘要改变时提示 changed_artifact。未交付的原结果不会记为通过。result.json 的秒数从该包本次查询开始计算，不含轮询等待或此前人工工作。

目录内 tools.sqlite 管理已验收版本。一次性 intake run 可显式加 --library 指定同一范围的工具库，不指定时独立运行。新研究先对照本次观测，全部符合才直接试用旧工具，部分符合可作为修订起点。排除库中已使用的键后仍须有上游用例和至少两个额外未见输入。修订版在同组复查中还需显示旧版实际给错结果。独立结果可复现地推翻复用时，下一次在该接口跳过该版本，其他接口仍可用。自动登记上限沿用工具库的四个活动版本。可用 tool_library 的 list 和 disable 命令检查和停用，保留旧记录。

### 根据使用方的实际要求评估升级

如果目标是保留某个项目依赖的行为，可以显式提供已审核、允许本机模型读取的测试 ZIP。只放可公开的测试资料。程序不会执行其中的代码。此模式将这些断言作为使用方要求，取代默认的上游新版兼容目标。

    python -m nivri.intake watch local/client-watch PUBLIC_PACKAGE --preserve local/client-tests.zip --budget 1
    python -m nivri.intake run local/new-study --digest FETCH_DIGEST --preserve local/client-tests.zip

两行是两种入口，选择一种。第一行只接受一个项目，向 PyPI 询问公开发行版，留存本机测试副本和摘要，测试内容不发往 PyPI。第二行复用新取件目录，适合离线研究。可用 investigate study 和 judge 各加同一 --preserve 参数检查两份指定版本，不与 --checks 同用。

Nivri 静态提取可解析的等值断言，按输入摘要预留复核样本，每个接口至少八个无歧义输入。最多调查四个接口。分别在隔离容器重放两版，优先处理旧版反复符合要求且升级后影响较多的接口。模型可以自行提出额外反例，依据旧版稳定实测值开发独立小工具。另进程复算时需至少四个合格留出输入、两种不同预期结果，同时含升级受损和正常调用，工具须全部通过。通过时用 workshop run 调用导出的 verified.json。兼容工具不会自动替换项目依赖或证明上游有错。没有发现可核实影响时不会编程。

## 从使用方目录追查变化

在上述 intake 的 run 或 watch 中，--preserve 还接受指定的本机测试目录。仅选择已获许可、无私密内容的公开材料。程序把匹配 test_*.py 或 *_test.py 的文件全文冻结为本地压缩包，跳过隐藏目录、常见依赖目录和链接，只解析静态断言。目录内容变化可触发新调查。两版运行结果稳定且存在偏差时，研究器检索函数内发生变化的语句，并在修订时依据模型查询再查两版源码。来源行号用于定位，不能证明因果。独立评判仍使用冻结的留出调用。移除参数即可恢复原观察方式。

## 官方渠道与原投递台账

运行 python -m scripts.official_channels DIRECTORY 只读核对原冻结目录、Orca 成员、会话和发件端，默认不读取邮件。可用 --mail 私有目录核对 muse.json 内的 sender、recipient、messages 与 evidence.json 内的 profile 及 Gmail 元数据 records。可选 grok.json 中的 recipient 只标识邮箱线索。离线记录不能证明实时权限或计费。

python -m scripts.field_mail refresh ROUTE 可重新核对 Gmail 账号和指定原邮件。已有凭据仅通过本机管道传入。send 或 recover 另需 --directory 原目录和 --slot 原名额。发送只接受已有、未过期、绑定同一原文与目标的 cleared 记录，具体字段见 scripts/field_mail.py 的 binding 与 validate。程序不能签发放行、变更计费或验证平台承诺。Gmail 回件只写入本机待审文件。独立 Bot 的 grok_hook 路由需要 bot_id 和官方例行任务 url，既有身份及触发器核验缺一不可。接口受理后仍须核对真实执行。超时仅核查原线程，绝不另投。所有路由、回件、台账均留在版本控制之外。

## 从旧版发行资料自主研究兼容性

在已配置本机模型和容器后，可用 python -m nivri.intake watch 新目录 公开包名 --historical --budget 1 访问 PyPI，冻结两版发行材料。只选择有授权的公开项目。与 --preserve 互斥。程序先按接口变化安排顺序，读取旧版公开测试和文档字面示例。只有四至七条独立断言时，全部保留给评判，研究阶段由本机模型提出其他输入，在隔离环境中重复测量旧版结果，再与新版比较。研究记录包含可索引入口、可解析断言、能关联到入口的数量及停止原因。

旧版与新版的差异可能是有意变更。历史断言只能证明兼容性，不能证明当前用户需要恢复原样。缺少正常对照、失败样本或独立留出时不通过交付。历史模式使用独立观察标识，关闭时去掉该选项。选择独立目录可隔离工具库。

## 追踪公开调用并审查生成程序

研究器会沿包内明确的公开导出追踪到内部定义，仍通过公开接口发起调用，并在离线容器核对函数源文件、行号与定义名。只处理静态 __all__ 或显式同名别名声明，跳过无法唯一解析的导出。

用 intake 研究新工具时，生成的首个通过开发样本的程序还会接受一次本机模型审查。模型从源码提出最多四个新输入，程序排除已用及留出样本，用目标发行包重复测量期望结果。源码摘录及输入都按不可信数据处理。差异可触发剩余预算内的修订并计入后续复查。study.json 的 implementation_review 单列本次探索，未能产生可重复样本时保留原因。最终验收仍需独立判分。模型审查会增加本机推理时间。

## 容器检查与中断恢复

启动本机模型前，可运行 `python -m nivri.intake check-runtime`。它只在固定镜像的离线容器里往返一个随机值。运行超时会单独记录清理结果。遇到引擎中断时，观察程序停下当前批次，不给候选程序判错。

用 `python -m nivri.intake check-runtime --interrupted 研究目录` 核对上次容器是否仍在。该命令不会删除容器或重试项目。确认原容器消失、环境正常且仍允许接续时，在原 run 命令后加 `--resume`，保留原摘要、工具库和使用方参数。也可在首次 watch 时加 `--recover` 及至少两次轮询，在后续轮询中自动接续一次，限同一批次原名额。放置 STOP 可停止后续观察。

恢复以同一代码、材料、配置和有序调用为限。研究时用本机 study.jsonl 保留已完成步骤，不合并相同输入的不同测量。独立验收在新进程从头执行，不复用研究结果作为判分。记录含模型回复、源码和观测，未加密，只保存在可信本机。中断前没有留下完整凭据的崩溃，以及已完成的任务，都不能通过该命令重新启动。原始结果和恢复记录分别保留。

## 从公开数据表发现研究机会

把允许本地模型读取的公开 CSV 放在单独的目录。工作目录会保存材料、研究记录和工具库，请用新的私有目录。两个目录不能互相包含。先配置本地模型和离线容器。

```text
python -m nivri.table_watch work --observe public_tables --reference manual.md
python -m nivri.table_watch work --reconcile public_tables
```

第一条只观察一次，默认最多研究一份新材料。可省略参考文档，或提供已审阅的 UTF-8 纯文本或 Markdown文件或最多含 16 份此类文档的目录（合计最多 96,000 字节）。只在本机检索指定材料，目录只读顶层。表格限顶层 32 个普通 UTF-8 CSV，每份最多 2 MB、25,000 行和 256 列。用 `--polls 4 --interval 3600 --budget 2` 分四次观察，每小时间隔，总计最多研究两份新材料。在工作目录放置 STOP 文件可阻止下一次研究。容器中断时，恢复环境后用 `python -m nivri.table_watch work --resume 运行目录名` 接续。

在对应运行目录查看 study.json 的依据和 judgment.json 的判定。只有通过留出检查才导出 verified.json，可用 `python -m nivri.workshop run 工具文件 输入JSON文件` 独立调用。建议中 record 从表头之后的第一条记录起算，原表保持不变。缺失本身可能有意义，每条建议都需复核。

第二条只核对后来补齐的记录，无需模型。表路径、列顺序及其他字段必须相同且能唯一匹配。发现冲突会暂停该工具在对应项目和输入输出字段上的自动复用。观察时也会先核对。同一工作目录共享候选工具和用过的输入，隔离项目请分开工作目录。

### 研究数据格式变化

两份已审阅的公开资料按新旧版本分开放置，使用相同的 CSV 文件名。下面第一条用已配置的本地服务，第二条在需要研究时启动可信的 llama-server，完成后关闭。二选一即可。

```text
python -m nivri.table_watch work --observe current --prior previous --reference manuals
python scripts/local_model.py --server SERVER --weights MODEL.gguf --low-memory --work work --observe current --prior previous --reference manuals
```

Nivri 寻找两版共有且唯一的键。至少 24 条记录、两侧各至少 80% 能匹配，覆盖最高的候选键得到相同对应关系后才继续。找不到单列键时还会在前 12 个共有字段中检查两列组合。它考虑同名字段及新增字段，在可见部分测算变化，交给本地模型查阅资料、区分格式变化和事实更新。列名、文本相似度与键重合都不能单独保证语义一致。请核对 freeze.json 的匹配依据。低内存模式使用 CPU，禁用额外权重重排，需模型后端支持相应选项。

对通过检查的转换，可用 `python -m nivri.table_watch work --convert 运行目录名 --input incoming.csv --output review.json` 批量处理带有原输入列的新记录。跳过空值和配对材料里的已有输入，每次最多处理 256 个不同新值，正反顺序一致后生成待审文件。输入保留原样。新值没有独立真值，仍需人工确认。

普通缺失字段研究可在观察时加 `--audit-changes`。启用后会在 Docker 中复核本版登记的工具。每轮最多核对四个工具与项目的组合，每组最多八个新增配对。报告一致只覆盖抽中的配对。错误单独复现后暂停对应复用。该选项不自动修订源文件。

### 在多个公开 Python 项目间分配研究预算

明确指定允许访问的公开 PyPI 包名和全新的本地目录。第一条命令会联网下载各项目两版通用 wheel 和当前源码包，保留下载地址和摘要。每份归档最多 4 MB，最多 12 个项目，研究预算 1 到 4 项。第二条只用已封存的材料，把 SEAL 换成第一条返回的摘要。它先在本机静态比较有公开例证的变化，优先给能分别进行修订和盲验的项目分配预算。有可研究的候选才启动模型，项目代码和生成代码只在离线容器里执行。

```text
python -m nivri.portfolio campaign PACKAGE_A PACKAGE_B --budget 2
python scripts/local_model.py --server SERVER --weights MODEL.gguf --portfolio campaign --seal SEAL --low-memory
```

查看 allocation.json 中的选择顺序及各编号目录的 study.json、judgment.json 和 verified.json。没有候选时不会分配预算。任一下载失败保留失败类型，已分配的批次不得重新分配。可用 STOP 文件阻止后续项目。容器中断后，按原运行目录和摘要使用 intake 的接续命令，工具库指定该批次目录中的 tools.sqlite，模型配置保持相同。

## 验证与继续开发

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -I -B -X utf8 scripts/review_boundaries.py
.venv\Scripts\python.exe -I -B -X utf8 scripts/check_recording.py
.venv\Scripts\ruff.exe check nivri.py nivri scripts tests
.venv\Scripts\ruff.exe format --check nivri.py nivri scripts tests
ui\node_modules\.bin\prettier.cmd --check ui/src/main.tsx ui/src/FileWitness.tsx ui/src/QuantityLab.tsx ui/src/quantity.css ui/src/Handoff.tsx ui/src/ReviewTrace.tsx ui/src/Profiles.tsx ui/src/profiles.css ui/src/Owner.tsx ui/src/owner.css ui/src/activityLabels.ts ui/src/Model.tsx ui/src/model.css ui/src/handoff.css ui/src/SkillCheck.tsx ui/src/Growth.tsx ui/src/EvidenceLab.tsx ui/src/Discovery.tsx ui/src/evidence-lab.css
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
```

可信的完整 Git 副本另执行 `.venv\Scripts\python.exe -I -B -X utf8 scripts/check_upgrade.py` 复验历史迁移及回退。最后十四项需当前 Python 环境安装 playwright 包及本机 Chrome。浏览器测试自动建立临时区并在退出时停止测试服务。通过 [25 项验收表](docs/acceptance.md) 追踪每项目标、反例及仍需真人和模型验证的部分。后续建设先读 [愿景](VISION.md)、[续建记录](STATUS.md) 和 [协作约定](AGENTS.md)。

## 个人数据

个人、演示数据默认分别存放在 local 目录下的两个 SQLite 文件中。可设置 NIVRI_HOME 指定专用本地目录。私有目录、导出文件、考题、原始身份、真实任务资料与凭据均不应提交。数据库与备份未加密。仅在可信单用户环境使用，勿将本地端口映射到公网。个人资料需备份时遵循[迁移步骤](docs/operations.md)。

[MIT 许可证](LICENSE) · Nivri contributors
