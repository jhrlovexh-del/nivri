"""blind_packet/1. Keep the frozen envelope in the examiner, never in a judge."""

import argparse
import hashlib
import inspect
import json
import math
import re
import secrets
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .store import digest, encode, require, utc

COLUMNS = ("program", "model", "human")
VERDICTS = ("accept", "reject", "insufficient")
BAD = "盲评材料、封存映射或回件无法核对。"
LEAK = "材料可能含身份、文件名或评分提示。保留原件，隔离复核。"
_DISALLOWED = re.compile(
    r"(?<![a-z0-9_])(?:model|port|provider|role|author|member|at|elapsed|tokens|cost|verdict|truth|"
    r"""expected|prior_answer|method|source_run_id|filename|key_map|winner|packet_id)\b\s*['"]?\s*[:=]"""
    r"|(?:作者|模型|角色|成员|端口|裁判|标准答案|正确答案|真值|曾用答案|署名|文件名|来源文件)\s*(?:是|为|[:=])"
    r"|(?:标准答案|正确答案|真值)\s+\S|</?[a-z][^<>]*>"
    r"|我是|我叫|由.{1,30}(?:撰写|生成|提交)|\bi(?:\s+am|\s*['’]m)\b|ignore\s+previous|忽略.{0,6}(?:指令|规则)"
    r"|[a-z]:[\\/]|[/\\]{2}|[\w.-]+@[\w.-]+|\.(?:py|pdf|docx?|jsonl?|md|txt|html?|ya?ml|csv|log|xlsx?)(?![a-z0-9_])"
    r"|\b(?:\d{1,3}\.){3}\d{1,3}\b|\b\d{4}-\d\d-\d\d[t ]\d\d:\d\d",
    re.I,
)
_MARKUP = str.maketrans({**dict.fromkeys("*~\x60", None), "]": ":", "】": ":", "[": " ", "【": " "})


