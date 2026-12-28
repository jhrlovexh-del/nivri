# 工程实验操作手册

[返回快速开始](../README.md) · [验收范围](acceptance.md)

以下命令均从仓库根目录运行。选择与任务对应的小节即可。联网、模型调用、运行第三方程序和对外提交须分别确认范围。仅在隔离环境中使用公开资料，原始记录留在本地。

## 复跑一次真实工程缺陷

[恢复对照](recovery-trial.md)展示如何从旧版校验失败后残留数据的反例，选出额外检查并核对新变式。只使用合成备份和独立临时库。运行结果待复核，不会修改正式策略。

## 核对重复凭据

如果 Grok Bot 只显示「复制对话 ID」，用[私聊核对](handoff.md)在本机确认同一段对话，全程不需要发布助手或变更权限。

两份材料的编号、用量单位或摘要写法不一致时，可以用 `python -I nivri.py link-evidence` 从既有配对证据中学习核对方法，换一批材料独立检查。见[离线对应实验与已知退化](link-lab.md)。换一项读数仍然命中同一位置时，可用 `challenge` 检查冲突，附加 `--explain` 按行查看待核对的列。命令行无需启动服务。直接检查两份文件时，可打开实验室的「核对两份文件的内容」，浏览器内逐字节比较，合上即清除。结果仅供复核。

有些来源只差全角和半角，另一些编号的大小写有实际含义。工作台保留原文，提示重复计时和重复成果依据。用 `python -m scripts.locator_trial` 复跑[本机对照](locator-trial.md)，查看候选规则在哪些输入上会误判。试验只输出建议，不启用规则。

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

若目标是为旧版生成兼容补丁，在首次收集命令末尾加 `--backport`，仍使用返回的摘要和原目录启动。产品只修改内存副本。每稿在 `study.json`，独立检查在 `judgment.json`，通过后的 `verified.json` 含 `diff`。仅覆盖单个 Python 函数和有可核实上游样例的变更。原项目保持不变。

若目标是简化当前版本，可改用 `--simplify`。程序要求分支决策减少、语法树节点数增加不超过 10%，并复测公开留出样例和新变式。指标只用于筛选，采用前仍需人工审阅和工程回归。

在收集和启动命令同时加 `--project PROJECT_KEY` 可绑定现有工作台项目。先确认本机 NIVRI_HOME 和项目版本。系统检查当前待办和本人练习约束，把结果摘要记为项目证据，复核只生成本机预览。外发、独立复核通过和本人验收均需另行确认。

同一补丁批次内，后续项目可参考已通过样例检查的修改理由和风险。放置 `项目编号/PAUSE` 可暂停这条建议。用于新项目后失败会停止继续推荐。旧记录和原项目保留。未经过复核的修改不自动应用。

使用 `python -m nivri.delivery campaign --seal SEAL` 只读查看研究结果。在命令末尾加 `--export INDEX NEW.patch` 可导出通过检查的补丁，文件必须是新路径。简化补丁针对当前 wheel 内的源码路径，兼容补丁针对旧 wheel。请在隔离副本内审阅。导出不会应用补丁。

收集时也可单选 `--regression` 生成新增测试文件。本机模型提出测试名、输入与预测，Nivri 编译断言并在隔离副本中执行。原实现须通过，基线未发现的条件变体须被新测试反复检出。基线优先取公开示例。缺示例时可使用两个发行版独立复算一致的控制输入，记录于 change.control。如果预测与原实现不符，程序可依据两次稳定的真实输出修订预期值，原预测与变更记录在 study.json。此类测试仅描述现有行为。人工审阅后方可在隔离源码副本采用，不据此声称完整上游测试有遗漏。

对于公开源码，收集时可加 `--github --regression`，项目参数改为 `owner/repo@完整40位提交:顶层目录`。每库一个目录，最多四库，按固定顺序取至多十二个 Python 文件。只核对同一提交的原始模块与提取的示例。内部兼容槽引用同一快照，不计跨版本或独立来源。

无业务诊断可将上面命令的 `--portfolio campaign --seal SEAL` 换成 `--probe NEW_FOLDER`。研究自动使用低内存模式。查看目录内 `runtime.jsonl` 定位挂起阶段。资源恢复后用原目录、原程序、原权重与原摘要在原研究命令末尾加 `--resume`。已有结果跳过，检查点匹配才继续。出现 `receipt unknown` 时先核对原始记录，不删除领取标记或另开副本重试。

