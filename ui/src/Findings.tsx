import { useState } from "react";
import type { Row } from "./types";

const verdicts: Record<string, string> = {
  keep: "保留原判断",
  change: "采用修正",
  different: "条件不同",
  defer: "待补证据",
};

export function Findings({
  rows,
  send,
}: {
  rows?: Row[];
  send: (cmd: Row) => Promise<void>;
}) {
  const [failure, warn] = useState("");
  const [busy, setBusy] = useState(false);
  if (!rows?.length) return null;
  const active = rows.filter(
    (f) => !f.expired && (!f.resolution || f.resolution.outcome === "defer"),
  );
  const current = active.at(-1);
  return (
    <details className="localFindings">
      <summary>
        {current ? current.issue : "查看已处理或已失效的核对记录"}
      </summary>
      {[...rows].reverse().map((f) => (
        <article key={f.id}>
          <strong>
            本机核对 · #{f.id}{" "}
            {f.expired
              ? "原依据已失效"
              : f.timing === "after_decision"
                ? "决定后复查"
                : f.timing === "requested"
                  ? "指令包含反驳要求"
                  : f.reveal
                    ? "意见揭示后发现"
                    : ""}
          </strong>
          <p>
            {current?.id !== f.id && f.issue} {f.impact}
          </p>
          <p>
            {f.check} {f.alternative}
          </p>
          <details>
            <summary>
              依据 {f.refs.map((i: number) => "#" + i).join("、")}
            </summary>
            <p>
              {f.at} {f.reveal && " · 揭示 #" + f.reveal}{" "}
              {f.decision_event && " · 决定 #" + f.decision_event}
            </p>
            {f.basis?.map((b: Row, i: number) => (
              <p key={i}>
                #{b.source} · {b.basis === "computed" ? "按原数据复算 · " : ""}
                {b.line} {b.assumption && " · 核对条件 " + b.assumption}
              </p>
            ))}
            {f.cases?.map((c: Row) => (
              <p key={c.cause}>
                {c.against}。{c.next}。
                {c.support?.row &&
                  "第 " +
                    c.support.row +
                    " 行，预测 " +
                    c.support.predicted +
                    "，观测 " +
                    c.support.actual}
              </p>
            ))}
            {f.context?.alternatives?.map((h: Row) => (
              <p key={h.name}>
                {h.name} ·{" "}
                {h.counter
                  ? "第 " +
                    h.reference +
                    " 行与第 " +
                    h.counter +
                    " 行不能同时解释"
                  : "与 " + h.observed + " 行相符，原因尚未证实"}
              </p>
            ))}
            {f.context?.audit && (
              <p>
                独立算式检查 {f.context.audit.checked} 行，偏差{" "}
                {f.context.audit.errors.length} 行。
              </p>
            )}
            {f.context?.task && <p>任务 #{f.context.task}</p>}
          </details>
          {f.resolution && f.resolution.outcome !== "defer" ? (
            <p>
              {verdicts[f.resolution.outcome]} · {f.resolution.reason}
            </p>
          ) : (
            !f.expired && (
              <form
                className="profileForm"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (busy) return;
                  setBusy(true);
                  const data = new FormData(e.currentTarget);
                  try {
                    await send({
                      op: "finding_resolve",
                      finding: f.id,
                      outcome: data.get("outcome"),
                      reason: data.get("reason"),
                    });
                  } catch (err) {
                    warn((err as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <select
                  aria-label="核对结论"
                  name="outcome"
                  required
                  defaultValue=""
                >
                  <option value="">记录本人判断</option>
                  {Object.entries(verdicts).map(([v, title]) => (
                    <option key={v} value={v}>
                      {title}
                    </option>
                  ))}
                </select>
                <input
                  aria-label="判断依据"
                  placeholder="依据或下一步"
                  required
                  name="reason"
                  maxLength={800}
                />
                <button type="submit" disabled={busy}>
                  记录判断
                </button>
              </form>
            )
          )}
        </article>
      ))}
      {failure && <p role="alert">{failure}</p>}
    </details>
  );
}