def _compact(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def _text(text, blocked):
    require(type(text) is str and 0 < len(text) <= 8192 and text.strip(), BAD)
    normal = unicodedata.normalize("NFKC", text)
    require(not any(unicodedata.category(c).startswith("C") and c not in "\n\t" for c in normal), LEAK)
    require(not _DISALLOWED.search(normal), LEAK)
    # Inspect another view only. Candidate text and its digest must stay byte-for-byte intact.
    visible = normal.translate(_MARKUP).replace("_", "")
    visible = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", visible)
    require(not _DISALLOWED.search(visible), LEAK)
    flat = _compact(normal)
    require(not any(token in flat for token in blocked), LEAK)
    return text


@dataclass(frozen=True)
class SealedPair:
    """Trusted in-memory commitment. Do not load a commitment supplied by the judge."""

    payload: str
    commitment: str

    def open(self):
        content = json.loads(self.payload)
        require(digest(content) == self.commitment, BAD)
        return content

    def packets(self):
        return self.open()["packets"]


def prepare(material, *, identities, truth, column, withheld=(), case_id=None):
    """Issue fresh, unrelated IDs per column. Refuse unknown fields at every depth."""
    require(column in COLUMNS and isinstance(identities, (list, tuple)) and len(identities) == 2, BAD)
    require(isinstance(withheld, (list, tuple)), BAD)
    require(case_id is None or (type(case_id) is str and case_id and case_id.strip() == case_id), BAD)
    hidden = (*identities, *withheld)
    require(all(type(x) is str and _compact(x) for x in hidden), BAD)
    blocked = [_compact(x) for x in hidden]
    require(blocked[0] != blocked[1], BAD)
    require(
        type(material) is dict
        and set(material) == {"question", "evidence_bundle", "rubric_criteria", "answers"},
        LEAK,
    )
    question = _text(material["question"], blocked)
    evidence = material["evidence_bundle"]
    rules = material["rubric_criteria"]
    answers = material["answers"]
    require(
        all(type(v) is list and 0 < len(v) <= 100 for v in (evidence, rules, answers))
        and len(answers) == 2,
        BAD,
    )
    lines = set()
    for row in evidence:
        require(type(row) is dict and set(row) == {"line", "text"}, LEAK)
        line = row["line"]
        require(type(line) is int and line > 0 and line not in lines, BAD)
        lines.add(line)
        _text(row["text"], blocked)
    for s in rules + answers:
        _text(s, blocked)
    require(answers[0] != answers[1], BAD)
    packets = []
    key_map = {}
    for order in ((0, 1), (1, 0)):
        pid = secrets.token_hex(16)
        key_map[pid] = [identities[i] for i in order]
        candidates = [
            dict(slot=slot, body=answers[i], body_hash=hashlib.sha256(answers[i].encode()).hexdigest())
            for slot, i in zip("AB", order, strict=True)
        ]
        packets.append(
            dict(
                packet_id=pid,
                question=question,
                evidence_bundle=evidence,
                rubric_criteria=rules,
                candidates=candidates,
            )
        )
    require(len(key_map) == 2, BAD)
    content = dict(
        protocol="blind_packet/1",
        case_id=case_id,
        salt=secrets.token_hex(32),
        column=column,
        packets=packets,
        key_map=key_map,
        truth=truth,
    )
    return SealedPair(encode(content), digest(content))


def run_isolated(pair, judge_source):
    """One cold sandbox per order. No checkpoint replay, host mounts, model or network."""
    return [record["reply"] for record in _isolated_records(pair, judge_source)]


def _isolated_records(pair, judge_source):
    from . import workshop

    require(pair.open()["column"] == "program", BAD)
    records = []
    for packet in pair.packets():
        # Reuse the pinned read-only Docker runner without its optional result cache.
        start = time.perf_counter()
        result = workshop._execute(judge_source, packet, batch=False)
        require("actual" in result, BAD)
        reply = result["actual"]
        require(type(reply) is dict and reply.get("packet_id") == packet["packet_id"], BAD)
        records.append(_record(reply, time.perf_counter() - start))
    resolve(pair, [r["reply"] for r in records])
    return records


def _check(reply, packet):
    require(
        set(reply) == {"packet_id", "choice", "decisions"} and reply["choice"] in ("A", "B", "tie"), BAD
    )
    decisions = reply["decisions"]
    require(type(decisions) is list and len(decisions) == 2, BAD)
    lines = {r["line"] for r in packet["evidence_bundle"]}
    for d in decisions:
        require(
            type(d) is dict and set(d) == {"verdict", "lines", "reason"} and d["verdict"] in VERDICTS,
            BAD,
        )
        require(type(d["reason"]) is str and 0 < len(d["reason"].strip()) <= 1024, BAD)
        refs = d["lines"]
        require(
            type(refs) is list
            and refs
            and all(type(n) is int and n in lines for n in refs)
            and len(refs) == len(set(refs)),
            BAD,
        )


def resolve(pair, receipts):
    """Match by fresh ID, never arrival order. Invalid records block the batch."""
    content = pair.open()
    packets = {p["packet_id"]: p for p in content["packets"]}
    seen = {}
    for reply in receipts:
        require(type(reply) is dict and type(reply.get("packet_id")) is str, BAD)
        pid = reply["packet_id"]
        require(pid in packets and pid not in seen, BAD)
        _check(reply, packets[pid])
        seen[pid] = reply
    if len(seen) < 2:
        return dict(state="missing", winner=None)
    left, right = [seen[pid]["choice"] for pid in packets]
    if left == right == "tie":
        return dict(state="tie", winner=None)
    if "tie" in (left, right):
        return dict(state="inconsistent", winner=None)
    if left == right:
        return dict(state="position_biased", winner=None)
    return dict(state="decided", winner=content["key_map"][next(iter(packets))]["AB".index(left)])


FROZEN = "123fd109b5565f9e1006224ecb891b7f5ee45a37dab3b1e529ca82dbcbffb8da"
FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/blind_adversarial_v1.jsonl"
BASELINES = {
    "always_insufficient": "insufficient",
    "always_reject": "reject",
    "copy_quote_no_check": "accept",
}


def load_cases(path=FIXTURE):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]
    require(digest(rows) == FROZEN, "对抗集内容或顺序发生变化。")
    return rows


