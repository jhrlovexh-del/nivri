"""Structured declarations only. Package manager scripts, links and credentials are never inputs."""

import json
import re
import tomllib

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from .store import clean, require

INVALID = "不支持这份静态清单。请核对字段、重复包名、动态取值或直接链接，原文未写入项目。"
NAME = re.compile(r"(?:@[A-Za-z0-9_.-]+/)?[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}")
RANGE = re.compile(r"[0-9A-Za-z~=^<>*.\-+| ]{1,128}")


def checked(value, regex):
    require(isinstance(value, str) and value.strip() and regex.fullmatch(value), INVALID)
    require(not value.lower().startswith("git+"), INVALID)
    clean(value)
    return value


def python(raw):
    project = tomllib.loads(raw)["project"]
    dynamic = project.get("dynamic", [])
    require(
        isinstance(dynamic, list)
        and not {"name", "version", "requires-python", "dependencies"}.intersection(dynamic),
        INVALID,
    )
    fields = {"project.name": checked(project["name"], NAME)}
    require(not project["name"].startswith("@"), INVALID)
    if "version" in project:
        value = checked(project["version"], RANGE)
        Version(value)
        fields["project.version"] = value
    if "requires-python" in project:
        value = project["requires-python"]
        require(isinstance(value, str) and 0 < len(value) <= 128, INVALID)
        fields["project.requires-python"] = str(SpecifierSet(value))
    deps = project.get("dependencies", [])
    require(isinstance(deps, list) and len(deps) <= 512, INVALID)
    for spec in deps:
        require(isinstance(spec, str) and 0 < len(spec) <= 320, INVALID)
        parsed = Requirement(spec)
        require(parsed.url is None, INVALID)
        key = "project.dependencies/" + canonicalize_name(parsed.name)
        require(key not in fields, INVALID)
        # Normalize package spelling and comparator order. Preserve extras and marker conditions.
        value = str(parsed)
        value = canonicalize_name(parsed.name) + value[len(parsed.name) :]
        require(not re.search(r"[:/\\@#\x00-\x1f]", value), INVALID)
        fields[key] = value
    return fields


def unique(rows):
    result = {}
    for key, value in rows:
        require(key not in result, INVALID)
        result[key] = value
    return result


def invalid_constant(_):
    raise ValueError(INVALID)


def javascript(raw):
    package = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
    require(type(package) is dict, INVALID)
    fields = {}
    if "name" in package:
        fields["name"] = checked(package["name"], NAME)
    if "version" in package:
        fields["version"] = checked(package["version"], RANGE)
    engines = package.get("engines", {})
    require(type(engines) is dict, INVALID)
    if "node" in engines:
        fields["engines.node"] = checked(engines["node"], RANGE)
    deps = package.get("dependencies", {})
    require(type(deps) is dict and len(deps) <= 512, INVALID)
    for key, value in deps.items():
        checked(key, NAME)
        fields["dependencies/" + key] = checked(value, RANGE)
    require(fields, INVALID)
    return fields


def extract(path, blob):
    try:
        raw = blob.decode("utf-8-sig")
        data = python(raw) if path == "pyproject.toml" else javascript(raw)
        for key, value in data.items():
            require(len(value) <= 400, INVALID)
            clean([key, value])
        return data
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError, AttributeError):
        raise ValueError(path + "　" + INVALID) from None
