import { ComparisonForm, field, integer } from "./ComparisonForm";
import type { Review } from "./Owner";
import { modes, type Row } from "./types";

const notes = [
  ["proof", "立项依据"],
  ["value", "项目价值"],
  ["displaced", "被推迟的工作"],
  ["why_now", "为何现在做"],
  ["salvage", "失败后可保留的成果"],
  ["cost", "费用与资源"],
];

export function OutcomeStart({
  token,
  target,
  members,
  close,
  onSaved,
}: {
  token: string;
  target: Row;
  members: Row[];
  close: () => void;
  onSaved: (saved: Row) => void;
}) {
  const { number, check, anchor, pair, arm, currency, cheapest, needs_choice } =
    target;
  const scope = `批次 #${number} · 第 ${pair} 对 · ${arm === "baseline" ? "通常" : "候选"}`;

  function person(role: number, seat: number) {
    const member = members.find((m) => m.number === role && m.id === seat);
    return `#${role} ${member?.name ?? ""} · 版本 #${seat}`;
  }

  function alternative(choice: Row) {
    return `${choice.method}，预计 ${choice.minutes} 分钟、${choice.cents} 分（${currency}），质量 ${choice.quality} 分`;
  }

  const terms = (
    <div className="budgetInfo">
      <strong>项目代号 · {target.key}</strong>
      <p>目标代号 · {target.material}</p>
      <p>当前方法 · {target.method}</p>
      <p>负责人 · {person(target.owner, target.seats[0])}</p>
      <p>独立复核人 · {person(target.reviewer, target.seats[1])}</p>
      <p>验收标准 · {target.test}</p>
      <p>停止条件 · {target.stop}</p>
      <p>
        限时 {target.minutes} 分钟，费用上限 {target.cap_cents} 分（{currency}
        ），质量至少 {target.floor} 分。
      </p>
      <p>最低可行替代 · {alternative(cheapest)}</p>
    </div>
  );

  function build(data: FormData) {
    const text = (name: string) => field(data, name);
    return {
      op: "outcome_project",
      number,
      check,
      anchor,
      title: text("title"),
      version: text("version"),
      mode: text("mode"),
      ...Object.fromEntries(notes.map(([name]) => [name, text(name)])),
      ...(needs_choice
        ? {
            choice: {
              method: text("choice_method"),
              minutes: integer(text("choice_minutes")),
              cents: integer(text("choice_cents")),
              quality: integer(text("choice_quality")),
              feasible: data.has("choice_feasible"),
            },
          }
        : {}),
    };
  }

  function present({ change, seconds }: Review) {
    return {
      heading: "核对项目立项",
      scope,
      confirm: "确认立项",
      body: (
        <>
          {terms}
          <div className="budgetInfo">
            <strong>{change.title}</strong>
            <p>
              版本 {change.version} · {modes[change.mode]}
            </p>
            {change.choice && (
              <p>已核实的可行备选 · {alternative(change.choice)}</p>
            )}
            {notes.map(([name, label]) => (
              <p key={name}>
                {label} · {change[name]}
              </p>
            ))}
          </div>
          <p className="ownerHelp">
            确认后只创建这一项，记录评估和机会方案，停在评估阶段。不会派工、调用模型或付款。预览{" "}
            {seconds / 60} 分钟内有效。
          </p>
        </>
      ),
    };
  }

  return (
    <ComparisonForm
      token={token}
      close={close}
      onSaved={onSaved}
      build={build}
      present={present}
    >
      <div className="ocStart">
        <h2>按顺序立项</h2>
        <p>{scope}</p>
        {terms}
        <p className="ocSub">
          以上条件沿用事前登记。计时从建项开始，请先确认可以开始工作。独立复核人不能参与执行。
        </p>
        {needs_choice && (
          <>
            <h3>另选可行备选</h3>
            <p className="ocSub">
              当前方法已是最低可行替代。请另填一种符合限时、预算和质量要求的方法。费用不能更低，同价时耗时不能更短。1
              分为 0.01 {currency}。
            </p>
            <div className="ocFields">
              <label>
                备选方法
                <input name="choice_method" required />
              </label>
              <label>
                预计耗时（分钟）
                <input name="choice_minutes" inputMode="numeric" required />
              </label>
              <label>
                预计费用（分）
                <input name="choice_cents" inputMode="numeric" required />
              </label>
              <label>
                预计质量分（0–100）
                <input name="choice_quality" inputMode="numeric" required />
              </label>
            </div>
            <label className="ocStartCheck">
              <input type="checkbox" name="choice_feasible" required />
              我已核实这项备选可行
            </label>
          </>
        )}
        <h3>项目与立项依据</h3>
        <div className="ocFields">
          <label>
            项目名称
            <input name="title" required />
          </label>
          <label>
            版本标识
            <input name="version" defaultValue="v1" required />
          </label>
          <label>
            协作方式
            <select
              name="mode"
              aria-label="协作方式"
              defaultValue="collab"
              required
            >
              {Object.entries(modes).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="ocSub">
          选择协作方式不会调用模型或启动任务。请用脱敏代号说明依据和被推迟的工作，方便签收后逐字核对。
        </p>
        <div className="ocFields">
          {notes.map(([name, label]) => (
            <label key={name}>
              {label}
              <textarea name={name} rows={2} required />
            </label>
          ))}
        </div>
      </div>
    </ComparisonForm>
  );
}
