"""Discover incomplete fields in explicitly shared public tables. Never edit the originals."""

import csv
import io
import json
import math
import re
from collections import Counter
from pathlib import Path

from . import workshop as w


def read_table(raw):
    if len(raw) > 2000000 or b"\0" in raw:
        raise ValueError("unsupported table")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    if not (
        2 <= len(header) <= 256
        and len(set(header)) == len(header)
        and all(k.strip() and len(k) <= 80 and k.isprintable() for k in header)
    ):
        raise ValueError("ambiguous header")
    result = []
    for i, row in enumerate(rows):
        if i >= 25000 or len(row) != len(header):
            raise ValueError("irregular or large table")
        result.append(row)
    return header, result


def split(rows):
    """Commit by row content before seeing any model choice; keep duplicates together."""
    private = []
    public = []
    for i, row in enumerate(rows):
        (private if int(w.digest(row)[:8], 16) % 3 == 0 else public).append(i)
    return public, private


def associations(header, rows, public, j):
    """Screen for repeatable signal against a rotated control, without fitting a rule."""

    def tokens(value):
        s = value.casefold()
        return set(zip(s, s[1:])) if len(s) > 1 else {s}

    def similarity(a, b):
        return 2 * len(a & b) / (len(a) + len(b))

    def valid(i, k):
        return len(rows[i][k]) <= 180 and bool(rows[i][k].strip())

    complete = [i for i in public if valid(i, j)]
    gaps = [i for i in public if not rows[i][j].strip()]
    candidates = []
    for k, name in enumerate(header):
        if k == j or not any(valid(i, k) for i in gaps):
            continue
        labels = {}
        sample = []
        for i in complete:
            if not valid(i, k):
                continue
            x, y = rows[i][k], rows[i][j]
            if x in labels and labels[x] != y:
                break
            if x not in labels and len(sample) < 64:
                sample.append((tokens(x), tokens(y)))
            labels[x] = y
        else:
            if len(labels) < 12 or not any(valid(i, k) and rows[i][k] not in labels for i in gaps):
                continue
            effects = []
            for part in (sample[::2], sample[1::2]):
                effects.append(
                    sum(
                        similarity(x, y) - similarity(x, part[n - 1][1])
                        for n, (x, y) in enumerate(part)
                    )
                    / len(part)
                )
            if min(effects) > 0:
                candidates.append(dict(field=name, min_lift=round(min(effects), 3), pairs=len(sample)))
    return sorted(candidates, key=lambda r: -r["min_lift"])[:2]


def shortlist(header, rows):
    public, _ = split(rows)
    options = []
    usable = {i for i in public if any(s.strip() and len(s) <= 180 for s in rows[i])}
    for j, name in enumerate(header):
        observed = Counter(rows[i][j] for i in public if rows[i][j].strip())
        gaps = len(public) - sum(observed.values())
        if not gaps or len(observed) < 3 or sum(observed.values()) < 12:
            continue
        coverable = sum(not rows[i][j].strip() for i in usable)
        if not coverable:
            continue
        score = (
            coverable
            * (1 - max(observed.values()) / sum(observed.values()))
            * min(len(observed), 24)
            / 24
        )
        options.append(
            dict(
                field=name,
                gaps=gaps,
                available=coverable,
                distinct=len(observed),
                priority=round(score, 4),
            )
        )
    # Bound the scan even for wide tables. Only consult the visible partition.
    ranked = sorted(options, key=lambda item: (-item["priority"], item["field"]))[:12]
    if ranked:
        public.sort(key=lambda i: w.digest(rows[i]))
    for option in ranked:
        clues = associations(header, rows, public[:512], header.index(option["field"]))
        option["signals"] = clues
        if clues:
            option["priority"] *= 1 + clues[0]["min_lift"]
    return sorted(ranked, key=lambda item: -item["priority"])[:6]


def terms(text):
    for word in re.findall(r"[\u3400-\u9fff]+|[^\W_]+", text.casefold()):
        if len(word) < 2:
            continue
        if "\u3400" <= word[0] <= "\u9fff":
            yield from (word[i : i + 2] for i in range(len(word) - 1))
        else:
            yield word


def references(path):
    if not path:
        return ""
    if path.is_symlink() or path.is_junction():
        raise ValueError("expected a reviewed reference")
    directory = path.is_dir()
    paths = (
        sorted(
            p
            for p in path.iterdir()
            if not p.name.startswith(".") and p.suffix.lower() in (".md", ".txt")
        )
        if directory
        else [path]
    )
    if not 1 <= len(paths) <= 16:
        raise ValueError("expected 1 to 16 reviewed references")
    remaining = 96000
    documents = {}
    for p in paths:
        if (
            p.is_symlink()
            or p.is_junction()
            or not p.is_file()
            or p.stat().st_nlink != 1
            or p.suffix.lower() not in (".md", ".txt")
        ):
            raise ValueError("expected a reviewed text reference")
        with p.open("rb") as stream:
            raw = stream.read(remaining + 1)
        remaining -= len(raw)
        if remaining < 0 or b"\0" in raw:
            raise ValueError("invalid or oversized reference")
        documents[p.name] = raw.decode("utf-8-sig")
    return "\0" + w.pack(documents) if directory else documents[path.name]


def documents(text):
    return json.loads(text[1:]) if text.startswith("\0") else {"": text}


