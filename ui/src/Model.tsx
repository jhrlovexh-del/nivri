import React, { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  ClipboardCopy,
  CornerDownLeft,
  Cpu,
  LoaderCircle,
  Square,
  X,
} from "lucide-react";
import "./model.css";
type Row = Record<string, any>;
type PreviewProps = {
  space: string;
  token: string;
  project: Row;
  draft: string;
  users: Row[];
  model?: Row;
  sources: Row[];
  close: () => void;
  run: (cmd: Row) => Promise<void>;
};

export function ModelPreview({
  space,
  token,
  project,
  draft,
  users,
  model,
  sources,
  close,
  run,
}: PreviewProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [role, choose] = useState<number>(project.owner);
  const [ids, setIds] = useState<number[]>([]);
  const [preview, setPreview] = useState<Row>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, restart] = useState(0);
  const person = users.find((x) => x.number === role);
  const input = {
    role,
    key: project.key,
    expected: project.id,
    message: draft.trim(),
    evidence: ids,
  };
  const fingerprint = JSON.stringify(input);
  const ready = preview?.request === fingerprint && !!preview.permit;
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    if (!model) return;
    const controller = new AbortController();
    setError("");
    setPreview(undefined);
    async function build() {
      try {
        const r = await fetch("/api/" + space, {
          method: "POST",
          signal: controller.signal,
          headers: { "x-nivri": token, "content-type": "application/json" },
          body: JSON.stringify({ op: "model_preview", ...input }),
        });
        const body = await r.json();
        if (!r.ok) throw Error(body.error ?? "无法准备预览，请刷新后重试。");
        if (!controller.signal.aborted)
          setPreview({ ...body.result, request: fingerprint });
      } catch (e) {
        if (!controller.signal.aborted) setError((e as Error).message);
      }
    }
    build();
    return () => controller.abort();
  }, [fingerprint, token, space, pending, !!model]);
  async function confirm() {
    if (!ready || busy) return;
    setBusy(true);
    setError("");
    try {
      await run({ ...input, op: "model_run", permit: preview!.permit });
      close();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <dialog
      className="modelDialog"
      ref={ref}
      aria-label="本机提问"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <header>
        <h2>向成员提问</h2>
        <button disabled={busy} onClick={close} aria-label="关闭提问">
          <X size={17} />
        </button>
      </header>
      {!model ? (
        <div className="modelBody">
          <h3>还没有配置本机模型</h3>
          <p>
            草稿仍在这里。启动工作台时可选择本机的模型服务，再从这里提问。普通笔记只保存在工作区。
          </p>
          <p>
            已有本机服务时，请配置 NIVRI_MODEL 与
            NIVRI_MODEL_PORT，然后重新启动工作台。单机启动步骤见项目内的
            docs/model.md。
          </p>
        </div>
      ) : (
        <>
          <div className="modelBody">
            <div className="modelWho">
              <label>
                回答成员
                <select
                  aria-label="回答成员"
                  disabled={busy}
                  value={role}
                  onChange={(e) => choose(Number(e.target.value))}
                >
                  {users.map((x) => (
                    <option key={x.id} value={x.number}>
                      {x.name} · {x.lens_name}
                    </option>
                  ))}
                </select>
              </label>
              <div>
                <span>本机模型</span>
                <b title={model.model}>
                  <Cpu size={14} />
                  {model.model}
                </b>
              </div>
            </div>
            <div className="modelQuestion">{draft.trim()}</div>
            {sources.length > 0 && (
              <fieldset disabled={busy}>
                <legend>
                  附带证据 <small>可选 · {ids.length} / 3</small>
                </legend>
                <div className="modelSources">
                  {sources.map((x) => (
                    <label key={x.id}>
                      <input
                        type="checkbox"
                        disabled={ids.length >= 3 && !ids.includes(x.id)}
                        checked={ids.includes(x.id)}
                        onChange={(e) =>
                          setIds(
                            e.target.checked
                              ? [...ids, x.id]
                              : ids.filter((id) => id !== x.id),
                          )
                        }
                      />
                      <span>
                        <b>证据 {String(x.index).padStart(2, "0")}</b>　
                        {x.message}
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <details className="wire">
              <summary>
                <ChevronDown size={14} />
                查看实际发送内容
              </summary>
              {ready &&
                preview?.messages.map((x: Row) => (
                  <div key={x.role}>
                    <b>{x.role === "system" ? "专业提示" : "问题与所选证据"}</b>
                    <p>{x.content}</p>
                  </div>
                ))}
            </details>
            <p className="modelCaption">
              使用所选成员的专业提示，由本机模型回答。原平台不会收到消息。
              <br />
              本机端口 {model.port} · 回复上限 {model.tokens} 个 token ·
              最多等待 {model.timeout} 秒
            </p>
            {error && (
              <p className="modelError" role="alert">
                {error}{" "}
                <button onClick={() => restart(pending + 1)}>重新预览</button>
              </p>
            )}
          </div>
          <footer>
            <button onClick={close} disabled={busy}>
              返回编辑
            </button>
            <button
              className="primary"
              onClick={confirm}
              disabled={!ready || busy}
            >
              {busy
                ? "正在提交"
                : !ready && !error
                  ? "准备预览…"
                  : "发送给 " + person?.name}
              <ArrowUpRight size={15} />
            </button>
          </footer>
        </>
      )}
    </dialog>
  );
}

type RunProps = {
  row: Row;
  changed: boolean;
  cancel: () => Promise<void>;
  copy: (s: string) => Promise<void>;
  reuse: () => void;
  refs: Row[];
  trace: (id: number) => void;
};
export function ModelReply({
  row,
  changed,
  cancel,
  copy,
  reuse,
  refs,
  trace,
}: RunProps) {
  const [stopping, setStopping] = useState(false);
  const live = row.status === "running";
  const complete = row.status === "succeeded";
  const label: Row = {
    running: "生成中",
    succeeded: "待核实",
    incomplete: "达到输出上限",
    failed: "执行失败",
    cancelled: "已取消",
    stale: "版本已变更",
    interrupted: "执行中断",
  };
  return (
    <>
      <div className="bubble">{row.message}</div>
      <section className="entry generated" data-status={row.status}>
        <header>
          <img src="/app-icon.svg" alt="" width={26} height={26} />
          <b>{row.name}</b>
          <small>
            {changed ? "旧版本 · " : ""}
            {label[row.status]}
          </small>
          {row.text && (
            <button
              className="copy"
              onClick={() => copy(row.text)}
              title="复制模型回复"
            >
              <ClipboardCopy size={14} />
            </button>
          )}
        </header>
        <div className="entrybody" aria-live="polite">
          {live ? (
            <div className="runWait">
              <LoaderCircle size={16} />
              正在本机生成{" "}
              <button
                disabled={stopping}
                onClick={async () => {
                  setStopping(true);
                  try {
                    await cancel();
                  } finally {
                    setStopping(false);
                  }
                }}
              >
                <Square size={10} />
                停止接收
              </button>
            </div>
          ) : (
            <p>{row.text || row.detail}</p>
          )}
          {row.evidence.length > 0 && (
            <div className="runCites">
              {row.evidence.map((id: number) => {
                const i = refs.findIndex((v) => v.id === id);
                return i >= 0 ? (
                  <button
                    key={id}
                    onClick={() => trace(id)}
                    title={"原始记录 #" + id}
                  >
                    证据 {String(i + 1).padStart(2, "0")}{" "}
                    <ArrowUpRight size={12} />
                  </button>
                ) : null;
              })}
            </div>
          )}
          <div className="receiptLine">
            <details
              onToggle={(e) => {
                const el = e.currentTarget;
                if (el.open)
                  requestAnimationFrame(() =>
                    el.scrollIntoView({ block: "nearest" }),
                  );
              }}
            >
              <summary>
                <Cpu size={13} /> {row.model}
                {row.elapsed_ms !== undefined &&
                  " · " + (row.elapsed_ms / 1000).toFixed(2) + " 秒"}{" "}
                <ChevronDown size={12} />
              </summary>
              <p>
                任务 #{row.id} · {row.version} ·{" "}
                {new Date(row.at).toLocaleString("zh-CN")}
              </p>
              <p>
                证据{" "}
                {row.evidence.length
                  ? row.evidence.map((n: number) => "#" + n).join("、")
                  : "未附带"}{" "}
                · 输入 {row.prompt_tokens ?? "未报告"} · 输出{" "}
                {row.completion_tokens ?? "未报告"} token
              </p>
              {row.receipt && (
                <p>
                  回执 #{row.receipt} · {label[row.status]}
                </p>
              )}
              <p title={row.request_hash}>
                请求摘要 {row.request_hash.slice(0, 12)}…
              </p>
            </details>
            {!live && !changed && (
              <button onClick={reuse}>
                {complete && row.text.length <= 1000 ? (
                  <>
                    <Check size={13} />
                    填入建议草稿
                  </>
                ) : (
                  <>
                    <CornerDownLeft size={13} />
                    取回问题
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </section>
    </>
  );
}
