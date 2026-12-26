"""Local text with an explicit list of sections. The program owns order, never prose."""

import re
from concurrent.futures import ThreadPoolExecutor

from . import mission_flow as flow
from . import section_planning as plan
from . import writer_transfer
from .store import clean, digest, encode

PLACEHOLDER = re.compile(
    r"待补充|尚未填写|请自行|此处省略|占位符|TODO|TBD|此处填写|待填写|此处插入", re.I
)
HOST = re.compile(r"主持(?:稿|词|台词|串词)")
SPEECH = re.compile(r"请|欢迎|让我们|咱们|大家|同学们|各位|朋友们|你(?:们|好)|您|一起来|谁想|谁能")
CONFLICT = re.compile(
    r"不(?:符合|足|完整|清楚|明确|准确|相关|合理|足够|一致|适合|能|恰当|满足|具体|太)|"
    r"缺(?:少|失|乏)|遗漏|空泛|有误|错误|矛盾|未(?:能|提|给|写|列|交代|说明|包含|提供|覆盖|明确|体现|达到)|"
    r"需(?:要)?(?:补|改|修|返工|调整|明确|重)|没有|无法|建议(?:补|改|修)|应当|应该|不详|存疑"
)
BAD_FORMAT = "请逐栏填写 JSON，栏目名为键，值只写该栏正文。不得增加、遗漏或重复栏目。"
CUT = "上次达到输出上限，未采纳残文。请用更短的完整句重新填写。"
LENGTH = re.compile(r"(?:[零一二三四五六七八九十百千万两数几多\d]+\s*(?:个)?[字词]|长文|详尽|长篇)")
BAD_REASON = "逐栏分析具体词句的作用或问题，引用本栏正文的关键词，再用自己的话解释。不要复述整句。"


def _norm(value):
    return re.sub(r"[\W_]+", "", value).casefold()


def _values(raw, labels):
    try:
        data = flow._decode(raw)
        if set(data) == set(labels) and all(type(v) is str for v in data.values()):
            for v in data.values():
                v.encode("utf8")
                if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]", v):
                    raise ValueError(BAD_FORMAT)
                clean(v)
            return {k: data[k].strip() for k in labels}
    except (ValueError, RecursionError):
        pass
    raise ValueError(BAD_FORMAT)


def screen(raw, brief, group, rules):
    """Return actual prose and a bounded issue. Never interpret malformed data as a task."""
    try:
        data = _values(raw, group["labels"])
    except ValueError:
        return {}, BAD_FORMAT
    for title, body in data.items():
        if len(body.splitlines()) != 1 or any(
            re.search(re.escape(name) + r"\s*[:：]", body) for name in brief["labels"]
        ):
            return {}, f"「{title}」只交一段正文，标题由程序填写，请勿夹带其他栏目。"
        norm = _norm(body)
        if (
            not 6 <= len(norm) <= 600
            or PLACEHOLDER.search(body)
            or norm in _norm(brief["topic"])
            or norm in _norm(title)
            or len(set(norm)) < 4
        ):
            return {}, f"「{title}」请直接交付具体正文，不要占位、重复指令或只写标题。"
        if title in rules and (defect := flow.check_paragraph(title, body, rules[title])):
            return {}, defect
        if HOST.search(brief["topic"]) and not SPEECH.search(body):
            return {}, f"「{title}」要面向在场听众直接说话，不能只写活动简介。"
    return data, ""


def render(data):
    return "\n".join(f"{label}：{text}" for label, text in data.items())


def _schema(labels, cap=None):
    limits = {"maxLength": cap} if cap else {}
    return flow._object(**{label: dict(type="string", **limits) for label in labels})


def _review_schema(labels, cap=None):
    return flow._object(
        逐栏意见=_schema(labels, cap),
        重点栏目=dict(type="string", enum=labels),
        结论=flow.REVIEW["properties"]["verdict"],
    )


