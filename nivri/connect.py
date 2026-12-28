"""Provider-neutral local hand-off. No network requests or execution of saved content."""

import re

from . import handoff, profiles, provenance
from .inbox import external_message
from .service import execute
from .store import integer, require
from .team import member, notify, pending, tick

# This is a restricted command set for cooperative adapters, not an authentication mechanism.
AGENT_OPS = frozenset(
    """
    context plan recall reuse remember retire signal explore reflect note project advance
    review meeting opinion challenge skill experiment history check_case check_values
""".split()
)


def agent(s, n, d):
    person = member(s, n)
    if isinstance(d, dict) and d.get("op") in handoff.AGENT:
        require(integer(d.get("role", n), 1) == n, "不能代替其他成员")
        return handoff.agent_action(s, n, {k: v for k, v in d.items() if k != "role"})
    require(profiles.route(s, person)["mode"] == "legacy", "已选择执行方式的档案仅开放逐次派工")
    require(isinstance(d, dict) and d.get("op") in AGENT_OPS, "请本人操作")
    require(d.get("role", n) == n, "不能代替其他成员")
    if d["op"] == "meeting":
        row = s.last("council", d["key"])
        require(row and n in row["panel"], "不在名单")
    if d["op"] == "recall":
        # Conflict pairs carry source text outside the legacy row filters below.
        require(d.get("hygiene") is not True, "请本人核对历史时点和冲突依据")
    if d["op"] == "remember":
        require("valid_at" not in d, "追溯事实生效日期请本人操作")
        require(not provenance.SCOPE.intersection(d), "关联项目证据需本人操作")
        require(d["layer"] not in ("identity", "user") and not d.get("shared"), "请本人确认记忆范围")
    if d["op"] == "reuse":
        require(
            not any(
                r["id"] == d.get("entry") and r.get("evidence_ids") for r in s.get("remember", d["key"])
            ),
            "请本人选择项目结论",
        )
    # Replacing a record retires it too. Check the original scope in both paths.
    if d["op"] == "retire" or (d["op"] == "remember" and d.get("replaces") is not None):
        rec = next((v for v in s.get("remember", d["key"]) if v["id"] == d["replaces"]), None)
        require(
            rec
            and rec["layer"] not in ("identity", "user")
            and not rec["shared"]
            and not rec.get("evidence_ids"),
            "请本人确认变更",
        )
    if d["op"] == "note":
        require(d.get("kind") not in ("decision", "request"), "不能代替本人发言")
    if d["op"] == "skill":
        prev = next((x for x in reversed(list(s.get("skill", d["key"]))) if x["role"] == n), None)
        require(
            (not prev or prev["stage"] <= 2) and integer(d["stage"], 0, 4) <= 2,
            "工具测试与真实验收交本人核对",
        )
    result = execute(s, {**d, "role": n})
    if d["op"] == "history":
        result["practice"] = [x for x in result["practice"] if not x.get("project")]
        # Older reuse events hold only the memory id, never its project scope.
        # Resolve even retired originals. Unknown origins stay owner-only.
        if result["reuse"]:
            allowed = {
                row["id"]
                for row in s.get("remember", d["key"])
                if "project" not in row
                and not row.get("evidence_ids")
                and (row["role"] == n or row.get("shared"))
            }
            result["reuse"] = [row for row in result["reuse"] if row["entry"] in allowed]
    if d["op"] == "context":
        # Context carries numeric review ids and reminders, unlike recall's rows.
        linked = {r["id"] for r in s.get("remember") if r.get("evidence_ids")}
        result["verify"] = [i for i in result["verify"] if i not in linked]
        hidden = {f"memory.{i}" for i in linked}
        result["inbox"] = [row for row in result["inbox"] if row["subject"] not in hidden]
    if d["op"] in ("context", "recall"):
        # Only an explicitly selected handoff may include linked claims.
        for field in ("active", "usable", "verify", "archive"):
            if field in result:
                result[field] = [
                    r for r in result[field] if not isinstance(r, dict) or not r.get("evidence_ids")
                ]
    return result


def _external_id(value):
    # Store external IDs only in decimal strings, never SQLite integer keys
    # or JSON numbers interpreted through a browser's floating-point type.
    return integer(value, 1, (1 << 64) - 1)


def _host_ref(s, host, number):
    # A prefixed internal revision can never collide with a legacy decimal ID.
    event = str(number)
    key = f"{host}:{event}"
    rows = s.get("external_source", key)
    row = next(rows, None)
    if row is None:
        row = s.put("external_source", key, host=host, event=event)
    else:
        # Never silently bind a second local revision to a completed source.
        require(
            next(rows, None) is None and row.get("host") == host and row.get("event") == event,
            "来源与本地编号不一致，请核对原始映射",
        )
    return "h" + str(row["id"])


def sync(s, incoming, closed=(), *, host=None):
    """An optional stable host alias scopes deliveries and permanent closure together."""
    if host is not None:
        require(
            type(host) is str and re.fullmatch(r"[a-zA-Z0-9\u4e00-\u9fff_-]{1,32}", host),
            "请指定一个稳定的本地来源代号",
        )
    closed = {_external_id(i) for i in closed}
    batch = {}
    for row in incoming:
        require(type(row) is dict and set(row) == {"id", "role"}, "only id and role allowed")
        i, n = _external_id(row["id"]), integer(row["role"], 1)
        require(i not in closed, "inconsistent source")
        batch[i, n] = None
    # A caller may catch a mapping error inside its own transaction.
    s.conn.execute("SAVEPOINT mirror_batch")
    try:
        labels = {}
        if host is not None:
            numbers = closed | {i for i, _ in batch}
            refs = {i: _host_ref(s, host, i) for i in sorted(numbers)}
            labels = {ref: (host, str(i)) for i, ref in refs.items()}
            batch = {(refs[i], n): None for i, n in batch}
            closed = {refs[i] for i in closed}
        result = _mirror(s, batch, closed, labels)
    except BaseException:
        s.conn.execute("ROLLBACK TO mirror_batch")
        raise
    finally:
        s.conn.execute("RELEASE mirror_batch")
    return result


def _mirror(s, batch, closed, labels):
    notifications = tick(s)
    added = cleared = 0
    # A final source receipt applies to every recipient, including a delayed first delivery.
    final = set()
    for i in closed:
        if not s.last("external_closed", str(i)):
            s.put("external_closed", str(i))
    checked = set()
    for i, n in batch:
        if i not in checked:
            checked.add(i)
            if s.last("external_closed", str(i)):
                final.add(i)
        if i in final:
            member(s, n)
            continue
        subject = f"external.{i}"
        message = (
            f"来源 {labels[i][0]} · " + external_message(labels[i][1])
            if i in labels
            else external_message(i)
        )
        if not notify(s, n, subject, str(i), message, origin="external").get("duplicate"):
            added += 1
    refs = {str(i) for i in closed}
    # Read the current pending set once in this transaction. Only independent
    # external notifications are eligible. Never resolve by local subject alone.
    for row in pending(s) if refs else ():
        ref = row["revision"]
        if row.get("origin") == "external" and ref in refs and row["subject"] == "external." + ref:
            s.put(
                "resolved",
                str(row["id"]),
                role=row["role"],
                ticket=row["id"],
                proof=(
                    f"来源 {labels[ref][0]} 已登记处理 #{labels[ref][1]}"
                    if ref in labels
                    else f"原收件箱已登记处理 #{ref}"
                ),
            )
            cleared += 1
    return {"new": added, "closed": cleared, "reviews": notifications["created"]}
