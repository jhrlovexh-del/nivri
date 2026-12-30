import type { Row } from "./types";
import "./projectPurpose.css";

export function ProjectDirection({
  context: c,
  locked,
  follow,
}: {
  context: Row;
  locked: boolean;
  follow: (goal: string) => void;
}) {
  return (
    <section className="projectDirection" aria-label="当前项目依据">
      <small>
        {c.name}　·　{c.version}　·　{c.stage}
      </small>
      <div>
        <strong>项目目标</strong>　{c.goal}
      </div>
      {c.job && <div>当前交接 #{c.job}</div>}
      {c.conflicts && (
        <div>
          待核对的记录　{c.conflicts.map((x: number) => "#" + x).join("、")}
        </div>
      )}
      {!!c.updates?.length && (
        <div className="directionAffected">
          {c.updates.map((item: Row) => (
            <div className="selectionEvidence" key={item.number}>
              <strong>任务 #{item.number}</strong>　{item.goal}
              <br />
              <small>
                依据 #{item.source}
                {item.target && " → #" + item.target}
                {item.changed !== null &&
                  "　·　" + item.changed + " 项判断变化"}
              </small>
              {item.problem && <p>{item.problem}</p>}
            </div>
          ))}
        </div>
      )}
      {!!c.evidence_count && (
        <small>
          本版有效证据 {c.evidence_count} 份{"　"}
          {c.evidence_count > 8 ? "最近 8 份　" : ""}
          {c.evidence.map((r: number) => "#" + r).join("、")}
        </small>
      )}
      {!c.updates?.length &&
        c.directive === "inspect" &&
        !c.tool_gap &&
        !c.last &&
        !c.conflicts &&
        !c.job && <div>{c.advice}</div>}
      {c.tool_gap && (
        <details>
          <summary>核对 {c.tool_gap.differences.length} 处差异</summary>
          {c.tool_gap.differences.map((item: Row) => (
            <div key={item.lines.join("-")}>
              第 {item.lines.join("、")} 行　原值 {item.original}　参考{" "}
              {item.reference}
            </div>
          ))}
          <small>仅比较开发组。请先确认单位和统计口径一致。</small>
        </details>
      )}
      {c.suggestion && (
        <button disabled={locked} onClick={() => follow(c.suggestion.goal)}>
          {c.suggestion.title}
        </button>
      )}
      {c.team_suggestion && (
        <button
          disabled={locked}
          onClick={() => follow(c.team_suggestion.goal)}
        >
          {c.team_suggestion.title}
        </button>
      )}
    </section>
  );
}

export function UpdateReceipt({
  rows,
  current,
  select,
  locked,
}: {
  rows: Row[];
  current: number;
  select: (n: number) => void;
  locked: boolean;
}) {
  return (
    <details open className="projectDirection" aria-label="本批复算">
      <summary>本批复算 · {rows.length} 项结果</summary>
      <small>
        下面是本批生成时的对应关系。旧版仅供核对，新版使用前请查看当前状态。
      </small>
      {rows.map((p: Row) => (
        <div className="directionPair" key={p.number}>
          <div>{p.title}</div>
          <div>
            <button disabled={locked} onClick={() => select(p.prior)}>
              原任务 #{p.prior}
            </button>
            <button
              aria-pressed={p.number === current}
              disabled={locked || p.number === current}
              onClick={() => select(p.number)}
            >
              新结果 #{p.number}
            </button>
          </div>
        </div>
      ))}
    </details>
  );
}
