"""Fictional offline examples. Never load user directories or contact a provider."""

from .service import execute
from .team import setup

NAMES = ["Atlas", "Pico", "Nova", "Iris", "Sage", "Echo"]


def seed(s):
    if s.last("start", "team"):
        return
    setup(s, NAMES, "做出可复现的作品，能独立解释每个关键结论。")

    def call(op, role, key, **d):
        return execute(s, dict(op=op, role=role, key=key, **d))

    for role, key, title, goal, number in [
        (4, "field", "无线感知 · 跨场景验证", "检查模型在新场景里是否稳定", 5),
        (3, "scope", "开源信号分析工具", "用一条命令复现实验", 4),
        (1, "lab", "高校创新赛 · 原型准备", "在限定时间内完成个人演示", 2),
    ]:
        p = call("project", role, key, title=title, goal=goal, version="v1")
        for step in range(1, number + 1):
            p = call(
                "advance",
                role,
                key,
                expected=p["id"],
                proof="示例步骤 " + str(step),
                version="v1",
                value=goal,
                alternative="先查已有样本",
                displaced="一场自习",
                why_now="测试窗口",
                stop="缺少独立样本时停止",
                salvage="保留负例",
                cost="0",
                test="按既定输入复跑",
                minutes=60,
                assumption="采样频率固定",
                unknowns="跨设备差异",
                failure_case="未见过的房间",
                artifact="synthetic-v1",
                selfcheck="合成样例冒烟测试",
            )
    call("signal", 1, "资格复查", revision="v1", message="确认个人参赛资格与组队要求", urgent=True)
    call("signal", 5, "时间取舍", revision="v1", message="本周只够一次实验，先验证哪一个假设？")
    call(
        "council",
        2,
        "transfer",
        panel=[2, 3, 4],
        question="新环境下性能降低，先换模型还是先查采样？",
        material="演示样本 A 与 B",
    )
    call(
        "opinion",
        2,
        "transfer",
        position="先查采样",
        evidence="样本 B 的缺失率较高",
        falsifier="统一采样后差距仍在",
        unknowns="设备批次",
    )
    call(
        "remember",
        4,
        "采样口径",
        layer="knowledge",
        scope="实验 A",
        fact="全程可用率以预期采样次数为分母。",
        confidence="high",
        source="合成样例",
        recheck="采样频率变化时",
        days=60,
        shared=True,
        authority="示例公开素材",
        version="v1",
        limitation="不能推出定位精度",
    )
    call(
        "practice",
        5,
        "信号采样",
        actor="human",
        level=2,
        help="示例说明",
        exercise="解释漏采",
        proof="演示用作答",
        bottleneck="分母选择",
        method="对比两个比例",
    )
    call("skill", 3, "环境复现", stage=0, version="1", proof="样例项目已复跑一次")
    call(
        "experiment",
        3,
        "缓存实验",
        candidate="局部索引",
        baseline="顺序扫描",
        sample="固定合成样本",
        source="演示对照",
        metric="耗时",
        risk="旧数据",
        rollback="停用索引",
        cases=8,
        old_ms=240,
        new_ms=110,
        old_errors=0,
        new_errors=0,
        safe=True,
    )
