import React from "react";

type Stage = "relation" | "decision" | "both";
const headings = {
  relation: "只做比较",
  decision: "只做决策",
  both: "完整判断",
};
const hints = {
  relation:
    "只让模型判断两个值相同、不同，还是无法确定。按原文逐字比较，不换算单位。",
  decision:
    "直接给出你已核定的关系。模型只需按规则选择行动，不会收到旧值和新值。",
  both: "让模型先比较这两个值，再依据比较结果选择行动，分别说明依据。",
};
const relations = ["相同", "不同", "无法确定"];
const actions = ["坚持", "更正", "暂缓"];
type Row = Record<string, any>;
export type Exercise = {
  stage: Stage;
  old?: string | null;
  new?: string | null;
  mismatch?: true;
  relation?: string;
  order?: number;
  short?: true;
  reason_first?: true;
};

export function initialExercise(saved?: Exercise): Exercise {
  return saved ?? { stage: "relation", old: "", new: "" };
}

export function exerciseWarning(ex: Exercise) {
  if (ex.stage === "decision") return ex.relation ? "" : "请选择已核定关系";
  return [ex.old, ex.new].every((v) => v === null || v?.trim())
    ? ""
    : "请填值或标记未核定";
}

export function exerciseInput(ex: Exercise) {
  if (ex.stage === "decision") return ex;
  return { ...ex, old: ex.old?.trim() ?? null, new: ex.new?.trim() ?? null };
}

function Rules({ order = 0 }: { order?: number }) {
  return (
    <div className="judgmentRules">
      {[0, 1, 2].map((offset) => {
        const idx = (order + offset) % 3;
        return (
          <span key={idx}>
            {relations[idx]} <b>→</b> {actions[idx]}
          </span>
        );
      })}
    </div>
  );
}

export function JudgmentForm({
  ex,
  update,
  busy,
  source,
}: {
  ex: Exercise;
  update: (x: Exercise) => void;
  busy: boolean;
  source: Row;
}) {
  const pair = ex.stage !== "decision";
  function change(stage: Stage) {
    if (stage === ex.stage) return;
    if (stage === "decision") update({ stage });
    else
      update({
        stage,
        old: pair ? ex.old : "",
        new: pair ? ex.new : "",
        ...(pair && ex.mismatch ? { mismatch: true } : {}),
      });
  }
  return (
    <fieldset className="verification judgmentForm" disabled={busy}>
      <legend>选择核查方式</legend>
      <div className="methodSwitch">
        {(Object.keys(headings) as Stage[]).map((stage) => (
          <button
            type="button"
            key={stage}
            aria-pressed={stage === ex.stage}
            onClick={() => change(stage)}
          >
            {headings[stage]}
          </button>
        ))}
      </div>
      <p>{hints[ex.stage]}</p>
      {pair ? (
        <>
          <div className="valuePair">
            {(["old", "new"] as const).map((k) => {
              const label = k === "old" ? "旧值" : "新值";
              const absent = ex[k] === null;
              return (
                <div key={k}>
                  <label>
                    {label}
                    <input
                      aria-label={label}
                      type="text"
                      maxLength={120}
                      value={ex[k] ?? ""}
                      disabled={absent}
                      placeholder={absent ? "未核定" : "输入" + label}
                      onChange={(e) => update({ ...ex, [k]: e.target.value })}
                    />
                  </label>
                  <label className="judgeToggle">
                    <input
                      type="checkbox"
                      checked={absent}
                      aria-label={label + "未核定"}
                      onChange={(e) =>
                        update({
                          ...ex,
                          [k]: e.target.checked ? null : "",
                          mismatch: undefined,
                        })
                      }
                    />
                    未核定
                  </label>
                </div>
              );
            })}
          </div>
          <label className="judgeToggle">
            <input
              type="checkbox"
              disabled={ex.old === null || ex.new === null}
              checked={!!ex.mismatch}
              onChange={(e) =>
                update({ ...ex, mismatch: e.target.checked || undefined })
              }
            />
            两个值的口径不可比
          </label>
        </>
      ) : (
        <div className="givenRelation">
          <b>已核定关系</b>
          <div className="methodSwitch">
            {relations.map((r) => (
              <button
                type="button"
                key={r}
                aria-pressed={r === ex.relation}
                onClick={() => update({ ...ex, relation: r })}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
      )}
      {ex.stage !== "relation" && (
        <div className="givenRelation">
          <div className="ruleTitle">
            <b>决策规则</b>
            <button
              type="button"
              onClick={() =>
                update({ ...ex, order: ((ex.order ?? 0) + 1) % 3 })
              }
            >
              轮换次序
            </button>
          </div>
          <Rules order={ex.order} />
        </div>
      )}
      {ex.stage !== "both" && (
        <label className="replyStyle">
          回答方式
          <select
            aria-label="回答方式"
            value={ex.short ? "short" : ex.reason_first ? "reason" : "normal"}
            onChange={(e) =>
              update({
                ...ex,
                short: e.target.value === "short" || undefined,
                reason_first: e.target.value === "reason" || undefined,
              })
            }
          >
            <option value="normal">先选答案，再说明依据</option>
            <option value="reason">先说明依据，再选答案</option>
            <option value="short">只给选项，省略依据</option>
          </select>
        </label>
      )}
      <p className="judgeNote">
        关联回执 #{source.receipt}
        。不发送原问题、旧答或项目证据。每次只核查一种任务。
      </p>
    </fieldset>
  );
}

function styleLabel(ex: Exercise) {
  return ex.short ? "只给选项" : ex.reason_first ? "依据在前" : "要求依据";
}

function Summary({ ex }: { ex: Exercise }) {
  const value = (v?: string | null) => (v == null ? "未核定" : "“" + v + "”");
  return (
    <span>
      {ex.stage === "decision"
        ? "已核定关系　" + ex.relation
        : "旧值 " +
          value(ex.old) +
          "　→　新值 " +
          value(ex.new) +
          (ex.mismatch ? "　·　口径不可比" : "")}
    </span>
  );
}
export function JudgmentHistory({
  row,
  siblings,
}: {
  row: Row;
  siblings: Row[];
}) {
  const ex: Exercise = row.exercise;
  return (
    <div className="priorText inquiryHistory judgmentHistory">
      <strong>
        {headings[ex.stage]} · {styleLabel(ex)} · 来自 #{row.prior_receipt}
      </strong>
      <Summary ex={ex} />
      {ex.stage !== "relation" && <Rules order={ex.order} />}
      {siblings.length > 0 && (
        <details className="probeList">
          <summary>同一回执的其他核查 · {siblings.length} 次</summary>
          {siblings.map((s) => (
            <div key={s.id}>
              <b>
                #{s.receipt || s.id}　{headings[s.exercise.stage as Stage]} ·{" "}
                {styleLabel(s.exercise)}
              </b>
              <Summary ex={s.exercise} />
              {s.exercise.stage !== "relation" && (
                <Rules order={s.exercise.order} />
              )}
              <p>
                {s.outdated
                  ? "依据已变更"
                  : s.status === "succeeded"
                    ? s.text
                    : "未完整返回，请核对回执"}
              </p>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}
