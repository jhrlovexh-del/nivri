import { useEffect, useRef, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { ownerRequest } from "./Owner";
import { OutcomePlan } from "./OutcomePlan";
import { OutcomeStart } from "./OutcomeStart";
import { OutcomeReceipt, type ReceiptTarget } from "./OutcomeReceipt";
import type { Row } from "./types";
import "./outcomeShelf.css";

const decisions: Record<string, string> = {
  owner_review: "可交本人复核",
  retain: "保留通常做法",
  insufficient: "证据不足",
};
const states: Record<string, string> = {
  missing: "项目未创建",
  unregistered: "缺立项记录",
  mismatch: "条件不匹配",
  failed: "未通过",
  pending: "待签收",
  timeout: "超时",
  over_budget: "超预算",
  ungraded: "未评分",
  qualified: "已合格",
};
const consequences: Record<string, string> = {
  unaffected: "无影响",
  delayed: "推迟",
  lost: "放弃",
};
const unit = (n: number | null | undefined, suffix = "") =>
  n == null ? "未知" : n + suffix;
function netValue(net: Row) {
  const [n, d] = net.exact_cents;
  const rounded = (net.net_cents > 0 ? "+" : "") + net.net_cents + " 分";
  return d === "1" ? rounded : rounded + "（取整前 " + n + "/" + d + " 分）";
}

function statement(item?: Row) {
  if (!item) return "未计价";
  if (item.status === "unsettled") return "#" + item.id + " · 待核实结算";
  if (item.status !== "recorded")
    return item.status === "invalid" ? "凭据失效" : "待补清单";
  return (
    "#" +
    item.id +
    " · " +
    item.line_count +
    " 行" +
    (item.previous ? " · 更正 #" + item.previous : "")
  );
}

type ItemActions = {
  signed: (Row | null)[];
  edit: (item: ReceiptTarget) => void;
};

function Pair({
  pair,
  index,
  report,
  plan,
  signed,
  edit,
}: ItemActions & {
  pair: Row;
  index: number;
  report: Row;
  plan: Row;
}) {
  const accounts = report.accounting?.receipts;
  const net = report.net_savings?.pairs[index];
  const readings = (arm: Row, item: Row | undefined, target: Row | null) => [
    states[arm.status] ?? "待核实",
    unit(arm.quality),
    unit(arm.severe),
    unit(arm.observed_severe),
    unit(arm.ungraded_reviews),
    unit(arm.failed_reviews),
    (arm.censored ? "至少 " : "") + unit(arm.elapsed_seconds, " 秒"),
    unit(arm.member_seconds, " 秒"),
    unit(arm.wait_seconds, " 秒"),
    unit(arm.rework_seconds, " 秒"),
    unit(arm.human_seconds, " 秒"),
    unit(arm.maintenance_seconds, " 秒"),
    unit(arm.paid_cents, " 分"),
    item?.consequence ? consequences[item.consequence] : "未知",
    unit(item?.loss_cents, " 分"),
    target ? "#" + target.delivery : "—",
    statement(item),
  ];
  const a = readings(pair.baseline, accounts?.[2 * index], signed[2 * index]);
  const b = readings(
    pair.candidate,
    accounts?.[2 * index + 1],
    signed[2 * index + 1],
  );
  return (
    <details className="ocPair">
      <summary>
        第 {index + 1} 对 ·{" "}
        {pair.first === "baseline" ? "通常先做" : "候选先做"} ·{" "}
        {pair.order_verified ? "顺序已核对" : "顺序未核实"}
      </summary>
      <div className="ocSub">单对净额 {net ? netValue(net) : "未知"}</div>
      {accounts && (
        <div className="ocEntry">
          {(["baseline", "candidate"] as const).map((arm, i) => {
            const target = signed[2 * index + i];
            const previous = accounts[2 * index + i];
            const label = i ? "候选" : "通常";
            if (!target || previous.status === "invalid") return null;
            if (target.remaining > 0)
              return (
                <span key={arm}>
                  {label}还需观察 {target.remaining} 秒，请到期刷新。
                </span>
              );
            if (!target.seconds && !plan.observe_seconds)
              return <span key={arm}>{label}没有可核对的计费区间。</span>;
            return (
              <button
                className="small"
                key={arm}
                onClick={() =>
                  edit({ arm, pair: index + 1, signed: target, previous })
                }
              >
                {previous.status === "missing" ? "登记" : "更正"}
                {label}清单
              </button>
            );
          })}
        </div>
      )}
      <table aria-label={"第 " + (index + 1) + " 对投入与结果"}>
        <thead>
          <tr>
            <th scope="col">核对项</th>
            <th scope="col">通常 · {plan.baseline}</th>
            <th scope="col">候选 · {plan.candidate}</th>
          </tr>
        </thead>
        <tbody>
          {[
            "结果",
            "质量分",
            "末次严重错误",
            "各轮已知严重错误",
            "未评分次数",
            "退回次数",
            "交付用时",
            "成员累计",
            "等待",
            "返工",
            "本人投入",
            "本人维护",
            "实付",
            "挤占后果",
            "额外损失",
            "签收编号",
            "清单",
          ].map((name, i) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{a[i]}</td>
              <td>{b[i]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function Comparison({
  plan,
  report,
  signed,
  edit,
}: ItemActions & { plan: Row; report: Row }) {
  const audit = report.accounting;
  const net = report.net_savings;
  return (
    <article className="ocReport" aria-label="整批核对结果">
      <h3>
        #{plan.number}　{plan.family} · {report.registered} 对
      </h3>
      <div className="ocSub">
        质量至少 {plan.floor} 分 · 每项限时 {plan.minutes} 分钟 · 费用上限{" "}
        {plan.cap_cents} 分 · 签收后观察 {plan.observe_seconds} 秒
      </div>
      <p className="ocSub">
        金额按 {plan.currency} 计，1 分为 0.01 {plan.currency}。本人时间
        {plan.hourly_cents == null
          ? "未事先计价"
          : "按每小时 " + plan.hourly_cents + " 分折算"}
        。
      </p>
      {["baseline", "candidate"].map((arm, i) => (
        <div className="ocLine" key={arm}>
          <span>
            {i ? "候选" : "通常"} · {plan[arm]}
          </span>
          <strong>
            合格 {report[arm].completion.join("/")} · 严重错误{" "}
            {unit(report[arm].severe)}
          </strong>
        </div>
      ))}
      <p className="ocDecision">{decisions[report.decision]} · 未自动采用</p>
      <div className="ocNet">
        <strong>整批净收益 {net ? netValue(net) : "未知"}</strong>
        {net ? (
          <>
            <p>
              通常减候选。实付差 {net.paid_saved_cents} 分，本人时间差{" "}
              {net.owner_seconds_saved} 秒，额外损失差 {net.loss_avoided_cents}{" "}
              分。
            </p>
            <p>本人时间含维护。按整批合计取整到分，负数表示候选成本更高。</p>
          </>
        ) : (
          <>
            {!audit ? (
              <p>这批没有事前单价，不能事后补价。</p>
            ) : (
              <>
                <p>
                  共需 {audit.expected} 份清单，缺 {audit.missing} 份，失效{" "}
                  {audit.invalid} 份。
                </p>
                {audit.owner_overlap !== false && (
                  <p>
                    {audit.owner_overlap
                      ? "本人时间跨项目重叠。"
                      : "无法排除本人时间跨项目重叠。"}
                  </p>
                )}
                {report.registered % 2 !== 0 && (
                  <p>对数为奇数，无法平衡两种执行顺序。</p>
                )}
                {!report.order_verified && <p>整批执行顺序尚未核实。</p>}
                <p>
                  须完成配对、签收和观察，核对投入及各轮评分，且质量、退回和严重错误符合要求。
                </p>
              </>
            )}
          </>
        )}
      </div>
      <p className="ocSub">
        仅按当前个人库复算。未独立核实外部付款或材料隔离，真实效果未知。
      </p>
      {report.pairs.map((pair: Row, i: number) => (
        <Pair
          pair={pair}
          index={i}
          key={i}
          report={report}
          plan={plan}
          signed={signed}
          edit={edit}
        />
      ))}
    </article>
  );
}

export function OutcomeShelf({
  token,
  back,
  members,
  projects,
  openProject,
  refreshProjects,
}: {
  token: string;
  back: () => void;
  members: Row[];
  projects: Row[];
  openProject: (key: string) => void;
  refreshProjects: () => void;
}) {
  const [rows, setRows] = useState<Row[]>([]);
  const [value, select] = useState("");
  const [data, setData] = useState<Row>();
  const [entry, edit] = useState<ReceiptTarget>();
  const [planning, plan] = useState(false);
  const [target, setTarget] = useState<Row>();
  const [created, setCreated] = useState<Row>();
  const [saved, notice] = useState<string>();
  const [error, warn] = useState("");
  const [busy, setBusy] = useState(true);
  const seq = useRef(0);
  async function start() {
    if (!data || busy) return;
    const id = ++seq.current;
    setBusy(true);
    warn("");
    notice(undefined);
    try {
      const next = await ownerRequest(
        { space: "personal", token },
        {
          op: "owner_next_comparison",
          number: data.plan.number,
          check: data.plan.check,
        },
      );
      if (id === seq.current) setTarget(next);
    } catch (e) {
      if (id === seq.current) warn((e as Error).message);
    } finally {
      if (id === seq.current) setBusy(false);
    }
  }
  async function load(
    number: string,
    refresh = false,
    stored?: string,
    createdCheck?: string,
  ) {
    const id = ++seq.current;
    notice(stored);
    setBusy(true);
    setData(undefined);
    warn("");
    select(number);
    const session = { space: "personal", token };
    try {
      let available = rows;
      if (refresh) {
        const result = await ownerRequest(session, {
          op: "delivery_comparisons",
        });
        if (id !== seq.current) return;
        available = result.rows;
        setRows(available);
      }
      if (!number) return;
      const row = available.find((r) => String(r.number) === number);
      const expected =
        createdCheck ?? rows.find((r) => String(r.number) === number)?.check;
      if (!row?.available || (refresh && row.check !== expected)) {
        select("");
        warn("批次已变化，请重新选择。");
        return;
      }
      const opened = await ownerRequest(session, {
        op: "delivery_comparison",
        number: row.number,
        check: row.check,
      });
      if (id === seq.current) setData(opened);
    } catch {
      if (id === seq.current) warn("本批次暂时无法核对，请刷新批次。");
    } finally {
      if (id === seq.current) setBusy(false);
    }
  }
  useEffect(() => {
    void load("", true);
    return () => {
      seq.current++;
    };
  }, [token]);
  if (created) {
    const ready = projects.some(
      (p) => p.key === created.key && p.id === created.id,
    );
    return (
      <section className="deliveryLibrary ocShelf" aria-label="立项结果">
        <h2>已创建并评估项目</h2>
        <p role="status">
          项目 {created.key} · 评估 #{created.id} · 机会方案 #
          {created.opportunity}
        </p>
        <p>
          当前停在评估阶段，没有派工。请留出登记的独立复核人，不要安排其参与执行。
        </p>
        <div className="ocButtons">
          <button
            type="button"
            className="small"
            onClick={() => {
              setCreated(undefined);
              void load(value, true);
            }}
          >
            返回配对核对
          </button>
          {ready ? (
            <button
              type="button"
              className="primary"
              onClick={() => openProject(created.key)}
            >
              打开已立项项目
            </button>
          ) : (
            <button type="button" className="small" onClick={refreshProjects}>
              刷新工作区
            </button>
          )}
        </div>
        {!ready && (
          <p className="ocSub">
            尚未从工作区核对到同一版本。请刷新查看已保存的项目，无需重新立项。
          </p>
        )}
      </section>
    );
  }
  if (target)
    return (
      <OutcomeStart
        token={token}
        members={members}
        target={target}
        close={() => {
          setTarget(undefined);
          void load(value, true);
        }}
        onSaved={(result) => {
          setTarget(undefined);
          setCreated(result);
          refreshProjects();
        }}
      />
    );
  if (planning)
    return (
      <OutcomePlan
        token={token}
        members={members}
        close={(id, check) => {
          plan(false);
          if (id)
            void load(
              String(id),
              true,
              "已登记批次 #" + id + "。尚未创建项目或派工。",
              check,
            );
        }}
      />
    );
  if (entry && data)
    return (
      <OutcomeReceipt
        token={token}
        plan={data.plan}
        entry={entry}
        close={(id) => {
          edit(undefined);
          void load(
            value,
            true,
            id
              ? "已追加清单 #" + id + "。仅记入本机，没有付款或自动采用。"
              : undefined,
          );
        }}
      />
    );
  return (
    <section className="deliveryLibrary ocShelf" aria-label="配对核对">
      <div className="ocHead">
        <button className="small" onClick={back}>
          <ArrowLeft size={15} /> 返回交付
        </button>
        <button
          className="small"
          onClick={() => void load(value, true)}
          disabled={busy}
        >
          <RefreshCw size={15} /> 刷新批次
        </button>
      </div>
      <div className="ocHead">
        <h2>配对核对</h2>
        <button
          type="button"
          className="small"
          disabled={busy || members.length < 2}
          onClick={() => plan(true)}
        >
          事前登记批次
        </button>
      </div>
      {members.length < 2 && (
        <p className="ocSub">
          需要负责人和独立复核人两名成员。请先用「添加智能体」补齐。
        </p>
      )}
      <p className="ocSub">
        先看交付质量，再比较净收益。按事先登记的完整批次核对，不会重新派工。
      </p>
      {rows.length > 0 ? (
        <label>
          选择批次
          <select value={value} onChange={(e) => void load(e.target.value)}>
            <option value="">请选择要核对的批次</option>
            {rows.map((r) => (
              <option key={r.number} disabled={!r.available} value={r.number}>
                #{r.number} ·{" "}
                {r.available
                  ? r.family +
                    " · " +
                    r.baseline +
                    " / " +
                    r.candidate +
                    " · " +
                    r.registered +
                    " 对"
                  : "登记已失效"}
              </option>
            ))}
          </select>
        </label>
      ) : !busy && !error ? (
        <p className="dlEmpty">
          暂无比较批次。请在创建第一个比较项目之前，登记整批的方法、顺序和计价依据。
        </p>
      ) : null}
      {busy && <p role="status">正在核对本机记录…</p>}
      {saved && <p role="status">{saved}</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {data &&
        data.report.pairs.some((p: Row) =>
          [p.baseline, p.candidate].some((r) => r.status === "missing"),
        ) && (
          <div className="ocEntry">
            <button
              type="button"
              className="small"
              disabled={busy}
              onClick={start}
            >
              按顺序立项
            </button>
            <span>只核对下一项的登记条件，预览不会建项。</span>
          </div>
        )}
      {data && (
        <Comparison
          plan={data.plan}
          report={data.report}
          signed={data.signed}
          edit={edit}
        />
      )}
    </section>
  );
}
