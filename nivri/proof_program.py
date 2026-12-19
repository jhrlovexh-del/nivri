"""Learn bounded, symmetric character comparisons from observed disagreements.

The generated instruction set contains two characters and optional neighboring
Unicode categories. No regular expressions, imports or callable names in a rule.
The isolated evaluator below receives unlabelled pairs only.
"""

import json
import sys
import unicodedata


def _edge(a, b, i):
    if i < 0 or i >= len(a):
        return "boundary"
    x, y = (unicodedata.category(v[i])[0] for v in (a, b))
    return x if x == y else "mixed"


def _diff(a, b):
    if len(a) != len(b):
        return None
    return [
        ("".join(sorted((x, y))), _edge(a, b, i - 1), _edge(a, b, i + 1))
        for i, (x, y) in enumerate(zip(a, b, strict=True))
        if x != y
    ]


def _covers(rule, diff):
    return rule["chars"] == diff[0] and all(
        rule[k] is None or rule[k] == diff[i] for i, k in enumerate(("before", "after"), 1)
    )


def _accept(rules, edits):
    return edits is not None and all(any(_covers(rule, edit) for rule in rules) for edit in edits)


def predict(rules, a, b):
    return _accept(rules, _diff(a, b))


def induce(rows):
    """Generalize the observed edits only as far as the controls permit."""
    positive = set()
    controls = []
    for a, b, same in rows:
        edits = _diff(a, b)
        if same:
            if edits is None:
                raise ValueError("当前工具不能推断插入或删除")
            positive.update(edits)
        else:
            controls.append(edits)
    if not positive or not controls or len(positive) > 24:
        raise ValueError("需要漏判、反例及不超过 24 处独立差异")
    rules = [dict(chars=chars, before=x, after=y) for chars, x, y in sorted(positive)]

    def harms():
        return any(_accept(rules, edits) for edits in controls)

    if harms():
        raise ValueError("现有字符和邻位证据不能区分正反例，请保留旧判断")
    for rule in rules:
        for side in ("before", "after"):
            saved = rule[side]
            rule[side] = None
            if harms():
                rule[side] = saved
    minimal = []
    for rule in rules:
        if rule not in minimal and not any(
            other != rule and _covers(other, (rule["chars"], rule["before"], rule["after"]))
            for other in rules
        ):
            minimal.append(rule)
    return minimal


if __name__ == "__main__":
    rules, cases = json.loads(sys.stdin.buffer.read(200000))
    results = [predict(rules, a, b) for a, b in cases]
    if sys.argv[1:] == ["--rollback"]:
        # Test removal in the same runtime. Neither pass receives the answer key.
        rules.clear()
        results = [results, [predict(rules, a, b) for a, b in cases]]
    print(json.dumps(results))
