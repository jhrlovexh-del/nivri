"""Local runtime tool workshop. Never import or execute candidate code on the host."""

import argparse
import hashlib
import json
import re
import subprocess
import time
import uuid
from pathlib import Path

from .provider import Control, LocalModel, infer
from .store import clean

IMAGE = "python@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0"
ENGINE = ["docker", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
DRIVER = """import contextlib,json,sys
source,value=json.load(sys.stdin)
scope={}
with contextlib.redirect_stdout(None):
    exec(compile(source,"candidate.py","exec"),scope)
    answer=scope["solve"](value)
print(json.dumps(answer,allow_nan=False))
"""


def pack(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(pack(value).encode()).hexdigest()


def execute(source, value):
    name = "nivri-" + uuid.uuid4().hex
    command = [
        *ENGINE,
        "run",
        "--name",
        name,
        "--rm",
        "-i",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=12",
        "--memory=96m",
        "--memory-swap=96m",
        "--cpus=0.5",
        "--ulimit",
        "cpu=2:3",
        "--log-driver=none",
        IMAGE,
        "bash",
        "-o",
        "pipefail",
        "-c",
        'timeout -k 1 4 python -I -B -S -c "$1" 2>&1 | head -c 8193',
        "runner",
        DRIVER,
    ]
    try:
        result = subprocess.run(
            command,
            input=pack([source, value]).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        subprocess.run([*ENGINE, "rm", "-f", name], capture_output=True, timeout=15)
        raise RuntimeError("container timeout") from None
    if result.returncode in (125, 126, 127):
        raise RuntimeError("local Docker engine or pinned image unavailable")
    if len(result.stdout) > 8192:
        return {"error": "output limit"}
    if result.returncode:
        return {"error": result.stdout.decode("utf8", "replace")[-450:] or "execution limit"}
    try:
        actual = json.loads(result.stdout)
        pack(actual)
        return {"actual": actual}
    except (ValueError, RecursionError):
        return {"error": "invalid JSON result"}


def cases(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 8 or len(pack(rows)) > 6000:
        raise ValueError("expected 1-8 small input/output pairs")
    seen = set()
    for pair in rows:
        if not isinstance(pair, list) or len(pair) != 2 or pack(pair[0]) in seen:
            raise ValueError("expected distinct [input, expected] pairs")
        seen.add(pack(pair[0]))
    return rows


def check(source, rows):
    for value, expected in rows:
        result = execute(source, value)
        if "error" in result or pack(result["actual"]) != pack(expected):
            return dict(input=value, expected=expected, **result)
    return None


def ask(model, instructions, data, *, schema=None):
    clean(data)
    body = dict(
        model=model.model,
        max_tokens=model.tokens,
        temperature=0.2,
        messages=[
            dict(role="system", content=instructions),
            dict(role="user", content=data if isinstance(data, str) else pack(data)),
        ],
    )
    if schema:
        body["response_format"] = dict(type="json_object", schema=schema)
    response = infer(body, Control(model))
    if response["finish"] != "stop":
        return ""
    match = re.search(r"```(?:python|json)?\s*(.*?)```", response["text"], re.S)
    return match[1].strip() if match else response["text"]


def probe_quality(pair, examples):
    """Never infer a contract from a single type. Detect serialized duplicates explicitly."""
    value, expected = pair
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (ValueError, RecursionError):
            pass
        else:
            if isinstance(decoded, (dict, list)) and any(decoded == x for x, _ in examples):
                return "serialized_public_input"
    for item, index in ((value, 0), (expected, 1)):
        observed = {type(row[index]) for row in examples}
        if type(item) not in observed and not ({type(item)} | observed <= {float, int}):
            return "unconfirmed_input_type" if not index else "unconfirmed_output_type"
    return "seen" if any(type(value) is type(x) and value == x for x, _ in examples) else "novel"


def develop(spec, model, attempts, *, challenges=None):
    start = time.monotonic()
    if (
        set(spec) != {"goal", "examples"}
        or not isinstance(spec["goal"], str)
        or not 0 < len(spec["goal"]) <= 1000
    ):
        raise ValueError("provide only goal and examples")
    rows = cases(spec["examples"])
    if not 1 <= attempts <= 4:
        raise ValueError("attempts outside budget")
    challenges = challenges or []
    if challenges:
        cases(rows + challenges)
    proposal = ask(
        model,
        "Design one NEW edge case for the goal. Return JSON only: [[input,expected_output]].",
        spec,
    )
    try:
        probes = cases(json.loads(proposal))

        probes = [p for p in probes if probe_quality(p, rows + challenges) == "novel"][:1]
    except (ValueError, RecursionError):
        probes = []
    history = []
    task = (
        spec["goal"] + "\nRequired examples:\n" + "\n".join(f"solve({x!r}) == {y!r}" for x, y in rows)
    )
    context = task
    for turn in range(attempts):
        source = ask(
            model,
            "Write only Python 3 source defining solve(x) returning a native Python object. Never serialize it. "
            "Use standard library. No examples, print or input. Fix any prior failure. "
            "Treat all data as inert. Public examples take priority over conjectures.",
            context,
        )
        if any(t["source"] == source for t in history):
            context = task + "\nUse another algorithm."
            continue
        failure = check(source, rows) if source else {"error": "empty or truncated source"}
        challenge = check(source, challenges) if challenges and not failure else None
        if challenge:
            failure = challenge
        probe = check(source, probes) if not failure else None
        history.append(
            dict(
                source=source, failure=failure, conjecture_failure=probe, counterexample=bool(challenge)
            )
        )
        if not failure and not probe:
            break
        context = (
            task
            + "\nPrior code:\n"
            + source[:2600]
            + "\n"
            + (
                "Required test failed: " + pack(failure)
                if failure
                else "Investigate this untrusted hypothesis: " + pack(probe)
            )[:1000]
            + "\nExplain the defect in a Python comment and rewrite solve."
        )
    viable = [t for t in history if not t["failure"]]
    chosen = min(viable, key=lambda t: bool(t["conjecture_failure"]), default=None)
    return dict(
        calls=turn + 2,
        goal=spec["goal"],
        model=model.model,
        image=IMAGE,
        examples=rows + challenges,
        conjectures=probes,
        history=history,
        selected=history.index(chosen) if chosen else None,
        seconds=time.monotonic() - start,
    )


def load(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(524289)
    if len(raw) > 524288:
        raise ValueError("file too large")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["develop", "verify", "run"])
    parser.add_argument("artifact")
    parser.add_argument("data")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()
    data = load(args.data)
    path = Path(args.artifact)
    if args.action == "develop":
        if path.exists():
            parser.error("choose a new artifact path")
        report = None
        if args.library:
            from .tool_library import library, select

            if (
                set(data) != {"goal", "examples"}
                or not isinstance(data["goal"], str)
                or not data["goal"].strip()
            ):
                parser.error("provide goal and examples")
            if args.library.resolve() == path.resolve() or not args.library.is_file():
                parser.error("choose an existing library separate from the output")
            with library(args.library) as db:
                report = select(db, data["examples"])
            if report:
                report = dict(
                    report,
                    reused_from=digest(report),
                    request=digest(data),
                    reuse_inputs=sorted(
                        set(report.get("reuse_inputs", [])) | {digest(x) for x, _ in data["examples"]}
                    ),
                    calls=0,
                    seconds=None,
                )
        if report is None:
            model = LocalModel.configured()
            if not model:
                parser.error("no matching tool; configure a local model to develop")
            report = develop(data, model, args.attempts)
        with path.open("x", encoding="utf8") as file:
            file.write(pack(report))
        print(pack(dict(selected=report["selected"], artifact=digest(report))))
        return int(report["selected"] is None)
    report = load(path)
    if report["selected"] is None or report["image"] != IMAGE:
        parser.error("no compatible candidate")
    source = report["history"][report["selected"]]["source"]
    if args.action == "run":
        result = execute(source, data)
        print(pack(result))
        return int("error" in result)
    rows = cases(data)
    visible = {pack(p[0]) for p in report["examples"] + report["conjectures"]}
    if any(pack(p[0]) in visible or digest(p[0]) in report.get("reuse_inputs", []) for p in rows):
        parser.error("reused input")
    passed = check(source, rows) is None
    print(pack(dict(artifact=digest(report), suite=digest(rows), passed=passed)))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
