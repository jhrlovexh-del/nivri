"""Query the supplied reference as inert text. No URL following or project imports."""

import hashlib
import math
import re
from collections import Counter
from html.parser import HTMLParser


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "svg", "template"):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.lines.append((self.getpos()[0], data.strip()))


def words(value):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", value).casefold()
    yield from re.findall(r"[a-z0-9]{2,}", text)
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        for i in range(len(run) - 1):
            yield run[i : i + 2]


def passages(text):
    if re.search(r"<(?:!doctype html|html|body|article|main|section)\b", text[:2000], re.I):
        parser = Text()
        parser.feed(text)
        parser.close()
        lines = parser.lines
    else:
        lines = enumerate(text.splitlines(), 1)
    block = ""
    first = 0
    for n, line in lines:
        line = " ".join(line.split())
        for i in range(0, len(line), 240):
            part = line[i : i + 240]
            if len(block) + len(part) > 239 and block:
                yield first, block
                block = ""
            if not block:
                first = n
            block = (block + " " + part).strip()
    if block:
        yield first, block


class Library:
    def __init__(self, text):
        self.rows = []
        self.frequency = Counter()
        for line, excerpt in passages(text):
            counts = Counter(words(excerpt))
            if counts:
                self.rows.append((line, excerpt, counts, sum(counts.values())))
                self.frequency.update(counts.keys())
        self.average = sum(r[3] for r in self.rows) / max(1, len(self.rows))

    def search(self, query, prior=(), limit=3):
        """BM25 with positive inverse document frequency and duplicate suppression."""
        terms = set(words(query))
        seen = {row["sha256"] for row in prior}
        ranked = []
        for line, excerpt, counts, size in self.rows:
            score = 0.0
            for term in sorted(terms.intersection(counts)):
                rarity = math.log((len(self.rows) + 1) / (self.frequency[term] + 0.5))
                saturation = counts[term] / (counts[term] + 1.2 * (0.25 + 0.75 * size / self.average))
                score += rarity * saturation
            if score:
                ranked.append((-score, line, excerpt))
        result = []
        for _, line, excerpt in sorted(ranked):
            mark = hashlib.sha256(excerpt.encode()).hexdigest()
            if mark not in seen:
                result.append(dict(line=line, excerpt=excerpt, sha256=mark))
                seen.add(mark)
            if len(result) >= limit:
                break
        return result
