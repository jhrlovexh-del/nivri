"""Offline proposals for local evidence labels. Never run a provider or install a rule."""

import re
import unicodedata
from time import perf_counter_ns

from .evidence import locator
from .store import digest, integer, require

_DOI = re.compile(
    r"(?:doi:|https?://(?:dx\.)?doi\.org/)?(10\.[0-9]{4,9}/[A-Za-z0-9._;()/-]+)",
    flags=re.ASCII | re.IGNORECASE,
)


def doi_label(value):
    """Only remove the wrapper. Keep suffix case, punctuation and digits."""
    match = _DOI.fullmatch(value)
    return match[1] if match else value


# Number of additional transformations per comparison key. This is a work
# budget, not a claim about runtime. The candidate inventory is fixed.
METHODS = {
    "exact": (0, str),
    "case": (1, str.casefold),
    "width": (1, locator),
    "doi": (1, doi_label),
    "nfkc": (1, lambda s: unicodedata.normalize("NFKC", s)),
    "fold": (2, lambda s: locator(s).casefold()),
}


def example():
    def pair(domain, a, b, same):
        return dict(domain=domain, left=a, right=b, same=same)

    return [
        pair("channel", "receipt-34", "receipt-３４", True),
        pair("channel", "receipt-X", "receipt-x", False),
        pair("channel", "receipt-2", "receipt-²", False),
        pair("channel", "receipt-78", "receipt-78", True),
    ], [
        pair("growth", "appendix:Ｃ", "appendix:C", True),
        pair("cost", "timer／08", "timer/08", True),
        pair("cost", "timer-4", "timer-④", False),
        pair("growth", "note-IV", "note-Ⅳ", False),
        pair("growth", "log_5", "log-5", False),
        pair("cost", "run-B", "run-b", False),
        pair("cost", "same", "same", True),
    ]


def _keys(rows, prior_dois=None):
    require(type(rows) is list and 1 <= len(rows) <= 500, "需要一至五百个对照")
    seen = set()
    dois = set() if prior_dois is None else prior_dois
    for row in rows:
        require(
            type(row) is dict
            and set(row) == {"left", "right", "domain", "same"}
            and type(row["same"]) is bool,
            "请逐项给出范围、标识和判定",
        )
        for field in ("left", "right", "domain"):
            value = row[field]
            require(
                type(value) is str
                and 0 < len(value) <= 180
                and value.isprintable()
                and value.strip() == value,
                "仅接受可打印且已去除首尾空白的标识",
            )
        key = tuple(sorted([row["left"], row["right"]]))
        require(key not in seen, "重复对照不能计入")
        # Leakage check only. Case variants cannot act as fresh material,
        # even if the proposed method failed to recognise them as aliases.
        names = {match[1].lower() for part in key if (match := _DOI.fullmatch(part))}
        require(not names.intersection(dois), "同一 DOI 不能换写法后再次计入对照")
        dois.update(names)
        seen.add(key)
    return seen


def _errors(rows, name):
    transform = METHODS[name][1]
    return {
        digest(row)
        for row in rows
        if (transform(row["left"]) == transform(row["right"])) != row["same"]
    }


def freeze(training, *, max_passes=1):
    """Only training mistakes may influence the choice."""
    _keys(training)
    integer(max_passes, 0, 2)
    baseline = _errors(training, "exact")
    choices = []
    for name, (passes, _) in METHODS.items():
        if passes <= max_passes:
            errors = _errors(training, name)
            if errors <= baseline:
                choices.append((len(errors), passes, name))
    remaining, passes, method = min(choices)
    return dict(
        schema=1,
        training=digest(training),
        max_passes=max_passes,
        method=method,
        passes=passes,
        misses=len(baseline),
        remaining=remaining,
    )


def evaluate(training, unseen, plan):
    require(
        type(plan) is dict
        and "max_passes" in plan
        and digest(plan) == digest(freeze(training, max_passes=plan["max_passes"])),
        "候选或训练材料已变",
    )
    dois = set()
    training_keys = _keys(training, dois)
    require(not training_keys.intersection(_keys(unseen, dois)), "保留材料与提炼材料重复")
    domains = {row["domain"] for row in unseen}
    require(not domains.intersection(row["domain"] for row in training), "请使用不同的保留领域")
    require({row["same"] for row in unseen} == {False, True}, "缺少反例或正常对照")
    t = perf_counter_ns()
    before = _errors(unseen, "exact")
    middle = perf_counter_ns()
    after = _errors(unseen, plan["method"])
    end = perf_counter_ns()
    rollback = before == _errors(unseen, "exact")
    good = rollback and plan["remaining"] == 0 and after < before and not after
    return dict(
        plan=digest(plan),
        holdout=digest(unseen),
        domains=sorted(domains),
        examples=len(unseen),
        baseline_errors=len(before),
        candidate_errors=len(after),
        remaining=sorted(after),
        regressions=sorted(after - before),
        elapsed_ns=[middle - t, end - middle],
        rollback=rollback,
        decision="review" if good else "stop",
        adopted=False,
    )
