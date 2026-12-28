import type { Row } from "./types";
import { useState } from "react";
import "./quantity.css";

const title: Record<string, string> = {
  frozen: "方法已固定，等待新材料",
  ambiguous: "几种解释都符合，先补一行",
  sealed: "预测已封存，等待独立读数",
  reviewed: "这一批相符，仍沿用原法",
  regressed: "发现反例，已停用",
  stopped: "已停止，沿用原法",
  restored: "恢复副本后已停用",
  expired: "来源或版本已变化，已停用",
  unsupported: "预测未完成，已停用",
  unchanged: "没有发现需要改变的行为",
  unexplained: "现有算式不能同时解释这些读数",
};
function term(t: any): string {
  if (typeof t === "string") return t;
  if (!t) return "暂时无法归纳";
  const [op, x, y] = t,
    a = term(x),
    b = term(y);
  if (op === "exact") return "整除(" + a + "，" + b + ")";
  if (op === "min" || op === "max")
    return (op === "min" ? "取小值" : "取大值") + "(" + a + "，" + b + ")";
  if (op === "//") return "向下取整(" + a + " ÷ " + b + ")";
  return "(" + a + " " + op + " " + b + ")";
}
function display(p: any) {
  if (!p) return "暂时无法归纳";
  if (Array.isArray(p[1])) {
    const [condition, k] = p[1];
    return (
      term(p[0]) +
      "，仅在 C " +
      (condition === "C=" ? "等于" : "不等于") +
      " " +
      k +
      " 时采用读数"
    );
  }
  return term(p[0]) + (p[1] ? "，仅保留结果 " + p[1] + " C 的读数" : "");
}
const inputs = (v: number[]) =>
  v
    .slice(0, -2)
    .map((n, i) => "ABC"[i] + "=" + n)
    .join("、");
