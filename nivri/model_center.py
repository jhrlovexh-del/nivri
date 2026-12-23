"""Keep subscriptions out of the local-only automation catalog."""

from . import work_records
from .connections import AppModel, connected
from .provider import LocalModel
from .store import digest, require


def catalog(s, default, *, paused=False):
    models = {}
    if default and not paused:
        models[digest(default.info())] = default
    for row in s.get("local_target"):
        model = LocalModel(**row["target"])
        require(row["key"] == digest(model.info()), "模型配置记录不一致")
        if row.get("paused", False) == paused:
            models[row["key"]] = model
        else:
            models.pop(row["key"], None)
    return models


def revision(s, model):
    row = (
        s.last("app_target", model.key)
        if isinstance(model, AppModel)
        else s.last("local_target", digest(model.info()))
    )
    return row["id"] if row else 0


def kind(key):
    return "app_target" if key.startswith("app-") else "local_target"


def selected(s, default, key, directory):
    require(type(key) is str, "请选择模型")
    if not s.last(kind(key), key) and key not in catalog(s, default) and not key.startswith("https-"):
        require(directory is not None, "请读取目录")
        return directory.resolve(key), True
    return interactive(s, default, key), False


def save(s, view):
    key = view["model_key"]
    return s.put(kind(key), key, target=view["target"], paused=view.get("paused", False))


def preview(s, d, default, directory=None):
    if d["op"] == "model_import":
        require(set(d) == {"op", "model_key"}, "请只选择目录中的模型")
        target, fresh = selected(s, default, d["model_key"], directory)
        require(fresh, "此模型已登记")
        return dict(model_key=d["model_key"], target=target.info())
    if d["op"] == "model_pause":
        require(set(d) == {"op", "model_key", "paused"} and type(d["paused"]) is bool, "请核对模型状态")
        key = d["model_key"]
        require(isinstance(key, str), "请选择模型")
        row = s.last(kind(key), key)
        require(row and row.get("paused", False) != d["paused"], "模型状态已变化")
        view = dict(model_key=key, target=row["target"], paused=d["paused"], previous=row["id"])
        if d["paused"]:
            view["affected"] = work_records.affected(s, model=key)
        return view
    require(set(d) == {"op", "model", "port", "tokens", "timeout"}, "仅支持本机模型参数")
    target = LocalModel(d["model"], d["port"], d["tokens"], d["timeout"]).info()
    key = digest(target)
    require(not s.last("local_target", key) and key not in catalog(s, default), "此配置已存在")
    return dict(model_key=key, target=target)


def interactive(s, default, key):
    if isinstance(key, str) and key.startswith("app-"):
        target = connected(s).get(key)
        require(target is not None, "此应用模型已停用，请重新选择")
        return target
    if isinstance(key, str) and key.startswith("https-"):
        from .compatible import catalog as external

        target = external().get(key)
        require(target is not None, "外部服务配置已变化")
        return target
    return resolve(s, default, key)


def resolve(s, default, key):
    require(isinstance(key, str), "请选择已登记的模型")
    value = catalog(s, default).get(key)
    require(value is not None, "本机模型或配置与绑定不一致，请重新核对")
    return value
