import { useEffect, useRef, useState } from "react";
import { ArrowRight, RefreshCw, X } from "lucide-react";
import { ownerRequest, type Review } from "./Owner";
import { MemoryPicker } from "./References";
import { Verdict, Lesson, Suggestions } from "./ReviewTrace";
import "./handoff.css";

type Row = Record<string, any>;
type Props = {
  space: string;
  token: string;
  project: Row;
  note: Row;
  people: Row[];
  jobs: Row[];
  lessons: Row[];
  pending: boolean;
  send: (cmd: Row) => Promise<void>;
  refresh: () => Promise<void>;
  reuse: (text: string) => void;
};
const labels: Record<string, string> = {
  ready: "待领取",
  claimed: "已领取，待答复",
  format_error: "回信格式未通过",
  expired: "已超时",
  cancelled: "已撤回",
  failed: "执行失败",
  stale: "依据已变化，原授权失效",
  closed: "已结束",
  submitted: "已答复，待独立复核",
  fail: "复核未通过",
  pass: "复核通过，待本人验收",
  unknown: "复核证据不足",
  accepted: "本人已验收",
};

export function Handoff(props: Props) {
  const {
    space,
    token,
    project,
    note,
    people,
    jobs,
    pending,
    send,
    refresh,
    reuse,
  } = props;
  const job = jobs.at(-1);
  const status = job?.status;
  const review = status === "submitted";
  const author = job?.parent ? jobs.find((j) => j.id === job.parent) : job;
  const showReply =
    job?.reply && !["stale", "cancelled", "closed"].includes(status);
  const relevant = props.lessons.filter(
    (h) =>
      h.note === note.id ||
      jobs.some(
        (j) => j.lesson?.source === h.source || h.failures.includes(j.id),
      ),
  );
  const active = status === "ready" || status === "claimed";
  const assignable =
    pending &&
    project.id === note.project_id &&
    (!job ||
      [
        "format_error",
        "expired",
        "cancelled",
        "failed",
        "stale",
        "fail",
        "unknown",
      ].includes(status));
  const [open, show] = useState<"assign" | "review">();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  async function perform(f: () => Promise<void>) {
    warn("");
    lock(true);
    try {
      await f();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      lock(false);
    }
  }
  if (!job && !assignable)
    return <small>{pending ? "项目已更新，请另建待办" : "已处理"}</small>;
  return (
    <div className="handoff" data-status={status || "draft"}>
      {job && (
        <div className="jobSummary" aria-live="polite">
          <span className="jobState">
            {status === "format_error" && job.format_check?.fields === false
              ? "回信字段未通过"
              : labels[status]}
          </span>
          {active && (
            <span>
              {job.name} ·{" "}
              {job.mode === "orca" && "仅限 Orca " + job.recipient + " · "}{" "}
              {new Date(job.deadline).toLocaleTimeString("zh-CN", {
                hour12: false,
              })}{" "}
              截止
            </span>
          )}
        </div>
      )}
      {job?.accepted && status === "stale" && (
        <div className="metaLine">
          曾由本人验收 · #{job.accepted}。历史回执仍在，不能直接复用。
        </div>
      )}
      {job?.awaiting_mail && (
        <div className="metaLine">
          Orca 已登记投递，尚未核实回信。若等待超时，请在原终端用 --resume-here
          核对，不要重发。
        </div>
      )}
      {showReply && job?.format_error && (
        <div className="parseIssue">
          {job.format_error} 原回信已保留。可重新派工，没有自动重发。
        </div>
      )}
      {showReply && <Verdict job={job} author={author!} />}
      <div className="jobActions">
        {(assignable || review) && (
          <button
            disabled={busy}
            onClick={() => show(review ? "review" : "assign")}
          >
            {review ? "选择复核人" : job ? "重新派工" : "准备派工"}{" "}
            <ArrowRight size={14} />
          </button>
        )}
        {status === "unknown" &&
          pending &&
          (!!job?.source_budget || !job?.budget_review) && (
            <button disabled={busy} onClick={() => show("review")}>
              补充复核
            </button>
          )}
        {active && (
          <button disabled={busy} onClick={() => perform(refresh)}>
            <RefreshCw size={13} />
            刷新进度
          </button>
        )}
        {status === "pass" && (
          <button
            disabled={busy}
            onClick={() =>
              perform(() => send({ op: "handoff_accept", job: job!.id }))
            }
          >
            本人验收并完成待办
          </button>
        )}
        {status === "accepted" && (
          <button
            disabled={busy}
            onClick={() =>
              perform(async () => {
                const result = await ownerRequest(
                  { space, token },
                  { op: "handoff_reuse", job: job!.id },
                );
                reuse(result.text);
              })
            }
          >
            带入新草稿
          </button>
        )}
        {(active || review || status === "pass") && (
          <button
            disabled={busy}
            onClick={() =>
              perform(() => send({ op: "handoff_stop", job: job!.id }))
            }
          >
            撤回派工
          </button>
        )}
      </div>
      {active && (
        <small>
          {status === "ready"
            ? "仅开放本机领取，尚未收到领取回执。"
            : "成员已领取，等待回报。"}
          撤回会拒收后续答复，已读内容无法收回。
        </small>
      )}
      {relevant.map((h) => (
        <Lesson
          hint={h}
          act={(d) => perform(() => send(d))}
          key={h.source}
          busy={busy}
          change={() =>
            perform(() =>
              send({
                op: "lesson_switch",
                source: h.source,
                expected: h.revision,
                enabled: !h.enabled,
              }),
            )
          }
        />
      ))}
      {jobs.length > 0 && (
        <details className="jobLog" key={job?.id + status}>
          <summary>查看派工与回执 · {jobs.length}</summary>
          {jobs.map((j) => (
            <div key={j.id} className="jobReply">
              <small>
                #{j.id} · {j.parent ? "复核 #" + j.parent : "执行"} · {j.name} ·{" "}
                {j.version} · {new Date(j.at).toLocaleString("zh-CN")}
              </small>
              {j.binding_id && (
                <small>
                  档案 #{j.member_id} · 绑定 #{j.binding_id} ·{" "}
                  {j.mode === "orca" ? "Orca " + j.recipient : "本机领取"}
                </small>
              )}
              {!!j.memory_ids.length && (
                <small>
                  选入记录{" "}
                  {j.memory_ids.map((id: number) => "M" + id).join("、")}
                </small>
              )}
              {j.lesson && (
                <small>
                  试用提示 #{j.lesson.source} · {j.lesson.text}
                </small>
              )}
              {j.reply ? (
                <>
                  <small>
                    {j.matched ? "Orca 会话已匹配" : "本地成员回报"} #
                    {j.reply.id} ·{" "}
                    {j.reply.result === "pass"
                      ? "成员判为通过"
                      : j.reply.result === "done"
                        ? "已答复"
                        : labels[j.reply.result]}
                  </small>
                  <div>{j.reply.text}</div>
                  {j.reply.counterexample && (
                    <div>反例 · {j.reply.counterexample}</div>
                  )}
                  {j.review_budget && (
                    <small>本人另选依据 M{j.review_budget}</small>
                  )}
                  {j.reply.stated_limit != null && (
                    <small>复核标注上限 {j.reply.stated_limit} 分钟</small>
                  )}
                  {j.reply.planned_minutes != null && (
                    <small>复核标注用时 {j.reply.planned_minutes} 分钟</small>
                  )}
                  {j.budget_review?.reasons.map((r: string) => (
                    <small key={r}>{r}</small>
                  ))}
                </>
              ) : (
                <small>{labels[j.status]} · 无答复</small>
              )}
              {j.accepted && (
                <small>
                  本人验收 #{j.accepted}
                  {j.status !== "accepted" ? " · 已失效" : ""}
                </small>
              )}
            </div>
          ))}
        </details>
      )}
      {error && <div role="alert">{error}</div>}
      {open && (
        <Prepare
          {...props}
          close={() => show(undefined)}
          previousJSON={author?.json_object}
          previousFields={author?.json_fields}
          source={open === "review" ? job : undefined}
        />
      )}
    </div>
  );
}

