import {
  ComparisonForm,
  field,
  integer,
  type EditProps,
} from "./ComparisonForm";
import type { Review } from "./Owner";
import type { Row } from "./types";

const periods = [
  ["member", "成员时段", "成员编号 起秒 止秒"],
  ["human", "本人时段", "起秒 止秒"],
  ["wait", "等待时段", "起秒 止秒"],
  ["rework", "返工时段", "起秒 止秒"],
  ["maintenance", "签收后本人维护时段", "起秒 止秒"],
];
const impactLabels: Record<string, string> = {
  unaffected: "无影响",
  delayed: "推迟",
  lost: "放弃",
};

function rows(raw: string) {
  return raw.split(/\r?\n/).map((line) => line.trim().split(/\s+/));
}
function times(data: FormData, name: string) {
  const raw = field(data, name);
  if (raw === "无") return [];
  return rows(raw).map((parts) => {
    if (parts.length !== (name === "member" ? 3 : 2))
      throw Error("请按示例分行填写时段，成员时段还需第一列成员编号。");
    return parts.map((n) => integer(n));
  });
}
export type ReceiptTarget = {
  arm: "baseline" | "candidate";
  pair: number;
  signed: Row;
  previous: Row;
};

export function OutcomeReceipt({
  token,
  close,
  plan,
  entry,
}: EditProps & { plan: Row; entry: ReceiptTarget }) {
  const { arm, pair, signed, previous } = entry;
  const { delivery, seconds } = signed;
  const { currency, observe_seconds, number, check } = plan;
  const label = arm === "baseline" ? "通常" : "候选";
  const scope =
    "批次 #" +
    number +
    " · 第 " +
    pair +
    " 对 · " +
    label +
    " · 签收 #" +
    delivery;
  const unsettled = previous.status === "unsettled";
  const edit = previous.status === "recorded" || unsettled;
  function build(data: FormData) {
    const cents = integer(field(data, "cents"));
    const lines = rows(field(data, "lines")).map((parts) => {
      if (parts.length !== 4)
        throw Error("每行账单请填起秒、止秒、金额和不含空格的明细代号。");
      const [start, end, amount, source] = parts;
      return {
        source,
        delivery,
        currency,
        start: integer(start),
        end: integer(end),
        cents: integer(amount, true),
      };
    });
    const sum = lines.reduce((total, line) => total + line.cents, 0);
    if (sum !== cents)
      throw Error(
        "含抵扣明细合计 " +
          sum +
          " 分，与实付 " +
          cents +
          " 分不符。请核对原账单。",
      );
    const work = field(data, "work");
    if (Array.from(work).length > 1000)
      throw Error("请按立项原文填写被推迟的工作，最多 1000 个字符。");
    return {
      op: "outcome_receipt",
      number,
      check,
      pair,
      arm,
      ledger: {
        delivery,
        source: field(data, "timeRef"),
        ...Object.fromEntries(
          periods.map(([name]) => [name, times(data, name)]),
        ),
        payment: { bill: field(data, "bill"), cents, currency },
      },
      lines,
      impact: {
        work,
        consequence: field(data, "consequence"),
        cents: integer(field(data, "loss")),
        source: field(data, "impactRef"),
        currency,
      },
      ...(edit ? { replaces: previous.id, reason: field(data, "why") } : {}),
    };
  }
  function present({ view, seconds: ttl, change }: Review) {
    return {
      heading: edit ? "核对清单更正" : "核对投入清单",
      scope,
      confirm: edit ? "确认更正" : "确认记账",
      body: (
        <>
          <div className="budgetInfo">
            <strong>
              {plan[arm]} · {view.line_count} 行明细 · {currency}
            </strong>
            <p>
              本人时间含维护 {view.owner_seconds} 秒，实付 {view.paid_cents}{" "}
              分。
            </p>
            <p>
              挤占后果为{impactLabels[view.consequence]}，额外损失{" "}
              {view.loss_cents} 分。
            </p>
            {unsettled ? (
              <p>
                更正清单 #{view.previous}
                。原凭据尚未核实，原金额不计入净额。保留历史。
              </p>
            ) : (
              edit && (
                <p>
                  更正清单 #{view.previous}。原为 {previous.owner_seconds}{" "}
                  秒，实付 {previous.paid_cents} 分，损失 {previous.loss_cents}{" "}
                  分。保留历史。
                </p>
              )
            )}
            <details>
              <summary>核对明细和依据代号</summary>
              <p>
                工时 {change.ledger.source} · 结算 {change.ledger.payment.bill}
              </p>
              {periods.map(([key, title]) => (
                <p key={key}>
                  {title} ·{" "}
                  {change.ledger[key]
                    .map((v: number[]) => v.join(" "))
                    .join("，") || "无"}
                </p>
              ))}
              {change.lines.map((line: Row) => (
                <p key={line.source}>
                  {line.source} · {line.start} 至 {line.end} 秒 · {line.cents}{" "}
                  分
                </p>
              ))}
              <p>
                {change.impact.work} · {change.impact.source}
              </p>
              {edit && <p>更正依据 · {change.reason}</p>}
            </details>
          </div>
          <p className="ownerHelp">
            确认后仅在个人库追加清单。不会付款、派工或自动采用。预览 {ttl / 60}{" "}
            分钟内有效。
          </p>
        </>
      ),
    };
  }
  return (
    <ComparisonForm token={token} close={close} build={build} present={present}>
      <h2>{edit ? "更正投入清单" : "登记投入清单"}</h2>
      <p>
        {scope} · {plan[arm]}
      </p>
      <p className="ocSub">
        只填写脱敏代号，工时、结算、明细和挤占依据须各不相同。未结算或不确定时请暂缓。所有金额按{" "}
        {currency} 的百分之一填写。
      </p>
      {edit && <p>请完整重填。确认后追加一版，保留原清单 #{previous.id}。</p>}
      {unsettled && <p>原凭据无法证明已结算，请核实后再更正。</p>}
      <h3>工时与维护</h3>
      <p className="ocSub">
        项目创建时为 0 秒，签收于 {seconds}{" "}
        秒。每行一个区间，起秒算入、止秒不计，用空格分隔。确认没有的项目填“无”。
        本人返工也要填入本人时段，重叠时间只计一次。单列的返工时段不会另计费用。
        {observe_seconds
          ? "维护仅填 " +
            seconds +
            " 至 " +
            (seconds + observe_seconds) +
            " 秒。"
          : "未设观察期，维护填“无”。"}
      </p>
      <label>
        工时依据代号
        <input name="timeRef" required maxLength={100} />
      </label>
      <div className="ocFields">
        {periods.map(([key, text, format]) => (
          <label key={key}>
            {text}
            <textarea rows={2} name={key} required placeholder={format} />
          </label>
        ))}
      </div>
      <h3>实付与抵扣</h3>
      <div className="ocFields">
        <label>
          结算依据代号
          <input name="bill" required maxLength={100} />
        </label>
        <label>
          实付金额（分）
          <input name="cents" inputMode="numeric" required />
        </label>
      </div>
      <label>
        账单明细
        <textarea
          name="lines"
          required
          rows={3}
          placeholder="起秒 止秒 金额分 明细代号"
        />
      </label>
      <p className="ocSub">
        每行四项，范围为 0 至 {seconds + observe_seconds}{" "}
        秒。抵扣填负数。零实付也需要结算和明细，代号中不留空格。
      </p>
      <h3>挤占其他工作的后果</h3>
      <label>
        立项时被推迟的工作
        <textarea name="work" rows={2} required />
      </label>
      <div className="ocFields">
        <label>
          实际后果
          <select name="consequence" required defaultValue="">
            <option value="" disabled>
              请选择
            </option>
            {Object.entries(impactLabels).map(([key, text]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label>
          额外损失（分）
          <input name="loss" inputMode="numeric" required />
        </label>
      </div>
      <p className="ocSub">
        只算额外损失，已付费用与本人时间不得重复计入。确认无影响时填 0。
      </p>
      <label>
        后果依据代号
        <input name="impactRef" required maxLength={100} />
      </label>
      {edit && (
        <label>
          更正依据代号
          <input name="why" required maxLength={100} />
        </label>
      )}
    </ComparisonForm>
  );
}
