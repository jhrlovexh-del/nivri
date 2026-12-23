"""One ephemeral streaming decoder per local workbench. Raw audio is never persisted."""

import base64
import hashlib
import secrets
import threading
from pathlib import Path

from .store import integer, require

# Apache-2.0, csukuangfj/sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23
# revision 204ad334e2e683fd295359930cc16fc0432a23ac
FILES = {
    "tokens": "8b294db9045d6e5f94647f4c1eec1af4da143a75053c399611444b378ff966ac",
    "encoder": "1c556ea57cec304e55ec4b72e52c1cc098bb01476ed7d90f3de939fe126487b1",
    "decoder": "22f123bb8cba9b38974b3df18a3f45e7081f4985ebb2e075d9f21f618c468bbf",
    "joiner": "a7cf9d82757bdcf786059454495a9ca95e4bd7347f72473fc08d794475c36169",
}


def load(folder):
    paths = {}
    for key, expected in FILES.items():
        path = Path(folder) / ("tokens.txt" if key == "tokens" else key + "-epoch-99-avg-1.int8.onnx")
        require(
            path.is_file()
            and path.stat().st_size < 25000000
            and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
            "离线语音模型缺失或内容不符",
        )
        paths[key] = str(path)
    import sherpa_onnx

    return sherpa_onnx.OnlineRecognizer.from_transducer(
        **paths,
        num_threads=2,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        provider="cpu",
    )


class Voice:
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        self.decoder = None
        self.session = None
        self.stream = None
        self.timer = None

    def _clear(self):
        if self.timer:
            self.timer.cancel()
        self.session = self.stream = self.timer = None

    def _expire(self, key, index):
        with self.lock:
            if self.session == key and self.index == index:
                self._clear()

    def _arm(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(15, self._expire, args=(self.session, self.index))
        self.timer.daemon = True
        self.timer.start()

    def action(self, d):
        with self.lock:
            try:
                return self._process(d)
            except (ImportError, OSError, RuntimeError) as exc:
                self._clear()
                raise ValueError("本机识别器不可用，请检查离线组件。") from exc

    def _process(self, d):
        require(self.folder, "未启用离线语音")
        if d == {"op": "voice_start"}:
            require(not self.session, "另一个窗口正在转写")
            if self.decoder is None:
                self.decoder = load(self.folder)
            self.stream = self.decoder.create_stream()
            self.session = secrets.token_hex(20)
            self.index = self.size = 0
            self._arm()
            return dict(session=self.session)
        require(self.session and d.get("session") == self.session, "转写已结束，请重新开始")
        if d["op"] == "voice_cancel":
            self._clear()
            return dict(stopped=True)
        require(
            d["op"] == "voice_chunk"
            and integer(d["index"]) == self.index
            and type(d["final"]) is bool
            and isinstance(d["pcm"], str),
            "音频顺序有误",
        )
        import numpy as np

        raw = base64.b64decode(d["pcm"], validate=True)
        require(
            (raw or d["final"])
            and len(raw) <= 32000
            and len(raw) % 2 == 0
            and self.size + len(raw) <= 32000 * 120,
            "请提供不超过两分钟的单声道音频",
        )
        self.size += len(raw)
        if raw:
            self.stream.accept_waveform(
                16000, np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            )
        if d["final"]:
            self.stream.accept_waveform(16000, np.zeros(9600, dtype=np.float32))
            self.stream.input_finished()
        while self.decoder.is_ready(self.stream):
            self.decoder.decode_stream(self.stream)
        text = self.decoder.get_result(self.stream)
        self.index += 1
        if d["final"]:
            self._clear()
        else:
            self._arm()
        return dict(text=text, index=self.index, final=d["final"])