def assess(raw, brief, draft, goal):
    """The reviewer selects the finding and explains every section in the submitted edition."""
    labels = brief["labels"]
    reply = flow._decode(raw)
    if set(reply) != {"逐栏意见", "重点栏目", "结论"} or reply["重点栏目"] not in labels:
        raise ValueError("section")
    decision = reply["结论"]
    if decision not in ("通过", "返工", "证据不足"):
        raise ValueError("decision")
    notes = _values(encode(reply["逐栏意见"]), labels)
    rows = flow.lines(draft)
    if len(rows) != len(labels):
        raise ValueError("section")
    facts = []
    whole = flow._terms(draft) | flow._terms(goal)
    for n, title in enumerate(labels, 1):
        reason = notes[title]
        body = rows[n - 1].split("：", 1)[1]
        if len(reason.splitlines()) != 1 or any(
            _norm(row.split("：", 1)[1]) in _norm(reason) for row in rows
        ):
            raise ValueError("copied")
        if decision == "通过" and (CONFLICT.search(reason) or len(flow._terms(reason) - whole) < 2):
            raise ValueError("conflict")
        if not (flow._terms(body) & flow._terms(reason)) - flow._terms(goal):
            raise ValueError("evidence")
        row = flow.verdict(encode(dict(line=n, reason=reason, verdict=decision)), draft, goal)
        facts.append(dict(label=title, line=n, reason=reason))
    main = facts[labels.index(reply["重点栏目"])]
    return dict(verdict=row["verdict"], line=main["line"], reason=main["reason"], findings=facts)