export function Prepare({
  space,
  token,
  project,
  note,
  people,
  send,
  source,
  close,
  lessons,
  previousJSON,
  previousFields,
  compose,
}: Pick<
  Props,
  "space" | "token" | "project" | "people" | "note" | "send" | "lessons"
> & {
  source?: Row;
  previousJSON?: boolean;
  previousFields?: string;
  close: () => void;
  compose?: { edit: (val: string) => void; created: () => void };
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [recipient, setRecipient] = useState<number>(note.role);
  const [lesson, selectLesson] = useState<number>();
  const [reviewer, choose] = useState(0);
  const [jsonObject, setJSON] = useState(!!previousJSON && !source);
  const [fields, setFields] = useState(previousFields ?? "");
  const [share, setShare] = useState(false);
  const [selected, select] = useState<number[]>([]);
  const [preview, setPreview] = useState<Review>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const eligible = lessons.filter(
    (h) =>
      h.enabled &&
      (h.code !== "json" || jsonObject) &&
      (h.code !== "fields" || (jsonObject && fields.trim())) &&
      h.review === !!source &&
      (!h.budget ||
        (source
          ? share && source.source_budget === h.budget
          : selected.includes(h.budget))),
  );
  const chosen = eligible.some((h) => h.source === lesson) ? { lesson } : {};
  const available = people.filter(
    (m) =>
      ![note.role, project.owner, ...project.contributors].includes(m.number),
  );
  const permit = useRef<string | undefined>(undefined);
  const cancel = () => {
    if (permit.current) {
      void ownerRequest(
        { space, token },
        { op: "owner_cancel", permit: permit.current },
      ).catch(() => {});
      permit.current = undefined;
    }
  };
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => {
      el.close();
      cancel();
    };
  }, []);
  async function submit() {
    lock(true);
    warn("");
    try {
      if (preview) {
        await send({
          op: "owner_confirm",
          permit: preview.permit,
          change: preview.change,
        });
        permit.current = undefined;
        compose?.created();
        close();
      } else {
        const change = source
          ? {
              op: "handoff_review",
              job: source.id,
              reviewer,
              ...chosen,
              ...(share ? { budget_id: source.source_budget } : {}),
            }
          : {
              ...chosen,
              ...(jsonObject ? { json_object: true } : {}),
              ...(jsonObject && fields.trim()
                ? { json_fields: fields.trim() }
                : {}),
              ...(compose
                ? {
                    op: "handoff_draft",
                    role: recipient,
                    message: note.message.trim(),
                  }
                : { op: "handoff", note: note.id }),
              key: project.key,
              expected: project.id,
              memory_ids: selected,
            };
        const p = await ownerRequest(
          { space, token },
          { op: "owner_preview", change },
        );
        permit.current = p.permit;
        if (!dialog.current?.open) {
          cancel();
          return;
        }
        setPreview({ ...p, change });
        dialog.current.scrollTop = 0;
      }
    } catch (e) {
      cancel();
      setPreview(undefined);
      warn((e as Error).message);
    } finally {
      lock(false);
    }
  }
  return (
    <dialog
      className="jobDialog"
      ref={dialog}
      aria-label="核对派工"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="jobTitle">
        <h2>
          {preview
            ? "确认交给 " + preview.view.name
            : source
              ? "选择独立复核人"
              : compose
                ? "安排任务"
                : "交给 " + people.find((m) => m.number === note.role)?.name}
        </h2>
        <button disabled={busy} aria-label="关闭派工" onClick={close}>
          <X size={18} />
        </button>
      </div>
      <small>
        {project.title} · {project.version}
        {compose ? " · 确认后才建立待办" : " · 待办 #" + note.id}
      </small>
      {preview ? (
        <>
          {preview.view.job.binding_id && (
            <p>
              绑定 #{preview.view.job.binding_id} ·{" "}
              {preview.view.job.mode === "orca"
                ? "仅限转交给 Orca " +
                  preview.view.job.recipient +
                  "，需另行核对，尚未发送"
                : "仅限本机领取"}
            </p>
          )}
          <h3>本次可领取的完整内容</h3>
          <div className="jobText">{preview.view.message}</div>
          <div>
            请在 5 分钟内确认。成员须在{" "}
            {new Date(preview.view.job.deadline).toLocaleString("zh-CN")}{" "}
            前领取并回报。答复可能复述所选内容。
          </div>
        </>
      ) : (
        <>
          {compose ? (
            <div className="draftEditor">
              <label>
                交给谁
                <select
                  aria-label="任务成员"
                  value={recipient}
                  disabled={busy}
                  onChange={(e) => {
                    setRecipient(Number(e.target.value));
                    select([]);
                    selectLesson(undefined);
                  }}
                >
                  {people.map((m) => (
                    <option key={m.id} value={m.number}>
                      {m.name} · {m.lens_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                任务与验收要求
                <textarea
                  aria-label="任务与验收要求"
                  autoFocus
                  maxLength={1000}
                  value={note.message}
                  disabled={busy}
                  onChange={(e) => compose.edit(e.target.value)}
                  placeholder="希望交付什么？需要哪些证据？"
                />
              </label>
            </div>
          ) : (
            <div className="jobText">{note.message}</div>
          )}
          {source ? (
            <>
              <label>
                复核人
                <select
                  aria-label="复核人"
                  value={reviewer}
                  disabled={busy}
                  onChange={(e) => {
                    choose(Number(e.target.value));
                    setShare(false);
                    selectLesson(undefined);
                  }}
                >
                  <option value={0}>请选择其他成员</option>
                  {available.map((m) => (
                    <option key={m.id} value={m.number}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
              <div>
                {available.length
                  ? "默认只提供任务和成员答复。请检查答复中是否包含不宜共享的内容。"
                  : "暂无合适成员。主责、作者和实施人不能复核本任务。"}
              </div>
              {source.source_budget && (
                <section className="referencePicker">
                  <label className="memoryOption">
                    <input
                      type="checkbox"
                      checked={share}
                      disabled={!reviewer || busy}
                      onChange={(e) => {
                        setShare(e.target.checked);
                        selectLesson(undefined);
                      }}
                    />
                    <span>本次另选项目时间上限 M{source.source_budget}</span>
                  </label>
                  <small>
                    未选时，复核人无法单凭作者答复确认预算。其他记忆不会随任务转交。
                  </small>
                </section>
              )}
            </>
          ) : (
            <MemoryPicker
              space={space}
              token={token}
              project={project}
              key={recipient}
              role={recipient}
              selected={selected}
              change={(ids) => {
                select(ids);
                selectLesson(undefined);
              }}
              busy={busy}
            />
          )}
        </>
      )}
      {!preview && !source && (
        <label className="answerFormat">
          <input
            type="checkbox"
            checked={jsonObject}
            disabled={busy}
            onChange={(e) => {
              setJSON(e.target.checked);
              selectLesson(undefined);
              warn("");
            }}
          />
          要求单行 JSON 对象 <span>用于程序读取</span>
        </label>
      )}
      {!preview && !source && jsonObject && (
        <div className="fieldContract">
          <label>
            约定字段和类型（可选）
            <input
              value={fields}
              disabled={busy}
              maxLength={480}
              placeholder="total:int, ok:bool, why:text"
              onChange={(e) => {
                setFields(e.target.value);
                selectLesson(undefined);
                warn("");
              }}
            />
          </label>
          <small>
            留空只查格式。最多 12 项，用英文逗号隔开。int 是整数，bool
            是真假值，text 是非空文字。 加 ? 允许空值，如
            total:int?。每项都要有，不能多填。
          </small>
        </div>
      )}
      {!preview && (
        <Suggestions
          hints={eligible}
          picked={lesson}
          select={selectLesson}
          busy={busy}
        />
      )}
      <div className="jobNotice">
        只开放一次本机领取。不会自动唤醒 Bot 或向外发送。
      </div>
      {error && <div role="alert">{error}</div>}
      <div className="jobFooter">
        <button
          disabled={busy}
          onClick={() => {
            if (preview) {
              cancel();
              setPreview(undefined);
            } else close();
          }}
        >
          {preview ? "返回修改" : "取消"}
        </button>
        <button
          disabled={
            busy ||
            (!!source && !reviewer) ||
            (!!compose && !note.message.trim())
          }
          onClick={submit}
        >
          {preview ? "确认开放领取" : "预览派工"}
        </button>
      </div>
    </dialog>
  );
}
