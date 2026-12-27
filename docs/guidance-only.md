# 练习时保留本人作答权

“我要自己写一份校园防汛广播稿，请勿代做，只给我两个提示”提到了文稿，也限定了团队能做什么。此前协作项目会据此预览整稿任务。现在[意图判断](../nivri/action_intent.py)沿用引文遮蔽和暂停优先级，把明确的引导请求归到「只讨论」，提示去「问成员」。系统不自动发送问题。

[范围判断](../nivri/writing_scope.py)核对完整分句。单独要求引导、明确对本人提供提示，或同时要求只提问并保留答案时，团队不能成稿。脚本里的主持人只提问、讲义不剧透答案及“不要只给我提示，直接交付”仍按原规则核对。省略主语的稿内要求与本人请求可能有歧义，建议给原文加引号。

参考了 [OpenAI Agents 的启动前输入检查](https://github.com/openai/openai-agents-python/blob/2b8d54441a8180d9d76a849782df1e070fc5ae3f/src/agents/guardrail.py#L74-L104)与 [Rasa 的歧义回退](https://github.com/RasaHQ/rasa/blob/60a3cff9c08183760355b07bd60f5223d8916d6b/rasa/nlu/classifiers/fallback_classifier.py#L99-L130)。本地实现复用已有的静态判定，不引入模型、评分阈值或额外依赖。

用 `uv run --offline --frozen pytest -q tests/test_guidance_only.py` 检查自动分工、旧按钮再次点击、手动启动、订阅预检及合成文稿交付。该检查不证明真人已经独立掌握，也不验证模型实际能给出优质提示。
