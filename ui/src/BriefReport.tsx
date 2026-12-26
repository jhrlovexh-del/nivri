import type { Row } from "./types";

export function BriefReport({ run, save }: { run: Row; save: () => void }) {
  const body = run.artifact,
    team = body?.team;
  const status: Record<string, string> = {
    running: "正在独立核对",
    blocked: "本次未交付",
    superseded: "原件已变，旧版停用",
    interrupted: "核对中断",
    delivered: "交接简报",
  };
  const last = run.events.filter((e: Row) => e.kind === "request").at(-1);
  return (
    <section
      className="selectionResult briefReport"
      aria-label="交接简报结果"
      aria-live="polite"
    >
      <strong className="selectionDecision">{status[run.status]}</strong>
      <p>{run.goal}</p>
      <p>
        {run.limit
          ? "本机成员 · " +
            run.calls +
            " / " +
            run.limit +
            " 次调用 · " +
            run.reworks +
            " 次返工"
          : "本机逐行对照 · 未调用模型"}
      </p>
      {run.reason && <p className="selectionIssue">{run.reason}</p>}
      {!body && run.status === "running" && (
        <p>{last?.stage ?? "整理原件"}。两份独答收齐前各自保密。</p>
      )}
      {body && (
        <>
          <p className="selectionIssue">
            {body.open.length
              ? "待查事项　" + body.open.join("、")
              : "未发现字面差异。仍需核实来源。"}
          </p>
          {team && (
            <div className="selectionEvidence">
              <strong>
                {team.dispute ? "保留不同意见" : "双方优先项一致"}
              </strong>
              {[team.author, team.critic].map((item: Row, i: number) => (
                <p key={i}>
                  {i ? "独立核对" : "主笔"} · 席位 {item.role}　{item.field}　
                  {item.action}（{item.cite}）
                </p>
              ))}
              <p>
                复核主笔建议　{team.review.verdict} · {team.review.cite}
              </p>
            </div>
          )}
          <p>
            同文不证明独立来源，表述不同也不一定矛盾。以下是两份证据的原文。
          </p>
          {body.origins && (
            <details>
              <summary>核对提交与清单</summary>
              <p>仅核对静态声明。未安装依赖、运行项目或验证兼容性。</p>
              {body.origins.map((origin: Row | null, i: number) =>
                origin ? (
                  <p key={i}>
                    证据 #{body.sources[i]} · {origin.files.join("、")}
                    <br />
                    <code style={{ overflowWrap: "anywhere" }}>
                      {origin.commit}
                    </code>
                  </p>
                ) : null,
              )}
            </details>
          )}
          {body.rows.map((row: Row) => (
            <div className="selectionEvidence" key={row.key}>
              <strong>
                {row.field} · {row.state}
              </strong>
              {row.quotes.map((q: Row | null, i: number) => (
                <div key={i} className="briefLine">
                  <small>
                    证据 #{body.sources[i]}
                    {q ? "　第 " + q.line + " 行 · " + q.key : "　未列出此项"}
                  </small>
                  {q && <p>{q.quote}</p>}
                </div>
              ))}
            </div>
          ))}
          <details>
            <summary>分工与回件依据</summary>
            <ol>
              {body.graph.map((step: Row, i: number) => (
                <li key={i}>
                  {step.role ? "席位 " + step.role : "程序"}　{step.job}
                </li>
              ))}
            </ol>
            {team && (
              <>
                {team.first.map((r: Row) => (
                  <p key={r.receipt}>
                    席位 {r.role} · 独答 #{r.receipt}　
                    {r.error || r.answer.field + " · " + r.answer.cite}
                  </p>
                ))}
                <p>
                  主笔 #{team.author.receipt}，独立核对 #{team.critic.receipt}
                  ，复核 #{team.review.receipt}。
                </p>
              </>
            )}
          </details>
          <button onClick={save}>保存交接简报</button>
        </>
      )}
    </section>
  );
}
