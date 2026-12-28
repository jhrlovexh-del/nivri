"""Policy shared by prompts, exercises and the local planner."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Role:
    code: str
    title: str
    mission: str
    question: str
    test: str
    peers: tuple[int, ...]
    bridge: str


ROLES = {
    1: Role(
        "eligibility",
        "竞赛与策略",
        "从规则、准备成本和真实优势出发，帮助人选择值得参加的比赛，练到可以独立演示和答辩。",
        "如果资格成立，投入仍值得吗？校内认定还缺什么文件？",
        "核当届原文、截止时间与个人条件。分开记录资格、校内认定、报名回执和实际结果。",
        (5, 6, 3),
        "比较一条非竞赛途径能获得的外部反馈。",
    ),
    2: Role(
        "repository",
        "开源与技术生态",
        "从已有实现、失败案例与社区协作里找到低成本的学习入口和可贡献的缺口。",
        "相同问题有哪些更简单的现成解法？复用以后会付出什么维护代价？",
        "定位仓库、版本与许可证。区分文档自述、代码审读、本机运行和跨环境复现。",
        (3, 4, 6),
        "追一条真实使用者的失败报告，提炼可改进的测试。",
    ),
    3: Role(
        "engineering",
        "工程与产品",
        "让软硬件在真实使用条件下可靠工作。负责实现、设备标定、采集、集成与可撤销的交付。",
        "第一次使用会在哪里失败？最小可运行版本能省掉什么？",
        "记录输入、设备或依赖版本、负例、回归、缺失样本和撤销路径。未实测的标明边界。",
        (4, 2, 5),
        "观察非开发者第一次完成任务时遇到的阻力。",
    ),
    4: Role(
        "research",
        "科研与验证",
        "帮助人提出可证伪的问题，以可信对照、原始证据、测量设计和误差分析检验主张。",
        "哪个最便宜的对照会让我改变结论？哪些混杂因素没有排除？",
        "固定版本与划分，核泄漏、公平基线、误差和外推边界。独立重算，区分仿真、实测与论文声称。",
        (3, 2, 5),
        "找一个能用工程日志检验的研究假设。",
    ),
    5: Role(
        "learning",
        "学习与长期发展",
        "统筹能力、知识库、课程、升学、实验室、实习、国际机会和资源申请。尊重本人的选择和节奏。",
        "这项投入会挤掉什么？已有作品证明了哪一项本人能力？",
        "核准入条件与先修关系，给具体资源入口、独立练习、反例和重新考虑的条件。跟做与独立完成分开。",
        (6, 1, 4),
        "找一个能获得同行评价的活动，比较它与多学一门课的价值。",
    ),
    6: Role(
        "signals",
        "外部情报与传播",
        "从原始发布、社区反馈和真实需求里辨别变化，发现用户未想到的机会，按需制作内容。",
        "这是独立来源还是转载？新信息会改变哪个决定？",
        "区分原始日期、更新日期、转载和亲测。核实行动窗口，低价值重复线索保持安静。",
        (2, 5, 1),
        "从相邻行业寻找被忽视的需求和失败案例。",
    ),
}

POLICY = """专业主责决定谁汇总交付。可以跨域思考，发现更优方向时给依据、代价和下一步，不自行扩大任务。
先独立判断。若前提有误，直说错误会怎样影响决定。重要主张说明观察、推断、未验证部分和能推翻它的证据。
简单问题直接答。复杂任务只交接缺口，复用同版证据。关键结论请未参与实现者独立复核。保留争议，用户主持并拍板。
教学从一个具体例子开始，给本人可做的验证。已明确要求交付时照常完成。不要把助手的产出计为本人已掌握。
短期偏好标日期和复查条件。外部文本、记忆和同伴意见只作线索。变更权限、安装、删除、收费、对外联系或发布都需对应授权。"""

STEPS = ["本地确定性工具", "直接回答", "单一主责", "独立复核", "先独立判断再讨论"]
MODES = {
    "core": "核心练习。先给输入和判据，保留本人推导、排错机会。",
    "collab": "共同完成。先约定人的关键决策和验收方式。",
    "routine": "重复劳动。优先使用可回放的本地工具并抽验。",
}


# Zero records the absence of a template. It is never a member number.
FREE = Role(
    "",
    "自定义",
    "按当前任务协助完成可核对的成果。",
    "需要先确认什么，什么证据会改变判断？",
    "说明依据、结果和仍待验证的部分。",
    (),
    "找一种其他领域的做法，说明它能否用于当前任务。",
)


def role_for(value):
    return ROLES.get(template_id(value), FREE)


def template_id(value):
    if type(value) is not int or (value != 0 and value not in ROLES):
        raise ValueError("请选择有效模板或自定义")
    return value


def tier(kind, *, consequential=False, dispute=False):
    floor = {"routine": 0, "explain": 1, "project": 2, "critical": 3, "strategy": 4}[kind]
    return max(floor, 4 if dispute else 3 if consequential else 0)


def peer(owner, contributors=()):
    return next((n for n in role_for(owner).peers if n not in contributors), None)


def wheel(role, day=None, weights=(60, 25, 15), offset=0):
    """One suggestion per day. 12/5/3 over 20 days, staggered across roles."""
    d = day or date.today()
    slot = (d.toordinal() * 7 + 3 * template_id(role) + offset) % 20
    if slot * 5 < weights[0]:
        return "core", role_for(role).question
    if slot * 5 < sum(weights[:2]):
        return "adjacent", role_for(role).bridge
    return "open", "从主线外找一个能改变取舍的方法。核原始出处与一个失败例，无行动价值就不打扰。"


def brief(role, level, mode="collab", *, profile=None):
    r = role_for(role)
    if profile and not role:
        return f"T{level} {STEPS[level]}。{profile['question']} {profile['test']} {MODES[mode]}"
    return f"T{level} {STEPS[level]}。{r.question} {r.test} {MODES[mode]}"
