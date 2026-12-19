"""Local evidence from already visible replies. Matches are clues, never authorizations."""

import re
import unicodedata

from .attempts import family


def _word(ch):
    return ch.isalnum() or ch == "_" or unicodedata.category(ch).startswith("M")


_GROUP = re.compile(r"['’٬ \u00a0\u2009\u202f]\d{3}(?!\d)")


def grouped_at(text, index):
    """A possible grouping boundary, never permission to convert the number."""
    return index > 0 and text[index - 1].isdecimal() and bool(_GROUP.match(text, index))


def locate(source, reply, *, positions=False):
    """An entire nontrivial single-line reply is present literally in a task.

    Use exact boundaries, including inside repeated examples. No user regex, no
    grammar or list of template names, no disclosure of surrounding text.
    """
    needle = reply.strip()
    if (
        len(needle) < 3
        or len(needle) > len(source)
        or len(needle.splitlines()) != 1
        or not any(ch.isalnum() for ch in needle)
        or (len(needle) < 8 and len(re.findall(r"\w+", needle)) < 2)
    ):
        return None
    first = None
    count = 0
    matches = []
    for number, text in enumerate(source.splitlines(), 1):
        pos = 0
        while (at := text.find(needle, pos)) != -1:
            end = at + len(needle)
            pos = at + 1
            if (at and _word(needle[0]) and _word(text[at - 1])) or (
                end < len(text) and _word(needle[-1]) and _word(text[end])
            ):
                continue
            if at and needle[0].isdigit() and text[at - 1] in "+-−.‐/":
                continue
            if (needle[0].isdecimal() and grouped_at(text, at - 1)) or (
                needle[-1].isdecimal() and grouped_at(text, end)
            ):
                continue
            if at >= 2 and needle[0].isdigit() and text[at - 1] in ",，٫" and text[at - 2].isdigit():
                continue
            if (
                needle[-1].isdigit()
                and end + 1 < len(text)
                and text[end] in ".,，٫/"
                and text[end + 1].isdigit()
            ):
                continue
            if first is None:
                first = number
            count += 1
            if positions:
                matches.append(dict(line=number, start=at, end=end))
    if first is None:
        return None
    return dict(line=first, count=count, **({"matches": matches} if positions else {}))


def shared(answers, meeting):
    groups = {}
    for a in answers:
        groups.setdefault(a["position"].strip(), []).append(a["role"])
    results = []
    for string, roles in groups.items():
        if len(roles) < 2:
            continue
        question = locate(meeting["question"], string)
        material = locate(meeting["material"], string)
        if question:
            entry = dict(roles=roles, source="question", **question)
            if material:
                entry["material"] = material
            results.append(entry)
        elif material:
            results.append(dict(roles=roles, source="material", **material))
    return results


# SI prefixes whose lowercase spelling is also a prefix. Protect the
# multi-letter lowercase units that otherwise look like capitalized prose.
_PREFIXED_UNIT = re.compile(r"[QRYZPM](?:mol|cd|rad|sr|lm|lx|kat)(?![a-zA-Z])")


def _shape(text):
    # Preserve separators, decimal points, signs and unit case. Allow the usual
    # initial capital of a word and a single trailing sentence stop.
    value = " ".join(unicodedata.normalize("NFC", text).split())
    if len(value) > 1 and value[-1] in ".。" and value[-2].isalpha():
        value = value[:-1]
    if (
        len(value) >= 3
        and value[0].isupper()
        and value[1:3].isalpha()
        and value[1:3].islower()
        and not _PREFIXED_UNIT.match(value)
    ):
        value = value[0].lower() + value[1:]
    return value


def _contrast(left, right):
    a, b = left["evidence"].strip(), right["evidence"].strip()
    x, y = _shape(a), _shape(b)
    offset = next((j for j, pair in enumerate(zip(x, y)) if pair[0] != pair[1]), min(len(x), len(y)))

    def excerpt(s):
        # Locate the difference in the original text, including repeated spaces.
        positions = [m.start() for m in re.finditer(r"\S|\s+", s)]
        i = positions[offset] if offset < len(positions) else len(s)
        # Keep adjacent source lines out of the compact difference preview.
        lines = r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]"
        before = re.split(lines, s[max(0, i - 12) : i])[-1]
        after = re.split(lines, s[i : i + 16], maxsplit=1)[0]
        return (
            ("…" if i > len(before) else "") + before + after + ("…" if len(s) > i + len(after) else "")
        )

    return dict(roles=[left["role"], right["role"]], left=excerpt(a), right=excerpt(b))


def compare(answers):
    """Find counterexamples to a loose match, then subdivide before counting."""
    families = {}
    for a in answers:
        readings = families.setdefault(family(a["evidence"]), {})
        readings.setdefault(_shape(a["evidence"]), []).append(a)
    similar = []
    contrasts = []
    for readings in families.values():
        groups = list(readings.values())
        for group in groups:
            if len(group) > 1:
                similar.append([row["role"] for row in group])
        for other in groups[1:]:
            contrasts.append(_contrast(groups[0][0], other[0]))
    return similar, contrasts


def shared_links(answers):
    """Report only locations of identical standalone page URLs, without fetching."""
    pages = {}
    for answer in answers:
        shape = _shape(answer["evidence"])
        for number, line in enumerate(answer["evidence"].splitlines(), 1):
            page = line.strip()
            if re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]+)?/[^\s?#@<>]+", page):
                pages.setdefault(page, {}).setdefault(answer["role"], (number, shape))
    return [
        [dict(role=role, line=line) for role, (line, _) in seats.items()]
        for seats in pages.values()
        if len({shape for _, shape in seats.values()}) > 1
    ]
