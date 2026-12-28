# 一个 Windows 入口

双击项目根目录下的 `Nivri.cmd`。已登记的团队会打开个人工作台，自动载入两份本机模型，交付清单保持只读。看到页面后就可以选择项目。只打开工作台不会派工，也不会自动调用订阅。再次双击会检查正在运行的服务，能确认是同一个工作台才打开已有页面。关闭服务可在启动终端按 Ctrl+C。

## 如果没有进入预期的工作台

- 全新安装还没有 `local/NivriWorkbench` 时打开隔离演示。请先按 [README](../README.md) 安装和构建。只想看演示可运行 `.venv\Scripts\python.exe -I -B -X utf8 scripts/open.py`。
- 已存在工作台目录时，缺配置、缺原库、清单格式不符、模型文件变化或登记位置发生跳转都会停止启动。核对原安装与备份，避免把空白库当作原库。
- 端口已占用时会逐一比对程序版本、前端目录与首页、工作区、清单和模型绑定。不匹配就停止。关闭原服务后重试，或从原安装目录继续工作。不会结束占用端口的进程，也不会重发上次任务。
- 原来单独的研究预览仍可用 `.venv\Scripts\python.exe -I -B -X utf8 scripts/research_preview.py` 打开。试迁移需自行指定 `--backup`，参见[迁移说明](integration.md)。

## 本机登记

`local/NivriWorkbench/desktop.json` 只接受六个字段。它仅描述已建好的工作台。文件应保存在本机，不进入版本库。首次建队参见[本机团队](autonomous-team.md)。

| 字段 | 约束 |
| --- | --- |
| version | 整数 1 |
| port | 1026 至 65535。前两个端口留给模型 |
| server | `local/runtime` 内的 `llama-版本/llama-server.exe` |
| writer、reviewer | 同一运行目录下两个不同的 GGUF 文件名 |
| checks | 按服务程序、主笔、复核的顺序填写三份已核对的 SHA-256 |

原库位置是此登记目录下的 `home/personal.sqlite3`，只读清单为 `deliveries.json`。启动器不导入任何旧库，不合并项目。运维验证可用 `Nivri.cmd --headless` 只启动服务。健康检查用于区分误开的工作台，不能证明操作系统进程身份，也不代表每个模型都能完成任务。不要使用来历不明的程序或权重。

## 设计依据

[Alma 原生入口](https://github.com/yetone/alma/blob/ab84c0a92b3802c3b533b081c3b8a70b7e4d85ea/desktop-native/main.go#L50-L52)把第二次打开交接给已有实例。[Ollama 启动检查](https://github.com/ollama/ollama/blob/fc2281e105ac9bb0f130240329bf5640bc7f934e/cmd/start.go#L13-L27)以服务实际应答确认就绪。Nivri 的不同工作区可能共用一个端口，所以还要检查此人要打开的工作区和清单。这里独立实现了对应行为，没有引入其客户端或运行依赖。
