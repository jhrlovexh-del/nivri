"""Compare raw commit identities with an explicitly approved public example, offline."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _git(*args):
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(ROOT), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout


def _commit(ref):
    return _git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode("ascii")


def _records(*args):
    data = _git("log", "-z", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce", *args, "--")
    if not data:
        return []
    fields = data.removesuffix(b"\0").split(b"\0")
    if len(fields) % 5:
        raise ValueError("invalid commit data")
    return [fields[i : i + 5] for i in range(0, len(fields), 5)]


def changes(reference, rows):
    """Return only public commit identifiers and positions of changed fields."""
    permitted = tuple(reference[1:3])
    if not all(permitted) or permitted != tuple(reference[3:5]):
        raise ValueError("reference must have one approved identity")
    for row in rows:
        different = [
            label
            for label, start in (("author", 1), ("committer", 3))
            if tuple(row[start : start + 2]) != permitted
        ]
        if different:
            yield row[0].decode("ascii")[:12], different


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved", required=True, help="commit with a reviewed public identity")
    parser.add_argument("--base", required=True, help="exclude commits reachable from this base")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()
    try:
        [reference] = _records("-1", _commit(args.approved))
        rows = _records(_commit(args.base) + ".." + _commit(args.head))
        findings = list(changes(reference, rows))
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError):
        print("Unable to verify range or approved identity.", file=sys.stderr)
        return 2
    for ref, kinds in findings:
        print(ref, "review", ",".join(kinds))
    print(f"Compared {len(rows)} commits. Identity changes requiring review: {len(findings)}")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
