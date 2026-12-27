import type { Row } from "./types";

const states: Record<string, string> = {
  waiting:
    "相同绑定的两轮完整独答都出现同类失误后，本机会寻找可复核的规则。只用数字，不再调用模型。",
  quiet: "最近两轮没有同类共同失误，暂不生成新方法。",
  interrupted:
    "上次计算中断。继续时沿用已封存的记录和已抽取的题，不向成员重新提问。",
  available: "这两轮可以在本机回放，生成检查方法。不会重发考题。",
  blocked: "证据或绑定不足，请核对原件。不会使用这条方法。",
  stale: "成员绑定有改动。旧方法不再用于新任务。",
  archived: "备份中的核对结果仅用于追溯，旧借用已停止。",
  rejected: "新题中仍有错误，已拒绝这条方法。不会换一组题重考。",
  failed: "隔离检查没有完成，保留原核算方法。",
  retired: "已改回独立核算，并停止借用。",
  declined: "仍有冲突或多种可行解释，沿用原核算方法。",
  ready:
    "本机检查可试用。使用时打开「核对件数或时长」，先查看条件，再决定本次是否试用。",
};
const topics = [
  "报名确认",
  "净增",
  "末下标",
  "有效样本",
  "无提示完成",
  "独立来源",
];
const signs = [">", "≥", "<", "≤"];
const answers = ["不成立", "成立", "证据不足"];
const failures: Record<string, string> = {
  timeout: "本机计算超时。",
  worker: "计算进程不可用。",
  input: "输入或证据校验中断。",
  unsupported: "新数据不满足方法的适用条件。",
  invalid_output: "隔离进程返回的行数或字段不符，无法比较。",
  execution: "未取得有效计算结果，不能据此认定判断错误。",
  replay: "未能重建原方法的核对记录。",
  disagreement: "试用方法的计算结果和独立核算不符。",
};

function formula(terms: number[]) {
  return terms
    .map((v, i) =>
      v === 0 ? "" : (v > 0 ? " + " : " − ") + ["A", "B", "C", "1"][i],
    )
    .join("")
    .trim()
    .replace(/^\+ /, "");
}

export function LearnedCheck({
  check,
  locked,
  act,
}: {
  check: Row;
  locked: boolean;
  act: (type: string) => void;
}) {
  const ok = check.state === "ready";
  const resumable = ["available", "interrupted"].includes(check.state);
  return (
    <div className="examFindings">
      <strong>
        {check.paused
          ? "已暂停从独答学习"
          : ok
            ? "从共同错误学到的检查方法"
            : "从独答中学习"}
      </strong>
      {check.runs && (
        <p>
          依据 {check.runs.map((n: number) => "#" + n).join(" 与 ")}。
          {check.before ? (
            <>
              最初有 {check.before.reduce((a: number, b: number) => a * b, 1)}{" "}
              种组合，补查 {check.asked} 个区分样例。
            </>
          ) : null}
        </p>
      )}
      {check.total != null && (
        <p>
          新题复核 {check.passed} / {check.total}
          。这是检查程序的结果，成员成绩保留原样。
        </p>
      )}
      {(!check.paused || !ok) && (
        <p>
          {failures[check.reason]}
          {(check.phase === "fit" || check.phase === "verify") &&
            Number.isSafeInteger(check.phase_ms) &&
            check.phase_ms >= 0 && (
              <span>
                {check.phase === "fit" ? "生成规则" : "封存后验证"}耗时{" "}
                {check.phase_ms} 毫秒。
              </span>
            )}
          {states[check.state]}
        </p>
      )}
      {ok && (
        <details>
          <summary>查看算式和追问依据</summary>
          <p>
            每道题的三个原始量按顺序记为 A、B、C。没有第三项时 C 为零。下标题的
            A 是长度，B 是起始下标。
          </p>
          {check.program.value.map((v: number[], i: number) => (
            <div key={i}>
              {topics[i]}　{formula(v)}
            </div>
          ))}
          <p>缺门槛时，判断为「{answers[check.program.missing]}」。</p>
          {check.examples.map((r: number[], i: number) => (
            <p key={i}>
              {topics[r[0]]} · 输入 {r.slice(1, 4).join("、")}，结果 {r[6]}。
              {r[5] == null
                ? "门槛未知"
                : r[6] + " " + signs[r[4]] + " " + r[5]}
              ，{answers[r[7]]}。
            </p>
          ))}
          <small>额外模型调用 0 次。仍需独立核对实际输入和适用条件。</small>
        </details>
      )}
      <div className="sourceByline">
        {resumable && !check.paused && (
          <button
            className="missionLaunch"
            disabled={locked}
            onClick={() => act("build")}
          >
            {check.state === "interrupted"
              ? "继续原检查"
              : "从封存答卷生成检查"}
          </button>
        )}
        <button
          disabled={locked}
          onClick={() => act(check.paused ? "allow" : "pause")}
        >
          {check.paused ? "恢复本机学习" : "暂停本机学习与试用"}
        </button>
      </div>
    </div>
  );
}
