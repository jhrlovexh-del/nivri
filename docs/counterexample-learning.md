# 让第二次失败改变下一次的做法

0.116 的真实实验产生两次方向错误，程序改用标定符号搜索才交付。已经知道哪个成员负责报告，但换题后仍要等作者连错两次才切换。这里先限定改进目标，缩短同类误判的处理路径，成员首次答错仍完整计入。

## 动手前的选择

- [Alma 的反思步骤](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/electron/skills/bundled/self-reflection/SKILL.md#L69-L88)把回看经历和写下判断分开。这里使用有边界的失败样本与交付回执，个人对话不作输入。
- [Hypothesis 复用已有失败](https://github.com/HypothesisWorks/hypothesis/blob/9047aba75c58f45d2d54c2e968c216041316fa7d/hypothesis/src/hypothesis/internal/conjecture/engine.py#L1078-L1126) 和 [缩小反例](https://github.com/HypothesisWorks/hypothesis/blob/9047aba75c58f45d2d54c2e968c216041316fa7d/hypothesis/src/hypothesis/internal/conjecture/engine.py#L1656-L1701) 支持把昂贵的失败转成可复现的小检查。这里比较等距、两侧三种情况，穷举能同时区分已错做法和已验做法的最小集合。
- [DSPy 的候选评估](https://github.com/stanfordnlp/dspy/blob/79269142cddf9759a44318f68a89c0717daddf3e/dspy/teleprompt/infer_rules.py#L23-L55) 保留候选并单独验证。这里先封存来源、合格条件、反例与新种子，原始回答产生之后才比较。每一行都有独立对照，不能用平均提升掩盖新错。
- [scikit-learn](https://github.com/scikit-learn/scikit-learn/blob/d7914e80432c3d0ae44911ab67b4aeb0e3c2d391/sklearn/model_selection/_validation.py#L1208-L1212) 检查分区是否完整。[OpenAI Evals](https://github.com/openai/evals/blob/8eac7a7de5215c907fbddc30efdaf316913eccdd/evals/record.py#L187-L219) 将采样与判定拆开。本机重复种子不能当独立输入，原结果、同输入的计算、是否真实执行要分别留证。

## 不可妥协的反例

只从相同项目、版本和有效绑定的完整结果获取反例。必须能独立重建当时第一个出错点，不能用一句失败描述、模型自称或容器故障来改派。没有有效证据就保留原路径。原例、换序、重复种子、旧批准、跨项目和撤回后的授权不能作为新改进的依据。

新成员看到正常的判决问题，不能先看到原错误、旧比较器或答案。对同一新输入逐位比较原始选择和备选，先记录两边的新错和修复。只准在同类错误被实际隔离测量确认且另一方法无新增错误时，跳过第二次盲猜。正式修复仍要实跑、核验和独立审校，错误方案不替作者刷新成绩。复核不同意、修复失效或无回执时停下。没有实际配对时间和足够新任务，不能声称整体提速或成员已经学会。
