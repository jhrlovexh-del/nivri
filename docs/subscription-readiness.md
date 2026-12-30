# 先认清订阅来源，再决定能交给谁

在个人工作区选择已有订阅。启动时仅查客户端是否在可执行路径内。用户点选来源后才向相应官方客户端请求目录或登录状态，可能需要客户端联网。查看订阅用量是单独的操作。检查结果不提供发送许可。更换来源就清除上一项显示，过期的回复不会决定本次发送。

## 依据和取舍

- [Alma 的 Claude CLI 调用](https://github.com/yetone/alma/blob/ab84c0a92b3802c3b533b081c3b8a70b7e4d85ea/electron/claude-cli-model.ts#L351-L396)与 [Anthropic 官方 Python SDK 的进程参数](https://github.com/anthropics/claude-agent-sdk-python/blob/6194733ee06e0a032d1c34afaafe0363d23aeb1e/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L966-L976)把内置工具和 [MCP 配置](https://github.com/anthropics/claude-agent-sdk-python/blob/6194733ee06e0a032d1c34afaafe0363d23aeb1e/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L1095-L1110)分开控制。关掉内置工具仍不足以排除其他接入。本阶段不建立 Claude 推理会话，不开工具，也不加载 Nivri 的项目给客户端。
- [Claude Code 命令参考](https://code.claude.com/docs/en/cli-reference)说明认证状态命令输出 JSON。[CodexBar 的状态读取](https://github.com/steipete/CodexBar/blob/4fe80b9893462a85ea3a472f76afdcba2d913a27/Sources/CodexBarCore/Providers/Claude/ClaudeCLIAuthStatusProbe.swift#L75-L101)在独立目录运行固定命令并限定等待时间。[OpenClaw 的解析](https://github.com/openclaw/openclaw/blob/0cafb70cd4504ed44b72feb1b3979053b96c0353/extensions/anthropic/cli-auth-seam.ts#L78-L97)区分登录、认证方式和方案。Nivri 只使用官方命令行的状态输出，遇到字段矛盾就停。状态不落盘，不读浏览器凭据或令牌。不保留邮箱、组织和原始结果。
- [Anthropic 对方案用量的解释](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan)区分用方案登录与 API 密钥。只看到 Claude 个人方案不能确认本轮剩余额度或超额费用。仅提供一个「Claude Code 当前会话」手动交接位置，不推测可用模型数量，也不将回填写成真实模型回执。
- [Google 的用量命令](https://antigravity.google/docs/cli/commands/usage/)可返回额度信息，[额外点数](https://antigravity.google/docs/cli/commands/credits/)属于另一项配置。[Grok Build 用量文档](https://docs.grok.com/build/agents-window/help/models-and-usage/usage-limits)区分不同方案上限。对无法核实的计费和身份不推断。Grok Build 显示 Cursor 登录时不能算作第二个独立账号。
- ChatGPT 沿用[已有的个人登录与逐次检查](subscriptions.md)。查看结果不替代发送范围、模型、窗口与预算的再核对。其他平台的手动记录都不进入全自动团队交付统计。

依据公开实现重新编写，未复制第三方源码。没有购买额度、安装新客户端或更改平台设置。

选择具体条目后，界面只传本机生成的条目标识给 Nivri，由 Nivri 对照本次客户端返回的身份和模型。ChatGPT 或独立 Cursor 切换账号，或者所选条目消失，都必须重新读目录。未选择模型时只能看到当次客户端的来源级状态。Gemini 的当前会话、Grok 的登录域名和 Claude 的手动位置都无法识别同一来源内的具体个人。检查结果不跨选择复用。

## 负例

退出登录、只报告登录布尔值、Console、API 密钥、托管网关、重复字段和非法 JSON 都不能冒充个人订阅。检查失败须清除旧用量，不能显示默认剩余。已添加的手动来源不能直接发问，模型名和账户不能从网页指定。没有真实确认时保留「未核实」，不触发下一次尝试。
