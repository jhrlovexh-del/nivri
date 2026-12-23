"""Bounded, explicit, single-revision public Python source snapshots. No credentials."""

import base64
import hashlib
import io
import json
import re
import zipfile

from . import intake
from . import workshop as w
from .store import require


def scope(spec):
    match = re.fullmatch(
        r"([A-Za-z0-9_-]{1,60}/[A-Za-z0-9_-]{1,80})@([0-9a-f]{40}):([A-Za-z][A-Za-z0-9_]{0,60})", spec
    )
    require(match, "expected owner/repository@full_commit:directory")
    return match.groups()


def fetch(spec, folder):
    repo, commit, directory = scope(spec)
    endpoint = f"https://api.github.com/repos/{repo}/contents/{directory}?ref={commit}"
    listing = intake.download(endpoint)
    entries = json.loads(listing)
    require(isinstance(entries, list) and 0 < len(entries) < 1000, "unsupported directory")
    choices = {}
    for item in entries:
        path = item["path"]
        if (
            item["type"] != "file"
            or not re.fullmatch(directory + r"/[a-zA-Z_][a-zA-Z0-9_]*\.py", path)
            or not 0 < item["size"] <= 48000
            or not re.fullmatch("[0-9a-f]{40}", item["sha"])
        ):
            continue
        require(path not in choices, "ambiguous source")
        choices[path] = item
    selected = sorted(choices, key=lambda p: (not p.endswith("/__init__.py"), w.digest([commit, p])))[
        :12
    ]
    require(selected, "no eligible Python sources")
    manifest = []
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as target:
        target.writestr(zipfile.ZipInfo(directory + "/"), b"")
        for path in selected:
            if (folder.parent / "STOP").exists():
                raise ValueError("stopped")
            item = choices[path]
            # Never follow links or URLs supplied by a directory response.
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
            try:
                source = intake.download(url)
            except OSError:
                payload = json.loads(
                    intake.download(f"https://api.github.com/repos/{repo}/contents/{path}?ref={commit}")
                )
                require(payload["encoding"] == "base64", "unsupported encoding")
                source = base64.b64decode(payload["content"].replace("\n", ""), validate=True)
            blob = hashlib.sha1(
                b"blob " + str(len(source)).encode() + b"\0" + source, usedforsecurity=False
            ).hexdigest()
            require(blob == item["sha"] and len(source) == item["size"], "changed public source")
            target.writestr(zipfile.ZipInfo(path), source)
            manifest.append(dict(path=path, url=url, sha256=intake.sha(source)))
    # Shared intake has two positional inputs. Both reference this same revision.
    # No version-difference claim and no independent evidence credit for the second slot.
    snapshot = archive.getvalue()
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w"):
        pass
    files = {"current.whl": snapshot, "prior.whl": snapshot, "source": listing}
    plan = dict(
        project=spec,
        versions=[commit],
        snapshot="single-source",
        origin=endpoint,
        modules=manifest,
        files={name: dict(sha256=intake.sha(raw), size=len(raw)) for name, raw in files.items()},
    )
    folder.mkdir()
    for name, raw in dict(
        files, **{"tests.zip": empty.getvalue(), "plan.json": w.pack(plan).encode()}
    ).items():
        with (folder / name).open("xb") as output:
            output.write(raw)
    return dict(versions=[commit], digest=w.digest([plan, intake.sha(empty.getvalue())]))


def release(project, folder, history):
    """Acquire only the current wheel, never expose other revisions to discovery."""
    from . import lineage

    name = intake.normalize(project)
    lineage.check(history, name)
    plan = intake.proposal(name)
    asset = plan["files"]["current.whl"]
    raw = intake.download(asset["url"])
    require(intake.sha(raw) == asset["sha256"] and len(raw) == asset["size"], "changed wheel")
    lineage.check(history, name, raw)
    folder.mkdir()
    with (folder / "current.whl").open("xb") as out:
        out.write(raw)
    return dict(project=name, version=plan["versions"][-1], asset=asset)
