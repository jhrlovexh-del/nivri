"""Private, optional drills after an approved delivery. Rebuild facts from each actual attempt."""

from datetime import datetime, timedelta

from . import study_proof
from . import study_variants as variants
from .store import digest, integer, require

OPS = (
    "mission_study",
    "mission_study_record",
    *(f"mission_study_{x}" for x in ("begin", "hint", "answer", "skip", "pause", "continue")),
)
VERSION = "project-exercise/1"
STALE = "原交付、题卡或时间依据有变，请核对原记录。"
ERRORS = (ValueError, KeyError, TypeError, IndexError, ArithmeticError, RuntimeError)


def time_of(e):
    at = datetime.fromisoformat(e["at"])
    require(at.utcoffset() == timedelta(), "请核对本机时间。")
    return at


def source(s, p, rid):
    from . import lab_flow, source_revisions, table_flow
    from .mission_flow import Halt

    run = s.by_id("mission", rid)
    end = s.last("mission_end", str(rid))
    require(
        run
        and end
        and end["status"] == "delivered"
        and run["key"] == p["key"]
        and run["project_id"] == p["id"]
        and run.get("delivery") in ("table", "bpsk")
        and not run.get("subscription")
        and source_revisions.live(s, run),
        STALE,
    )
    try:
        approved = (table_flow if run["delivery"] == "table" else lab_flow).verified(s, run, end)
    except Halt as exc:
        raise ValueError(STALE) from exc
    return run, end, digest([VERSION, run["id"], p["id"], end["id"], approved["stamp"]])


class Study:
    def __init__(self, s, p, rid):
        self.run, end, self.seal = source(s, p, rid)
        self.key = str(rid)
        self.clock = time_of(end)
        self.start = self.next = None
        self.card = self.key_data = self.feedback = self.topic = None
        self.paused = self.hinted = self.active = False
        self.seen = set()
        self.records = []
        self.submissions = {}
        self.explanations = set()
        self.count = 0
        self.ticket = 0
        self.id = end["id"]
        require(not s.last("study_freeze", self.key), STALE)
        for event in s.get("study_event", self.key):
            self.apply(event)
        require(s.now >= self.clock, STALE)

    def phase(self, now):
        if self.paused:
            return "paused"
        if self.active:
            return "open"
        if self.count == 3:
            return "complete"
        if not self.next:
            return "ready"
        return "due" if self.next <= now else "waiting"

    def apply(self, event):
        at = time_of(event)
        action, data = event["action"], event["data"]
        seal = digest([self.seal, event["at"], action, data])
        require(seal == event["seal"] and self.clock <= at and event["id"] > self.id, STALE)
        mode = self.phase(at)
        if action == "begin":
            require(mode in ("ready", "due"), "还没到下一次独答时间，先保留这次结果。")
            require(not self.topic or self.topic == data["topic"], STALE)
            self.topic = data["topic"]
            self.visible = {k: data[k] for k in ("topic", "data")}
            self.blind = data["holdout"]
            require(self.blind["topic"] == self.topic, STALE)
            if self.topic == "bpsk":
                require(
                    all(
                        self.visible["data"][name] == self.blind["data"][name]
                        for name in ("one", "zero", "tie")
                    ),
                    "题卡和封存样本使用了不同判决约定，不能据此评价个人能力。",
                )
            public, self.key_data = variants.solve(self.run, self.visible)
            _, hidden = variants.solve(self.run, self.blind)
            fingerprints = {digest(public["data"]), digest(self.key_data["expected"])}
            fingerprints.update((digest(self.blind["data"]), digest(hidden["expected"])))
            require(len(fingerprints) == 4, STALE)
            require(not fingerprints.intersection(self.seen), STALE)
            self.seen.update(fingerprints)
            self.active, self.hinted = True, False
            self.ticket = event["id"]
            self.card = dict(public, id=self.ticket)
            self.feedback = None
            self.opened = at
        else:
            require(self.ticket and data["ticket"] == self.ticket, "题卡已切换，请刷新。")
            if action == "pause":
                require(mode in ("open", "waiting", "due"), "当前无需暂停。")
                self.paused = True
            elif action == "continue":
                require(self.paused, "当前没有暂停。")
                self.paused = False
            else:
                require(mode == "open", "本题已结束或暂缓，不能再次修改。")
                if action == "hint":
                    self.hinted = True
                else:
                    require(action in ("answer", "skip"), STALE)
                    self.submit(at, action, data)
        self.clock, self.seal, self.id = at, seal, event["id"]

    def submit(self, at, action, data):
        skipped = action == "skip"
        if skipped:
            result = dict(correct=False, missed=[], explanation=self.key_data["explanation"])
        else:
            require(type(data["assisted"]) is bool, "请说明是否有其他帮助。")
            result = variants.mark(data["answer"], self.key_data)
        implementation = reused = False
        if "proof" in data:
            proof = data["proof"]
            implementation = study_proof.assess(self.run, self.visible, self.blind, proof, result)
            key = study_proof.fingerprint(proof["derivation"])
            reused = key in self.explanations
            self.explanations.add(key)
        self.submissions[self.ticket] = dict(
            card=self.card, answer=data.get("answer"), proof=data.get("proof"), feedback=result
        )
        assisted = self.hinted or data.get("assisted", False)
        stage = (0, 7, 30)[self.count]
        self.records.append(
            dict(
                ticket=self.ticket,
                at=at.isoformat(),
                stage=stage,
                assisted=assisted,
                correct=result["correct"],
                skipped=skipped,
                hinted=self.hinted,
                attempted_rule="proof" in data,
                implementation=implementation,
                reused_explanation=reused,
                elapsed=int((at - self.opened).total_seconds()),
            )
        )
        if result["correct"] and not assisted:
            if not self.count:
                self.start = at
            self.count += 1
            self.next = (
                max(at + timedelta(days=7), self.start + timedelta(days=(7 if self.count == 1 else 30)))
                if self.count < 3
                else None
            )
        else:
            self.count = 0
            self.start = None
            self.next = at + timedelta(days=1)
        self.feedback = result
        self.active = False

    def view(self, now, private=True):
        mode = self.phase(now)
        result = dict(
            phase=mode,
            independent=self.count,
            stage=(0, 7, 30, 30)[self.count],
            run=self.run["id"],
            project=self.run["key"],
            project_id=self.run["project_id"],
            kind=self.run["delivery"],
            retention=("unknown", "unknown", "reported_7", "reported_30")[self.count],
            verified_gain=False,
            next=self.next.isoformat() if self.next else None,
            records=self.records,
            ticket=self.ticket,
        )
        if private and mode == "open":
            result["card"] = self.card
            if self.hinted:
                result["hint"] = self.key_data["hint"]
        elif private and self.feedback and mode != "paused":
            result["feedback"] = self.feedback
        return result

    def add(self, s, action, data):
        seal = digest([self.seal, s.now.isoformat(), action, data])
        created = s.put("study_event", self.key, action=action, data=data, seal=seal)
        self.apply(s.by_id("study_event", created["id"]))


