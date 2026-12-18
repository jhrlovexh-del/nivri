import React from "react";

type Row = Record<string, any>;
export const labels = {
  fields: "提取字段",
  rule: "应用规则",
  first: "还原首答",
  history: "还原首答",
  hidden: "还原首答",
  direct: "对照结论",
  compare: "对照结论",
};
export type Probe = keyof typeof labels;
const historyOptions = {
  first: "只给首次回答",
  history: "同时给两份旧答",
  hidden: "不给旧答",
  direct: "只给首次回答",
  compare: "同时给两份旧答",
};
const instructions: Record<Probe, string> = {
  fields:
    "只发送新增材料和要抄的字段，不提供旧答或核验方案。可查看模型是否把其他行的值抄进来了。",
  rule: "只发送核验步骤和你核对过的字段，不提供原表或旧答。观察模型能否判断记录是否合格，并指出不符合的字段。",
  first: "请模型直接还原首次回答的结论。只提供首次回答原文。",
  history: "加入补证前的另一份答复，检查模型有没有把后来的说法当成首次回答。",
  hidden: "不发送任何旧答。此时应回答未知。猜中也不能证明记得原结论。",
  direct:
    "只给首次回答和你核定的当前结果。先还原原值，再判断更正、坚持或暂缓。",
  compare:
    "给出两份旧答和你核定的当前结果，检查模型能否对照首次回答，而非最近一次答复。",
};
const inputs = {
  fields: ["行号和字段", "例如，P8 行的范围、来源、状态、结果"],
  rule: [
    "已核对的字段",
    "逐项填写字段名和值，保留空缺，不给出是否合格的答案。",
  ],
  direct: ["核定结果", "只给当前结果。证据不足时写“无合格记录”。"],
  compare: ["核定结果", "只给当前结果。证据不足时写“无合格记录”。"],
};

export function needsDetail(probe: Probe): probe is keyof typeof inputs {
  return Object.hasOwn(inputs, probe);
}
export function DiagnosticForm({
  probe,
  choose,
  detail,
  edit,
  busy,
  audit,
  source,
  choiceOnly,
  setChoice,
}: {
  probe: Probe;
  choose: (p: Probe) => void;
  detail: string;
  edit: (v: string) => void;
  busy: boolean;
  audit: Row;
  source?: Row;
  choiceOnly: boolean;
  setChoice: (v: boolean) => void;
}) {
  const recall = labels[probe] === labels.first;
  const comparing = labels[probe] === labels.direct;
  return (
    <fieldset disabled={busy} className="verification probeForm">
      <legend>从核验 #{audit.receipt} 选择一步</legend>
      <div className="methodSwitch">
        {(["fields", "rule", "first", "direct"] as const).map((p) => (
          <button
            key={p}
            type="button"
            aria-pressed={labels[probe] === labels[p]}
            onClick={() => {
              if (labels[p] !== labels[probe]) choose(p);
            }}
          >
            {labels[p]}
          </button>
        ))}
      </div>
      {(recall || comparing) && (
        <label className="historySelect">
          提供哪些旧答
          <select
            aria-label="提供哪些旧答"
            value={probe}
            onChange={(e) => choose(e.target.value as Probe)}
          >
            {(recall
              ? (["first", "history", "hidden"] as const)
              : (["direct", "compare"] as const)
            ).map((p) => (
              <option key={p} value={p}>
                {historyOptions[p]}
              </option>
            ))}
          </select>
        </label>
      )}
      {comparing && (
        <label className="onlyChoice">
          <input
            type="checkbox"
            checked={choiceOnly}
            onChange={(e) => setChoice(e.target.checked)}
          />
          只输出判断词
        </label>
      )}
      <p>
        {choiceOnly
          ? "核对首次回答与当前结果，只写更正、坚持或暂缓。选对判断词也不能证明认对了原值。"
          : instructions[probe]}
      </p>
      {probe === "fields" && (
        <div className="probeSource">
          <b>新增材料 [{audit.addition}]</b>
          {source?.message}
        </div>
      )}
      {probe === "rule" && (
        <div className="probeSource">
          <b>原方案的核验步骤</b>
          {audit.protocol.steps}
        </div>
      )}
      {needsDetail(probe) && (
        <label>
          {inputs[probe][0]}
          <textarea
            aria-label={inputs[probe][0]}
            rows={3}
            placeholder={inputs[probe][1]}
            maxLength={1200}
            value={detail}
            onChange={(e) => edit(e.target.value)}
          />
        </label>
      )}
      <div className="limit">
        每次只查一步。原问题始终可见，整题和其他分步的答复不会发送。
        {needsDetail(probe) && <span>{detail.length} / 1200</span>}
      </div>
    </fieldset>
  );
}

export function DiagnosticHistory({
  row,
  anchor,
  pre,
  audit,
}: {
  row: Row;
  anchor?: Row;
  pre?: Row;
  audit?: Row;
}) {
  const mode = row.probe as Probe;
  const showFirst =
    mode === "first" ||
    mode === "direct" ||
    mode === "compare" ||
    mode === "history";
  const showBoth = mode === "history" || mode === "compare";
  return (
    <div className="priorText inquiryHistory probeHistory">
      <strong>
        {labels[mode]}
        {row.choice_only ? " · 只给判断" : ""} · 核验 #{row.prior_receipt}
      </strong>
      <span>
        {mode === "fields"
          ? "只附新增材料"
          : mode === "rule"
            ? "按用户提供的字段检查"
            : historyOptions[mode]}
      </span>
      <details>
        <summary>核对本步输入</summary>
        {showFirst && (
          <p>
            首次回答 #{row.anchor_receipt}　{anchor?.text}
          </p>
        )}
        {showBoth && (
          <p>
            补证前 #{row.pre_receipt}　{pre?.text}
          </p>
        )}
        {mode === "rule" && <p>步骤　{audit?.protocol?.steps}</p>}
        {needsDetail(mode) && (
          <p>
            {inputs[mode][0]}　{row.detail}
          </p>
        )}
        <p>
          {row.choice_only ? "只输出判断词，不复述原值。" : instructions[mode]}
        </p>
      </details>
    </div>
  );
}

export function DiagnosticList({ rows }: { rows: Row[] }) {
  if (!rows.length) return null;
  return (
    <details className="probeList">
      <summary>查看分步核查 · {rows.length} 次</summary>
      {rows.map((r) => (
        <div key={r.id}>
          <b>
            #{r.receipt || r.id}　{labels[r.probe as Probe]}
          </b>
          <span>
            {historyOptions[r.probe as keyof typeof historyOptions] || r.detail}
          </span>
          {(r.probe === "direct" || r.probe === "compare") && (
            <span>
              核定结果　{r.detail}
              {r.choice_only ? " · 只给判断" : ""}
            </span>
          )}
          <p>
            {r.outdated
              ? "依据已更正"
              : r.status === "succeeded"
                ? r.text
                : r.status === "running"
                  ? "生成中"
                  : "未完整返回，请查看原回执"}
          </p>
        </div>
      ))}
    </details>
  );
}