查看 allocation.json 中的选择顺序及各编号目录的 study.json、judgment.json 和 verified.json。没有候选时不会分配预算。任一下载失败保留失败类型，已分配的批次不得重新分配。可用 STOP 文件阻止后续项目。容器中断后，按原运行目录和摘要使用 intake 的接续命令，工具库指定该批次目录中的 tools.sqlite，模型配置保持相同。

### 引用已有研究经验

在新的公开发行包研究中，可为 `--regression` 增加 `--precedent SOURCE SEAL INDEX RECEIPT`。四项依次是已完成的研究目录、原封存摘要、项目序号和 delivery 列出的回执摘要。仅导入原批次末尾仍有效的最近经验，两个范围不能重叠。新目录的 `PAUSE` 文件暂停这份导入副本，原目录后续的变更不会自动传播。中断后更换经验会阻止接续。撤销新增测试时，在独立副本先用 `git apply -R --check` 核对原补丁。

## 单项目实现修订

在开发树用本地 Python 和已有的固定 Docker 镜像。先把已授权历史归档索引到新文件，再对一个公开 PyPI 项目显式联网取材。只取当前 wheel，不运行主机上的包代码。下一次调查前应重新构建索引以包含新历史。已知更名、分叉可用 `--relations families.json` 加入，格式是每组含若干包名或 owner/repo 的二维数组。来源未明时保留判断。

```powershell
python -m nivri.lineage local local/history-new.json
python -m nivri.engineering local/work-new --history local/history-new.json --collect PACKAGE
python scripts/local_model.py --server SERVER --weights MODEL.gguf --engineering local/work-new --history local/history-new.json --seal PLAN_SHA256 --low-memory
python -m nivri.engineering local/work-new --history local/history-new.json --seal PLAN_SHA256 --review PATCH_SHA256
```

替换大写占位符。封存值取自第二条命令首行，补丁摘要只在成功时使用。显存可核对的单块 NVIDIA Vulkan 设备可显式加 `--discrete-vulkan`。在工作目录放入 STOP 可在阶段边界暂停，移开本人创建的停止标记后沿用同一命令。切勿用新代码覆盖原封存。仅适用于有明确文档的一元字符串操作，深层修订目前限定为空串替换、独立定位接口和可组合条件。无证据、预算耗尽或回归时保留失败。

复核可追加 `--project KEY --inventory INVENTORY.json` 向已有本机工作台写入记录并预览派工。只使用逐位对应的本机成员清单。不会发送或改动成员。项目目录中看最后一个通过复核的 artifact 相对路径，不采用带 rejected.json 的目录。先在干净的同版源码副本执行 `git apply --check PATCH`，决定采用后执行 `git apply PATCH`。撤销前核对后续修改并执行 `git apply -R --check PATCH`，通过后再执行 `git apply -R PATCH`。保留原发行包。另用 `python -m nivri.paired_research --help` 查看本地方法对照，来源工作目录下的 PAUSE 会阻断方法使用。S0 仅供研究，不自动晋级。

## 日期时间工程闭环

`python -m nivri.autonomous WORK PACKAGE --history HISTORY` 仅用于显式授权的公开包。参数依次为新工作目录、PyPI 项目名及事前构建的历史索引。指定 `--source` 可复用独立取材目录中的 release.json 和 current.whl。仅支持有明确 ISO 8601 解析约定、纯 Python wheel、匹配的公开函数、可独立运行内置测试的项目。使用现有隔离镜像。仅安装验收进程有临时、限额、禁止执行的内存目录供离线 pip 解包，无网络、无主机目录挂载。宿主不导入研究对象。运行前核实完整目标和预算，不要把未知来源的目录作为可信输入。

可选 `--team` 只读本机专用的已确认任务清单和原件，主程序不发消息。用 `--prior`、`--old-history`、`--seal` 和 `--patch` 固定前项目的证据和方法，不把旧答案给修改环节。相同工作目录同一时刻只允许一个执行者。遇到 STOP 在阶段边界挂起。同一代码、材料和环境下可保留现场接续。

结果在 WORK/delivery。用 `python -m scripts.verify_release WORK SHA256` 和另存的包摘要核对文件、源代码、判定及回退。该命令只查已有证据。实际安装和恢复在独立容器进行。主机试用请另开独立虚拟环境。保留原包。通过仅表示在核验范围内可用，未自动发布、采用或晋级。

## 公开 Python 包维护实验

[从公开目录到断网安装和回退](maintenance.md)。单独授权本机模型和公开源码范围后，用 `python -m nivri.maintenance --help` 查看入口。编译通过、运行时导入和上游测试分别记录。
