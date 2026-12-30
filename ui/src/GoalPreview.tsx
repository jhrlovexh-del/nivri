import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";
import { ProjectDirection } from "./ProjectDirection";

type Context = {
  active: boolean;
  screenOnly: boolean;
  goal: string;
  limit: number;
  space: string;
  token: string;
  project: Row;
  stamp?: string;
  revision: number;
};

export function useGoalPreview({
  active,
  screenOnly,
  goal,
  limit,
  space,
  token,
  project,
  stamp,
  revision,
}: Context) {
  const [selected, select] = useState<{ at: string; hash: string }>();
  const [preview, setPreview] = useState<Row>();
  const [fixedAt, setFixedAt] = useState<string>();
  const { id, key } = project;
  const text = goal.trim();
  const at = JSON.stringify([space, key, id, stamp, goal, limit, screenOnly]);
  const source = selected?.at === at ? selected.hash : null;
  const fixed = fixedAt === at;
  const identity = JSON.stringify([at, source, revision, fixed]);
  useEffect(() => {
    if (!active || !stamp || !text) {
      setPreview(undefined);
      return;
    }
    let live = true;
    const timer = window.setTimeout(async () => {
      try {
        const answer = await ownerRequest(
          { space, token },
          screenOnly
            ? { op: "mission_screen", key, expected: id, goal: text }
            : {
                op: "mission_route",
                key,
                expected: id,
                goal: text,
                stamp,
                limit,
                source_ref: source,
                ...(fixed ? { keep_writers: true } : {}),
              },
        );
        if (live) setPreview({ ...answer, identity });
      } catch (err) {
        if (live)
          setPreview({
            identity,
            ready: false,
            message: (err as Error).message,
          });
      }
    }, 260);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [
    active,
    screenOnly,
    text,
    id,
    key,
    space,
    token,
    limit,
    stamp,
    source,
    identity,
    fixed,
  ]);
  const plan =
    active && stamp && text && preview?.identity === identity
      ? preview
      : undefined;
  function choose(hash?: string) {
    select(hash ? { at, hash } : undefined);
  }
  return {
    plan,
    choose,
    source,
    fixed,
    fix: (on: boolean) => setFixedAt(on ? at : undefined),
  };
}

export function GoalPreview({
  plan,
  fixed,
  fix,
  remember,
  source,
  choose,
  locked,
  hasGoal,
  follow,
}: {
  plan?: Row;
  fixed?: boolean;
  fix?: (on: boolean) => void;
  remember?: (memory: Row) => void;
  source: string | null;
  choose: (value?: string) => void;
  locked: boolean;
  hasGoal: boolean;
  follow: (text: string) => void;
}) {
  return (
    <div className="missionScope" aria-live="polite">
      {!plan ? (
        <p>
          {hasGoal
            ? "正在本机核对目标与资料…"
            : "可交付文稿、表格、方案选型、分组工具或 BPSK 仿真。对照两份记录可写「请根据项目证据写一份交接简报」。已有分组表可写「找出计算规律，做成以后能用的工具」。输入时只在本机预览。"}
        </p>
      ) : (
        <>
          {plan.ready && (
            <strong>
              {plan.title} ·{" "}
              {plan.limit ? "最多 " + plan.limit + " 次本机调用" : "不调用模型"}
            </strong>
          )}
          <p>{plan.message}</p>
          {plan.context && (
            <ProjectDirection
              context={plan.context}
              follow={follow}
              locked={locked}
            />
          )}
          {plan.kind === "group_tool" && plan.ready && (
            <small>
              工具包含源码、使用说明、自检样例和本次分组结果。不会执行外部程序。
              {plan.challenge
                ? plan.limit
                  ? "两位成员独立设计测试，复核通过才查看留出结果。"
                  : "本次只用本机程序复算，不向成员派工。"
                : plan.reuse
                  ? "会重新核对原件和程序。请确认单位、采集方式及计算口径未改变。"
                  : plan.transfer
                    ? "本项目按新表头生成程序。核验失败会保留原因，不能换个规则重试同一批留出。"
                    : plan.limit
                      ? "成员只能看到开发组、列名和新试算题。"
                      : "希望两人合作，可在目标开头写「请本机团队根据样例」。"}
            </small>
          )}
          {plan.history && (
            <details className="missionDiagnosis">
              <summary>
                上次同类文稿 #{plan.history.run} · {plan.history.stage}
              </summary>
              <p>
                相同分工下有 {plan.history.count} 份回件未通过。
                {plan.history.action}
              </p>
              <p>
                旧稿和意见不会发给本次成员。
                {!plan.writers?.hint && "当前分工未变。"}
              </p>
            </details>
          )}
          {plan.crosscheck && remember && (
            <div className="writerPolicy">
              <strong>共同错选 · 任务 #{plan.crosscheck.previous}</strong>
              <p>
                首答 #{plan.crosscheck.responses[0]} 和 #
                {plan.crosscheck.responses[1]} 一同选中违反「
                {plan.crosscheck.relation}」条件的方案。
              </p>
              <p>
                {!plan.crosscheck.enabled
                  ? "已暂停本条经验。"
                  : plan.crosscheck.phase === "contrast"
                    ? "两次漏审后本轮试用「" +
                      plan.crosscheck.method +
                      "」。两人仍先独答，只在复核前提供能推翻末稿的证据。不增加调用。"
                    : plan.crosscheck.phase === "withdraw"
                      ? "上次交叉核对已给过提示。这次撤去专门提示，先看两人的独立判断。"
                      : "两人独答后，若都选中同一方案，且违反的限制与上次使用相同的比较符号，交叉核对时会指出本次原值和门槛。符号相同不能证明原因相同。"}
                旧表和旧答不会发给成员。
              </p>
              <button
                type="button"
                disabled={locked}
                onClick={() => remember(plan.crosscheck)}
              >
                {plan.crosscheck.enabled ? "暂停" : "恢复"}参考任务 #
                {plan.crosscheck.previous}
              </button>
            </div>
          )}
          {plan.writers && (
            <div className="writerPolicy">
              {plan.writers.hint && (
                <p>
                  根据任务 #{plan.writers.hint.previous} 的两份回件，本次「
                  {plan.writers.hint.label}」
                  {plan.writers.hint.to_role === plan.writers.hint.from_role
                    ? "由原执笔人同时提交台词和邀请原文。"
                    : "从席位 " +
                      plan.writers.hint.from_role +
                      " 改由席位 " +
                      plan.writers.hint.to_role +
                      " 执笔。"}
                </p>
              )}
              {plan.writers.memory && remember && (
                <details key={plan.writers.memory.revision}>
                  <summary>
                    {plan.writers.memory.enabled
                      ? plan.writers.memory.skipped
                        ? "已跨过 " +
                          plan.writers.memory.skipped +
                          " 次其他任务"
                        : "本次参考了上一项任务"
                      : "已暂停参考任务 #" + plan.writers.memory.previous}
                  </summary>
                  <p>
                    只在这个项目中参考同类栏目。不会将旧稿和评语发给成员，历史交付保持原样。
                  </p>
                  <button
                    type="button"
                    disabled={locked}
                    onClick={() => remember(plan.writers.memory)}
                  >
                    {plan.writers.memory.enabled ? "暂停" : "恢复"}参考任务 #
                    {plan.writers.memory.previous}
                  </button>
                </details>
              )}
              {!plan.writers.hint && !fixed && (
                <p>
                  同一栏目连续两次不合格，
                  {plan.writers.alternate
                    ? "可由另一位本机执笔人接手。"
                    : "主持词可改用台词与邀请原文逐字核对。"}
                  保留独立复核和本次上限。
                </p>
              )}
              <label>
                <input
                  disabled={locked}
                  type="checkbox"
                  checked={!!fixed}
                  onChange={(e) => fix?.(e.currentTarget.checked)}
                />
                本轮固定原分工和写法
              </label>
            </div>
          )}
          {plan.origin && (
            <div>
              依据　{plan.source ? "#" + plan.source.id + " " : ""}
              {plan.origin}
            </div>
          )}
          {plan.extracts && (
            <details className="briefExtracts">
              <summary>核对本次原文 · {plan.extracts.length} 项</summary>
              {plan.extracts.map((entry: Row) => (
                <div key={entry.field} className="briefLine">
                  <strong>{entry.field}</strong>
                  {entry.lines.map((text: string, i: number) => (
                    <p key={i}>{text}</p>
                  ))}
                </div>
              ))}
            </details>
          )}
          {plan.choices && (
            <div className="optionFiles">
              {plan.choices.map((item: Row) => (
                <button
                  key={item.hash}
                  disabled={locked}
                  onClick={() => choose(item.hash)}
                >
                  选用 #{item.id}　{item.label}
                </button>
              ))}
            </div>
          )}
          {source && (
            <button disabled={locked} onClick={() => choose()}>
              重新匹配资料
            </button>
          )}
        </>
      )}
    </div>
  );
}
export function CalculationReport({
  run,
  save,
}: {
  run: Row;
  save: (archive: boolean) => void;
}) {
  const a = run.artifact;
  return (
    <section className="selectionResult" aria-label="表格核算结果">
      <div className="missionMeta" role="status">
        <strong>
          {a
            ? "本机表格核算完成"
            : run.status === "superseded"
              ? "原表已更新"
              : "核算未完成"}
        </strong>
        <span>未调用模型{a && " · " + a.rows + " 行原始数据"}</span>
      </div>
      <p>
        #{run.id}　{run.goal}
      </p>
      {!a ? (
        <p>{run.reason}</p>
      ) : (
        <>
          <p>
            依据　
            {a.evidence
              ? "#" + a.evidence.id + " " + a.evidence.label
              : "本次提供的表格"}
          </p>
          {a.findings.map((r: Row, index: number) => (
            <div key={index} className="selectionEvidence">
              <small>
                {r.formula} · {r.operation}
              </small>
              <div>
                <strong>{r.result}</strong>
              </div>
            </div>
          ))}
          <p>
            已从原表逐行复算。均值按行等权，趋势按原顺序。未做单位换算或因果推断。
          </p>
          <details>
            <summary>怎样复查</summary>
            <p>
              下载核算包，内含原表和逐行结果。在解压目录执行{" "}
              <code>python -I -B reproduce.py</code>
              。本机程序的复算没有记为成员独立复核。
            </p>
          </details>
          <div className="missionActions">
            <button onClick={() => save(false)}>下载报告</button>
            <button onClick={() => save(true)}>
              <Download size={14} />
              下载核算包
            </button>
          </div>
        </>
      )}
    </section>
  );
}