class Draft:
    def __init__(self, job, brief):
        if not brief:
            raise flow.Halt("bad_plan")
        self.job, self.brief = job, brief
        self.bounded = job.planning in plan.LIMITED
        self.crew = {a["role"]: a for a in job.crew}
        self.rules = flow._shape(job.goal)
        self.done, self.fixes = {}, {}
        self.repairs = 0
        self.seen = set()
        self.tasks = writer_transfer.assignments(brief, job.crew)
        self.origin = job.event("brief", version=job.planning, brief=brief, parents=[])
        job.event("plan", source=self.origin, tasks=self.tasks)
        self.changes = writer_transfer.Changes(self) if job.planning == plan.TRANSFER else None
        if self.changes and (hint := getattr(job, "writer_hint", None)):
            self.changes.apply(hint)

    def writer_limit(self, task):
        # Bytes, characters and tokens differ. This is headroom, not a completion guarantee.
        i = task["index"]
        labels = self.brief["groups"][i - 1]["labels"]
        n = len(labels)
        if not self.bounded:
            return min(800, n * 218 + 48), None
        if LENGTH.search(self.job.goal) or any(self.rules.get(k) for k in labels):
            return 800, None
        tokens = min(self.crew[task["role"]]["tokens"], 800, 96 + 360 * n)
        limit = max(32, min(90, (tokens - 48) // (4 * n)))
        if self.fixes.get(i, {}).get("issue") == CUT:
            limit = max(24, limit // 2)
        return tokens, limit

    def write(self, t):
        i = t["index"]
        group = self.brief["groups"][i - 1]
        parents, data = [self.origin], {}
        if self.changes and i in self.changes.references:
            parents.append(self.changes.references[i])
        if t["after"]:
            prior = self.done[t["after"]]
            parents.append(prior["id"])
            data["前置成果"] = prior["text"]
        patch = self.fixes.get(i)
        if patch:
            parents.extend(dict.fromkeys([patch["previous"], patch["source"]]))
            data["修改依据"] = patch["issue"]
            if patch["old"]:
                data["待修内容"] = patch["old"][:900]
        instruction = (
            "你是执笔人。将正文写成可直接使用的原文，只输出 JSON 对象。"
            "用分配给你的栏目名作键，值为一段简短的中文正文。标题由程序补上，值中不写标题。"
        )
        direct = self.changes and i in self.changes.direct
        if direct:
            instruction = (
                "你是现场主持人。每一栏独立写能直接说给听众的完整台词，邀请听众现在做具体的事。"
                "只输出 JSON，以栏目为键。每栏的台词字段给出完整原文。邀请原文字段只抄台词中"
                "连续的 5 至 48 个字符，包含请听众做什么。不要写活动简介、标题、括号或舞台指示。"
            )
        elif HOST.search(self.brief["topic"]):
            instruction += "请扮演现场主持人，直接对听众说话。用口语请听众做一件与本栏主题有关的具体事情。不要介绍活动目的或写舞台指示。"
        for label in group["labels"]:
            if label in self.rules:
                n = self.rules[label]
                instruction += f"「{label}」" + (
                    f"只写{n}句不同的问题，每句用问号结尾。" if n else "只写一句话。"
                )
        if patch:
            instruction += "依据退回要求重写该组，保留正确内容。"
        tokens, cap = self.writer_limit(t)
        if cap:
            instruction += f"每栏控制在{max(12, cap // 2)}字左右，最多{cap}个字符。请用完整句结束。"
        schema = _schema(group["labels"], cap)
        if direct:
            schema = writer_transfer.speech_schema(group["labels"], cap)
        return self.job.call(
            self.crew[t["role"]],
            "局部返工" if patch else "执行",
            instruction,
            plan.focus(self.brief, i) + (encode(data) if data else ""),
            schema=schema,
            tokens=tokens,
            parents=parents,
            part=i,
            assignment=t["task"],
        )

    def send_back(self, i, part, issue, review=None):
        source = review or part["id"]
        if review is None:
            self.job.event("invalid", stage="栏目检查", source=source, issue=issue)
        fingerprint = digest([i, _norm(part["text"])])
        if fingerprint in self.seen:
            raise flow.Halt("stalled")
        self.seen.add(fingerprint)
        if self.repairs >= flow.MAX_REWORK:
            raise flow.Halt("rejected" if review else "section_failed")
        affected = {i}
        for t in self.tasks:
            if t["after"] in affected:
                affected.add(t["index"])
        self.job.reserve(len(self.tasks) - len(self.done.keys() - affected) + 1)
        self.job.event(
            "return", part=i, source=source, review=review, affected=sorted(affected), reason=issue
        )
        self.repairs += 1
        for k in affected:
            self.done.pop(k, None)
            self.fixes.pop(k, None)
        # A malformed object can contain arbitrary other headings or instructions. Only reuse
        # the writer's typed, checked paragraphs. The raw response stays in the original record.
        self.fixes[i] = dict(
            previous=part["id"], source=source, issue=issue, old=part["text"] if "data" in part else ""
        )

    def batch(self):
        ready = [
            t
            for t in self.tasks
            if t["index"] not in self.done and (not t["after"] or t["after"] in self.done)
        ]
        for t in ready:
            if t["index"] in self.fixes:
                return [t]
        lanes, batch = set(), []
        for t in ready:
            port = self.crew[t["role"]]["port"]
            if port not in lanes:
                batch.append(t)
                lanes.add(port)
        if not batch:
            raise flow.Halt("bad_plan")
        return batch

    def fill(self):
        while len(self.done) < len(self.tasks):
            self.job.reserve(len(self.tasks) - len(self.done) + 1)
            batch = self.batch()
            if len(batch) == 1:
                answers = [self.write(batch[0])]
            elif hasattr(self.job, "recorded_batch"):
                answers = self.job.recorded_batch(batch, self.write)
            else:
                with ThreadPoolExecutor(max_workers=len(batch)) as pool:
                    answers = list(pool.map(self.write, batch))
            issues = []
            for task, answer in zip(batch, answers, strict=True):
                i = task["index"]
                _, cap = self.writer_limit(task)
                self.fixes.pop(i, None)
                if self.bounded and answer.get("finish") == "length":
                    issues.append((i, answer, CUT))
                    continue
                group = self.brief["groups"][i - 1]
                raw = answer["text"]
                if self.changes and i in self.changes.direct:
                    raw = writer_transfer.speech(raw, group["labels"])
                    if raw is None:
                        issues.append((i, answer, writer_transfer.ASK))
                        continue
                data, issue = screen(raw, self.brief, group, self.rules)
                if cap and any(len(v) > cap for v in data.values()):
                    issue = f"请缩短正文，每栏不超过{cap}个字符。"
                if (
                    self.bounded
                    and not issue
                    and HOST.search(self.brief["topic"])
                    and any(not re.search(r"[。！？?!…\.][”’」』）)]?$", v) for v in data.values())
                ):
                    issue = "主持人台词必须是完整句子，请在句末加上标点。"
                if issue:
                    issues.append((i, answer, issue))
                else:
                    self.done[i] = dict(id=answer["id"], data=data, text=render(data))
            if self.changes:
                # Screen all simultaneous answers before considering anyone as a replacement.
                self.changes.rejected.update(self.tasks[i - 1]["role"] for i, _, _ in issues)
                for task in batch:
                    if task["index"] in self.done:
                        self.changes.recent.pop(task["index"], None)
            for failure in issues:
                self.send_back(*failure)
                if self.changes:
                    self.changes.observe(*failure)

    def assemble(self):
        seen = set()
        parts = [self.done[t["index"]] for t in self.tasks]
        for i, part in enumerate(parts, 1):
            for label, body in part["data"].items():
                key = _norm(body)
                if key in seen:
                    self.send_back(i, part, f"「{label}」与另一栏正文重复，请写独有的内容。")
                    return None
                seen.add(key)
        text = plan.assemble(self.brief, parts)
        if not text:
            raise flow.Halt("section_failed")
        if issue := flow._deliverable(self.job.goal, text):
            # Global literal requirements may not name an owner. Route them to the first writer.
            self.send_back(1, parts[0], issue)
            return None
        key = self.job.event("assembly", text=text, parents=[p["id"] for p in parts], automatic=True)
        return key, text, parts

    def review(self, key, text):
        labels = self.brief["labels"]
        prompt = (
            "你是独立审稿人。对照目标检查整份文稿的准确性、完整性和实际可用性。"
            "输出 JSON。逐栏意见的每一项用一句话分析该栏正文中一个具体做法有什么作用或问题。"
            "必须用到本栏正文里的具体词语，不要照搬原句、复述标题或只说符合要求。"
            "重点栏目选最需修改或最能说明结论的一栏。结论可选返工、证据不足、通过。"
            "有错误或遗漏就选择返工，无法判断选证据不足，全部符合才通过。"
        )
        correction = ""
        for attempt in range(2):
            self.job.reserve(1)
            tokens = min(820, 102 + 96 * len(labels))
            cap = None
            if self.bounded:
                tokens = min(self.job.reviewer["tokens"], 820, 162 + 216 * len(labels))
                cap = max(22, min(54, (tokens - 96) // (4 * len(labels))))
                if correction == CUT:
                    cap = max(18, cap // 2)
            constraint = f"每栏意见最多{cap}个字符。" if cap else ""
            feedback = self.job.call(
                self.job.reviewer,
                "复核",
                prompt + constraint + correction,
                text,
                schema=_review_schema(labels, cap),
                tokens=tokens,
                parents=[key],
            )
            try:
                check = assess(feedback["text"], self.brief, text, self.job.goal)
                if cap and any(len(f["reason"]) > cap for f in check["findings"]):
                    raise ValueError("too long")
            except ValueError:
                correction = CUT if self.bounded and feedback.get("finish") == "length" else BAD_REASON
                self.job.event("invalid", stage="逐栏复核", source=feedback["id"], issue=correction)
            else:
                return feedback["id"], check
        raise flow.Halt("section_review")


def run(job, brief):
    doc = Draft(job, brief)
    while True:
        doc.fill()
        edition = doc.assemble()
        if not edition:
            continue
        key, text, parts = edition
        review, check = doc.review(key, text)
        receipt = dict(draft=key, review=review, sha256=flow.artifact_hash(text))
        job.event("decision", **receipt, check=check, defect="")
        if check["verdict"] == "unknown":
            raise flow.Halt("uncertain")
        if check["verdict"] == "pass":
            originals = [dict(id=p["id"], text="\n".join(p["data"].values())) for p in parts]
            job.event(
                "contributions",
                parents=[key, review],
                rows=plan.kept(job.goal, originals, doc.tasks, text),
            )
            return receipt
        label = brief["labels"][check["line"] - 1]
        i = next(i for i, p in enumerate(parts, 1) if label in p["data"])
        doc.send_back(i, parts[i - 1], f"「{label}」" + check["reason"], review)
