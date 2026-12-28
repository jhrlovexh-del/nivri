import { Research } from "./Research";
import { useState } from "react";
import type { Row } from "./types";
import { ownerRequest } from "./Owner";

const states: Record<string, string> = {
  delivered: "项目已交付",
  pending: "待本人派工",
  ready: "待领取",
  claimed: "处理中",
  submitted: "待复核",
  pass: "待本人验收",
  accepted: "已验收",
  stale: "依据已变更",
  cancelled: "已撤回",
  failed: "未完成",
  format_error: "格式有误",
  expired: "已超时",
  disputed: "来源有争议",
  unknown: "证据不足",
  fail: "复核未通过",
  closed: "已关闭",
};
type Props = {
  meeting: Row;
  projects: Row[];
  members: Row[];
  session: { space: string; token: string };
  send: (cmd: Row) => Promise<void>;
};
export function MeetingTask({
  meeting,
  projects,
  members,
  session,
  send,
}: Props) {
  const [review, setReview] = useState<Row>();
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const task = meeting.task;
  if (task)
    return (
      <section className="profileSummary">
        <strong>
          {task.title} · {task.name} · {states[task.status] ?? "待核对"}
        </strong>
        <p style={{ whiteSpace: "pre-wrap" }}>{task.message}</p>
        {session.space === "personal" &&
          (task.status === "pending" || task.receipt) &&
          projects
            .filter(
              (p) =>
                p.key === task.project &&
                (p.id === task.project_id ||
                  p.research?.meeting === meeting.meeting.key),
            )
            .map((p) => (
              <Research
                key={p.id}
                p={p}
                send={send}
                token={session.token}
                meeting={meeting.meeting.key}
              />
            ))}
        {task.receipt && (
          <p>
            成果回执 #{task.receipt} · {task.result}
          </p>
        )}
      </section>
    );
  if (!projects.length) return <p>有项目后可将决定转为待办。</p>;
  return (
    <details>
      <summary>将决定转为项目待办</summary>
      <form
        className="profileForm"
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          const data = new FormData(e.currentTarget);
          lock(true);
          warn("");
          try {
            if (review) {
              setReview(undefined);
              await send({
                op: "owner_confirm",
                change: review.change,
                permit: review.permit,
              });
            } else {
              const p = projects.find(
                (p) => p.id === Number(data.get("project")),
              )!;
              const change = {
                op: "meeting_task",
                meeting: meeting.meeting.key,
                decision: meeting.decision.id,
                project: p.key,
                expected: p.id,
                role: Number(data.get("role")),
                plan: data.get("plan"),
                criteria: data.get("criteria"),
              };
              const response = await ownerRequest(session, {
                op: "owner_preview",
                change,
              });
              setReview({ ...response, change });
            }
          } catch (e) {
            warn((e as Error).message);
          } finally {
            lock(false);
          }
        }}
      >
        <div hidden={!!review}>
          <label>
            目标项目
            <select name="project" required defaultValue="">
              <option disabled value="">
                选择项目
              </option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title} · {p.version}
                </option>
              ))}
            </select>
          </label>
          <label>
            负责人
            <select name="role" required defaultValue="">
              <option disabled value="">
                选择成员
              </option>
              {members.map((m) => (
                <option key={m.number} value={m.number}>
                  {m.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            执行计划
            <textarea name="plan" required maxLength={400} />
          </label>
          <label>
            验收条件
            <textarea name="criteria" required maxLength={400} />
          </label>
        </div>
        {review && (
          <>
            <strong>
              {review.view.title} · {review.view.version} · {review.view.name}
            </strong>
            <p style={{ whiteSpace: "pre-wrap" }}>{review.view.message}</p>
            <button
              type="button"
              disabled={busy}
              onClick={() => setReview(undefined)}
            >
              返回修改
            </button>
          </>
        )}
        <small>仅写入本机待办，派工需另行确认。</small>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>{review ? "确认生成待办" : "预览待办"}</button>
      </form>
    </details>
  );
}
