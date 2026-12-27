# 项目再次使用旧版本名时如何复核证据

项目按 v1、v2、v1 推进时，第一轮 v1 的原文和结论仍可追溯。它们在第一次切换到 v2 时已失效，不能直接复用，也不能成为新一轮的异议。需要沿用时，请在当前项目补录核实过的材料，打开旧结论并选择新证据复核。同一版本内推进阶段不影响有效证据，资料自身的版本号也不决定项目范围。

程序沿用项目预算判断版本的规则，按事件顺序找出每条证据首次离开所属版本的时点。更正、撤回、离开版本中最早发生的一项结束其效力。仅在两条结论曾同时有效时保留历史冲突。旧备份通过原有事件还原，既有回答、引用和审计记录不重写。此检查只覆盖显式关联的材料，无法识别手工改写后重新录入的旧观点。

参考 [Kubernetes 对同名对象不同身份的说明](https://github.com/kubernetes/client-go/blob/cd977426cd2cf215e1437a2976dbba3e62e8ed29/tools/cache/shared_informer.go#L128-L135) 和 [etcd 用创建修订号验证持有者](https://github.com/etcd-io/etcd/blob/f85a0b355cd1fc7a80dd6bc58e0ecde7e41262c1/client/v3/concurrency/mutex.go#L152-L154)。本地实现复用现有事件编号，无新增外部依赖。

回归见 [版本回退](../tests/test_memory_epoch.py)、[同轮冲突](../tests/test_claim_conflicts.py) 和 [工作台复核](../scripts/e2e_knowledge.py)。
