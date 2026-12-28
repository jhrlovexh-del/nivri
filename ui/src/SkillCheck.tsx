import type { Row } from "./types";

export function ClaimReview({ skill }: { skill: Row }) {
  const conflicts: Row[] = skill.claim_conflicts || [];
  if (!conflicts.length) return null;
  return (
    <section className="budgetInfo">
      <strong>请复核这份申报</strong>
      {conflicts.map((item, index) => (
        <p key={index}>
          {item.field === "unknown"
            ? "缺少可核对的任务或证据编号。"
            : `第 ${item.first} 与第 ${item.again} 条的${item.field === "task" ? "任务" : "证据"}编号重复。`}
        </p>
      ))}
      <p>请对照原件核实是否为两次独立使用。原申报已保留。</p>
    </section>
  );
}

export function SkillCheck({
  skill,
  state,
  act,
}: {
  skill: Row;
  state: Row;
  act: (o: Row) => void;
}) {
  const run = state.skill_runs.find((r: Row) => r.id === skill.run);
  const plan = [...state.skill_plans]
    .reverse()
    .find((p: Row) => p.skill === skill.tool_record);
  const candidates = state.handoffs.filter(
    (h: Row, i: number, all: Row[]) =>
      h.role === skill.role &&
      h.status === "format_error" &&
      h.format_check?.syntax &&
      !all.slice(i + 1).some((x) => x.note === h.note),
  );
  const common = { key: skill.key, role: skill.role };
  return (
    <>
      <h3>
        {skill.current ? "申报" : "历史申报"} S{skill.reported_stage}
      </h3>
      {skill.current && (
        <p>
          {skill.verified_stage === 4
            ? "程序核验 S4 · 跨项目交付与独立验收"
            : skill.verified_stage === 3
              ? "程序核验 S3 · 本机字段检查"
              : skill.verification === "recheck"
                ? "原核验已失效，请重新检查"
                : "尚无可复核的程序凭据"}
          {skill.stage === 4 && skill.verified_stage !== 4
            ? "。真实任务原件尚未核实。"
            : ""}
        </p>
      )}
      <ClaimReview skill={skill} />
      {skill.can_replay && (
        <section className="skillCheck">
          <strong>本机对照</strong>
          <p>
            比较仅检查语法和同时检查字段的结果。使用原反例和合成变式，不投递、不启用工具。
          </p>
          {candidates.length ? (
            candidates.map((x: Row) => (
              <button
                className="small"
                key={x.id}
                onClick={() =>
                  act({
                    ...common,
                    op: "skill_freeze",
                    expected: skill.id,
                    source: x.id,
                  })
                }
              >
                固定反例 #{x.id} · {x.project}
              </button>
            ))
          ) : (
            <p>需要本成员仍有效的字段错误回执。</p>
          )}
          {plan && (
            <>
              <p>
                方案 #{plan.id} · 来源 #{plan.source} ·{" "}
                {plan.until.slice(0, 10)} 到期
              </p>
              <button
                className="small"
                onClick={() =>
                  act({ ...common, op: "skill_trial", plan: plan.id })
                }
              >
                运行本机对照
              </button>
            </>
          )}
          {run && (
            <div className="trialResult">
              <p>
                最近一次 · 方案 #{run.plan} ·{" "}
                {run.results.decision === "review" ? "待独立复核" : "已拒绝"}
              </p>
              <p>
                {run.results.cases} 个输入中含 {run.results.held_out}{" "}
                个保留变式。误判 {run.results.baseline_errors} →{" "}
                {run.results.candidate_errors}。
                {run.results.rollback_ok ? "已复跑原方法" : "回退结果不一致"}。
              </p>
              <details>
                <summary>核对样本与结果</summary>
                <p>
                  程序 {run.tool_sha256.slice(0, 12)} · 样本{" "}
                  {run.sample_sha256.slice(0, 12)}
                </p>
                {run.results.outcomes.map((r: Row) => (
                  <div key={r.index}>
                    #{r.index} · 应{r.expected ? "接受" : "拒绝"} ·{" "}
                    {r.baseline ? "接受" : "拒绝"} →{" "}
                    {r.candidate ? "接受" : "拒绝"}
                  </div>
                ))}
              </details>
            </div>
          )}
        </section>
      )}
    </>
  );
}
