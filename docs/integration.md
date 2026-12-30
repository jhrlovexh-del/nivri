# 在新目录试用、迁移和回退

## 0.162 本地候选

1. 停止在途工作，关闭工作台。按[迁移步骤](operations.md)备份，保留原程序、原库和导出。先在单独的本机目录用副本验证。不要在个人库上运行测试。
2. 在有完整历史的可信源码目录运行 [README](../README.md) 中的迁移检查。共 166 个历史起点，新增 0.161 候选 `5d3878bcaf1ade427fb8c3ec0d406a2ae410b1a9`，避免从同版本号的后续功能提交开始。SQLite 仍用 `user_version=1`。
3. 打开旧批次，核对项目顺序、复核和签收记录。未事前计价的批次只能按原条件查看，不能从后录账单推断净收益。旧名单损坏且无法判断归属时，先恢复原件。
4. 需要回退时停止新版，保留新版目录和新记录，用原程序打开升级前保留的原库。不要将新版登记、复核或授权直接移植回旧版。

## 0.116 本地候选

新增 0.115 起点 `e914dee`，共 118 个历史起点。沿用本机事件表。旧版实验只按原规则只读重建，不从旧批准推断新版能力，不能在新版接续旧版未结束的调用。新版运行使用独立工作目录。回退前先停止任务、关闭新版，保留新目录供查验，在原版本打开升级前的原库。不向旧程序移植新任务或授权。

## 0.115 本地候选

补入 0.114 起点 `1bc1d70`，共 117 个。使用原有 SQLite 事件表。独立实验区保留目标、调用、判决、复核和文件摘要，不改旧库。停止工作台后可从原版本和原库继续。不要把新实验的运行权限移植到其他安装。未结束运行只有在本机绑定、项目和任务类型一致且所有已发请求都有回执时才能由本人显式接续。旧版无法验证本版实验文件，请保留原实验区和已下载的交付包。

## 0.114 本地候选

新增 0.113 本地起点 `eddef93`，共 116 个。沿用原事件表，订阅项目与单次回执各自标记。运行许可仅存于当前进程，不能随备份迁移。独立试用区不修改旧库。停止新版工作台后可继续用原程序和原库，不向原版本移植发送许可或代为恢复暂停的连接。

## 0.113 本地候选

增加 0.112 的本地起点 `da189df`，共 115 个。自主任务在原有事件表中保留目标、分工、回件、复核与终态。新建的试用工作区独立，不路由到原安装。停用时先停止协作，再按 Ctrl+C 关闭启动器，继续使用原程序和原库。若在升级副本中试用，保留新版副本查回件，回退用升级前备份，不能用旧程序续发新版任务。

## 0.112 本地候选

新增 0.111 的本地起点 `e4170b0`，共 114 个。沿用现有数据库结构。团队自查的来源、预测、对照和暂停记录跟随本机数据，不能用来恢复领取授权。回退时使用旧程序和升级前的原库，避免旧版误解新版派工。新版不为旧任务补造事先预测。

## 0.111 本地候选

在原有 111 个起点之外，保留 0.110 的两个源码状态 `08af123` 和 `03fd74b`。后者位于本地开发分支。完整迁移检查需有这两个 Git 对象及下方的 0.109 历史。跨整合点只接受已核对的共同祖先，其余起点仍逐对检查血缘。本次无数据库结构迁移。独立试用时使用本副本的启动器与空目录，回退时关掉试用进程，回到原版和原库。

## 0.110 统一提交

