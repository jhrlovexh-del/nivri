"""Source for a networkless search worker. Only compile input; never import or run it."""

import io
import string
import tokenize
import warnings


def observation(text):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            code = compile(text, "input.py", "exec", dont_inherit=True)
        except (ValueError, OverflowError, SyntaxError, RecursionError):
            return None
    return (code.co_code, repr(code.co_consts), code.co_names), [
        (n.lineno, n.category.__name__) for n in notes
    ]


def sites(text):
    observation_row = observation(text)
    if observation_row is None or not observation_row[1]:
        return
    lines = {number for number, _ in observation_row[1]}
    for part in tokenize.generate_tokens(io.StringIO(text).readline):
        if not any(part.start[0] <= n <= part.end[0] for n in lines):
            continue
        if len(part.string) > 8192 or not part.string.strip():
            continue
        state = observation(part.string)
        if state and state[1]:
            yield part, state


def proposals(word):
    # Single-symbol edits and repeated-symbol edits. No diagnostics, fix text or
    # language-specific prefixes are supplied to this search.
    alphabet = string.ascii_letters + string.digits + string.punctuation
    for position in range(min(3, len(word))):
        yield (position, 1, "")
        for c in alphabet:
            yield (position, 0, c)
            yield (position, 1, c)
    for position in range(3, min(len(word), 192)):
        yield (position, 1, "")
        if word[position] in alphabet:
            yield (position, 0, word[position])
    for c in sorted(set(word).intersection(alphabet)):
        yield (-1, 0, c)


def transform(word, op):
    pos, drop, add = op
    if pos == -1:
        return word.replace(add, add + add)
    return word[:pos] + add + word[pos + drop :]


def solve(files):
    samples = []
    seen = set()
    for text in files:
        for part, state in sites(text):
            if part.string in seen:
                continue
            samples.append((part.type, part.string, state))
            seen.add(part.string)
            if len(samples) == 24:
                break
        if len(samples) == 24:
            break
    remaining = set(range(len(samples)))
    checks = 0
    rules = []
    while remaining and len(rules) < 6 and checks < 10000:
        options = {}
        for i in sorted(remaining):
            kind, word, (sem, notes) = samples[i]
            for op in proposals(word):
                if checks >= 10000:
                    break
                checks += 1
                edited = transform(word, op)
                if observation(edited) == (sem, []):
                    options.setdefault((kind, notes[0][1], op), set()).add(i)
                    break
        if not options:
            break
        # Re-evaluate alternatives on other failures, retaining the broadest operation first.
        for (kind, category, op), matches in options.items():
            for j in remaining - matches:
                k, value, (semantic, notes) = samples[j]
                if k == kind and notes[0][1] == category and checks < 10000:
                    checks += 1
                    if observation(transform(value, op)) == (semantic, []):
                        matches.add(j)
        best = max(options, key=lambda key: len(options[key]))
        remaining -= options[best]
        rules.append([*best, len(options[best])])
    return dict(examples=len(samples), attempts=checks, unexplained=len(remaining), rules=rules)
