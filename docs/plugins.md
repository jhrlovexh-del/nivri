# 从任务中选用工具

建队、写任务、独立复核、本人验收、练习和方法实验沿用原入口。默认没有插件服务。命令行工具只读取本次输入，不连接账号、读取项目库或改变验收结果。不要把令牌、网页内容或完整私人导出交给插件。例行任务的网络操作与这些只读工具完全分开。

## 先核对一项变化

在项目根目录用已安装依赖的 Python 运行 `python -I -B nivri.py plugin list` 查看能力。一个工具读一个 UTF-8 JSON 对象。下例是合成记录，适用于 PowerShell。

```powershell
'{"repo":"example/demo","previous":[],"current":[{"number":1,"base":{"repo":{"full_name":"example/demo"}},"head":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"state":"open"}]}' | python -I -B nivri.py plugin github_review
```

- [GitHub](https://docs.github.com/en/rest/pulls/pulls) 和 [GitLab](https://docs.gitlab.com/api/merge_requests/) 的同仓记录按编号、提交头与开关状态复查。后者用 `gitlab_review`，repo 为字符串形式的项目编号，记录需含 project_id、iid、sha、state。两份列表都须由调用者核实范围与完整性。review 逐个给出需复查的请求和版本。缺项进 absent_from_input，不能据此推断删除。未变仅指这几个字段。基线、依赖、草稿状态、评审意见和运行环境变化仍须核实。保留全部发布检查。
- [Zotero](https://www.zotero.org/support/duplicate_detection) 的去重思路用于 `zotero_references`。输入 items，每条需有独立的字符串 id 和 title，按可选 DOI 归组，接受裸编号、doi: 前缀和 doi.org 链接。只提示核查题名与出处，不删除、合并或自动采信。
- [Google Drive](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/list) 的增量读取用于 `drive_changes`。输入 start 与有序 pages。每页带本次 requested 和 changes，逐条提供 fileId 和明确的布尔值 removed，访问变化需复核。中途页用 nextPageToken，末页用 newStartPageToken。调用者在核实结果后自行保存 resume。未读完、中途重复、跳页或缺字段均不返回新起点。
- [Google 日历](https://developers.google.com/workspace/calendar/api/v3/reference/events) 与 [Outlook](https://learn.microsoft.com/graph/api/resources/event) 使用 `calendar_conflicts`，输入 google 和 outlook 两个数组。每条有 id 与 start、end 内的 dateTime。前者要带偏移，后者要求 timeZone 为 UTC、isCancelled 和 showAs。先展开周期，全天事件另核。取消和空闲不占时间。仅同一 UID 且起止时刻相同才提示同一场，不据此取消日程。
- Nivri 的 `evidence_discover` 接受同长的 observed、records 两组乱序记录，每组 3 至 256 行，同组列一致，值限整数与字符串。保留返回的 plan。用 `evidence_review` 提交 plan 和两组独立新记录，隔离复查对应关系。冲突不合并。发现阶段不接判据，复查阶段不给技能升档。独立评分仍见 `link-evidence`。

本机 [MCP 标准输入输出](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) 可显式启动 `python -I -B nivri.py plugin serve`。支持初始化、ping、工具列表和调用。单行每条请求最多 2 MB，普通清单最多 500 条。关闭输入即退出。调用者决定具体输入，注意调用者自身的数据使用范围。服务没有网络监听、任意命令、账户绑定、派工或发送工具。[Grok Bot 的云端命令](https://docs.grok.com/grok-bot/mcp) 无法靠这一步访问本机进程。

## 已有 Grok Bot 例行任务

仅适用于本人已独立核对的[现有例行任务](https://docs.grok.com/grok-bot/routine-triggers)。没有现成入口、身份、独立私聊、材料范围、预算、零增费或独占投递证据时停在本机。不创建例程，不从对话编号推断 Bot 编号，不接管任何测试台账。此通道不能绕过已有批次授权和占槽。无法从提供方自动证明费用和执行状态。

1. 本机从受信任的进程环境读取 NIVRI_ROUTINE_URL。运行 `python -m scripts.grok_routine` 只产生入口指纹。限 HTTPS 的 grok.com、grok.bot 或 x.ai 及子域，拒绝带参数、重定向和其他地址。这是本地限制，实际地址和载荷兼容性待验证。
2. 在个人工作区选择成员、已有助手、例行任务，填指纹。安排任务时核对编号原文及 SHA-256，不附带记忆或他人答复。预览和保存均不联网。原文仅可用于已批准的公开源码。核心流程无需此渠道。
3. 在同一工作区运行上面命令附加 `--job 编号`，只在本机核对原文和本次确认值。只有独立核实前述条件后，本人另行提供临时进程变量 NIVRI_ROUTINE_TOKEN、同一任务的 `--confirm` 值、`--public-source` 与 `--private-no-extra-cost` 才会尝试一次 POST。载荷为 reference 与 message。不得在聊天、命令参数、项目文件或日志填写密钥。确认声明不能替代实际成本控制。
4. 请求前事务占用，超时、断线和非成功响应都不重试。HTTP 200 仅记录接口接收。到原渠道分别核对受理、运行、原回件和来源，仍走独立复核。撤回会停止后续登记，无法撤销已经发出的请求。请勿从旧磁盘镜像、其他机器或并行副本重投。

## 回退

停止标准输入服务，保留原件和失败记录。停用绑定后旧授权不可用。完整试用和旧版重开按[集成说明](integration.md)执行，勿覆盖原库。

## 仅核对本机目录

已有可信 Orca 客户端并获准读取本机目录时，可在干净的项目根目录用 `python -B -m scripts.inspect_roster --read-orca`。从标准输入传入 UTF-8 JSON 数组，每项只含原 id、name、agent。最多 64 项。不要把私人清单放进仓库。该命令只调用状态与目录查询，离线时停止。输出只有输入序号与匹配状态，重名、重复编号、后端变化和暂停都会阻止匹配。不读会话正文，不写入绑定。

另有明确授权时可附加 `--check-grok-usage` 查询现有 CLI 的用量模式。只识别按量无限制的风险，其余包括缺字段和查询失败均为未知。即使全部匹配，也不能从目录信息证明私聊隔离、账户归属、单次费用、任务执行或收件。报告的费用核实和投递授权恒为否。工具不启动 Bot，不改账户，不发送测试消息。