此版从主线提交 `e3ea5cb` 整理为一个提交。开发者做历史迁移检查时使用完整 Git 副本，另保留 [#107 的公开历史](https://github.com/jhrlovexh-del/nivri/pull/107)，审查锚点为 `66f0b6de833f23c2c5056deff37afb7e666ad420`。浅克隆或仅下载源文件不能重建完整名单。缺少旧对象时先在可信仓库执行 `git fetch origin codex/runtime-refutation`，核对锚点后再执行 `python -m scripts.migration_plan`。历史范围和当前分支分开核验，缺失或顺序错误均停止。应用日常运行不读取这些 Git 对象。

试用时选择独立数据目录，升级前保留旧程序及原数据库。要回退时停止试用实例，用旧程序打开原目录。已封存的候选补丁保留原源码，升级只改变新编制的候选。

## 旧版本接续

0.26 从 #23 的完整提交接续，0.27 接续 #24，0.28 接续 #25，0.29 接续 #26，0.30 接续 #27，0.31 接续 #28，0.32 接续 #29，0.33 接续 #30，0.34 接续 #31，0.35 接续 #32，0.36 接续 #33，0.37 接续 #34，0.38 接续 #35，0.39 接续 #36，0.40 接续 #37，0.41 接续 #38，0.42 接续 #39，0.43 接续 #40，0.44 接续 #41，0.45 接续 #42，0.46 接续 #43，0.47 接续 #44，0.48 接续 #45，0.49 接续 #46，0.50 接续 #47，0.51 接续 #48，0.52 接续 #49，0.53 接续 #50，0.54 接续 #51，0.55 接续 #52，0.56 接续 #53，0.57 接续 #54，0.58 接续 #55，0.59 接续 #56，0.60 接续 #57，0.61 接续 #58，0.62 接续 #59，0.63 接续 #60，0.64 接续 #61，0.65 接续 #62，0.66 接续 #63，0.67 接续 #64，0.68 接续 #65，0.69 接续 #66，0.70 接续 #67，0.71 接续 #68，0.72 接续 #69，0.73 接续 #70，0.74 接续 #71，0.75 接续 #72，0.76 接续 #73，0.77 接续 #74，0.78 接续 #75，0.79 接续 #76，0.80 接续 #77，0.81 接续 #78，0.82 接续 #79，0.83 接续 #80，0.84 接续 #81，0.85 接续 #82，0.86 接续 #85，0.87 接续 #86，0.88 接续 #87，0.89 接续 #88，0.90 接续 #89（目标 main）。下表的「前序」是 Git 祖先关系。前 83 个 PR 的目标分支都是 main，#84 指向 #83 的分支，#85 指向 #84 的分支，逐个审查可以用相邻提交做差异。无需逐个合并或重新拣选。0.12 的转交工作已在 #11 的历史里。此表记录候选建立时的版本，未代表维护者合并或验收。

## 试用

按 [README](../README.md) 在单独检出的候选目录安装构建。仅看演示时，在新终端把 `NIVRI_HOME` 指向新的空目录，再执行 `scripts/open.py --port 17326`。不要复用日常版端口或数据目录。启动器核对版本、目录和前端入口摘要，端口冲突或未能确认已有服务时停止。首次打开时，Windows 可能要约两秒才确认端口未监听。该摘要只用来识别安装，不能验证本机进程可信。升级前先保存重要草稿，跨版本不搬运浏览器草稿。

需要带原数据试用时，使用可信的本人备份。先在原版目录按[操作说明](operations.md)导出到新文件，关闭原版写入。在候选目录新开 PowerShell，示例中的路径由自己选择。目标目录必须尚不存在。

```powershell
.venv\Scripts\python.exe -I -B -X utf8 nivri.py stage ../before.jsonl ../trial-home
$env:NIVRI_HOME = (Resolve-Path ../trial-home).Path
.venv\Scripts\python.exe -I -B -X utf8 scripts/open.py --personal --port 17326
```

`stage` 校验顺序、校验和及工作区可读性，在目标的同级临时目录核验复制件。源文件被替换且内容校验结果不一致时，不创建试用目录。核验后才在新目录保存 `rollback.jsonl`，不支持硬链接时使用独占复制并复查。试用库停用未结授权和旧成员通道，包括旧版的隐式通道。个人区标明「试用副本」。继续前核对项目、证据与成员，确需执行时再单独绑定。正常 `restore` 的兼容行为保留。所有副本都含私有明文。磁盘写入失败请保留现场，使用原导出和另一个新目录重试。

## 回到原版

停止试用服务，保留副本。原安装未变时直接从原入口继续。需要从备份恢复时，在原版本另开终端，把 `NIVRI_HOME` 指向第三个空目录，执行原版本的 `nivri.py restore ../trial-home/rollback.jsonl`。比对返回的 verified 与原导出的 checksum，执行 `nivri.py status` 核对内容。试用期间新增内容仅留在试用库，不自动回写。不同版本恢复后均须核对旧任务状态，禁止凭旧凭据重发。

## 复验依赖和回退

可信完整 Git 副本内运行 `.venv\Scripts\python.exe -I -B -X utf8 scripts/check_upgrade.py`。脚本按下表核验历史，运行各历史版本的 CLI，逐一创建双成员单项目合成库，导出后由当前版迁入、追加成员，再用原程序恢复原导出，对比状态和校验和。默认逐一执行。可加 `--jobs 4` 并行验证不同起点，每个起点的迁移与回退仍按原顺序执行。脚本不连接账号。它不覆盖全部历史记录类型、跨机器迁移或真实用户数据。

| 来源 | 提交 | 前序 | 范围 |
| --- | --- | --- | --- |
| main | `e3ea5cb6415d32b0d9cd1322e30b2658b5e0dde0` | — | 0.1 起点 |
| #1 | `a94dced4b25d5022882db123c61ba438ef530cd1` | main | v0.2-inbox |
| #2 | `8a1fc0c78bdbacaaf5e9d9646087f1cae4994815` | #1 | v0.3-local-model |
| #3 | `f9ffacdb9869587b88baa52e039e0fc55a591832` | #2 | v0.4-owner-confirmation |
| #4 | `8363fc3f56fca19ebdefa823ce1a35073bab2dda` | #3 | v0.5-evidence-revision |
| #5 | `ac4b760d018cab4fb29e879945967a40f13578e7` | #4 | v0.6-conflicting-evidence |
| #6 | `78a3adcae1daecc2c90b96dfa2e34928d7035b57` | #5 | v0.7-evidence-requests |
| #7 | `f2b4b880076c4ed923504e680b149c4533de31b4` | #6 | v0.8-verification-plans |
| #8 | `28b2ef9cdaca0762a18aef33a7b67fe6e3fef65e` | #7 | v0.9-verification-diagnostics |
| #9 | `9d61e5e2a13aaef1bf8562b661a36a64a6ba0b07` | #8 | v0.10-value-decisions |
| #10 | `1739ef898a4b3d294521a7030cee8e02cac42b68` | #9 | v0.11-learning-continuity |
| #11 | `595ffc31bb5c2599d2274c7e6aa0fbbfee4f0fd7` | #10 | v0.13-learning-review（含 0.12） |
| #12 | `dc392a7c32fdfc724e2ebfe5dc99e0dada7f7960` | #11 | v0.14-verified-delivery |
| #13 | `577fc4a712837b3e03c764d0b88ea4d7879cfc37` | #12 | v0.15-member-bindings |
| #14 | `a19ebef4e3a398bdfb187ea9e1d75573c7494148` | #13 | v0.16-execution-scope |
| #15 | `4403260d9782f8e418d6221a107bbc919dd56069` | #14 | v0.17-evidence-scope |
| #16 | `f942f0c076d801c684f0065c23c4168f13616133` | #15 | v0.18-attempt-ledger |
| #17 | `9462aeccf196ae65bef3bab712c098bee274a981` | #16 | v0.19-skill-trials |
| #18 | `ba91de33bd72e26bf3c60d3442b254c072907185` | #17 | v0.20-team-review |
| #19 | `70d1920153af00bfb271f97ab7582bea5077194d` | #18 | v0.21-learning-evidence |
| #20 | `b3e4a273896ef980938d7d9ef7b6b5cc6b4b7675` | #19 | v0.22-portable-templates |
| #21 | `a183a80bdd0d903a3da970f7fc3a1957755436e8` | #20 | v0.23-assistant-drafts |
| #22 | `6826d15da89c702e33a9e39e633f7517ccba5c8a` | #21 | v0.24-recovery-trials |
| #23 | `24b05a4779603490b96ed303dee429c4ca651881` | #22 | v0.25-field-evidence |
| #24 | `084e7db63d5c74ec24c43cfecbc1608d71496bd9` | #23 | v0.26-integration |
| #25 | `85ee1375488eb0edced78d83a322b9c727f9b429` | #24 | v0.27-evidence-lab |
| #26 | `21576c0946ea7f5a7486ff48760ace8d5cae0d0a` | #25 | v0.28-receipt-review |
| #27 | `ef0a591f7f58b7e48a5011f6d996c5357be736df` | #26 | v0.29-evidence-impact |
| #28 | `4eb50336093972001bc3d49182d5ca4a05637461` | #27 | v0.30-exact-handoff |
| #29 | `1815f2cc302849bdcecc08974a470ec5c99b7dcf` | #28 | v0.31-evidence-linkage |
| #30 | `eb2c36c953d01a4d7881b0f79620b089be8e12a0` | #29 | v0.32-private-chat |
| #31 | `e33a884a742753daab7fd707ae6a76d5f1ee80a1` | #30 | v0.33-team-plugins |
| #32 | `f595759795dcc75e13487ec5c53559ab030e33dc` | #31 | v0.34-discovery |
| #33 | `88874768024ebade25cd2ba9b6e5743384bf2b67` | #32 | v0.35-independent-evidence |
| #34 | `6b107777cdec490a6021b764cf7599b4e2fb3330` | #33 | v0.36-behavior-witnesses |
| #35 | `fe90a7831f52157c31387f38469a13cdb002679e` | #34 | v0.37-cost-feedback |
| #36 | `530ffcbde809100ea6645adfd30e25f37bfa8edf` | #35 | v0.38-confirm-records |
| #37 | `6610c4536d1fb4c96f33763db84491eccd295dd3` | #36 | v0.39-material-challenges |
| #38 | `8631cc682e4180ec3b0192ed415adaf007c9b61e` | #37 | v0.40-count-transfer |
| #39 | `c72216bfe920eb9658a8750be277dd931796a93e` | #38 | v0.41-import-scan |
| #40 | `00e1e09b71b599291487b007825f62d26dcea319` | #39 | v0.42-evidence-conflicts |
| #41 | `427ccba413fd8b176f41df875720c0dcea07a5d5` | #40 | v0.43-clock-review |
| #42 | `737d427473ff9340c4e325fc30e12fccaeb6e990` | #41 | v0.44-measurement-recovery |
| #43 | `2be14fae3a31f0e04eda74bb77b1f9f6e5bf7708` | #42 | v0.45-response-evidence |
| #44 | `121e3cbaf76d41af82e8de2b82ccd675ce47d6cd` | #43 | v0.46-review-context |
| #45 | `3c406a88873b14abf3029026ac7785dc33629419` | #44 | v0.47-exploration-notes |
| #46 | `3cdbd4b080df96bfb5ab22f589d5851fb8cdab3b` | #45 | v0.48-exploration-review |
| #47 | `b41423f39fc8f9de435100f48f19da98918b3197` | #46 | v0.49-project-history |
| #48 | `ea97dd0e0a8c78efdd0ea6132f3d05726b9a3b2f` | #47 | v0.50-citation-review |
| #49 | `57d8ed6c33de3454018138a88e6db368481de60f` | #48 | v0.51-use-receipts |
| #50 | `f1ee4acbcd96caadf27cca1b9990ec6695dcbccb` | #49 | v0.52-shared-citations |
| #51 | `2eb99b3d9e1c17419ea97f56e25b44f9f73f1448` | #50 | v0.53-time-scope |
| #52 | `13f70a2b9cf2c314ae7c2bc68aa68db5a6a049bb` | #51 | v0.54-practice-context |
| #53 | `4c100c32c0b6f5e8806f6a87840628d7851ed966` | #52 | v0.55-practice-reminders |
| #54 | `f40b687ae49dd6b9c5efdf4bedf485fda209c63e` | #53 | v0.56-project-practice |
| #55 | `67c4eb9bc8776bbfaf0bc9f12cfa2e3fbb604bbf` | #54 | v0.57-receipt-precision |
| #56 | `94a91296ee1cb6fcd47d8b01b4a0a5c1830504cd` | #55 | v0.58-verified-rollback |
| #57 | `942f3a3acad6e38231b60817730a95028621888e` | #56 | v0.59-restore-deadlines |
| #58 | `325078abd4c6fb32103842f7a907775daa730de5` | #57 | v0.60-budget-citations |
| #59 | `d0a96aa8df7173a38469794eb042d7ca13ddaad8` | #58 | v0.61-matched-blockquotes |
| #60 | `da388926fc2a008e28df3b017142a89667867c8a` | #59 | v0.62-citation-context |
| #61 | `1fa360050dc921832001de85e2290f467648ee86` | #60 | v0.63-wait-overlap |
| #62 | `fbaf0f1fac8207a86be542764408616e1dabb241` | #61 | v0.64-source-labels |
| #63 | `8e53c2e1b47abc0c145ad72131b08f4a013e7724` | #62 | v0.65-version-context |
| #64 | `85bb7f822dae21994ce76b4ebd17cc213797f73e` | #63 | v0.66-retest-chain |
| #65 | `0818125fdbff711a5addcf8c03d81f979e07da31` | #64 | v0.67-unit-case |
| #66 | `29bd9087bac3224ef063cd296e9b12a0b13a7957` | #65 | v0.68-archived-uses |
| #67 | `a843a61d5857d4adea7bcd340d45d942215e2510` | #66 | v0.69-returned-budget |
| #68 | `7bd351ca4b457b1b7f391417c5cc74bbce1e5f4e` | #67 | v0.70-external-ids |
| #69 | `3d758513bf5b26420f88bb0b43a54ac29a46d414` | #68 | v0.71-utc-inspections |
| #70 | `104f2ffc57be832c41871da5dbf89d358a3cd8eb` | #69 | v0.72-signal-origin |
| #71 | `67e0b3a5ce18ac367e4839577265bc0527465650` | #70 | v0.73-electrical-units |
| #72 | `8cd54d27ee124e42cb60a776666ad48f20be2450` | #71 | v0.74-review-receipts |
| #73 | `739dda497b6652b56f6e91d268c8c41b47abb9a0` | #72 | v0.75-receipt-nanoseconds |
| #74 | `c5c1cc5fa97d0aa4bcf38b513da916dcda8cec8d` | #73 | v0.76-grouped-citations |
| #75 | `3ce4e2196cbcacfda238c5415fa6586b1991add8` | #74 | v0.77-long-retests |
| #76 | `72c3213ff8388d0359e675d9230b82660ed5e977` | #75 | v0.78-retest-receipts |
| #77 | `8abaac37533f7e86c3778318e813ae8a025a4aef` | #76 | v0.79-retest-hyphenation |
| #78 | `0f640f47c299c1d6b9546bbf878bc069ce072b29` | #77 | v0.80-calendar-citations |
| #79 | `c08934b9358cb271b2463242c5c5e30f618f4256` | #78 | v0.81-paired-failures |
| #80 | `d8cf1b9104ab59e845c90000d6a31e6c5c806914` | #79 | v0.82-reuse-quality |
| #81 | `8972d297457cfb63335a71ae9419efb362bde9db` | #80 | v0.83-unseen-questions |
| #82 | `5d82c373c19aa6e59795f952310b7cbbde6ce41d` | #81 | v0.84-late-notifications |
| #83 | `6d042cab1322ebbbc85b621da25c40486b86801c` | #82 | v0.85-receipt-offsets |
| #84 | `c2f8d3ace2c46fb5ead5cd6badaa6f0e3d444b5b` | #83 | field-evidence-guide |
| #85 | `942c11180551ce803febf0daff31389f59710844` | #84 | remove-obsolete-handoff-code |
| #86 | `86facaeb2b2015b0afb83b413f0721d4cd569c93` | #85 | v0.86-source-recheck |
| #87 | `c75634ee7a819b897ec8c67c9b127f3603b95b41` | #86 | v0.87-experiment-failures |
| #88 | `62e6ef76f53c71f45708b9f8e9b345b98834416a` | #87 | v0.88-local-research |
| #89 | `c63ad1af7eebdf2883e9c765504beac5d9a5b250` | #88 | v0.89-series-challenge |

另测 #11 历史中的 0.12 末版 `d904306c9534686b86d1f2189bb79e840f461156`。版本相同的多个已审起点全部保留。只在可信完整副本中执行旧程序。
