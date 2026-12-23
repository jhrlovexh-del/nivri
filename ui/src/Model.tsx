import type { Row } from "./types";
import { runLabels as label } from "./activityLabels";
import { useEffect, useRef, useState } from "react";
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
import { MemoryPicker, RuleResult } from "./References";
import {
  JudgmentForm,
  JudgmentHistory,
  exerciseInput,
  exerciseWarning,
  initialExercise,
  type Exercise,
} from "./Judgment";
import {
  DiagnosticForm,
  DiagnosticHistory,
  DiagnosticList,
  needsDetail,
  labels,
  type Probe,
} from "./Diagnostics";
import {
  Verification,
  VerificationHistory,
  blankPlan,
  planError,
  type Method,
} from "./Verification";
export type ReviewMode =
  "repeat" | "compare" | "inquiry" | "diagnose" | "judgment";
function AnswerHistory({ answer, title }: { answer?: Row; title: string }) {
  if (!answer) return null;
  return (
    <details>
      <summary>
        {title} · 回执 #{answer.receipt}
      </summary>
      <p>{answer.text}</p>
    </details>
  );
}
type PreviewProps = {
  space: string;
  token: string;
  project: Row;
  draft: string;
  previous?: Row;
  mode?: ReviewMode;
  savedExercise?: Exercise;
  anchor?: Row;
  users: Row[];
  model?: Row;
  models: Row[];
  answers: Row[];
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
  mode,
  savedExercise,
  anchor,
  users,
  model: fallback,
  models,
  answers,
  sources,
  close,
  run,
}: PreviewProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [role, choose] = useState<number>(previous?.role ?? project.owner);
  const [ids, setIds] = useState<number[]>(previous?.current_evidence ?? []);
  const [memoryIds, setMemoryIds] = useState<number[]>([]);
  const [independent, setIndependent] = useState(true);
  const comparing = mode === "compare";
  const inquiry = mode === "inquiry";
  const checking = inquiry && !!previous?.inquiry;
  const [method, setMethod] = useState<Method>("check");
  const [plan, editPlan] = useState(blankPlan);
  const usingPlan = checking && method === "given";
  const diagnosing = mode === "diagnose";
  const judging = mode === "judgment";
  const [exercise, setExercise] = useState(() =>
    initialExercise(savedExercise),
  );
  const [choiceOnly, setChoice] = useState(false);
  const [probe, pick] = useState<Probe>("fields");
  const [detail, setDetail] = useState("");
  function selectProbe(p: Probe) {
    if (labels[p] !== labels[probe]) {
      setDetail("");
      setChoice(false);
    }
    pick(p);
  }
  const warning = judging
    ? exerciseWarning(exercise)
    : diagnosing && needsDetail(probe) && !detail.trim()
      ? "请填写本步输入"
      : usingPlan
        ? planError(plan)
        : "";
  const [prompted, setPrompted] = useState(false);
  const [extra, selectExtra] = useState<number | undefined>(
    inquiry && !checking ? 0 : undefined,
  );
  const [sourcesFirst, setSourcesFirst] = useState(false);
  const originals =
    comparing || inquiry ? sources.filter((s) => ids.includes(s.id)) : sources;
  const candidates =
    comparing || (inquiry && (checking || ids.length < 2))
      ? sources.filter(
          (s) => !ids.includes(s.id) && (!checking || s.id > previous!.receipt),
        )
      : [];
  const needsSource =
    (comparing || inquiry) &&
    !(inquiry && extra === 0) &&
    !candidates.some((s) => s.id === extra);
  const [preview, setPreview] = useState<Row>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, restart] = useState(0);
  const person = users.find((x) => x.number === role);
  const [critique, setCritique] = useState(0);
  const drafts = answers.filter(
    (r) =>
      r.project_id === project.id &&
      r.role !== role &&
      r.status === "succeeded" &&
      !r.outdated &&
      !r.memory_ids &&
      !r.evidence.length &&
      !r.revisit &&
      !r.inquiry &&
      !r.critique &&
      r.text.length <= 1400,
  );
  const [once, pickModel] = useState("");
  const bound = person?.binding?.target;
  const selected = models.find((m) =>
    ["model", "port", "tokens", "timeout", "host", "path", "auth"].every(
      (k) => m[k] === bound?.[k],
    ),
  );
  const model = once
    ? models.find((m) => m.model_key === once)
    : person?.binding?.mode === "legacy"
      ? fallback
      : selected;
  const input = {
    ...(once ? { once } : {}),
    ...(critique ? { critique } : {}),
    role,
    key: project.key,
    expected: project.id,
    message: draft.trim(),
    ...(!previous && memoryIds.length ? { memory_ids: memoryIds } : {}),
    evidence: judging
      ? []
      : diagnosing
        ? probe === "fields"
          ? [previous!.addition]
          : []
        : extra
          ? [...ids, extra]
          : ids,
    ...(comparing ? { compare: extra } : {}),
    ...(comparing && sourcesFirst ? { sources_first: true } : {}),
    ...(previous ? { revisit: previous.id } : {}),
    ...(judging
      ? { inquiry: "judgment", exercise: exerciseInput(exercise) }
      : diagnosing
        ? {
            inquiry: "diagnose",
            probe,
            ...(needsDetail(probe) ? { detail } : {}),
            ...(choiceOnly ? { choice_only: true } : {}),
          }
        : inquiry
          ? {
              inquiry: checking
                ? method === "check"
                  ? "check"
                  : "audit"
                : prompted
                  ? "plan"
                  : "open",
              ...(usingPlan ? { protocol: plan } : {}),
              addition: extra,
            }
          : previous
            ? { independent }
            : {}),
  };
  const fingerprint = JSON.stringify(input);
  const ready =
    !!model &&
    !needsSource &&
    !warning &&
    preview?.request === fingerprint &&
    !!preview.permit;
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    if (!model || needsSource || warning) return;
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
    const timer = window.setTimeout(
      build,
      usingPlan || diagnosing || judging ? 200 : 0,
    );
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [
    fingerprint,
    token,
    space,
    pending,
    !!model,
    needsSource,
    warning,
    usingPlan,
    diagnosing,
    judging,
  ]);
  async function confirm() {
    if (!ready || busy) return;
    setBusy(true);
    setError("");
    try {
      await run({
        ...input,
        op: "model_run",
        permit: preview!.permit,
        ...(model?.host ? { external_ack: model.model_key } : {}),
      });
      close();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <dialog
      className={
        inquiry || diagnosing || judging
          ? "modelDialog inquiryDialog"
          : "modelDialog"
      }
      ref={ref}
      aria-label={model?.host ? "外部提问" : "本机提问"}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <header>
        <h2>
          {judging
            ? "核查判断"
            : diagnosing
              ? "分步核查"
              : inquiry
                ? checking
                  ? "补证后复核"
                  : "检查证据缺口"
                : comparing
                  ? "比较新证据"
                  : previous
                    ? "用当前证据复问"
                    : "向成员提问"}
        </h2>
        <button disabled={busy} onClick={close} aria-label="关闭提问">
          <X size={17} />
        </button>
      </header>
      {!models.length ? (
        <div className="modelBody">
          <h3>还没有配置本机模型</h3>
          <p>
            草稿仍在这里。启动工作台时可选择本机的模型服务，再从这里提问。普通笔记只保存在工作区。
          </p>
          <p>
            已有本机服务时，请到团队设置的模型中心登记，或配置 NIVRI_MODEL 与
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
                  onChange={(e) => {
                    setMemoryIds([]);
                    setCritique(0);
                    pickModel("");
                    choose(Number(e.target.value));
                  }}
                >
                  {users.map((x) => (
                    <option key={x.id} value={x.number}>
                      {x.name} · {x.lens_name}
                    </option>
                  ))}
                </select>
              </label>
              {selected && !previous && models.length > 1 ? (
                <label>
                  本次模型
                  <select
                    disabled={busy}
                    value={once}
                    onChange={(e) => {
                      setMemoryIds([]);
                      setCritique(0);
                      pickModel(e.target.value);
                    }}
                  >
                    <option value="">
                      默认 · {selected.model} · {selected.host ?? selected.port}
                    </option>
                    {models
                      .filter(
                        (m) =>
                          m !== selected &&
                          (!m.host || (!ids.length && !inquiry)),
                      )
                      .map((m) => (
                        <option key={m.model_key} value={m.model_key}>
                          {m.model} · {m.host ? "外部 " + m.host : m.port} ·{" "}
                          {m.tokens} token · {m.timeout} 秒
                        </option>
                      ))}
                  </select>
                </label>
              ) : (
                <div>
                  <span>{model?.host ? "外部模型" : "本机模型"}</span>
                  <b title={model?.model}>
                    <Cpu size={14} />
                    {model?.model ?? "当前不可用"}
                  </b>
                </div>
              )}
            </div>
            {judging && previous ? (
              <JudgmentForm
                ex={exercise}
                update={setExercise}
                busy={busy}
                source={previous}
              />
            ) : (
              <div className="modelQuestion">{draft.trim()}</div>
            )}
            {inquiry && (
              <div className="priorChoice">
                {checking ? (
                  <>
                    <strong>核对当时的条件和这次的材料</strong>
                    <p>
                      以下两份答复会原样发送给模型，请它说明应更正、坚持还是暂缓。不会自动采纳。
                    </p>
                    <AnswerHistory answer={anchor} title="首次回答" />
                    <AnswerHistory
                      answer={previous}
                      title={
                        previous?.inquiry === "open"
                          ? "补证前 · 只问原题"
                          : "补证前 · 明确追问"
                      }
                    />
                  </>
                ) : (
                  <>
                    <label>
                      <input
                        type="checkbox"
                        checked={prompted}
                        disabled={busy}
                        onChange={(e) => setPrompted(e.target.checked)}
                      />
                      明确追问补证方法
                    </label>
                    <p>
                      {prompted
                        ? "请模型说明缺什么、如何核验、哪些结果会改变判断。"
                        : "只问原题，观察模型是否主动提出补证。"}
                      本轮不发送旧答，也不会自动查找材料。
                    </p>
                    <AnswerHistory answer={previous} title="出发点" />
                  </>
                )}
              </div>
            )}
            {diagnosing && previous && (
              <DiagnosticForm
                probe={probe}
                choose={selectProbe}
                choiceOnly={choiceOnly}
                setChoice={setChoice}
                detail={detail}
                edit={setDetail}
                busy={busy}
                audit={previous}
                source={sources.find((s) => s.id === previous.addition)}
              />
            )}
            {previous && !inquiry && !diagnosing && !judging && (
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
            {!diagnosing && !judging && originals.length > 0 && (
              <fieldset disabled={busy || !!previous}>
                <legend>
                  {comparing || inquiry
                    ? "原材料"
                    : previous
                      ? "当前证据"
                      : "附带证据"}{" "}
                  <small>
                    {comparing || inquiry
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
            {(comparing || checking || (inquiry && candidates.length > 0)) && (
              <fieldset disabled={busy} className="comparisonSources">
                <legend>
                  {checking ? "后来登记的证据" : "补充材料"}{" "}
                  <small>{inquiry ? "最多一条" : "选择一条对照"}</small>
                </legend>
                {candidates.length || inquiry ? (
                  <div className="modelSources">
                    {inquiry && (
                      <label>
                        <input
                          type="radio"
                          name="extra"
                          checked={extra === 0}
                          onChange={() => selectExtra(0)}
                        />
                        <span>{checking ? "没有新材料" : "只用原材料"}</span>
                      </label>
                    )}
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
                {checking && (
                  <p>
                    可先返回项目，把查到的内容与来源保存为「证据」。只列出这次补证请求完成后登记的材料。
                  </p>
                )}
                {comparing && (
                  <>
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
                  </>
                )}
              </fieldset>
            )}
            {once && <p>仅这次换模，不带记忆。下一次提问恢复成员默认配置。</p>}
            {!previous && !once && !model?.host && drafts.length > 0 && (
              <details className="wire" open={critique ? true : undefined}>
                <summary>
                  请这位成员审稿
                  {critique ? " · 将发送回执 #" + critique + " 的正文" : ""}
                </summary>
                <select
                  aria-label="待审答复"
                  disabled={busy}
                  className="draftChoice"
                  value={critique}
                  onChange={(e) => {
                    setMemoryIds([]);
                    setCritique(Number(e.target.value));
                  }}
                >
                  <option value={0}>不附带答复</option>
                  {drafts.map((r) => (
                    <option key={r.id} value={r.receipt}>
                      #{r.receipt} · {r.name} · {r.model}
                    </option>
                  ))}
                </select>
                {!!critique && (
                  <>
                    <p>{drafts.find((r) => r.receipt === critique)?.text}</p>
                    <p>
                      仅发送上述答复正文，不带原问题和记忆。审稿人已读原稿，不计独立初答。
                    </p>
                  </>
                )}
              </details>
            )}
            {!previous && !once && !model?.host && !critique && (
              <MemoryPicker
                key={role}
                space={space}
                token={token}
                project={project}
                role={role}
                selected={memoryIds}
                change={setMemoryIds}
                busy={busy}
              />
            )}
            {judging && ready && preview?.rule && (
              <RuleResult rule={preview.rule} preview />
            )}
            {checking && (
              <Verification
                method={method}
                plan={plan}
                change={setMethod}
                edit={editPlan}
                busy={busy}
              />
            )}
            {!needsSource && !warning && (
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
            {model ? (
              <p className="modelCaption">
                {model.host ? (
                  <strong>
                    将公开问题发送到 https://{model.host}
                    {model.path}
                    。不附档案、记忆或证据。配置声明免计费，费用未经核实。
                  </strong>
                ) : (
                  "使用所选成员的专业提示，由本机模型回答。原平台不会收到消息。"
                )}
                <br />
                {model.host ? "外部接口 · 未探测" : "本机端口 " + model.port} ·
                回复上限 {model.tokens} 个 token · 最多等待 {model.timeout} 秒
              </p>
            ) : (
              <p role="alert" className="modelError">
                {bound?.model
                  ? bound.model + " 已暂停或配置发生变化，请在模型中心核对。"
                  : "请先在成员详情绑定本项目的模型，或切换回答成员。"}
              </p>
            )}
            {model && error && !warning && !needsSource && (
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
              {!model
                ? "不可发送"
                : busy
                  ? "正在提交"
                  : needsSource
                    ? checking
                      ? "请选择有无新材料"
                      : "请选择补充材料"
                    : warning
                      ? warning
                      : !ready && !error
                        ? "准备预览…"
                        : model.host
                          ? "确认外发至 " + model.host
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
  anchor?: Row;
  revisit?: (mode: ReviewMode) => void;
  compared: boolean;
  queried: boolean;
  peer?: Row;
  pre?: Row;
  probes: Row[];
  siblings: Row[];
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
  anchor,
  revisit,
  compared,
  queried,
  peer,
  pre,
  probes,
  siblings,
}: RunProps) {
  const [stopping, setStopping] = useState(false);
  const live = row.status === "running";
  const complete = row.status === "succeeded";
  const diagnostic = row.inquiry === "diagnose";
  const judgment = row.inquiry === "judgment";
  const checking = row.inquiry === "check" || row.inquiry === "audit";
  const preparing = row.inquiry === "open" || row.inquiry === "plan";

  return (
    <>
      <div className="bubble">{judgment ? "核查这次判断" : row.message}</div>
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
                : queried
                  ? "已有补证记录 · 待核实"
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
          {diagnostic && (
            <DiagnosticHistory
              row={row}
              anchor={anchor}
              pre={pre}
              audit={prior}
            />
          )}
          {judgment && <JudgmentHistory row={row} siblings={siblings} />}
          {judgment && row.rule && !changed && <RuleResult rule={row.rule} />}
          {row.memory_ids?.length > 0 && (
            <div className="referenceHelp">
              {row.confirmed_minutes && !changed && (
                <strong>
                  本人已确认 · 每日上限 {row.confirmed_minutes} 分钟。{" "}
                </strong>
              )}
              本次授权的记忆　
              {row.memory_ids.map((id: number) => "M" + id).join(" · ")}
              。再次使用时请新提问并重新选择。
            </div>
          )}
          {row.inquiry && !diagnostic && !judgment && (
            <div className="priorText inquiryHistory">
              <strong>
                {checking
                  ? row.addition
                    ? "复核 · 新材料 [" + row.addition + "]"
                    : "复核 · 没有新材料"
                  : row.inquiry === "plan"
                    ? "明确追问补证方法"
                    : "只问原题"}
              </strong>
              {checking && <AnswerHistory answer={anchor} title="首次回答" />}
              {row.inquiry === "audit" && (
                <>
                  <VerificationHistory row={row} peer={peer} />
                  <DiagnosticList rows={probes} />
                </>
              )}
              <AnswerHistory
                answer={prior}
                title={
                  checking
                    ? prior?.inquiry === "plan"
                      ? "补证前 · 明确追问"
                      : "补证前 · 只问原题"
                    : "此前回答"
                }
              />
              <span>
                {checking
                  ? "本次向模型提供了以上两份答复"
                  : "本次未向模型提供旧回答"}
              </span>
            </div>
          )}
          {prior && !row.inquiry && (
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
          {row.inquiry && row.status === "incomplete" && (
            <div className="revisionWarning">
              {judgment
                ? "判断被截断，不计为完成。"
                : "补证答复被截断，不能据此复核或采纳判断。"}
            </div>
          )}
          {row.prompt_fragment && complete && (
            <div className="revisionWarning">
              答复含提示原句或材料标题。请核对是否只是复述输入，编号匹配不能证明判断有据。
            </div>
          )}
          {preparing && complete && !row.outdated && (
            <div className="referenceHelp">
              请核对是否说清了缺什么、怎么查、什么结果会改变判断。查到材料后可保存为「证据」，再回到这里复核。
            </div>
          )}
          {(row.compare || checking) && complete && !row.outdated && (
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
                  : checking
                    ? row.inquiry === "audit"
                      ? "请核对每步用到的记录、实际字段和判断依据。"
                      : "请核对判断、补证前的条件和实际依据。"
                    : "请核对判断、正文和双方依据是否一致。"}
                未自动采纳。
              </span>
            </div>
          )}
          {live ? (
            <div className="runWait">
              <LoaderCircle size={16} />
              {row.model_target?.host
                ? "正在等待外部接口"
                : "正在本机生成"}{" "}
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
              {row.text || (diagnostic ? row.failure : row.detail)}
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
                    {row.cited.includes(id)
                      ? row.inquiry
                        ? "回答提及"
                        : "回答引用"
                      : "已附材料"}{" "}
                    [{id}]
                    <ArrowUpRight size={12} />
                  </button>
                ) : null;
              })}
            </div>
          )}
          {complete && row.outdated && (
            <div className="revisionWarning">
              {row.memory_outdated ? (
                "引用的记忆已失效，请重新选择有效记录。"
              ) : row.missing_evidence ? (
                "原证据缺失或已撤回，请核对历史记录。"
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
          {complete &&
            !row.outdated &&
            !diagnostic &&
            row.evidence.length > 0 && (
              <div className="referenceHelp">
                {row.quoted_labels?.length > 0 && (
                  <div>
                    原文摘录中的 {row.quoted_labels.join(" ")}{" "}
                    未计作本次材料编号。
                  </div>
                )}
                {row.unmatched.length > 0
                  ? "有编号不在本次材料中 · " +
                    row.unmatched.map((id: number) => "[" + id + "]").join(" ")
                  : checking &&
                      row.addition &&
                      !row.cited.includes(row.addition)
                    ? "回答未标明新增材料编号。"
                    : row.compare && row.cited.length !== row.evidence.length
                      ? "回答未完整标明双方材料编号，请逐条核对。"
                      : !row.cited.length
                        ? "回答未标明可核对的材料编号"
                        : "编号已匹配，结论仍需核对原文"}
              </div>
            )}
          {prior && complete && !row.outdated && row.evidence.length > 0 && (
            <div
              className={
                "basisText" +
                (row.compare || row.inquiry ? " comparisonBasis" : "")
              }
            >
              {refs
                .filter((x) => row.evidence.includes(x.id))
                .map((x) => (
                  <div key={x.id}>
                    <strong>
                      [{x.id}]{" "}
                      {diagnostic
                        ? "新增材料"
                        : row.inquiry
                          ? x.id === row.addition
                            ? checking
                              ? "新增材料"
                              : "补充材料"
                            : "原材料"
                          : row.compare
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
          {row.critique && (
            <p>
              <button
                type="button"
                onClick={() =>
                  document
                    .getElementById("reply-" + row.source_run)
                    ?.scrollIntoView({ block: "center" })
                }
              >
                查看原稿 #{row.critique}
              </button>{" "}
              · {row.source_model} · 已读原稿
              {row.echoed_question && (
                <strong> · 回复与问题相同，未给出审稿意见。</strong>
              )}
            </p>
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
                {row.model_target &&
                  " · " + (row.model_target.host ?? row.model_target.port)}
                {row.temporary && " · 仅本次"}
                {row.model_target &&
                  !live &&
                  (row.reported_model
                    ? " · 服务报告一致"
                    : " · 服务未确认型号")}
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
              !row.memory_ids &&
              !row.inquiry &&
              !row.missing_evidence &&
              row.evidence.length > 0 && (
                <>
                  <button
                    className="revisitButton"
                    onClick={() => revisit("repeat")}
                  >
                    <CornerDownLeft size={13} />
                    {row.outdated ? "用最新证据复问" : "复问核对"}
                  </button>
                  {!row.outdated && row.evidence.length < 3 && (
                    <button
                      className="revisitButton"
                      onClick={() => revisit("compare")}
                    >
                      比较新证据
                    </button>
                  )}
                </>
              )}
            {revisit &&
              !row.outdated &&
              !row.missing_evidence &&
              ((diagnostic && !live) ||
                (row.inquiry === "audit" &&
                  !!row.protocol &&
                  !!row.addition &&
                  (complete || row.status === "incomplete"))) && (
                <button
                  className="probeButton"
                  onClick={() => revisit("diagnose")}
                >
                  {diagnostic ? "再查一步" : "分步核查"}
                </button>
              )}
            {revisit &&
              !row.outdated &&
              !row.missing_evidence &&
              !row.memory_ids &&
              (complete || (judgment && !live)) && (
                <button
                  className="judgeButton"
                  onClick={() => revisit("judgment")}
                >
                  {judgment ? "再核查" : "核查判断"}
                </button>
              )}
            {complete &&
              revisit &&
              !row.memory_ids &&
              !judgment &&
              !diagnostic &&
              !checking &&
              !row.outdated &&
              !row.missing_evidence &&
              row.evidence.length <= 2 && (
                <button
                  className="revisitButton"
                  onClick={() => revisit("inquiry")}
                >
                  {preparing ? "补证后复核" : "检查证据缺口"}
                </button>
              )}
            {!live &&
              !changed &&
              !row.outdated &&
              !row.memory_ids &&
              !row.revisit &&
              !queried &&
              !compared && (
                <button onClick={reuse}>
                  {complete &&
                  !row.echoed_question &&
                  row.text.length <= 1000 ? (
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
