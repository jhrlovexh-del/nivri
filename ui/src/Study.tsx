import { useState } from "react";
import { Download, Table2 } from "lucide-react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";
import "./study.css";

const titles: Record<string, string> = {
  practice: "先试着找出列之间的关系",
  candidate: "找到一条候选关系",
  reused: "旧方法通过新一批观测",
  revised: "旧方法失效，已推导新候选",
  refuted: "有反例，已停止沿用",
  inconclusive: "新方法优势不足，暂不沿用",
};

export function EvidenceTable({ note }: { note: Row }) {
  const rows = note.message.split("\n");
  return (
    <details className="previousTable" id={"table-" + note.id}>
      <summary>查看原表 · {rows.length - 1} 行</summary>
      <pre>{note.message}</pre>
    </details>
  );
}

type Props = {
  study: Row;
  note: Row;
  project: Row;
  space: string;
  token: string;
  send: (data: Row) => Promise<void>;
  prepare: (role: number, message: string) => void;
  localParent: boolean;
};

function discrepancy(row: Row) {
  return (
    "第 " +
    row.row +
    " 行第 " +
    row.column +
    " 列，预计 " +
    Number(row.predicted.toPrecision(9)) +
    "，实测 " +
    row.actual
  );
}

export function Study({
  study: x,
  note,
  project,
  space,
  token,
  send,
  prepare,
  localParent,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const session = { space, token };
  const scope = { key: project.key, expected: project.id };
  async function act(op: string) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const cmd = {
        op: "study_" + op,
        ...scope,
        study: x.id,
        revision: x.revision,
      };
      if (op === "tool") {
        const result = await ownerRequest(session, cmd);
        const url = URL.createObjectURL(
          new Blob([result.source], { type: "text/plain;charset=utf-8" }),
        );
        const a = document.createElement("a");
        a.href = url;
        a.download = "check.py";
        a.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 30000);
        setMessage("离线运行 python check.py data.csv，使用原列名与顺序。");
      } else if (op === "review") {
        const advice = await ownerRequest(session, {
          op: "next_step",
          ...scope,
        });
        if (advice.study !== x.id) {
          setMessage(advice.reason || "请先处理当前项目的待办。");
          return;
        }
        const reviewer = advice.reviewers[0];
        if (!reviewer) {
          setMessage("当前没有可独立复核的成员。可先自行核对新数据。");
          return;
        }
        prepare(
          reviewer.role,
          "请独立检查证据 [" +
            note.id +
            "] 中的数值关系。说明适用条件，用新的观测寻找反例，指出原始行号。缺少数据时请明确说明。",
        );
        setMessage(
          "已为 " + reviewer.name + " 起草本地待办。仅引用编号，尚未发送。",
        );
      } else await send(cmd);
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const foreign = x.origin && x.origin !== project.key;
  return (
    <div className="study">
      <div className="studyTitle">
        <Table2 size={16} aria-hidden="true" />
        <strong>{x.stopped ? "已暂停检查" : titles[x.status]}</strong>
        <small>本机试算</small>
      </div>
      {x.blocked_by && <p>旧反例 #{x.blocked_by} 仍不通过，未重新启用。</p>}
      {x.explanation && <div className="studyFormula">{x.explanation}</div>}
      {x.chain && (
        <details className="localFindings">
          <summary>查看方法沿革与独立检查</summary>
          {x.chain.map((r: Row) => (
            <p key={r.id}>
              证据 #{r.note} · {titles[r.status]}。
              {r.previous && "原方法偏差在" + discrepancy(r.previous) + "。"}
              {r.audit && (
                <>
                  隔离算式复核 {r.audit.checked} 行，偏差{" "}
                  {r.audit.errors.length} 行。工具 {r.audit.tool.slice(0, 12)} ·
                  核验器 {r.audit.checker.slice(0, 12)}。
                </>
              )}
            </p>
          ))}
          <p>程序只核对数值关系，未获成员签署或本人验收。</p>
        </details>
      )}
      {x.permutation && <p>已按同名列调整顺序，请核对单位和记录条件。</p>}
      {x.shadow && (
        <p>
          同一批 {x.shadow.size} 行留出数据，旧方法错 {x.shadow.prior} 行，
          {x.shadow.fresh == null
            ? "从头推导未找到可比关系"
            : "从头推导错 " + x.shadow.fresh + " 行"}
          。
        </p>
      )}
      {x.checked && (
        <div className="studyStats">
          {x.holdout ? "留出检验" : "新观测"} {x.checked} 行 · 偏差 {x.misses}{" "}
          行
          {x.prior_misses != null
            ? " · 原方法错 " + x.prior_misses + " 行"
            : " · 沿用上一行会错 " +
              x.baseline +
              " 行" +
              (x.comparison !== x.checked
                ? "（可比较 " + x.comparison + " 行）"
                : "")}
        </div>
      )}
      {x.previous && x.holdout && (
        <div className="studyError">原方法在{discrepancy(x.previous)}</div>
      )}
      {x.first && (
        <div className="studyError">
          {discrepancy(x.first)}。请核对单位或记录条件。
        </div>
      )}
      {foreign && <small>方法来源于项目「{x.origin}」</small>}
      <div className="studyActions">
        {localParent && (
          <button
            disabled={busy}
            onClick={() => {
              const table = document.getElementById(
                "table-" + x.parent_note,
              ) as HTMLDetailsElement | null;
              if (table) {
                table.open = true;
                table.querySelector("summary")?.focus({ preventScroll: true });
                table.scrollIntoView({ block: "center" });
              }
            }}
          >
            回看上批数据
          </button>
        )}
        {x.status === "practice" && (
          <button disabled={busy} onClick={() => act("run")}>
            本次直接给出结果
          </button>
        )}
        {x.usable && (
          <button disabled={busy} onClick={() => act("tool")}>
            <Download size={14} />
            下载检查工具
          </button>
        )}
        {!x.stopped && (x.usable || x.first) && project.stage < 5 && (
          <button disabled={busy} onClick={() => act("review")}>
            起草独立核对待办
          </button>
        )}
        {x.stopped && (
          <button disabled={busy} onClick={() => act("resume")}>
            恢复本项目试算
          </button>
        )}
      </div>
      <details>
        <summary>
          原始表格 · {x.size} 行{x.usable ? " / 试算范围" : ""}
        </summary>
        <pre>{note.message}</pre>
        {x.usable && (
          <>
            <small>
              仅检查数值关系，不能推断因果。
              {x.shared
                ? "同表头的其他本机项目可试用此公式。"
                : "后续只在本项目按相同表头试算。"}
              已下载的文件需自行管理。
            </small>
            <div className="studyActions">
              {!foreign && (
                <button
                  disabled={busy}
                  onClick={() => act(x.shared ? "unshare" : "share")}
                >
                  {x.shared ? "取消跨项目试算" : "允许其他本机项目试算"}
                </button>
              )}
              <button disabled={busy} onClick={() => act("stop")}>
                暂停此方法
              </button>
            </div>
          </>
        )}
      </details>
      {message && <div role="status">{message}</div>}
    </div>
  );
}
