"""Local-only readiness. Never log prompts, model paths or service responses."""

import ctypes
import os
import shutil
import time

from . import intake, provider


def capacity(root):
    result = dict(disk=shutil.disk_usage(root).free >> 20)
    if os.name == "nt":

        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                (name, ctypes.c_uint64)
                for name in ("total", "free", "limit", "commit", "virtual", "available", "extended")
            ]

        mem = Memory()
        mem.length = ctypes.sizeof(mem)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            raise ctypes.WinError()
        result.update(physical=mem.free >> 20, commit=mem.commit >> 20)
    return result


def record(root, **event):
    with (root / "runtime.jsonl").open("ab") as stream:
        stream.write(intake.w.pack(dict(time=time.time(), **event)).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def probe(root, prepare=None, inspect=None, bind=None):
    stage = "configuration"
    weights_mib = 0

    def check(name, operation):
        nonlocal stage
        stage = name
        value = operation()
        if not value:
            raise ValueError(name)
        record(root, stage=name, ready=True)
        return value

    def resources(name, startup=False, retries=3):
        nonlocal stage
        stage = name
        values = capacity(root)
        limits = dict(
            disk=128, physical=512 + (weights_mib if startup else 0), commit=1536 if startup else 384
        )
        short = [key for key, value in values.items() if value < limits[key]]
        record(root, stage=name, mib=values, minimum=limits, low=short)
        if short:
            if retries and values.get("commit", 1024) >= 384:
                time.sleep(2)
                return resources(name, startup, retries - 1)
            raise MemoryError()

    def sandbox():
        result = intake.check_runtime()
        if not result["ready"]:
            record(root, stage=stage, sandbox=result)
        return result["ready"]

    try:
        model = check(stage, provider.LocalModel.configured)
        resources("before", True)
        if inspect:
            size = check("files_port", inspect)
            if type(size) is int:
                weights_mib = (size + 1048575) // 1048576
        if bind:
            check("runtime_identity", bind)
        check("sandbox", sandbox)
        resources("before_launch", True)
        if prepare:
            check("launch", lambda: prepare() is not False)
        resources("loaded")
        body = dict(
            model=model.model,
            max_tokens=16,
            temperature=0,
            messages=[dict(role="user", content="Reply with OK.")],
        )

        def infer():
            return provider.infer(body, provider.Control(model))["text"].strip()

        check("inference", infer)
        resources("after_inference")
        check("joint_sandbox", sandbox)
        check("joint_inference", infer)
        resources("joint")
    except (ValueError, OSError, RuntimeError, MemoryError, provider.ProviderError) as error:
        reason = str(error) if isinstance(error, provider.ProviderError) else type(error).__name__
        record(root, stage=stage, ready=False, reason=reason)
        return dict(state="suspended", stage=stage, reason=reason)
    return dict(state="ready")
