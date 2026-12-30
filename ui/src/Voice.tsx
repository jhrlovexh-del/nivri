import { useEffect, useState, useRef } from "react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";

type Session = { space: string; token: string };

// Only a local Chinese voice may read an already revealed opinion. Never infer "heard".
export function Speak({
  text,
  role,
  name,
}: {
  text: string;
  role: number;
  name: string;
}) {
  const [voices, set] = useState<SpeechSynthesisVoice[]>([]);
  const [speaking, show] = useState(false);
  const active = useRef<SpeechSynthesisUtterance | null>(null);
  function stop() {
    if (active.current) {
      active.current = null;
      window.speechSynthesis.cancel();
      show(false);
    }
  }
  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    const update = () =>
      set(
        synth
          .getVoices()
          .filter((x) => x.localService && /^zh[-_](CN|Hans)/i.test(x.lang)),
      );
    update();
    synth.addEventListener("voiceschanged", update);
    return () => {
      synth.removeEventListener("voiceschanged", update);
      stop();
    };
  }, [text, role]);
  if (!voices.length) return null;
  return (
    <button
      type="button"
      className="small"
      onClick={() => {
        if (speaking) {
          stop();
          return;
        }
        const synth = window.speechSynthesis;
        synth.cancel();
        const u = new SpeechSynthesisUtterance(text);
        u.voice = voices[(role - 1) % voices.length];
        u.lang = u.voice.lang;
        active.current = u;
        show(true);
        u.onend = u.onerror = () => {
          if (active.current === u) {
            active.current = null;
            show(false);
          }
        };
        synth.speak(u);
      }}
    >
      {speaking ? "打断朗读" : "朗读 · " + name}
    </button>
  );
}

export function Dictation({
  session,
  apply,
}: {
  session: Session;
  apply: (s: string) => void;
}) {
  const [draft, write] = useState("");
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const current = useRef<null | Control>(null);
  function cancel() {
    current.current?.cancel();
    current.current = null;
    lock(false);
  }
  useEffect(() => {
    const stopHidden = () => {
      if (document.hidden) cancel();
    };
    document.addEventListener("visibilitychange", stopHidden);
    return () => {
      document.removeEventListener("visibilitychange", stopHidden);
      current.current?.cancel();
    };
  }, []);
  async function start(file?: File) {
    if (current.current) return;
    lock(true);
    warn("");
    const timer = window.setTimeout(() => {
      if (!closed) fail(new Error("转写已到时限，已停止。"));
    }, 125000);
    let id = "",
      closed = false,
      index = 0;
    let context: AudioContext | undefined, stream: MediaStream | undefined;
    const call = (cmd: Row) => ownerRequest(session, cmd);
    function release() {
      window.clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
      if (context && context.state !== "closed") void context.close();
    }
    function abort() {
      closed = true;
      release();
      if (id) void call({ op: "voice_cancel", session: id }).catch(() => {});
    }
    current.current = { cancel: abort };
    function fail(e: unknown) {
      if (!closed) {
        warn(e instanceof Error ? e.message : "转写中断");
        cancel();
      }
    }
    async function chunk(values: Float32Array, final = false) {
      if (closed) return;
      const bytes = new Uint8Array(values.length * 2);
      const view = new DataView(bytes.buffer);
      values.forEach((x, i) =>
        view.setInt16(
          2 * i,
          Math.max(-32768, Math.min(32767, x * 32768)),
          true,
        ),
      );
      const response = await call({
        op: "voice_chunk",
        session: id,
        index: index++,
        final,
        pcm: btoa(String.fromCharCode(...bytes)),
      });
      if (closed) return;
      write(response.text);
      if (final) {
        closed = true;
        release();
        current.current = null;
        lock(false);
        if (!response.text) warn("未识别出文字，请直接输入。");
      }
    }
    try {
      context = new AudioContext({ sampleRate: 16000 });
      if (context.sampleRate !== 16000) throw Error("浏览器不支持此采样率");
      id = (await call({ op: "voice_start" })).session;
      if (closed) {
        abort();
        return;
      }
      if (file) {
        if (file.size > 4000000 || !file.name.toLowerCase().endsWith(".wav"))
          throw Error("仅支持 4 MB 内的 WAV");
        const data = new Uint8Array(await file.arrayBuffer());
        if (
          String.fromCharCode(...data.slice(0, 4)) !== "RIFF" ||
          String.fromCharCode(...data.slice(8, 12)) !== "WAVE"
        )
          throw Error("请选择 WAV 文件");
        const audio = await context.decodeAudioData(data.buffer);
        if (audio.duration > 120 || audio.numberOfChannels !== 1)
          throw Error("请使用两分钟内的单声道语音");
        const samples = audio.getChannelData(0);
        for (let i = 0; i < samples.length && !closed; i += 3200)
          await chunk(samples.slice(i, i + 3200), i + 3200 >= samples.length);
        return;
      }
      await context.audioWorklet.addModule("/voice-capture.js");
      if (closed) return;
      window.speechSynthesis?.cancel();
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true },
      });
      if (closed) {
        release();
        return;
      }
      const node = new AudioWorkletNode(context, "nivri-capture");
      let queue = Promise.resolve(),
        waiting = 0;
      node.port.onmessage = (e) => {
        if (closed) return;
        if (++waiting > 10) {
          fail(Error("本机转写积压，已停止采集"));
          return;
        }
        if (e.data.final) release();
        queue = queue
          .then(() => chunk(e.data.samples, e.data.final))
          .then(() => {
            waiting--;
          })
          .catch(fail);
      };
      context.createMediaStreamSource(stream).connect(node);
      node.connect(context.destination);
      await context.resume();
      if (!closed)
        current.current = {
          cancel: abort,
          finish: () => node.port.postMessage("end"),
        } as Control;
    } catch (e) {
      fail(e);
    }
  }
  type Control = { cancel: () => void; finish?: () => void };
  return (
    <details
      onToggle={(e) => {
        if (!e.currentTarget.open) cancel();
      }}
    >
      <summary>本机中文转写</summary>
      <p>单次最多两分钟，音频仅在本机处理。校对后再填入，不会自动提交。</p>
      {busy ? (
        <>
          <button
            type="button"
            onClick={() => (current.current as Control)?.finish?.()}
          >
            结束发言
          </button>
          <button type="button" onClick={cancel}>
            停止处理
          </button>
        </>
      ) : (
        <>
          <button type="button" disabled={!!draft} onClick={() => void start()}>
            开启麦克风
          </button>
          <label>
            选择本机 WAV
            <input
              type="file"
              accept=".wav"
              disabled={!!draft}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void start(f);
                e.target.value = "";
              }}
            />
          </label>
        </>
      )}
      <label>
        转写草稿
        <textarea
          value={draft}
          readOnly={busy}
          onChange={(e) => write(e.target.value)}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <button
        type="button"
        disabled={busy || !draft.trim()}
        onClick={() => {
          apply(draft.trim());
          write("");
        }}
      >
        填入并校对
      </button>
    </details>
  );
}
