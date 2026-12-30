import { useState } from "react";
import type { Row } from "./types";

type Props = {
  run: number;
  locked: boolean;
  request: (op: string, data: Row) => Promise<Row | undefined>;
};

function Stage({ round }: { round: number }) {
  return <>{round ? "第 " + round + " 天复测" : "首次练习"}</>;
}
function Question({ card }: { card: Row }) {
  return (
    <>
      <p>{card.task}</p>
      {card.topic === "bpsk" ? (
        <div className="practiceSamples">
          <p>接收值　{card.data.received.join("，")}</p>
          <details>
            <summary>对照发送序列</summary>
            <code>{card.data.sent}</code>
          </details>
        </div>
      ) : (
        <pre className="practiceSamples">{card.data}</pre>
      )}
    </>
  );
}

export function ProjectPractice({ run, locked, request }: Props) {
  const [view, set] = useState<Row>();
  const [answers, write] = useState<Record<string, string>>({});
  const [aid, declare] = useState("");
  const [skip, confirm] = useState(false);
  const [advanced, challenge] = useState(false);
  const [proof, explain] = useState<Record<string, string>>({});
  const [review, inspect] = useState<Row>();
  async function submit(action = "", extra: Row = {}) {
    const next = await request("study" + (action ? "_" + action : ""), {
      run,
      ...(action && action !== "begin" ? { ticket: view?.ticket } : {}),
      ...extra,
    });
    if (next) {
      if (action !== "hint") {
        write({});
        declare("");
        challenge(false);
        explain({});
        inspect(undefined);
      }
      set(next);
      confirm(false);
    }
  }
  const card = view?.card;
  const records: Row[] = view?.records ?? [];
  const latest = records.at(-1);
  const feedback = view?.feedback;
  const paused = view?.phase === "paused";
  return (
    <details
      className="projectPractice"
      onToggle={(e) => {
        if (e.currentTarget.open && !view && !locked) void submit();
      }}
    >
      <summary>
        自己试一道新题 <span>可选 · 不影响交付</span>
      </summary>
      <div className="practiceContent">
        {!view ? (
          <button disabled={locked} onClick={() => void submit()}>
            查看练习记录
          </button>
        ) : view.phase === "held" ? (
          <p>{view.reason}</p>
        ) : (
          <>
            {paused ? (
              <>
                <p>已暂停提醒。恢复时保留原题和已看过的提示。</p>
                <button
                  disabled={locked}
                  onClick={() => void submit("continue")}
                >
                  继续练习
                </button>
              </>
            ) : (
              <>
                {view.phase !== "complete" && (
                  <strong>
                    <Stage round={view.stage} />
                  </strong>
                )}
                {view.phase === "ready" && (
                  <p>
                    用另一组数据独立完成。只在本机判分，不请求模型。首次作答和使用提示的情况会保留在本机，不自动调整能力等级。
                  </p>
                )}
                {view.phase === "due" && (
                  <p>到复测日期了。下一题会换一组数据。</p>
                )}
                {["ready", "due"].includes(view.phase) && (
                  <button
                    disabled={locked}
                    onClick={() => void submit("begin")}
                  >
                    领取新题
                  </button>
                )}
                {card && (
                  <>
                    <Question card={card} />
                    {Object.keys(card.fields).map((field) => (
                      <label key={field}>
                        {card.fields[field]}
                        <input
                          maxLength={80}
                          autoComplete="off"
                          value={answers[field] ?? ""}
                          disabled={locked}
                          onChange={(e) =>
                            write({ ...answers, [field]: e.target.value })
                          }
                        />
                      </label>
                    ))}
                    <label className="practiceOpt">
                      <input
                        type="checkbox"
                        checked={advanced}
                        disabled={locked}
                        onChange={(e) => challenge(e.target.checked)}
                      />
                      另验我的规则与反例
                    </label>
                    {advanced && (
                      <div className="practiceProof">
                        <p>
                          请给出每
                          {card.topic === "bpsk"
                            ? "个接收值的判决"
                            : "一行的计算"}
                          规则。会用另一组未展示的输入再验一次。
                        </p>
                        <label>
                          我的规则
                          <input
                            value={proof.rule ?? ""}
                            maxLength={220}
                            disabled={locked}
                            onChange={(e) =>
                              explain({ ...proof, rule: e.target.value })
                            }
                            placeholder={
                              card.topic === "bpsk"
                                ? "用 x、比较符和数字 0 写出判为 1 的条件"
                                : "用列名、运算符和括号写出公式"
                            }
                          />
                        </label>
                        <p>
                          有人说所有位置都和第一个位置的结果相同。请找出一个反例。
                        </p>
                        <label>
                          反例位置
                          <input
                            value={proof.index ?? ""}
                            maxLength={12}
                            disabled={locked}
                            onChange={(e) =>
                              explain({ ...proof, index: e.target.value })
                            }
                            placeholder={
                              card.topic === "bpsk"
                                ? "序号从 1 开始"
                                : "填写行标识"
                            }
                          />
                        </label>
                        <label>
                          该处的正确值
                          <input
                            value={proof.witness ?? ""}
                            maxLength={80}
                            disabled={locked}
                            onChange={(e) =>
                              explain({ ...proof, witness: e.target.value })
                            }
                          />
                        </label>
                        <label>
                          我的推导与纠错
                          <textarea
                            rows={3}
                            maxLength={1000}
                            value={proof.derivation ?? ""}
                            disabled={locked}
                            onChange={(e) =>
                              explain({ ...proof, derivation: e.target.value })
                            }
                            placeholder="为什么这样算？这个反例推翻了什么？"
                          />
                        </label>
                        <small>
                          文字仅留在本机，待独立复核。规则或反例不符合时，本次结果会标为需要再练。
                        </small>
                      </div>
                    )}
                    {view.hint ? (
                      <p className="practiceHint">已记录提示。{view.hint}</p>
                    ) : (
                      <button
                        disabled={locked}
                        onClick={() => void submit("hint")}
                      >
                        查看提示并标记为有帮助
                      </button>
                    )}
                    <label>
                      本次作答
                      <select
                        aria-label="本次作答"
                        value={aid}
                        disabled={locked}
                        onChange={(e) => declare(e.target.value)}
                      >
                        <option value="">请选择实际情况</option>
                        <option value="alone">
                          {view.hint
                            ? "只使用了本题提示"
                            : "本人独立完成，未借助提示"}
                        </option>
                        <option value="help">另有他人、模型或资料帮助</option>
                      </select>
                    </label>
                    <small>
                      提交后本题不能再修改。使用过提示的结果不会计作独答。
                    </small>
                    <div className="sourceByline">
                      <button
                        className="missionLaunch"
                        disabled={
                          locked ||
                          !aid ||
                          (advanced &&
                            ["derivation", "rule", "index", "witness"].some(
                              (k) => !proof[k]?.trim(),
                            )) ||
                          Object.keys(card.fields).some(
                            (k) => !answers[k]?.trim(),
                          )
                        }
                        onClick={() =>
                          void submit("answer", {
                            answer: answers,
                            assisted: aid === "help",
                            ...(advanced ? { proof } : {}),
                          })
                        }
                      >
                        交卷并核对
                      </button>
                      <button disabled={locked} onClick={() => confirm(!skip)}>
                        {skip ? "保留这道题" : "放弃此题"}
                      </button>
                    </div>
                    {skip && (
                      <p>
                        放弃会保留记录，至少一天后再练。
                        <button
                          disabled={locked}
                          onClick={() => void submit("skip")}
                        >
                          确认放弃
                        </button>
                      </p>
                    )}
                  </>
                )}
                {feedback && latest && (
                  <div role="status" className="practiceFeedback">
                    <strong>
                      {latest.skipped
                        ? "这次未作答"
                        : feedback.correct
                          ? latest.assisted
                            ? "有帮助时答对"
                            : "独答核对通过"
                          : "有步骤需要再练"}
                    </strong>
                    {!!feedback.missed.length && (
                      <p>
                        待核对的部分　
                        {feedback.missed
                          .map(
                            (k: string) =>
                              (
                                ({
                                  work: "中间步骤",
                                  value: "最终数值",
                                  labels: "并列对象",
                                  rule: "规则在两组输入上的结果",
                                  witness: "反例位置与数值",
                                }) as Record<string, string>
                              )[k],
                          )
                          .join("、")}
                      </p>
                    )}
                    <p>{feedback.explanation}</p>
                    {feedback.checks && (
                      <p>
                        {feedback.checks.rule
                          ? "规则通过两组输入"
                          : "规则验证未通过"}{" "}
                        · {feedback.checks.witness ? "反例成立" : "反例未成立"}
                        。
                        {latest.reused_explanation
                          ? "文字与之前的推导相同。"
                          : ""}
                        文字推导尚未独立复核。
                      </p>
                    )}
                  </div>
                )}
                {view.phase === "waiting" && (
                  <p>
                    下次开放于{" "}
                    {new Date(view.next).toLocaleString("zh-CN", {
                      hour12: false,
                    })}
                    。届时在项目里提醒。
                  </p>
                )}
                {view.phase === "complete" && (
                  <p>这组练习已完成两次延迟复测。这里只反映此类题上的表现。</p>
                )}
                {["waiting", "due", "open"].includes(view.phase) && (
                  <button
                    disabled={locked}
                    onClick={() => void submit("pause")}
                  >
                    暂停练习和提醒
                  </button>
                )}
              </>
            )}
            {records.length > 0 && (
              <details>
                <summary>本人作答记录 · {records.length} 次</summary>
                {!card && !paused && (
                  <>
                    <div className="sourceByline">
                      {records.map((r) => (
                        <button
                          key={r.ticket}
                          disabled={locked}
                          onClick={async () =>
                            inspect(
                              await request("study_record", {
                                run,
                                ticket: r.ticket,
                              }),
                            )
                          }
                        >
                          查看题卡 #{r.ticket}
                        </button>
                      ))}
                    </div>
                    {review && (
                      <div className="practiceFeedback">
                        <Question card={review.card} />
                        {review.answer ? (
                          Object.keys(review.card.fields).map((k) => (
                            <p key={k}>
                              {review.card.fields[k]}　{review.answer[k]}
                            </p>
                          ))
                        ) : (
                          <p>未交卷</p>
                        )}
                        {review.proof && (
                          <>
                            <p>
                              规则　{review.proof.rule} · 反例　
                              {review.proof.index} → {review.proof.witness}
                            </p>
                            <p>当时的推导　{review.proof.derivation}</p>
                          </>
                        )}
                        <p>独立复算　{review.feedback.explanation}</p>
                        <button onClick={() => inspect(undefined)}>
                          收起题卡
                        </button>
                      </div>
                    )}
                  </>
                )}
                {records.map((r) => (
                  <p key={r.ticket}>
                    {new Date(r.at).toLocaleDateString("zh-CN")} ·{" "}
                    <Stage round={r.stage} /> ·{" "}
                    {r.skipped
                      ? "放弃"
                      : (r.assisted ? "有帮助" : "自报独答") +
                        " · " +
                        (r.correct ? "正确" : "有误")}
                  </p>
                ))}
              </details>
            )}
          </>
        )}
      </div>
    </details>
  );
}
