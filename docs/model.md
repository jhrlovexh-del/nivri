# 在项目里向本机模型提问

从 0.3.0 起提供一次一问的本机模型入口。选一个成员可以使用对应的专业角度。由本机服务生成答复，原平台不会收到消息。默认没有配置模型，保存笔记、查证据与验收项目都可离线使用。

## 体验一次真实答复

1. 完成 [安装步骤](../README.md)。以下两种方式任选其一。启动后进入演示区的「无线感知 · 跨场景验证」。
2. 在输入框写「只根据给出的参考材料，用一句话告诉我，新房间识别正确多少次？」。点「问成员」。选择 Iris 并勾选一条证据。展开「查看实际发送内容」，确认专业提示和材料。返回编辑不会提交。输入框的箭头和 Ctrl+Enter 保留原来的保存功能。
3. 点「发送给 Iris」。生成中可停止接收。回到项目后查看回复、模型标识、版本、耗时及服务报告的 token 数。点证据编号回看原文。此例对应的合成记录为 71 次，核对是否正确。
4. 可靠的短答可填入建议草稿。只有再保存才成为项目建议。模型不能替人执行项目操作、更新身份、签署独立复核或写入个人成绩。

## 方法一　启动指定的本地程序和模型

在自己的电脑上准备可信的 [llama.cpp 发行包](https://github.com/ggml-org/llama.cpp/releases) 与本地 GGUF 权重。可选 [Qwen2.5 0.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) 或 [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)。按来源核验下载文件并遵守各自许可证。执行程序、依赖库和权重均由使用者准备，不随仓库分发。

以 Windows 为例，将发行包解压到 local/runtime/llama-b13361，保留配套 DLL。把选择的模型保存到 local/runtime。以下为测试过的一组命令。

```powershell
.venv\Scripts\python.exe -I -B -X utf8 scripts/local_model.py --server local/runtime/llama-b13361/llama-server.exe --weights local/runtime/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias qwen2.5-0.5b-instruct --open
```

脚本只在启动时读取本机参数，不从数据库或网页取得可执行文件名。默认模型端口 17317，工作台端口 7317，均绑定到 127.0.0.1。已占用的端口会报错，不接管其他进程。可用 --model-port 和 --port 改成不同的空闲端口。CPU 线程默认 4。按 Ctrl+C 停止，启动器退出时关闭它启动的模型服务。单独运行多个版本时请为它们分别指定 NIVRI_HOME 和不同端口。单独关闭浏览器不会结束服务。

## 方法二　已有模型服务

使用本人信任、明确配置为纯本地推理的服务。需要支持 [llama.cpp 的聊天接口](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)，在端口上接收 POST /v1/chat/completions。服务应识别指定模型标识，并返回单个 assistant 文本结果及 stop 或 length。先核对服务没有远程转发功能。Nivri 无法替第三方进程保证离线或不记日志。

```powershell
$env:NIVRI_MODEL = "nivri-local"
$env:NIVRI_MODEL_PORT = "17317"
$env:NIVRI_MAX_TOKENS = "256"
$env:NIVRI_TIMEOUT = "75"
.venv\Scripts\python.exe -I -B -X utf8 nivri.py start --port 7317 --open
```

模型名和端口一起配置。上限可设为 32 到 1024 个 token，等待上限为 3 到 180 秒。进程读取启动时的值。重新配置后重启。模型标识是配置名称，不能证明权重的身份。未报告用量时保留未知。界面显示已配置只说明启动参数有效。

## 有了新证据，再问原来的问题

0.5 起，旧回答会标出已更正的材料。复问要求原项目、版本、成员修订和问题一致，按原来的顺序把材料更新到各自的最新修订。默认独立重答，模型看不到旧回答。主动选择对照时才额外带上原回答，超过 1400 字请用独立模式。更正材料的来源会随材料发送，内部更正原因留在本机记录。两种方式都要单独预览和确认。

「已附材料」表示发给模型的内容。回答正文中的 `[数字]` 还要与本次实际发送的编号核对。编号正确仍可能引用错误事实，须点回材料核实。复问会新增一条记录并关联原回执，不改写旧回答。见[实测及反例](revision.md)。

## 0.6 · 还没有确定哪份材料更可信

从原问题出发。保留原材料，通过输入区的「证据」类型另存补充材料，尽量写明出处、时间、口径和可复查内容。点旧回答下的「比较新证据」，只选择要对照的那一条。原回答须已完成且材料仍有效，原成员和项目版本相同，原来附带一至两份材料。已经替代的证据请走「用最新证据复问」。比较本身不能当成下一轮原回答，换材料时请回到最初的回答。

默认只比较两方材料，模型不知道它之前如何回答。勾选「把旧回答发给模型对照」才会多发原答。「先比较来源，最后给判断」是另一种可选问法，在本机小样本中未见稳定改善。换材料或选项后，重新核对预览并单独确认。每次确认只请求一次。

界面标出模型原话中能识别的首行或末行选择，以及回答中实际写出的编号。只写暂缓、只引用一方、回显输入或先说更正再照抄旧结论都需要复查。模型没有访问外部原件的能力。比较不改写证据、记忆或验收状态。双方仍有分歧时保留两份材料，补查后再决定是否明确更正。详见[同题对照](conflicts.md)。

## 数据和失败处理

- 普通提问只提交专业视角、该成员的使命、当前问题和明确勾选的同项目同版证据，最多三条、合计 1800 字。成员使命可能含有自定义文字，请在预览时核对。不会自动拼接对话、项目标题、成长路线、其他成员意见、过期记忆或考试答案。
- 预览绑定工作区、项目轮次、成员版本、问题、证据、请求与运行参数，有效期五分钟。重新打开预览会产生新确认。同一个有效确认重放不会再次执行。同一服务进程同一时间只处理一个生成请求。只支持单进程部署。
- 请求直连固定回环地址，不使用代理、重定向、远程模型密钥或工具调用。仅在可信单用户电脑使用。端口不要转发给其他人。不同浏览器标签页和使用同一系统账户的程序不构成隔离边界。
- 模型执行不占用数据库事务。回复在写回前重新核对角色与项目。期间版本变化将丢弃答复正文，保留过期回执。答复后再改版时，已有内容标成旧版本。出现中断、超时、无效回复、截断或取消时展示相应状态，不自动重发或切换模型。停止接收不能保证服务端瞬间停止计算。异常退出且没有终态回执的任务在时限加五秒后标记中断。
- 问题、选中的证据编号、成员版本、请求摘要、状态与合规答复进入对应本地库。历史与导出包含私人内容。命令行 agent 入口不能自行触发生成。网页通过已有同源检查和会话令牌提交 model_preview、model_run、model_cancel。服务不提供任意命令、凭据、外部地址或本机文件路径输入框。

## 复现测试

用项目虚拟环境跑 pytest。以下浏览器测试还需当前 Python 的 playwright 和 Chrome。默认运行仅使用临时库与合成服务，第二条命令需要已准备的实际模型。

```powershell
python -X utf8 scripts/e2e_model.py
python -X utf8 scripts/e2e_model.py --server local/runtime/llama-b13361/llama-server.exe --weights local/runtime/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias qwen2.5-0.5b-instruct
```

第二条验证的是一次证据提取任务，模型回答不含材料中的预期数字时检查会失败。需要比较模型时，可在本机用下方脚本运行六类合成变式。首轮生成题目和独立的参考答案，第二轮复用同一批题。每次指定新的输出目录，只对自己创建并信任的试验库使用 --replay。

```powershell
.venv\Scripts\python.exe -I -B -X utf8 scripts/local_pilot.py --server local/runtime/llama-b13361/llama-server.exe --weights local/runtime/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias qwen2.5-0.5b-instruct --rounds 3 --output local/pilot-a
.venv\Scripts\python.exe -I -B -X utf8 scripts/local_pilot.py --server local/runtime/llama-b13361/llama-server.exe --weights local/runtime/qwen2.5-1.5b-instruct-q4_k_m.gguf --alias qwen2.5-1.5b-instruct --replay local/pilot-a/pilot.sqlite3 --output local/pilot-b
```

每题两个短答，要求用中英文逗号分隔。先检查两段格式，再逐项去掉前后空白进行精确比对。另报告整题命中数、匹配「不能」的次数，以及不读题、只固定第二问答「不能」的对照。此法会对正确但带解释、单位或额外标点的答复扣分。请同时阅读失败样例，不将它解释为通用准确率。题目、答案、原始输出和试验库仅留本机。仅比较程序和本机模型，不能据此声称原平台的真实成员已通过考试。
