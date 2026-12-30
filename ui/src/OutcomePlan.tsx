import { useRef, useState } from "react";
import {
  ComparisonForm,
  field,
  integer,
  type EditProps,
} from "./ComparisonForm";
import type { Review } from "./Owner";
import type { Row } from "./types";

const odd = "奇数对可以登记，但无法核算整批净收益。";
const unpriced = "未计价的批次不能事后补价、登记投入清单或核算净收益。";

function order(index: number) {
  return `第 ${index + 1} 对 · ${index % 2 ? "候选" : "通常"}先做`;
}

function input(name: string, label: string, numeric = false) {
  return (
    <label>
      {label}
      <input name={name} required inputMode={numeric ? "numeric" : undefined} />
    </label>
  );
}

export function OutcomePlan({
  token,
  close,
  members,
}: EditProps & { members: Row[] }) {
  const [pricing, setPricing] = useState("");
  const [pairs, setPairs] = useState([1, 2]);
  const next = useRef(3);

  function memberSelect(name: string, label: string) {
    return (
      <label>
        {label}
        <select name={name} aria-label={label} required defaultValue="">
          <option value="" disabled>
            请选择
          </option>
          {members.map((m) => (
            <option key={m.id} value={m.number}>
              {m.number} · {m.name} · 版本 #{m.id}
            </option>
          ))}
        </select>
      </label>
    );
  }

  function build(data: FormData) {
    const text = (name: string) => field(data, name);
    const number = (name: string) => integer(text(name));
    const owner = number("owner");
    const reviewer = number("reviewer");
    if (owner === reviewer) throw Error("负责人和复核人必须不同。");
    const seats = [owner, reviewer].map((n) => {
      const member = members.find((m) => m.number === n);
      if (!member) throw Error("成员已变化，请刷新后重新选择。");
      return member.id;
    });
    const valuation = text("valuation");
    if (valuation !== "priced" && valuation !== "unpriced")
      throw Error("请选择是否计价。");
    const column = (name: string) =>
      data.getAll(name).map((v) => String(v).trim());
    const materials = column("material");
    const baseline = column("baseline_key");
    const candidate = column("candidate_key");
    const cases = pairs.map((_, i) => {
      if (!materials[i] || !baseline[i] || !candidate[i])
        throw Error(`请填全第 ${i + 1} 对的材料和项目代号。`);
      return {
        material: materials[i],
        baseline: baseline[i],
        candidate: candidate[i],
      };
    });
    return {
      op: "outcome_plan",
      key: text("key"),
      family: text("family"),
      difficulty: text("difficulty"),
      owner,
      reviewer,
      seats,
      baseline: text("baseline"),
      candidate: text("candidate"),
      test: text("test"),
      stop: text("stop"),
      minutes: number("minutes"),
      cap_cents: number("cap_cents"),
      currency: text("currency"),
      floor: number("floor"),
      observe_seconds: number("observe_seconds"),
      ...(valuation === "priced"
        ? {
            valuation: {
              hourly_cents: number("hourly_cents"),
              source: text("source"),
            },
          }
        : {}),
      cheapest: {
        method: text("cheap_method"),
        minutes: number("cheap_minutes"),
        cents: number("cheap_cents"),
        quality: number("cheap_quality"),
        feasible: data.has("cheap_feasible"),
      },
      cases,
    };
  }

  function present({ change, view, seconds }: Review) {
    const { cheapest, valuation, currency } = change;
    function person(n: number, id: number) {
      const m = members.find((row) => row.id === id && row.number === n);
      return `#${n} ${m?.name ?? ""} · 版本 #${id}`;
    }
    return {
      heading: "核对事前登记",
      scope: `批次 ${change.key} · ${view.pairs} 对`,
      confirm: "确认登记批次",
      body: (
        <>
          <div className="budgetInfo">
            <strong>
              {change.family} · {change.difficulty}
            </strong>
            <p>负责人 {person(change.owner, change.seats[0])}</p>
            <p>复核人 {person(change.reviewer, change.seats[1])}</p>
            <p>通常方法 · {change.baseline}</p>
            <p>候选方法 · {change.candidate}</p>
            <p>验收方法 · {change.test}</p>
            <p>停止条件 · {change.stop}</p>
            <p>
              每项限时 {change.minutes} 分钟，费用上限 {change.cap_cents} 分（
              {currency}），质量至少 {change.floor} 分，签收后观察{" "}
              {change.observe_seconds} 秒。
            </p>
            <p>
              {view.priced
                ? `本人时间每小时 ${valuation.hourly_cents} 分（${currency}） · 依据 ${valuation.source}`
                : unpriced}
            </p>
            <p>
              已核实最低可行替代 · {cheapest.method}，预计 {cheapest.minutes}{" "}
              分钟、{cheapest.cents} 分（{currency}）、质量 {cheapest.quality}{" "}
              分。
            </p>
            {change.cases.map((pair: Row, i: number) => (
              <section key={i}>
                <strong>{order(i)}</strong>
                <p>材料 · {pair.material}</p>
                <p>
                  {i % 2
                    ? `候选 ${pair.candidate} → 通常 ${pair.baseline}`
                    : `通常 ${pair.baseline} → 候选 ${pair.candidate}`}
                </p>
              </section>
            ))}
            {view.pairs % 2 === 1 && <p>{odd}</p>}
          </div>
          <p className="ownerHelp">
            确认后在个人库登记并固定这些条件。不会创建项目、派工或付款。预览{" "}
            {seconds / 60} 分钟内有效。
          </p>
        </>
      ),
    };
  }

  return (
    <ComparisonForm token={token} close={close} build={build} present={present}>
      <div className="ocPlan">
        <h2>事前登记比较批次</h2>
        <p className="ocSub">
          请在创建第一个项目之前登记。文本每项限 100
          字，只填脱敏代号，保留一份供后续建项核对。确认后不能修改。
        </p>
        <div className="ocFields">
          {input("key", "批次代号")}
          {input("family", "任务类型")}
          {input("difficulty", "难度")}
        </div>
        <h3>成员和方法</h3>
        <p className="ocSub">
          负责人和复核人必须不同。复核人不能参与执行。
          {members.length < 2 && "请先在「智能体」中添加成员，至少需要两人。"}
        </p>
        <div className="ocFields">
          {memberSelect("owner", "负责人")}
          {memberSelect("reviewer", "复核人")}
          {input("baseline", "通常方法")}
          {input("candidate", "候选方法")}
          {input("test", "验收方法")}
          {input("stop", "停止条件")}
        </div>
        <h3>两种方法共用的条件</h3>
        <p className="ocSub">
          每项从建项计时到签收，观察期从签收开始。金额均填整数，1
          分等于登记币种的百分之一。
        </p>
        <div className="ocFields">
          {input("minutes", "每项限时（分钟）", true)}
          {input("floor", "最低质量分（0–100）", true)}
          {input("currency", "币种（三位大写字母）")}
          {input("cap_cents", "每项费用上限（分）", true)}
          {input("observe_seconds", "签收后观察期（秒）", true)}
          <label>
            本人时间计价
            <select
              name="valuation"
              aria-label="本人时间计价"
              required
              value={pricing}
              onChange={(e) => setPricing(e.target.value)}
            >
              <option value="" disabled>
                请选择
              </option>
              <option value="priced">登记每小时单价</option>
              <option value="unpriced">不计价</option>
            </select>
          </label>
        </div>
        {pricing === "priced" ? (
          <>
            <div className="ocFields">
              {input("hourly_cents", "本人每小时单价（分）", true)}
              {input("source", "计价依据代号")}
            </div>
            <p className="ocSub">
              填 0 表示确认本人时间不折价，仍需依据和工时记录。
            </p>
          </>
        ) : (
          <p className="ocSub">{unpriced}</p>
        )}
        <h3>最低可行替代</h3>
        <p className="ocSub">
          在满足限时、预算和质量要求的替代方案中选费用最低的一项。若为通常方法，请照原名填写。
        </p>
        <div className="ocFields">
          {input("cheap_method", "替代方法")}
          {input("cheap_minutes", "预计耗时（分钟）", true)}
          {input("cheap_cents", "预计费用（分）", true)}
          {input("cheap_quality", "预计质量分（0–100）", true)}
        </div>
        <label className="ocPlanCheck">
          <input type="checkbox" name="cheap_feasible" required />
          我已核实这项替代方法可行
        </label>
        <h3>材料和执行顺序</h3>
        <p className="ocSub">
          每对用同一份材料，材料代号不得跨对重复。各项目使用不同的新代号。按下列顺序，前一项结束后再创建下一项。
        </p>
        {pairs.map((id, i) => (
          <fieldset className="ocPlanPair" key={id}>
            <legend>{order(i)}</legend>
            <div className="ocFields">
              {input("material", "材料代号")}
              {input("baseline_key", "通常项目代号")}
              {input("candidate_key", "候选项目代号")}
            </div>
            <button
              type="button"
              className="small"
              disabled={pairs.length === 1}
              onClick={() => setPairs(pairs.filter((value) => value !== id))}
            >
              删除第 {i + 1} 对
            </button>
          </fieldset>
        ))}
        <div className="ocEntry">
          <button
            type="button"
            className="small"
            disabled={pairs.length >= 40}
            onClick={() => setPairs([...pairs, next.current++])}
          >
            添加一对
          </button>
          <span role="status">
            共 {pairs.length} 对，最多 40 对。{pairs.length % 2 === 1 && odd}
          </span>
        </div>
      </div>
    </ComparisonForm>
  );
}