def action(s, p, cmd, base):
    rid = integer(cmd.get("run"), 1)
    op = cmd["op"]
    action = op.removeprefix("mission_study").removeprefix("_")
    expected = base | {"run"}
    if action and action != "begin":
        expected.add("ticket")
    if action == "answer":
        expected.update({"answer", "assisted"})
        if "proof" in cmd:
            expected.add("proof")
    require(set(cmd) == expected, "只接受本机当前题卡和本人的作答。")
    try:
        study = Study(s, p, rid)
    except ERRORS as error:
        if not action:
            return dict(phase="held", reason=STALE)
        raise ValueError(STALE) from error
    if action == "record":
        ticket = integer(cmd["ticket"], 1)
        require(not study.active and ticket in study.submissions, "作答期间不能查阅旧解答。")
        return study.submissions[ticket]
    if action == "begin":
        if study.phase(s.now) == "open":
            return study.view(s.now)
        require(study.phase(s.now) in ("ready", "due"), "当前无新题可领，请保留首次结果。")
        entry = variants.generate(study.run, study.seen, study.topic)
        _, key = variants.solve(study.run, entry)
        held = study.seen | {digest(entry["data"]), digest(key["expected"])}
        entry["holdout"] = variants.generate(study.run, held, entry["topic"], like=entry)
        study.add(s, action, entry)
    elif action:
        record = dict(ticket=integer(cmd["ticket"], 1))
        if action == "answer":
            record.update(assisted=cmd["assisted"], answer=cmd["answer"])
            if "proof" in cmd:
                record["proof"] = cmd["proof"]
        if action != "hint" or not (
            study.hinted and study.phase(s.now) == "open" and study.ticket == record["ticket"]
        ):
            study.add(s, action, record)
    return study.view(s.now)


def summaries(s, project=None):
    result = []
    refs = s.conn.execute("select distinct ref from entries where kind='study_event'").fetchall()
    for (key,) in refs:
        try:
            rid = integer(int(key), 1)
            run = s.by_id("mission", rid)
            if not run or (project and project["key"] != run["key"]):
                continue
            p = project or s.last("project", run["key"])
            if not p:
                continue
            study = Study(s, p, rid)
            result.append(study.view(s.now, private=False))
        except ERRORS:
            continue
    return result


def on_restore(s):
    rows = s.conn.execute("select distinct ref from entries where kind='study_event'").fetchall()
    for (key,) in rows:
        events = list(s.get("study_event", key))
        last = next(
            (e for e in reversed(events) if e.get("action") in ("answer", "skip", "begin")), None
        )
        if last and last["action"] == "begin" and not s.last("study_freeze", key):
            s.put("study_freeze", key, reason="restore")
