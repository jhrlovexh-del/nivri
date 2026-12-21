"""Gmail API for a previously verified personal Muse mailbox. No token persistence."""

import base64
import hashlib
import http.client
import json
import re
from email.message import EmailMessage
from email.policy import SMTP

from nivri.store import require


def gmail(token):
    def request(resource, data=None):
        conn = http.client.HTTPSConnection("gmail.googleapis.com", timeout=15)
        try:
            conn.request(
                "GET" if data is None else "POST",
                "/gmail/v1/users/me/" + resource,
                None if data is None else json.dumps(data).encode(),
                {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            )
            reply = conn.getresponse()
            require(reply.status == 200, "邮箱请求未确认")
            raw = reply.read(2000001)
            require(len(raw) <= 2000000, "邮箱回执超限")
            return json.loads(raw)
        finally:
            conn.close()

    return request


def header(message, name):
    values = [item["value"] for item in message["payload"]["headers"] if item["name"].lower() == name]
    require(len(values) <= 1, "邮件头不唯一")
    return values[0] if values else ""


def address(message, name):
    raw = header(message, name)
    require("\r" not in raw and "\n" not in raw, "异常地址")
    parsed = SMTP.header_factory(name, raw)
    require(
        not parsed.defects
        and len(parsed.addresses) == 1
        and all(g.display_name is None for g in parsed.groups),
        "需单一邮箱",
    )
    return parsed.addresses[0].addr_spec.lower()


def authenticated(message, route):
    require(
        address(message, "from") == route["recipient"] and address(message, "to") == route["sender"],
        "通信双方不符",
    )
    if header(message, "reply-to"):
        require(address(message, "reply-to") == route["recipient"], "回信目标变化")
    require(not any(header(message, k) for k in ("cc", "bcc", "resent-to")), "额外收件人")
    server, *results = header(message, "authentication-results").lower().split(";")
    require(
        server.strip() == "mx.google.com"
        and all(
            any(
                re.match(method + r"=pass\s", r.strip())
                and re.search(r"\s" + field + r"muse\.ai(?:\s|$)", r)
                for r in results
            )
            for method, field in (("dkim", r"header\.i=@"), ("dmarc", r"header\.from="))
        ),
        "未确认发件域",
    )


def identifier(value):
    require(re.fullmatch("[a-fA-F0-9]{8,64}", value), "邮箱编号无效")
    return value


def verify(route, evidence):
    require(
        re.fullmatch(r"[a-z0-9._+-]+@muse\.ai", route["recipient"])
        and re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+", route["sender"])
        and route["sender"] == evidence["profile"].lower(),
        "邮箱不符",
    )
    ids = [identifier(i) for i in route["messages"]]
    records = evidence["records"]
    require(
        ids
        and len(ids) == len(set(ids))
        and sorted(ids) == sorted(identifier(m["id"]) for m in records),
        "邮件来源变化",
    )
    for m in records:
        authenticated(m, route)
    return dict(
        account_match=True,
        authenticated_mail=len(records),
        independent_session=False,
        delivery_authorized=False,
    )


def refresh(route, request):
    account = request("profile")["emailAddress"]
    require(account.lower() == route["sender"], "发件账号不符")
    fields = "".join(
        "&metadataHeaders=" + k
        for k in ("From", "To", "Reply-To", "Cc", "Bcc", "Resent-To", "Authentication-Results")
    )
    return verify(
        route,
        dict(
            profile=account,
            records=[
                request("messages/" + identifier(i) + "?format=metadata" + fields)
                for i in route["messages"]
            ],
        ),
    )


def deliver(route, ref, wire, request, reserve):
    refresh(route, request)
    msg = EmailMessage(policy=SMTP)
    msg["From"] = route["sender"]
    msg["To"] = route["recipient"]
    msg["Subject"] = "Nivri " + ref
    msg.set_content(wire.encode(), maintype="text", subtype="plain", cte="base64")
    msg.set_param("charset", "utf-8")
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    reserve()
    result = request("messages/send", dict(raw=raw))
    return dict(
        id=identifier(result["id"]),
        threadId=identifier(result["threadId"]),
        sha256=hashlib.sha256(wire.encode()).hexdigest(),
    )


def body(m):
    part = m["payload"]
    if part["mimeType"] == "multipart/alternative":
        choices = [p for p in part["parts"] if p["mimeType"] == "text/plain"]
        require(len(choices) == 1, "缺少唯一文本")
        part = choices[0]
    require(part["mimeType"] == "text/plain" and not part.get("filename"), "需正文")
    return base64.b64decode(part["body"]["data"], altchars=b"-_", validate=True)


def recover(route, sent, request):
    """Return untrusted bytes for review, never a verdict."""
    refresh(route, request)
    thread = identifier(sent["threadId"])
    result = request("threads/" + thread + "?format=full")
    messages = result["messages"]
    require(
        result["id"] == thread
        and len(messages) == 2
        and all(m["threadId"] == thread for m in messages),
        "等待唯一原线程回信",
    )
    original, reply = messages
    require(
        original["id"] == sent["id"]
        and "SENT" in original["labelIds"]
        and address(original, "to") == route["recipient"]
        and address(original, "from") == route["sender"]
        and hashlib.sha256(body(original)).hexdigest() == sent["sha256"],
        "原件不符",
    )
    msgid = header(original, "message-id")
    require(
        msgid
        and header(reply, "in-reply-to") == msgid
        and reply["id"] not in [sent["id"], *route["messages"]]
        and not set(reply["labelIds"]).intersection({"DRAFT", "SENT", "SPAM", "TRASH"}),
        "回件无法归属",
    )
    authenticated(reply, route)
    data = body(reply)
    require(data.strip(), "空回件")
    return data