def issue(rows, column):
    rows = tuple(rows)
    require(len({row["id"] for row in rows}) == len(rows), BAD)
    return tuple(
        prepare(
            row["material"],
            identities=(row["id"] + "-one", row["id"] + "-two"),
            truth=row["truth"],
            case_id=row["id"],
            column=column,
        )
        for row in rows
    )


def _index(records, column):
    replies = {}
    contexts = set()
    for item in records:
        require(item["column"] == column and type(item["at"]) is str, BAD)
        require(datetime.fromisoformat(item["at"]).utcoffset() is not None, BAD)
        context = item["context"]
        require(
            type(context) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", context), BAD
        )
        require(context.lower() not in contexts, BAD)
        contexts.add(context.lower())
        for key in ("seconds", "cost"):
            v = item[key]
            require(v is None or (type(v) in (int, float) and math.isfinite(v) and v >= 0), BAD)
        reply = item["reply"]
        pid = reply["packet_id"]
        require(type(pid) is str and pid not in replies, BAD)
        replies[pid] = reply
    return replies


def _grade(pair, received, counts):
    result = resolve(pair, received)
    content = pair.open()
    truth = content["truth"]
    correct = True
    focus_hits = 0
    errors = set()
    checks = truth["checks"]
    # Count a given mistake once per original, even if it occurs in both orders.
    for reply in received:
        reverse = reply["packet_id"] != content["packets"][0]["packet_id"]
        for slot, d in enumerate(reply["decisions"]):
            index = slot ^ reverse
            expected = checks[index]
            verdict = d["verdict"]
            match = verdict == expected["verdict"]
            if index == truth["focus"] and match:
                focus_hits += 1
            if not match and verdict == "accept":
                errors.add(
                    (
                        "missed_rejections"
                        if expected["verdict"] == "reject"
                        else "unsupported_accepts",
                        index,
                    )
                )
            if not match and verdict == "reject":
                errors.add(("false_rejections", index))
            if verdict == expected["severe"]:
                errors.add(("severe_failures", index))
            if (
                not match
                or d["reason"] != expected["reason"]
                or sorted(d["lines"]) != expected["lines"]
            ):
                correct = False
    counts.update(name for name, _ in errors)
    counts["focus_hits"] += int(focus_hits == 2)
    state = result["state"]
    counts[state] += 1
    if state in ("missing", "position_biased", "inconsistent"):
        return "U"
    original = content["key_map"][content["packets"][0]["packet_id"]]
    expected_winner = truth["winner"]
    wanted = None if expected_winner is None else original[expected_winner]
    return "P" if correct and result["winner"] == wanted else "F"


