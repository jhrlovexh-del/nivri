"""Per-document subscriptions. Only a live catalog can supply new model choices."""

from .connections import AppModel
from .store import digest, require

INVALID = "请从同一 ChatGPT 登录的当前目录中选择两个不同的 GPT 模型。"
STALE = "本次模型或原有成员已不可用。请核对本机分工及模型状态。"


def select(directory, keys):
    require(
        directory is not None
        and isinstance(keys, list)
        and len(keys) == 2
        and all(isinstance(k, str) and k.startswith("app-") for k in keys),
        INVALID,
    )
    models = [directory.resolve(key) for key in keys]
    require(
        all(isinstance(m, AppModel) and m.key == k for m, k in zip(models, keys, strict=True)), INVALID
    )
    return [m.info() for m in models]


def _revision(s, model, before):
    if before is None:
        row = s.last("app_target", model.key)
    else:
        number = s.conn.execute(
            "select max(id) from entries where kind='app_target' and ref=? and id<?",
            (model.key, before),
        ).fetchone()[0]
        row = s.by_id("app_target", number) if number else None
    if not row:
        return 0
    require(row["target"] == model.info() and row["paused"] is False, STALE)
    return row["id"]


def apply(s, local, choice, pair, *, before=None):
    """Retain all original seat identities. No changes to the model center or bindings."""
    require(choice and all("port" in seat and "provider" not in seat for seat in local), STALE)
    require(
        isinstance(pair, list)
        and len(pair) == 2
        and all(
            isinstance(info, dict)
            and set(info) == {"model", "provider", "account"}
            and all(isinstance(v, str) for v in info.values())
            and info["provider"] == "codex"
            and info["model"].startswith("gpt-")
            for info in pair
        ),
        INVALID,
    )
    writer, reviewer = (AppModel(**info) for info in pair)
    require(
        writer.account == reviewer.account and writer.model.casefold() != reviewer.model.casefold(),
        INVALID,
    )
    models = [(model, _revision(s, model, before)) for model in (writer, reviewer)]
    assigned = []
    for original in local:
        model, revision = models[int(original["role"] == choice[1]["role"])]
        seat = {k: v for k, v in original.items() if k not in ("model", "port", "tokens", "timeout")}
        assigned.append(
            dict(
                **seat,
                original=digest(original),
                app_revision=revision,
                tokens=0,
                timeout=model.timeout,
                **model.info(),
            )
        )
    return assigned