const value = (v: number | null) => (v === null ? "拒绝" : String(v));
function parse(s: string, n: number, predict: boolean, measure: boolean) {
  if (!s.trim()) throw Error("请先输入观测行。");
  return s
    .trim()
    .split(/\r?\n/)
    .map((l, i) => {
      const a = l.trim().split(/[\s,，]+/);
      if (n === 0 ? ![4, 5].includes(a.length) : a.length !== n)
        throw Error("第 " + (i + 1) + " 行的列数不对。");
      return a.map((t, j) => {
        const input = predict || j < a.length - 2;
        if (t === "-" && !input) return null;
        if (
          !/^\d{1,10}$/.test(t) ||
          Number(t) > 1000000000 ||
          (!measure && j > 0 && input && !Number(t))
        )
          throw Error(
            "第 " +
              (i + 1) +
              " 行需十亿以内的非负整数。" +
              (measure
                ? "缺失的输入不能填减号。"
                : "B 和可选的 C 必须大于零。"),
          );
        return Number(t);
      });
    });
}
export function QuantityLab({
  lab,
  run,
}: {
  lab: Row | null;
  run: (data: Row) => Promise<any>;
}) {
  const [draft, set] = useState(""),
    [batch, setBatch] = useState(""),
    [basis, choose] = useState("");
  const [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const [extra, change] = useState("");
  const [enabled, enable] = useState(false);
  const state = lab?.state,
    m = lab?.model,
    probe = m?.probe;
  const fit = !lab || lab.closed,
    predict = state === "frozen" || state === "reviewed",
    review = state === "sealed";
  const measure = fit ? enabled : lab?.measure === true;
  const count = lab?.counts,
    problem = lab?.problem?.[0];
  const columns = fit
    ? "A B [C]"
    : (review ? lab!.inputs[0].length : m?.width) === 3
      ? "A B C"
      : "A B";
  async function send(stop = false, refine = false) {
    lock(true);
    fail("");
    try {
      const expected = lab?.id || 0;
      if (refine) {
        const raw = extra.trim().split(/[\s,，]+/);
        if (
          raw.some(
            (v) =>
              !/^\d{1,10}$/.test(v) ||
              Number(v) > 1e9 ||
              (!lab?.measure && !Number(v)),
          )
        )
          throw Error(
            lab?.measure
              ? "每行补一个非负整数，不知道时请暂停。"
              : "每行补一个正整数。",
          );
        const values = raw.map(Number);
        await run({ op: "quantity_refine", expected, values });
        change("");
      } else if (stop) await run({ op: "quantity_stop", expected });
      else {
        if (
          (fit || predict) &&
          (!/^[1-9]\d{0,9}$/.test(batch) || Number(batch) > 1e9)
        )
          throw Error("请用正整数标记材料来源。");
        if (review && !basis) throw Error("先独立核对这一批，再选择判据。");
        const rows = parse(
          draft,
          fit
            ? 0
            : predict
              ? m.width
              : review
                ? lab!.inputs[0].length + 2
                : m.width + 2,
          predict,
          measure,
        );
        const data = fit
          ? {
              op: "quantity_fit",
              source: Number(batch),
              rows,
              ...(measure ? { measure: true } : {}),
            }
          : predict
            ? { op: "quantity_predict", source: Number(batch), inputs: rows }
            : review
              ? { op: "quantity_review", basis, checked: true, rows }
              : { op: "quantity_probe", rows };
        await run({ ...data, expected });
        if (fit) enable(false);
      }
      set("");
      setBatch("");
      choose("");
    } catch (e: any) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <details className="panel quantityLab">
      <summary>从异常读数推导计数方法</summary>
      <p>
        同一批数据的计数不一致时，贴入数字找原因。只在本机比较，不改原文件。每次只核对一件事。
      </p>
      {lab && (
        <div className="quantityResult" role="status">
          <strong>
            {title[state]} · #{lab.id}
            {lab.measure ? " · 计量模式" : ""}
          </strong>
          {state === "unsupported" && (
            <p>
              {lab.cause === "timeout"
                ? "本机计数超时，尚不能判断算式是否适用。"
                : lab.cause === "range"
                  ? "输入超出计算范围，请核对算式的适用条件。"
                  : lab.cause === "worker"
                    ? "未取得有效的计算结果，请检查本机运行环境。"
                    : "没有可核实的停止原因。"}
              沿用原法。这批输入已见，后续验证请换新材料。
            </p>
          )}
          {m && (
            <>
              <p>
                已有读数符合 {display(m.baseline)}。参考读数的候选为{" "}
                {display(m.candidate)}。
              </p>
              <p>
                原有差异 {m.mistakes.length}{" "}
                行。只在有限算式中查找，不能据此确定因果。
              </p>
              {probe && (
                <p>
                  试 {inputs(probe)}。{display(m.rival)} 预测
                  {value(probe.at(-2))}，候选预测{value(probe.at(-1))}。
                </p>
              )}
            </>
          )}
          {count && (
            <p>
              材料 {lab.source} 共 {count.total} 行。原法错 {count.old}{" "}
              行，候选错 {count.new} 行，新增 {count.introduced} 行，修正{" "}
              {count.fixed} 行。
            </p>
          )}
          {problem && (
            <p>
              {inputs(problem.slice(0, -1))}。原法{value(problem.at(-3))}，候选
              {value(problem.at(-2))}，参考{value(problem.at(-1))}
              。先查单位和遗漏的条件。
            </p>
          )}
          {review && (
            <p>
              请按原顺序核对材料 {lab.source}。输入为{" "}
              {lab.inputs.map((r: number[]) => r.join(" / ")).join("，")}
              。不显示预测，避免影响判定。
            </p>
          )}
        </div>
      )}
      <fieldset disabled={busy}>
        {lab?.missing && (
          <div className="quantityRefine">
            <strong>
              {lab.measure ? "为什么有些读数不能用？" : "整除也会漏掉整行"}
            </strong>
            <p>
              {lab.measure
                ? "用同一标准为每行补上事先可知的计量值 C，例如原始时段里最多同时有几项。不能用事后结论代替。"
                : "核对文件头或原始记录里是否还有已知总数。可以只补 C。"}
              这一批将改作开发材料。重验须另取新材料。
            </p>
            <label>
              按以下 A / B 的顺序补 C
              <span>
                {lab.missing.map((r: number[]) => r.join(" / ")).join("，")}
              </span>
              <textarea
                rows={2}
                value={extra}
                onChange={(e) => change(e.target.value)}
                placeholder="只填事先存在的数值，空格分开"
              />
            </label>
            <button onClick={() => send(false, true)}>用失败记录重推</button>
          </div>
        )}
        {fit && (
          <label className="measureChoice">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => {
                enable(e.target.checked);
                fail("");
              }}
            />
            <span>使用计量模式，允许 B 和 C 为零</span>
          </label>
        )}
        {(fit || predict) && (
          <label>
            材料编号
            <input
              inputMode="numeric"
              value={batch}
              onChange={(e) => setBatch(e.target.value)}
              placeholder="同一来源用同一个正整数"
            />
          </label>
        )}
        <label>
          {predict
            ? "另取新材料，每行只填 " + columns
            : "每行填 " + columns + " 原有读数 参考读数"}
          <textarea
            rows={4}
            value={draft}
            onChange={(e) => set(e.target.value)}
            placeholder={
              predict
                ? "不要输入答案"
                : fit
                  ? "至少三行，用空格分列"
                  : "按上方输入的顺序填写"
            }
          />
        </label>
        <p>
          {fit
            ? measure
              ? "例如 A 是全部时长，B 是其中不计入的时长。只填事先已有的读数。"
              : "例如 A 是总字节，B 是每行字节。如果还知道头部声明的行数，可加一列 C。请勿将事后答案填入 C。"
            : ""}
          每批最多 48 行。
          {measure
            ? "零表示确实没有，不能用来代替未知。除数为零仍会停用。"
            : "B 和可选的 C 必须为正。"}
          {predict
            ? "已看过的来源和输入不能重复验证。"
            : "用 - 表示拒绝。只填单独核对过的参考值。"}
        </p>
        {review && (
          <label>
            独立核验依据
            <select value={basis} onChange={(e) => choose(e.target.value)}>
              <option value="">请选择已核对的来源</option>
              <option value="spec">原始规范</option>
              <option value="reader">独立程序</option>
              <option value="measurement">实测记录</option>
            </select>
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <div>
          <button onClick={() => send()}>
            {fit
              ? "推导并找反例"
              : predict
                ? "封存这批预测"
                : review
                  ? "比较独立读数"
                  : "补上判别结果"}
          </button>
          {!fit && <button onClick={() => send(true)}>停止本次实验</button>}
        </div>
      </fieldset>
    </details>
  );
}
