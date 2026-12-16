import { useEffect, useRef, useState } from "react";
import { ArrowRight, RefreshCw, X } from "lucide-react";
import { ownerRequest, type Review } from "./Owner";
import { MemoryPicker } from "./References";
import "./handoff.css";

type Row = Record<string, any>;
type Props = {
  space: string;
  token: string;
  project: Row;
  note: Row;
  people: Row[];
  jobs: Row[];
  pending: boolean;
  send: (cmd: Row) => Promise<void>;
  refresh: () => Promise<void>;
  reuse: (text: string) => void;
};
const labels: Record<string, string> = {
  ready: "待领取",
  claimed: "已领取，待答复",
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
  const active = status === "ready" || status === "claimed";
  const assignable =
    pending &&
    project.id === note.project_id &&
    (!job ||
      ["expired", "cancelled", "failed", "stale", "fail", "unknown"].includes(
        status,
      ));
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
    <div className="handoff">
      {job && (
        <div className="jobSummary" aria-live="polite">
          <strong>
            {job.parent ? "复核" : "执行"} #{job.id} · {job.name}
          </strong>
          <span>{labels[status]}</span>
          {active && (
            <small>
              {new Date(job.deadline).toLocaleTimeString("zh-CN", {
                hour12: false,
              })}{" "}
              截止
            </small>
          )}
        </div>
      )}
      {jobs.length > 0 && (
        <details
          key={job?.id + status}
          open={
            review ||
            status === "pass" ||
            status === "accepted" ||
            status === "unknown" ||
            status === "fail"
          }
        >
          <summary>查看派工与回执</summary>
          {jobs.map((j) => (
            <div className="jobReply" key={j.id}>
              <small>
                #{j.id} · {j.parent ? "复核 #" + j.parent : "执行"} · {j.name} ·{" "}
                {j.version} · {new Date(j.at).toLocaleString("zh-CN")}
              </small>
              {j.memory_ids.length > 0 && (
                <small>
                  选入记录{" "}
                  {j.memory_ids.map((id: number) => "M" + id).join("、")}
                </small>
              )}
              {j.reply ? (
                <>
                  <small>
                    {j.matched ? "Orca 会话已匹配" : "本地成员回报"} #
                    {j.reply.id} ·{" "}
                    {j.reply.result === "done"
                      ? "已答复"
                      : j.reply.result === "pass"
                        ? "成员判为通过"
                        : labels[j.reply.result]}
                  </small>
                  <div>{j.reply.text}</div>
                  {j.review_budget && (
                    <small>本人另选依据 M{j.review_budget}</small>
                  )}
                  {j.reply.stated_limit != null && (
                    <small>答复声称的上限　{j.reply.stated_limit} 分钟</small>
                  )}
                  {j.reply.planned_minutes != null && (
                    <small>计划用时　{j.reply.planned_minutes} 分钟</small>
                  )}
                  {j.budget_check && (
                    <div className="budgetVerdict">
                      {
                        (
                          {
                            withheld: "未另选时间依据，预算待核实",
                            unverified: "缺少复核人标注的上限或用时，暂缓验收",
                            wrong_limit: "答复中的上限与已确认预算不符",
                            over_budget: "计划用时超过已确认上限",
                            consistent: "复核人标注的数值符合预算",
                          } as Row
                        )[j.budget_check]
                      }
                    </div>
                  )}
                  {j.reply.counterexample && (
                    <div>反例 · {j.reply.counterexample}</div>
                  )}
                </>
              ) : (
                <small>{labels[j.status]} · 无答复</small>
              )}
              {j.accepted && <small>本人验收 #{j.accepted}</small>}
            </div>
          ))}
        </details>
      )}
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
        {status === "unknown" && (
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
          仅在本机等候成员领取和回报。撤回会拒收后续答复，已读内容无法收回。
        </small>
      )}
      {error && <div role="alert">{error}</div>}
      {open && (
        <Prepare
          {...props}
          close={() => show(undefined)}
          source={open === "review" ? job : undefined}
        />
      )}
    </div>
  );
}

function Prepare({
  space,
  token,
  project,
  note,
  people,
  send,
  source,
  close,
}: Props & { source?: Row; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [reviewer, choose] = useState(0);
  const [share, setShare] = useState(false);
  const [selected, select] = useState<number[]>([]);
  const [preview, setPreview] = useState<Review>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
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
        close();
      } else {
        const change = source
          ? {
              op: "handoff_review",
              job: source.id,
              reviewer,
              ...(share ? { budget_id: source.source_budget } : {}),
            }
          : {
              op: "handoff",
              key: project.key,
              expected: project.id,
              note: note.id,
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
              : "交给 " + people.find((m) => m.number === note.role)?.name}
        </h2>
        <button disabled={busy} aria-label="关闭派工" onClick={close}>
          <X size={18} />
        </button>
      </div>
      <small>
        {project.title} · {project.version} · 待办 #{note.id}
      </small>
      {preview ? (
        <>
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
          <div className="jobText">{note.message}</div>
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
                      onChange={(e) => setShare(e.target.checked)}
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
              role={note.role}
              selected={selected}
              change={select}
              busy={busy}
            />
          )}
        </>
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
        <button disabled={busy || (!!source && !reviewer)} onClick={submit}>
          {preview ? "确认开放领取" : "预览派工"}
        </button>
      </div>
    </dialog>
  );
}
