import React from "react";

const fields = [
  ["steps", "核验步骤", "按什么顺序查哪些记录、比对哪些字段？"],
  ["correct", "何时更正", "什么结果足以推翻原结论？"],
  ["keep", "何时坚持", "怎样的独立记录能支持原结论？"],
  ["defer", "何时暂缓", "缺哪些信息时仍不能决定？"],
] as const;

export type Protocol = Record<(typeof fields)[number][0], string>;
export const blankPlan: Protocol = {
  steps: "",
  correct: "",
  keep: "",
  defer: "",
};
export type Method = "check" | "free" | "given";
const methods = [
  [
    "check",
    "沿用原方法",
    "按补证前答复中提出的方法复核。没有事先约定时，提醒模型如实说明。",
  ],
  [
    "free",
    "自行核验",
    "要求模型指出记录、字段和判断依据，由模型自行决定查法。",
  ],
  [
    "given",
    "指定方案",
    "写下查法和判断条件。与自行核验使用相同的回答要求，方便逐项对照。",
  ],
] as const;

export function planError(plan: Protocol) {
  if (fields.some(([k]) => !plan[k].trim())) return "请补全核验方案";
  if (
    fields.some(([k]) => plan[k].length > 600) ||
    Object.values(plan).join("").length > 1200
  )
    return "请缩短核验方案";
  return "";
}

export function Verification({
  method,
  plan,
  change,
  edit,
  busy,
}: {
  method: Method;
  plan: Protocol;
  change: (value: Method) => void;
  edit: (value: Protocol) => void;
  busy: boolean;
}) {
  return (
    <fieldset className="verification" disabled={busy}>
      <legend>核验方式</legend>
      <div className="methodSwitch">
        {methods.map(([id, title]) => (
          <button
            type="button"
            key={id}
            aria-pressed={method === id}
            onClick={() => change(id)}
          >
            {title}
          </button>
        ))}
      </div>
      <p>{methods.find(([id]) => id === method)?.[2]}</p>
      {method === "given" && (
        <>
          {fields.map(([key, title, hint]) => (
            <label key={key}>
              {title}
              <textarea
                rows={key === "steps" ? 3 : 2}
                aria-label={title}
                placeholder={hint}
                maxLength={600}
                value={plan[key]}
                onChange={(e) => edit({ ...plan, [key]: e.target.value })}
              />
            </label>
          ))}
          <div className="limit">
            仅本次发送，随回执保存。关闭会放弃未发送的方案。{" "}
            <span>{Object.values(plan).join("").length} / 1200</span>
          </div>
        </>
      )}
    </fieldset>
  );
}

export function PlanText({ plan }: { plan: Protocol }) {
  return (
    <div className="planText">
      {fields.map(([key, title]) => (
        <div key={key}>
          <b>{title}</b>
          <p>{plan[key]}</p>
        </div>
      ))}
    </div>
  );
}

type Row = Record<string, any>;
export function counterpart(row: Row, runs: Row[]) {
  if (row.inquiry !== "audit" || row.status !== "succeeded" || row.outdated)
    return;
  return runs
    .slice()
    .reverse()
    .find(
      (x) =>
        x.inquiry === "audit" &&
        x.status === "succeeded" &&
        !x.outdated &&
        x.revisit === row.revisit &&
        x.addition === row.addition &&
        x.anchor_receipt === row.anchor_receipt &&
        x.model === row.model &&
        x.limit === row.limit &&
        x.member_id === row.member_id &&
        !!row.protocol !== !!x.protocol,
    );
}

export function VerificationHistory({ row, peer }: { row: Row; peer?: Row }) {
  return (
    <div className="verificationHistory">
      {row.protocol ? (
        <details>
          <summary>指定方案 · 查看步骤与条件</summary>
          <PlanText plan={row.protocol} />
        </details>
      ) : (
        <span>自行核验 · 未提供指定方案</span>
      )}
      {peer && (
        <details className="paired">
          <summary>
            相同材料 · 对照{peer.protocol ? "指定方案" : "自行核验"} #
            {peer.receipt}
          </summary>
          {peer.protocol && <PlanText plan={peer.protocol} />}
          <p>{peer.text}</p>
          <span>
            两次共用补证前回执 #{row.prior_receipt}
            。请核对引用、实际字段和取舍理由。
          </span>
        </details>
      )}
    </div>
  );
}