def search(text, query):
    """Rank bounded prose passages by rare query terms, keeping original line numbers."""
    words = set(terms(query))
    if not words:
        return []
    passages = []
    counts = Counter()
    lines = (
        (source, number, line)
        for source, doc in documents(text).items()
        for number, line in enumerate(doc.splitlines(), 1)
    )
    for source, number, line in lines:
        for start in range(0, len(line), 280):
            s = line[start : start + 300].strip()
            if len(s) < 6 or "|" in s or "\t" in s or s.count(",") > 4:
                continue
            freq = Counter(terms(s))
            if freq:
                counts.update(freq.keys() & words)
                passages.append((source, number, s, freq))
    n = len(passages)
    if not n:
        return []
    avg = sum(freq.total() for _, _, _, freq in passages) / n
    ranked = []
    for source, number, s, freq in passages:
        norm = 1.2 * (0.25 + 0.75 * freq.total() / avg)
        score = sum(
            math.log((n + 1) / (counts[t] + 0.5)) * freq[t] / (norm + freq[t])
            for t in sorted(freq.keys() & words)
        )
        if score:
            ranked.append((-score, source, number, s))
    results = []
    for _, source, number, s in sorted(ranked):
        if any(hit["excerpt"] == s for hit in results):
            continue
        hit = dict(line=number, excerpt=s)
        if source:
            hit["source"] = source
        results.append(hit)
        if len(results) == 3:
            break
    return results


def examine(header, rows, target, features):
    if not isinstance(features, list) or not all(isinstance(f, str) and f in header for f in features):
        raise ValueError("unknown inputs")
    if (
        target not in header
        or target in features
        or not 1 <= len(features) <= 3
        or len(set(features)) != len(features)
    ):
        raise ValueError("invalid projection")
    indices = [header.index(f) for f in features]
    j = header.index(target)
    shown, hidden = split(rows)

    def project(index):
        fields = [rows[index][n] for n in indices]
        if any(not s.strip() or len(s) > 180 for s in fields):
            return None
        return fields[0] if len(fields) == 1 else fields

    def examples(indices):
        pairs = {}
        for idx in indices:
            x = project(idx)
            y = rows[idx][j]
            if x is None or not y.strip() or len(y) > 180:
                continue
            code = w.pack(x)
            if code in pairs and pairs[code][1] != y:
                raise ValueError("conflicting observations")
            pairs[code] = [x, y]
        return pairs

    known = examples(shown)
    excluded = {w.pack(project(i)) for i in shown}
    labeled = {w.pack(project(i)) for i, row in enumerate(rows) if row[j].strip()}
    pending = []
    for i, row in enumerate(rows):
        if not row[j].strip():
            x = project(i)
            if x is not None and w.pack(x) not in labeled:
                pending.append([i, x])

    def blind():
        unseen = examples(hidden)
        if any(k in known and known[k] != pair for k, pair in unseen.items()):
            raise ValueError("independent contradiction")
        return [pair for k, pair in unseen.items() if k not in excluded]

    ordered = sorted(known.values(), key=lambda p: w.digest(p[0]))
    return ordered, pending, blind


def focus(header, options):
    """Prioritize the target and competing inputs before filling the context budget."""
    fields = []
    for option in options:
        fields.append(option["field"])
        fields.extend(r["field"] for r in option["signals"])
    return list(dict.fromkeys(fields + header))[:24]


def preview(header, rows, options):
    public, _ = split(rows)
    first = header.index(options[0]["field"])
    ordered = sorted(public, key=lambda i: w.digest(rows[i]))
    present = [i for i in ordered if rows[i][first].strip()]
    empty = [i for i in ordered if not rows[i][first].strip()]
    chosen = empty[:1] + present[:4]
    fields = focus(header, options)
    sample = []
    for i in chosen:
        item = {}
        for field in fields:
            value = rows[i][header.index(field)]
            if len(value) <= 180 and len(w.pack({**item, field: value})) <= 1050:
                item[field] = value
        if len(w.pack(sample + [item])) <= 5600:
            sample.append(item)
    return sample


def assess_choice(header, rows, plan, *, migration=False):
    """Reject untestable causal claims before allocating a development attempt."""
    try:
        known, gaps, _ = examine(header, rows, plan["target"], plan["inputs"])
    except ValueError as exc:
        return None, dict(reason=str(exc))
    info = dict(
        complete_inputs=len(known),
        applicable_gaps=len(gaps),
        distinct_outputs=len({y for _, y in known}),
    )
    if (not gaps and not migration) or len(known) < 12 or info["distinct_outputs"] < 3:
        return None, dict(info, reason="no actionable gap or insufficient distinct evidence")
    return known, info


def read_regular(path):
    if path.is_symlink() or path.is_junction() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("not a single regular file")
    with path.open("rb") as stream:
        return stream.read(2000001)


def tables(root, rejected=None):
    """Read only regular, explicitly shared, top-level CSV files."""
    root = Path(root)
    if root.is_symlink() or root.is_junction() or not root.is_dir():
        raise ValueError("need a shared directory")
    paths = sorted(
        p for p in root.iterdir() if p.suffix.lower() == ".csv" and not p.name.startswith(".")
    )
    if len(paths) > 32:
        raise ValueError("too many tables")
    for path in paths:
        try:
            raw = read_regular(path)
            header, rows = read_table(raw)
        except (csv.Error, ValueError) as exc:
            if rejected is not None:
                reason = str(exc) if type(exc) is ValueError else "malformed CSV or encoding"
                rejected.append(dict(source=path.name, reason=reason))
            continue
        yield path, raw, header, rows


def sources(root, rejected=None):
    for path, raw, header, rows in tables(root, rejected):
        options = shortlist(header, rows)
        if options:
            yield path, raw, options


def training(raw):
    header, rows = read_table(raw)
    indices, _ = split(rows)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header)
    writer.writerows(rows[i] for i in indices)
    return stream.getvalue().encode("utf8")
