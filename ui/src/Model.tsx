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
  previous?: Row;
  comparing?: boolean;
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
  previous,
  comparing = false,
  users,
  model,
  sources,
  close,
  run,
}: PreviewProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [role, choose] = useState<number>(previous?.role ?? project.owner);
  const [ids, setIds] = useState<number[]>(previous?.current_evidence ?? []);
  const [independent, setIndependent] = useState(true);
  const [extra, selectExtra] = useState<number>();
  const [sourcesFirst, setSourcesFirst] = useState(false);
  const originals = comparing
    ? sources.filter((s) => ids.includes(s.id))
    : sources;
  const candidates = comparing
    ? sources.filter((s) => !ids.includes(s.id))
    : [];
  const needsSource = comparing && !candidates.some((s) => s.id === extra);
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
    evidence: comparing && extra ? [...ids, extra] : ids,
    ...(comparing ? { compare: extra } : {}),
    ...(comparing && sourcesFirst ? { sources_first: true } : {}),
    ...(previous ? { revisit: previous.id, independent } : {}),
  };
  const fingerprint = JSON.stringify(input);
  const ready =
    !needsSource && preview?.request === fingerprint && !!preview.permit;
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    if (!model || needsSource) return;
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
  }, [fingerprint, token, space, pending, !!model, needsSource]);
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
        <h2>
          {comparing
            ? "比较新证据"
            : previous
              ? "用当前证据复问"
              : "向成员提问"}
        </h2>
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
                  disabled={busy || !!previous}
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
            {previous && (
              <div className="priorChoice">
                <label>
                  <input
                    type="checkbox"
                    checked={!independent}
                    disabled={busy || previous.text.length > 1400}
                    onChange={(e) => setIndependent(!e.target.checked)}
                  />{" "}
                  把旧回答发给模型对照
                </label>
                <p>
                  {independent
                    ? "独立重答只发送原问题与当前证据。旧回答留在本机，方便事后对比。"
                    : "模型将同时看到旧回答，可能沿用其中的错误。"}
                  {previous.text.length > 1400 &&
                    "旧回答过长，仅支持独立重答。"}
                </p>
                <details open={!independent}>
                  <summary>旧回答 · 回执 #{previous.receipt}</summary>
                  <p>{previous.text}</p>
                </details>
              </div>
            )}
            {originals.length > 0 && (
              <fieldset disabled={busy || !!previous}>
                <legend>
                  {comparing ? "原材料" : previous ? "当前证据" : "附带证据"}{" "}
                  <small>
                    {comparing
                      ? "保留原回答的依据"
                      : previous
                        ? "沿原证据追溯至最新版本"
                        : "可选 · " + ids.length + " / 3"}
                  </small>
                </legend>
                <div className="modelSources">
                  {originals.map((x) => (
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
                        <b>
                          [{x.id}]{" "}
                          {x.source ||
                            "证据 " + String(x.index).padStart(2, "0")}
                        </b>
                        {" · "}
                        {x.message}
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {comparing && (
              <fieldset disabled={busy} className="comparisonSources">
                <legend>
                  补充材料 <small>选择一条对照</small>
                </legend>
                {candidates.length ? (
                  <div className="modelSources">
                    {candidates.map((x) => (
                      <label key={x.id}>
                        <input
                          type="radio"
                          name="extra"
                          checked={extra === x.id}
                          onChange={() => selectExtra(x.id)}
                        />
                        <span>
                          <b>
                            [{x.id}]{" "}
                            {x.source ||
                              "证据 " + String(x.index).padStart(2, "0")}
                          </b>{" "}
                          · {x.message}
                        </span>
                      </label>
                    ))}
                  </div>
                ) : (
                  <p>
                    还没有另一条有效材料。返回项目，将记录类型选为「证据」，保存来源和内容后再回来比较。
                  </p>
                )}
                <p>
                  请模型判断应更正、坚持还是暂缓，并说明双方依据。两份材料都会保留，不会自动更正记录。
                </p>
                <label className="responseOrder">
                  <input
                    type="checkbox"
                    checked={sourcesFirst}
                    onChange={(e) => setSourcesFirst(e.target.checked)}
                  />
                  先比较来源，最后给判断
                </label>
              </fieldset>
            )}
            {!needsSource && (
              <details className="wire">
                <summary>
                  <ChevronDown size={14} />
                  查看实际发送内容
                </summary>
                {ready &&
                  preview?.messages.map((x: Row) => (
                    <div key={x.role}>
                      <b>
                        {x.role === "system" ? "专业提示" : "问题与所选证据"}
                      </b>
                      <p>{x.content}</p>
                    </div>
                  ))}
              </details>
            )}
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
              {previous ? "取消复问" : "返回编辑"}
            </button>
            <button
              className="primary"
              onClick={confirm}
              disabled={!ready || busy}
            >
              {busy
                ? "正在提交"
                : needsSource
                  ? "请选择补充材料"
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
  prior?: Row;
  revisit?: (compare: boolean) => void;
  compared: boolean;
};
export function ModelReply({
  row,
  changed,
  cancel,
  copy,
  reuse,
  refs,
  trace,
  prior,
  revisit,
  compared,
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
      <section
        id={"reply-" + row.id}
        className="entry generated"
        data-status={row.status}
      >
        <header>
          <img src="/app-icon.svg" alt="" width={26} height={26} />
          <b>{row.name}</b>
          <small>
            {row.outdated
              ? "历史回答 · 依据已失效"
              : row.compare && complete
                ? "证据比较 · 待核实"
                : compared
                  ? "已有证据比较 · 待核实"
                  : (changed ? "旧版本 · " : "") + label[row.status]}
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
          {prior && (
            <div className="priorText">
              <details>
                <summary>
                  {row.independent ? "独立重答" : "对照复问"} · 查看旧回答 #
                  {row.prior_receipt}
                </summary>
                <p>{prior.text}</p>
              </details>
              <span>
                {row.independent
                  ? "本次未向模型提供旧回答"
                  : "本次向模型提供了旧回答"}
              </span>
            </div>
          )}
          {row.compare && row.status === "incomplete" && (
            <div className="revisionWarning">
              比较回答被截断，请勿沿用其中的判断。
            </div>
          )}
          {row.compare && complete && !row.outdated && (
            <div className="comparisonResult">
              <strong>
                {row.judgment
                  ? (row.sources_first ? "模型末行 · " : "模型首行 · ") +
                    row.judgment
                  : (row.sources_first ? "末行" : "首行") + "未单独标明判断"}
              </strong>
              <span>
                {row.judgment && !row.text.trim().includes("\n")
                  ? "只给出判断，未说明依据。"
                  : "请核对判断、正文和双方依据是否一致。"}
                未自动采纳。
              </span>
            </div>
          )}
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
            <p className={row.outdated ? "oldMaterial" : undefined}>
              {row.text || row.detail}
            </p>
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
                    {row.cited.includes(id) ? "回答引用" : "已附材料"} [{id}]
                    <ArrowUpRight size={12} />
                  </button>
                ) : null;
              })}
            </div>
          )}
          {complete && row.outdated && (
            <div className="revisionWarning">
              {row.missing_evidence ? (
                "原证据缺失，请核对历史记录。"
              ) : (
                <>
                  依据已更正，请勿直接沿用上面的旧答。
                  {row.current_evidence
                    .filter((id: number) => !row.evidence.includes(id))
                    .map((id: number) => (
                      <button key={id} onClick={() => trace(id)}>
                        新证据 [{id}] <ArrowUpRight size={12} />
                      </button>
                    ))}
                </>
              )}
            </div>
          )}
          {complete && !row.outdated && row.evidence.length > 0 && (
            <div className="referenceHelp">
              {row.unmatched.length > 0
                ? "有编号不在本次材料中 · " +
                  row.unmatched.map((id: number) => "[" + id + "]").join(" ")
                : row.compare && row.cited.length !== row.evidence.length
                  ? "回答未完整标明双方材料编号，请逐条核对。"
                  : !row.cited.length
                    ? "回答未标明可核对的材料编号"
                    : "编号已匹配，结论仍需核对原文"}
            </div>
          )}
          {prior && complete && !row.outdated && (
            <div
              className={"basisText" + (row.compare ? " comparisonBasis" : "")}
            >
              {refs
                .filter((x) => row.evidence.includes(x.id))
                .map((x) => (
                  <div key={x.id}>
                    <strong>
                      [{x.id}]{" "}
                      {row.compare
                        ? x.id === row.compare
                          ? "补充材料"
                          : "原材料"
                        : "本次材料"}
                      {x.source ? " · " + x.source : ""}
                    </strong>{" "}
                    {x.message}
                  </div>
                ))}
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
            {complete &&
              revisit &&
              !row.compare &&
              !row.missing_evidence &&
              row.evidence.length > 0 && (
                <>
                  <button
                    className="revisitButton"
                    onClick={() => revisit(false)}
                  >
                    <CornerDownLeft size={13} />
                    {row.outdated ? "用最新证据复问" : "复问核对"}
                  </button>
                  {!row.outdated && row.evidence.length < 3 && (
                    <button
                      className="revisitButton"
                      onClick={() => revisit(true)}
                    >
                      比较新证据
                    </button>
                  )}
                </>
              )}
            {!live &&
              !changed &&
              !row.outdated &&
              !row.revisit &&
              !compared && (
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
