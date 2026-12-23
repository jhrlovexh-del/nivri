import type { Row } from "./types";
import { useState } from "react";
import "./evidence-lab.css";

const domains: Record<string, string> = {
  channel: "外部回执",
  cost: "复用计时",
  growth: "成果用途",
};
const empty = () => ({ left: "", right: "", same: true });
const status: Record<string, string> = {
  pending: "待独立复查",
  review: "等待本人决定",
  stop: "未通过对照",
  fault: "隔离运行失败",
  regression: "误报后已停用",
  restore: "恢复后已停用",
  owner: "已停用",
  stale: "成员或工具已变，需重新验证",
};
const describe = (value: string | null) =>
  value === null
    ? "不限"
    : (
        {
          N: "数字",
          L: "字母或汉字",
          P: "标点",
          S: "符号",
          boundary: "边界",
          mixed: "不同类别",
        } as Record<string, string>
      )[value] || value;

function differences(left: string, right: string) {
  const code = (c: string) =>
    "U+" + c.codePointAt(0)!.toString(16).toUpperCase().padStart(4, "0");
  const compare = Array.from(right);
  return Array.from(left)
    .flatMap((c, i) =>
      c === compare[i] || !compare[i]
        ? []
        : ["第 " + (i + 1) + " 位　" + code(c) + " ↔ " + code(compare[i])],
    )
    .join("，");
}