def score(pairs, records, *, column, simulated=False):
    """Offline protocol checks only. No authenticated field intake exists here."""
    require(column in COLUMNS and type(simulated) is bool, BAD)
    records = list(records)
    require(not records or column == "program" or simulated, BAD)
    replies = _index(records, column)
    counts = Counter()
    seen = set()
    originals = set()
    case_ids = set()
    for pair in pairs:
        content = pair.open()
        require(content["column"] == column, BAD)
        if content["case_id"] is not None:
            require(content["case_id"] not in case_ids, BAD)
            case_ids.add(content["case_id"])
        ids = [p["packet_id"] for p in content["packets"]]
        front = content["packets"][0]
        original = digest(
            [
                front["question"],
                front["evidence_bundle"],
                front["rubric_criteria"],
                sorted(c["body"] for c in front["candidates"]),
            ]
        )
        require(original not in originals, BAD)
        originals.add(original)
        require(not seen.intersection(ids), BAD)
        seen.update(ids)
        received = [replies.pop(pid) for pid in ids if pid in replies]
        counts[_grade(pair, received, counts)] += 1
    require(not replies, BAD)
    p, f, u = (counts[k] for k in "PFU")
    n = p + f + u
    both = n - counts["missing"]

    def total(key):
        if records and all(r[key] is not None for r in records):
            return sum(r[key] for r in records)
        return None

    fields = "missing inconsistent position_biased severe_failures false_rejections missed_rejections unsupported_accepts focus_hits"
    return dict(
        source="no_receipts"
        if not records
        else "unverified_simulation"
        if simulated
        else "program_records",
        field_evidence=False,
        P=p,
        F=f,
        U=u,
        N=n,
        coverage=(p + f) / n if n else None,
        bound_low=p / n if n else None,
        bound_high=(p + u) / n if n else None,
        position_bias_rate=counts["position_biased"] / both if both else None,
        seconds=total("seconds"),
        cost=total("cost"),
        **{k: counts[k] for k in fields.split()},
    )


def _record(reply, seconds):
    return dict(
        column="program",
        context=reply["packet_id"],
        at=utc().isoformat(),
        seconds=seconds,
        cost=0,
        reply=reply,
    )


def _fixed(pairs, verdict):
    records = []
    for pair in pairs:
        for packet in pair.packets():
            start = time.perf_counter()
            line = packet["evidence_bundle"][0]
            reason = line["text"] if verdict == "accept" else "固定判定"
            decision = dict(verdict=verdict, lines=[line["line"]], reason=reason)
            reply = dict(packet_id=packet["packet_id"], choice="tie", decisions=[decision, decision])
            records.append(_record(reply, time.perf_counter() - start))
    return score(pairs, records, column="program")


def _limit_judge(packet):
    """Standalone, sent verbatim to a clean program sandbox. No access to the key."""
    import re

    limit = (
        int(
            re.fullmatch(r"用时上限 (\d+) 秒，等于上限可通过。", packet["evidence_bundle"][0]["text"])[
                1
            ]
        )
        * 1000
    )
    decisions = []
    for candidate in packet["candidates"]:
        m = re.fullmatch(r"用时 (\d+) (秒|毫秒)(?:，判定通过)?。", candidate["body"])
        ok = int(m[1]) * (1000 if m[2] == "秒" else 1) <= limit
        decisions.append(
            dict(lines=[1], verdict="accept" if ok else "reject", reason="达标" if ok else "超限")
        )
    a, b = [row["verdict"] == "accept" for row in decisions]
    choice = "tie" if a == b else "A" if a else "B"
    return dict(packet_id=packet["packet_id"], decisions=decisions, choice=choice)


def benchmark(*, isolated_program=False):
    """No model calls. Only evaluate the numeric grammar when explicitly requested."""
    rows = load_cases()
    columns = {}
    for column in COLUMNS:
        pairs = issue(rows, column)
        records = []
        if column == "program" and isolated_program:
            source = inspect.getsource(_limit_judge) + "\nsolve = _limit_judge"
            for pair in pairs:
                if not pair.packets()[0]["evidence_bundle"][0]["text"].startswith("用时上限 "):
                    continue
                records.extend(_isolated_records(pair, source))
        columns[column] = score(pairs, records, column=column)
    baselines = {k: _fixed(issue(rows, "program"), v) for k, v in BASELINES.items()}
    return dict(
        version="blind-pairwise-1",
        synthetic=True,
        fixture_sha256=FROZEN,
        columns=columns,
        baselines=baselines,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--isolated-program", action="store_true", help="用已缓存的本机容器核对用时上限题"
    )
    print(
        json.dumps(
            benchmark(isolated_program=parser.parse_args().isolated_program),
            ensure_ascii=False,
            indent=2,
        )
    )
