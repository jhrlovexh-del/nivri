import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";

const modes: Record<string, string> = {
  direct: "独立核算",
  checked: "试用与独立核算一致",
  reverted: "试用已停，保留独立核算",
};
const outcomes: Record<string, string> = {
  timeout: "隔离核算超时。请先核对本机负载，不能据此判断方法算错。",
  worker: "本机计算进程不可用。请检查运行环境，这次没有可比较的结果。",
  invalid_output: "核算回件的行数、字段或数值格式不符，无法比较。",
  execution: "本机运行未完成",
  unsupported: "适用条件不符",
  replay: "不能重建方法",
  disagreement: "与独立核算不符",
};
const formats = [
  [
    "合格件数",
    "核对合格件数是否不少于100件",
    "批次,总件数(件),未送检(件),送检不合格(件)",
  ],
  [
    "可用时长",
    "核对可用时长是否大于60秒",
    "场次,总时长(分钟),未接通(秒),接通后中断(秒)",
  ],
  [
    "非调用时长",
    "核对非调用时长是否不超过150毫秒",
    "任务,总时长(秒),执行串行调用(毫秒),复核串行调用(毫秒),误差上限(毫秒)",
  ],
];

function note(r: Row, row: Row) {
  const math =
    [row.total, row.first, row.second].join(" − ") +
    " = " +
    row.value +
    " " +
    r.unit;
  const interval = row.radius
    ? "。计入误差为 " + row.low + " 至 " + row.high + " " + r.unit
    : "";
  const reason =
    row.why === "no_threshold"
      ? "。缺少门槛，先保留数值"
      : row.why === "uncertain"
        ? "。误差范围跨过门槛，暂缓判断"
        : "";
  return math + interval + reason + "。";
}
function save(x: Row) {
  const r = x.result;
  const lines = [
    "Nivri · 本机核对 #" + x.id,
    x.goal,
    r.condition,
    modes[r.mode],
    r.reason ? outcomes[r.reason] : "",
    x.live ? "" : "历史结果，当前已停用或需重核。",
    x.origin ? "检查版本 " + x.origin : "",
    "",
    ...r.rows.map(
      (row: Row) => row.name + " · " + row.decision + "　" + note(r, row),
    ),
    "",
    "输入原表",
    x.table,
    "",
    "记录摘要 " + x.seal,
  ];
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", lines.join("\r\n")], {
      type: "text/plain;charset=utf-8",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "Nivri-check-" + x.id + ".txt";
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Receipt({ item }: { item: Row }) {
  if (item.status !== "closed")
    return <p role="alert">记录需要重新核对，未展示未经核实的数值。</p>;
  const r = item.result;
  return (
    <div className="measureResult">
      <strong>
        #{item.id}　{item.goal}
      </strong>
      <p>
        {modes[r.mode]} · {r.rows.length} 行 · 无模型调用
      </p>
      {!item.live && (
        <p>{outcomes[r.reason]} 此记录只供追溯，不继续沿用试用方法。</p>
      )}
      {r.rows.map((row: Row) => (
        <div className="measureRow" key={row.name}>
          <strong>
            {row.name}　{row.decision}
          </strong>
          <div>{note(r, row)}</div>
        </div>
      ))}
      <details>
        <summary>核对原表与条件</summary>
        <p>{r.condition}</p>
        {item.origin && <p>检查版本 {item.origin}</p>}
        <pre>{item.table}</pre>
      </details>
      <button onClick={() => save(item)}>
        <Download size={15} />
        保存核对结果
      </button>
      <small>含本次原表，仅下载到本机。</small>
    </div>
  );
}

type Props = { project: Row; token: string; space: string; locked: boolean };
export function Measurement({ project, token, space, locked }: Props) {
  const [open, expand] = useState(false);
  const [info, show] = useState<Row>();
  const [target, lend] = useState(0);
  const [preview, confirm] = useState<Row>();
  const [goal, changeGoal] = useState("");
  const [text, changeText] = useState("");
  const [method, select] = useState("");
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const seq = useRef(0);
  const blocked = busy || locked;
  function clear() {
    confirm(undefined);
    select("");
    warn("");
  }
  const request = (op: string, args: Row = {}) =>
    ownerRequest(
      { space, token },
      {
        op: "mission_measure_" + op,
        key: project.key,
        expected: project.id,
        ...args,
      },
    );
  useEffect(() => {
    if (!open) return;
    const id = ++seq.current;
    wait(true);
    void request("status")
      .then((reply) => {
        if (id === seq.current) show(reply);
      })
      .catch((err) => {
        if (id === seq.current) warn((err as Error).message);
      })
      .finally(() => {
        if (id === seq.current) wait(false);
      });
    return () => {
      seq.current++;
    };
  }, [open, space, token, project.id]);
  async function perform(op: string, extra: Row = {}) {
    if (blocked) return;
    const id = ++seq.current;
    wait(true);
    warn("");
    try {
      const reply = await request(op, extra);
      if (id !== seq.current) return;
      if (op === "preview") {
        confirm(reply);
        select("");
        return;
      }
      show(reply);
      clear();
      lend(0);
    } catch (e) {
      if (id === seq.current) {
        clear();
        warn((e as Error).message);
      }
    } finally {
      if (id === seq.current) wait(false);
    }
  }
  const data = { goal, table: text };
  return (
    <details
      className="measureBlock"
      onToggle={(e) => {
        expand(e.currentTarget.open);
        if (!e.currentTarget.open) {
          clear();
          lend(0);
          show(undefined);
        }
      }}
    >
      <summary>核对件数或时长</summary>
      {open && (
        <div className="examBody">
          <p>填写目标和原表。数据只在本机核算，不调用模型或修改原交付。</p>
          <details>
            <summary>查看三种表头</summary>
            {formats.map(([title, hint, head]) => (
              <div key={title}>
                <p>{hint}</p>
                <pre>{head}</pre>
                <button
                  disabled={blocked || !!goal || !!text}
                  onClick={() => {
                    clear();
                    changeGoal(hint);
                    changeText(head + "\n");
                  }}
                >
                  使用{title}表头
                </button>
              </div>
            ))}
            <p>
              时间单位可用分钟、秒、毫秒。支持大于、不少于、小于和不超过。不知道门槛时写「核对合格件数是否达标」。如要填入表头，请先清空两项输入。
            </p>
          </details>
          <label>
            核对目标
            <input
              aria-label="核对目标"
              disabled={busy}
              value={goal}
              maxLength={160}
              placeholder="核对合格件数是否不少于100件"
              onChange={(e) => {
                changeGoal(e.target.value);
                clear();
              }}
            />
          </label>
          <label>
            数据与单位
            <textarea
              aria-label="数据与单位"
              disabled={busy}
              rows={4}
              maxLength={6000}
              placeholder={formats[0][2]}
              value={text}
              onChange={(e) => {
                changeText(e.target.value);
                clear();
              }}
            />
          </label>
          {preview ? (
            <div className="measurePlan">
              <strong>
                {preview.title} · {preview.rows} 行
              </strong>
              <p>
                {preview.condition}
                {preview.cutoff == null
                  ? "未给门槛，将只核算数值。"
                  : "统一换算为" +
                    preview.unit +
                    "，门槛 " +
                    preview.cutoff +
                    " " +
                    preview.unit +
                    "。"}
              </p>
              {preview.methods.length > 0 && (
                <label>
                  本次核算方法
                  <select
                    aria-label="本次核算方法"
                    disabled={blocked}
                    value={method}
                    onChange={(e) => select(e.target.value)}
                  >
                    <option value="">独立核算</option>
                    {preview.methods.map((m: Row) => (
                      <option key={m.token} value={m.token}>
                        试用
                        {m.borrowed ? "「" + m.project + "」借出" : "本项目"}
                        的方法 · {m.version}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {method && (
                <p>
                  先复核原规则，再与逐行独立核算比较。有分歧就停用，保留独立结果。
                </p>
              )}
              <div className="sourceByline">
                <button
                  className="missionLaunch"
                  disabled={blocked}
                  onClick={() =>
                    void perform("run", {
                      ...data,
                      method: method || null,
                      proof: preview.proof,
                    })
                  }
                >
                  确认条件并保存本次核对
                </button>
                <button disabled={blocked} onClick={clear}>
                  取消
                </button>
              </div>
            </div>
          ) : (
            <button
              disabled={blocked || !goal.trim() || !text.trim()}
              onClick={() => void perform("preview", data)}
            >
              预览核对条件
            </button>
          )}
          {busy && <p role="status">正在核对本机记录…</p>}
          {error && <p role="alert">{error}</p>}
          {info && info.history.length > 1 && (
            <label>
              历史核对
              <select
                aria-label="历史核对"
                disabled={blocked}
                value={info.current?.id}
                onChange={(e) =>
                  void perform("status", { receipt: Number(e.target.value) })
                }
              >
                {info.history.map((row: Row) => (
                  <option key={row.id} value={row.id}>
                    #{row.id}　{new Date(row.at).toLocaleDateString("zh-CN")}
                  </option>
                ))}
              </select>
            </label>
          )}
          {info?.current && <Receipt item={info.current} />}
          {info && (info.targets.length > 0 || info.loans.length > 0) && (
            <details className="measureLend">
              <summary>借用范围与撤回</summary>
              <p>
                只有指定项目的当前版本可以试用。保留原题、原表和回信在来源项目，不授予模型访问权。项目更新或方法停用后失效。
              </p>
              {info?.loans.map((r: Row) => (
                <div key={r.id} className="sourceByline">
                  <span>
                    {r.name} · {r.live ? "可试用" : "已暂停"}
                  </span>
                  <button
                    disabled={blocked}
                    onClick={() => void perform("revoke", { grant: r.id })}
                  >
                    撤回借用
                  </button>
                </div>
              ))}
              {info?.targets.length > 0 && (
                <>
                  <select
                    aria-label="仅借给一个项目版本"
                    value={target}
                    disabled={blocked}
                    onChange={(e) => lend(Number(e.target.value))}
                  >
                    <option value={0}>选择项目版本</option>
                    {info.targets.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name} · {t.version} · #{t.id}
                      </option>
                    ))}
                  </select>
                  <button
                    disabled={blocked || !target}
                    onClick={() =>
                      void perform("lend", {
                        project: target,
                        stamp: info.stamp,
                      })
                    }
                  >
                    仅借出此检查方法
                  </button>
                </>
              )}
            </details>
          )}
        </div>
      )}
    </details>
  );
}