export function EvidenceLab({
  lab,
  people,
  run,
}: {
  lab: Row | null;
  people: Row[];
  run: (input: Row) => Promise<any>;
}) {
  const [restart, setRestart] = useState(false);
  const review = lab?.decision === "pending" && !restart && !lab?.reason;
  const [rows, setRows] = useState([empty(), { ...empty(), same: false }]);
  const [domain, choose] = useState("");
  const [role, pick] = useState("");
  const [basis, setBasis] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [detail, show] = useState<Row>();
  const options = Object.keys(domains).filter(
    (k) => !review || !lab?.excluded.includes(k),
  );
  const members = people.filter((m) => !review || lab?.author !== m.number);
  const mode = options.includes(domain) ? domain : options[0];
  const current = members.find((m) => m.number === Number(role))?.number;
  function update(i: number, edit: Row) {
    setRows(rows.map((v, j) => (i === j ? { ...v, ...edit } : v)));
  }
  async function act(op: string, body: Row) {
    if (busy) return;
    setBusy(true);
    fail("");
    try {
      const result = await run({ op, ...body });
      if (op === "proof_inspect") {
        show({ ...result, id: body.warning });
        return;
      }
      show(undefined);
      setRestart(false);
      setRows([empty(), { ...empty(), same: false }]);
      pick("");
      choose("");
      setBasis("");
    } catch (e) {
      fail(e instanceof Error ? e.message : "未保存，请重新核对");
    } finally {
      setBusy(false);
    }
  }
  const canStart = !lab || review || restart;
  const ready = Boolean(
    current &&
    mode &&
    rows.every((r) => r.left.trim() && r.right.trim()) &&
    (!review || basis.trim()),
  );
  return (
    <details className="panel proofLab">
      <summary>
        检查重复凭据
        {lab &&
          " · " +
            (lab.active ? "提示已启用" : status[lab.reason || lab.decision])}
      </summary>
      <p>
        用原件已核对的编号找出容易漏判的写法。工具只提示可能重复的记录，保留原件和原判定。请勿填写密钥或聊天正文。
      </p>
      {lab && (
        <>
          {lab.refined && (
            <p>上一轮因误报停用。本轮规则根据这条反例缩小了匹配范围。</p>
          )}
          <p>
            从{domains[lab.domain]}发现 {lab.missed} 组漏判。
            {lab.score && (
              <>
                在{lab.domains.map((d: string) => domains[d]).join("、")}
                上的错判从 {lab.score[0]} 组变为 {lab.score[1]} 组。
              </>
            )}
          </p>
          <details>
            <summary>查看生成的 {lab.rules.length} 条规则</summary>
            {lab.rules.map((r: Row, i: number) => (
              <p key={i}>
                <code>
                  {Array.from(r.chars as string)
                    .map(
                      (c) =>
                        c +
                        " (U+" +
                        c.codePointAt(0)?.toString(16).toUpperCase() +
                        ")",
                    )
                    .join(" ↔ ")}
                </code>{" "}
                · 前一位{describe(r.before)}，后一位{describe(r.after)}
              </p>
            ))}
          </details>
          {lab.available && (
            <>
              <p>
                已按登记的复查样本运行。请自行核实两位成员是否独立、编号能否互换。仅在通过复查的领域提示。
              </p>
              <button
                disabled={busy}
                onClick={() =>
                  act("proof_switch", {
                    report: lab.report,
                    enabled: true,
                    checked: true,
                  })
                }
              >
                已核对范围，启用提示
              </button>
            </>
          )}
          {lab.active && (
            <>
              <p>
                已核对 {lab.reviewed} 组，待核对 {lab.warnings.length} 组。
                {lab.limited && "本次只检查了部分记录。"}
              </p>
              {lab.warnings.map((w: Row) => (
                <div key={w.id} className="proofPair">
                  <strong>
                    {domains[w.domain]} · #{w.left} 与 #{w.right}
                  </strong>
                  {detail?.id === w.id ? (
                    <>
                      <code>
                        {detail!.left} ↔ {detail!.right}
                      </code>
                      <span className="difference">
                        {differences(detail!.left, detail!.right)}
                      </span>
                      <p>请按原件判断。误报将停用当前提示。</p>
                      <button
                        disabled={busy}
                        onClick={() =>
                          act("proof_feedback", {
                            report: lab.report,
                            warning: w.id,
                            same: true,
                            checked: true,
                          })
                        }
                      >
                        核实为同一份
                      </button>
                      <button
                        disabled={busy}
                        onClick={() =>
                          act("proof_feedback", {
                            report: lab.report,
                            warning: w.id,
                            same: false,
                            checked: true,
                          })
                        }
                      >
                        误报，停止提示
                      </button>
                    </>
                  ) : (
                    <button
                      disabled={busy}
                      onClick={() =>
                        act("proof_inspect", {
                          report: lab.report,
                          warning: w.id,
                          checked: true,
                        })
                      }
                    >
                      核对两个编号
                    </button>
                  )}
                </div>
              ))}
              <button
                disabled={busy}
                onClick={() =>
                  act("proof_switch", {
                    report: lab.report,
                    enabled: false,
                    checked: true,
                  })
                }
              >
                停用本轮提示
              </button>
            </>
          )}
          {!lab.active && (
            <button
              disabled={busy}
              onClick={() => {
                setRestart(!restart);
                pick("");
                fail("");
                choose("");
                setRows([empty(), { ...empty(), same: false }]);
                setBasis("");
              }}
            >
              {restart ? "返回上一轮" : "另起一轮"}
            </button>
          )}
        </>
      )}
      {canStart && (
        <fieldset disabled={busy}>
          <legend>
            {review ? "用另一领域的原件复查" : "从已知差异提炼方法"}
          </legend>
          <p>
            {review
              ? "请由另一位成员提供未用于归纳的新编号。每轮只能复查一次。"
              : "至少填一组漏掉的重复编号，再填一组看起来相似却确实不同的编号。"}
          </p>
          <div className="proofFields">
            <label>
              {review ? "复查成员" : "归纳成员"}
              <select value={role} onChange={(e) => pick(e.target.value)}>
                <option value="">选择成员</option>
                {members.map((m) => (
                  <option key={m.number} value={m.number}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              样本来源
              <select value={mode} onChange={(e) => choose(e.target.value)}>
                {options.map((k) => (
                  <option key={k} value={k}>
                    {domains[k]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {rows.map((r, i) => (
            <div key={i} className="proofPair">
              <label>
                第 {i + 1} 组
                <select
                  value={r.same ? "yes" : "no"}
                  onChange={(e) =>
                    update(i, { same: e.target.value === "yes" })
                  }
                >
                  <option value="yes">同一份</option>
                  <option value="no">不同份</option>
                </select>
              </label>
              <div className="proofFields">
                <input
                  aria-label={"左侧编号 " + (i + 1)}
                  placeholder="原编号"
                  value={r.left}
                  maxLength={180}
                  onChange={(e) => update(i, { left: e.target.value })}
                />
                <input
                  aria-label={"右侧编号 " + (i + 1)}
                  placeholder="待比较的编号"
                  value={r.right}
                  maxLength={180}
                  onChange={(e) => update(i, { right: e.target.value })}
                />
              </div>
              {rows.length > 2 && (
                <button onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                  移除第 {i + 1} 组
                </button>
              )}
            </div>
          ))}
          {rows.length < 40 && (
            <button onClick={() => setRows([...rows, empty()])}>
              再加一组
            </button>
          )}
          {review && (
            <label>
              复查依据
              <input
                maxLength={1000}
                value={basis}
                placeholder="在哪里核对了原件"
                onChange={(e) => setBasis(e.target.value)}
              />
            </label>
          )}
          <button
            className="primary"
            disabled={!ready}
            onClick={() =>
              act(review ? "proof_evaluate" : "proof_discover", {
                role: current,
                samples: rows.map((row) => ({ ...row, domain: mode })),
                ...(review ? { plan: lab?.plan, basis } : {}),
              })
            }
          >
            {review ? "隔离复查" : "生成检查规则"}
          </button>
        </fieldset>
      )}
      {error && <p role="alert">{error}</p>}
    </details>
  );
}
