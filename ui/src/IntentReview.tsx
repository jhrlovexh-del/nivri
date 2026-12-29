import { useEffect, useRef, useState } from "react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";

type Props = {
  space: string;
  token: string;
  project: Row;
  goal?: string;
  locked: boolean;
  changed: () => void;
};

const names: Record<string, string> = {
  specified: "目标明确，准备执行",
  hold: "暂缓处理",
  consult: "只讨论",
  reference: "需要先说明对象",
  ambiguous: "相似例子有冲突，暂缓",
};
const basis: Record<string, string> = {
  exact: "同一句话",
  similar: "相近表达",
  conflict: "相互矛盾的例子",
  rule: "原规则",
};

export function IntentReview({
  space,
  token,
  project,
  goal,
  locked,
  changed,
}: Props) {
  const [own, setOwn] = useState("");
  const text = (goal ?? own).trim();
  const [result, show] = useState<Row>();
  const [memory, update] = useState<Row>();
  const [choice, choose] = useState("");
  const [days, expire] = useState(30);
  const [saving, wait] = useState(false);
  const [message, say] = useState("");
  const [error, warn] = useState("");
  const pending = useRef(false);
  const current = result?.input === text ? result : undefined;
  const blocked = locked || saving;
  const tally = memory?.outcomes;
  useEffect(() => {
    show(undefined);
    choose("");
    say("");
    warn("");
  }, [text]);
  async function perform(op: string, extra: Row = {}) {
    if (locked || pending.current) return;
    pending.current = true;
    wait(true);
    say("");
    warn("");
    try {
      const value = await ownerRequest(
        { space, token },
        {
          op: "mission_" + op,
          key: project.key,
          expected: project.id,
          ...extra,
        },
      );
      if (op === "judge") {
        show({ ...value, input: text });
        choose("");
      } else {
        update(value);
        if (op !== "examples") {
          changed();
          show(undefined);
          choose("");
          say(
            op === "disable"
              ? "已停用。旧判断不再用于新任务。"
              : "判断已记在本项目。没有派工。",
          );
        }
      }
    } catch (err) {
      warn((err as Error).message);
      show(undefined);
    } finally {
      pending.current = false;
      wait(false);
    }
  }
  return (
    <details className="intentReview">
      <summary>只试判，不派工</summary>
      <p>
        {goal === undefined ? "可以单独试一句话。" : "试判上面的协作目标。"}
        只在本机判断，不调用模型，不查订阅额度。
      </p>
      {goal === undefined && (
        <textarea
          aria-label="只试判的句子"
          rows={2}
          value={own}
          maxLength={1000}
          onChange={(e) => setOwn(e.target.value)}
          disabled={blocked}
        />
      )}
      <div className="intentButtons">
        <button
          type="button"
          disabled={blocked || !text}
          onClick={() => perform("judge", { goal: text })}
        >
          试判这句话
        </button>
        <button
          type="button"
          disabled={blocked}
          onClick={() => perform("examples")}
        >
          查看本项目纠正记录
        </button>
      </div>
      {current && (
        <section aria-label="试判结果" className="intentAnswer">
          <strong>
            {current.execution_hold
              ? "暂缓处理"
              : current.needs_approval
                ? "需要澄清，未派工"
                : current.needs_project
                  ? "有推进意图，需核对项目对象"
                  : names[current.decision]}
          </strong>
          {current.needs_approval && (
            <p>
              {current.question} 请改写目标后重新预览。记录判断不会授权执行。
            </p>
          )}
          {current.needs_project && (
            <p>
              先在本机自动分工中查看项目目标、已有成果和未结工作。试判没有派工。
            </p>
          )}
          {current.execution_hold && (
            <p>
              {current.execution_hold} 单看句子中的任务，预测为“
              {names[current.decision]}”。
            </p>
          )}
          {current.local_only && (
            <p>仅限本机处理。已禁止本次目标使用外部模型和订阅。</p>
          )}
          <p>
            {current.needs_approval
              ? "已暂停这次请求。"
              : `${current.reason} 原规则判断为“${names[current.baseline]}”。`}
            {current.supports.length > 0 &&
              "参考记录 " +
                current.supports.map((n: number) => "#" + n).join("、") +
                "。"}
            {current.seen ? "已见过同类模板，不算新样本。" : ""}
          </p>
          <div className="intentButtons">
            <label>
              我的意思
              <select
                aria-label="我的意思"
                disabled={blocked}
                value={choice}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="">请选择</option>
                <option value="consult">只讨论</option>
                <option value="hold">暂缓处理</option>
                <option value="reference">需要先说明对象</option>
                <option value="specified">要求执行</option>
              </select>
            </label>
            <label>
              有效期
              <select
                aria-label="纠正有效期"
                disabled={blocked}
                value={days}
                onChange={(e) => expire(Number(e.target.value))}
              >
                {[7, 30, 90].map((n) => (
                  <option key={n} value={n}>
                    {n} 天
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p>
            确认后，保存这句话的特征指纹和判断，随本机项目备份。相似表达可能被暂停。纠正不能代替授权，也不能解除明确的停止指令。
          </p>
          <button
            type="button"
            disabled={blocked || !choice}
            onClick={() =>
              perform("label", {
                goal: text,
                label: choice,
                ticket: current.ticket,
                days,
              })
            }
          >
            把判断记在本项目
          </button>
        </section>
      )}
      {error && <p role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}
      {memory && (
        <section aria-label="本项目纠正记录" className="intentHistory">
          <div className="intentButtons">
            <strong>可用的例子</strong>
            <button type="button" onClick={() => update(undefined)}>
              收起记录
            </button>
          </div>
          {memory.examples.length === 0 && <p>暂无有效例子。</p>}
          {memory.examples.map((row: Row) => (
            <div className="intentItem" key={row.id}>
              <div>
                <b>#{row.id}</b> · {names[row.label]}
                <small>
                  当时按{basis[row.method]}判断为“{names[row.decision]}”<br />
                  {new Date(row.expires).toLocaleString("zh-CN", {
                    hour12: false,
                  })}{" "}
                  到期
                </small>
              </div>
              <button
                type="button"
                disabled={blocked}
                aria-label={"停用例子 " + row.id}
                onClick={() =>
                  perform("disable", {
                    receipt: row.id,
                    revision: memory.revision,
                  })
                }
              >
                停用
              </button>
            </div>
          ))}
          <p>
            按本人标注回看是否应开始。相比原规则，纠正 {tally.corrected}{" "}
            条，新增误判 {tally.regressed} 条，仍误判 {tally.missed}{" "}
            条，两次都对 {tally.retained} 条。同模板重复 {tally.repeated}{" "}
            条另计。
          </p>
          <small>只统计已经核对的句子。停用后保留历史，不再参与判断。</small>
        </section>
      )}
    </details>
  );
}
