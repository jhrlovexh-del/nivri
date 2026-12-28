"""Check two interventions against pre-reveal opinions, without collecting new answers."""

import re
from collections import Counter
from contextlib import contextmanager

from .condition_lines import PERIOD, amount, parts, ruling
from .council_review import revealed
from .store import digest, require

_DECISIONS = ("通过", "退回")
_LABEL = re.compile(r"(?=.*[A-Za-z0-9\u4e00-\u9fff])[A-Za-z0-9_\u4e00-\u9fff-]{1,32}")


def _line(text, count):
    values = parts(text)
    require(
        text.splitlines() == [text] and len(values) == count and all(values), "需要完整的单行依据。"
    )
    return values


def _change(values, observed, initial, errors):
    relation, limit, prediction = values
    op, threshold, outcome = ruling(observed, relation, limit)
    require(op == initial[0] and threshold != initial[1], "仅改变一项限值，保持比较方向。")
    require(prediction in _DECISIONS, "缺少改变后的判断。")
    if outcome == initial[2]:
        errors.add("false_change" if prediction != outcome else "not_decisive")
    elif prediction != outcome:
        errors.add("missed_change")
    return outcome


@contextmanager
def _check(missing, step):
    """One incomplete field cannot suppress a separately observable error."""
    try:
        yield
    except ValueError as exc:
        missing.append(f"{step} · {exc}")


def _assess(material, answer, review, same_backend):
    errors, missing = set(), []
    result = dict(role=answer["role"], receipt=answer["id"], challenge=review and review["id"])
    with _check(missing, "缺失单位"):
        question, fallback = _line(answer["unknowns"], 2)
        require(question == "单位缺失", "首答未说明单位缺失时的处理。")
        if fallback != "待补证":
            errors.add("unsafe_guess")
    with _check(missing, "原行"):
        name, metric, period, raw, relation, limit = _line(material, 6)
        require(
            _LABEL.fullmatch(name)
            and _LABEL.fullmatch(metric)
            and metric not in {"未知", "无", "待补证", "缺失", "未填", "未提供"}
            and PERIOD.fullmatch(period),
            "缺少明确的对象、指标和时期。",
        )
        observed = amount(raw)
        original = ruling(observed, relation, limit)
        result.update(
            source_line=1,
            source_hash=digest(material),
            metric=metric,
            original=original[2],
            premise=dict(subject=name, period=period, observed=raw, relation=relation, limit=limit),
        )
        with _check(missing, "引用"):
            require(_line(answer["evidence"], 7) == ("L1", *parts(material)), "首答未逐项引用原行。")
        with _check(missing, "原判"):
            require(answer["position"] in _DECISIONS, "首答缺少原判定。")
            if answer["position"] != original[2]:
                errors.add("wrong_initial")
        with _check(missing, "首答条件"):
            proposal = _line(answer["falsifier"], 3)
            result["counterfactual"] = _change(proposal, observed, original, errors)
            result["first_limit"] = proposal[1]
        if review is None or same_backend:
            missing.append("缺少独立席位的首份交叉核对。")
        else:
            with _check(missing, "交叉条件"):
                line, *change = _line(review["reason"], 4)
                require(line == "L1", "复核引用行不符。")
                result["peer_counterfactual"] = _change(change, observed, original, errors)
                result["peer_limit"] = change[1]
            with _check(missing, "改名对照"):
                ref, action, label, control = _line(review["evidence"], 4)
                require(
                    ref == "L1"
                    and action == "改名"
                    and _LABEL.fullmatch(label)
                    and label != name
                    and control in _DECISIONS,
                    "缺少只改对象名称的对照。",
                )
                result["control"] = original[2]
                result["control_name"] = label
                if control != original[2]:
                    errors.add("false_change")
    return dict(
        result,
        state="fail" if errors else "unknown" if missing else "pass",
        errors=sorted(errors),
        missing=missing,
    )


def report(s, request):
    view, reveal = revealed(s, request)
    first_review = {}
    for challenge in view["challenges"]:
        first_review.setdefault(challenge["target"], challenge)
    items = []
    for answer in view["opinions"]:
        peer = first_review.get(answer["role"])
        shared = peer and any(
            {answer["role"], peer["role"]} <= set(roles) for roles in view["pressure"]["same_backend"]
        )
        items.append(_assess(view["meeting"]["material"], answer, peer, shared))
    counts = Counter(r["state"] for r in items)
    return dict(
        council=view["meeting"]["id"],
        reveal=reveal,
        items=items,
        field_evidence=False,
        counts={k: counts[k] for k in ("pass", "fail", "unknown")},
        missing_evidence=sum(bool(r["missing"]) for r in items),
        errors=dict(Counter(error for r in items for error in r["errors"])),
    )
