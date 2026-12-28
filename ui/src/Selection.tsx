import { useState } from "react";
import { Download } from "lucide-react";
import { ReviewLesson } from "./ReviewLesson";
import type { Row } from "./types";
import "./selection.css";

type Action = {
  locked: boolean;
  request: (op: string, data?: Row) => Promise<Row | undefined>;
};

export function SelectionInput({
  pair,
  allowPair,
  choosePair,
  locked,
  request,
  csv,
  setCsv,
  choice,
  choose,
}: Action & {
  pair: boolean;
  allowPair: boolean;
  choosePair: (value: boolean) => void;
  csv: string;
  setCsv: (value: string) => void;
  choice?: Row;
  choose: (value?: Row) => void;
}) {
  const [sources, setSources] = useState<Row[]>();
  async function inspect() {
    const answer = await request("selection_sources");
    if (answer) {
      setSources(answer.sources);
      if (choice && !answer.sources.some((x: Row) => x.hash === choice.hash))
        choose(undefined);
    }
  }
  return (
    <div className="selectionInput">
      <p>
        默认从本项目中匹配唯一有效的方案表。写清限制条件，最后写一项排序标准。初选可留空。
      </p>
      <div className="missionActions">
        <button
          type="button"
          disabled={locked || !!csv.trim()}
          onClick={inspect}
        >
          查看项目方案表
        </button>
        {choice && (
          <button disabled={locked} onClick={() => choose()}>
            恢复自动匹配
          </button>
        )}
      </div>
      {choice && (
        <p>
          使用 #{choice.id} {choice.label} · {choice.columns.join("、")}
        </p>
      )}
      {sources && !csv.trim() && (
        <div className="optionFiles">
          {!sources.length && <p>项目暂无可用方案表。可在下方粘贴本次数据。</p>}
          {sources.map((x) => (
            <button
              key={x.hash}
              disabled={locked}
              aria-pressed={choice?.hash === x.hash}
              onClick={() => choose(x)}
            >
              #{x.id} {x.label} · {x.rows} 个方案 · {x.columns.join("、")}
            </button>
          ))}
        </div>
      )}
      {!choice && (
        <details>
          <summary>
            本次提供方案表{csv.trim() ? " · 已填，优先使用" : ""}
          </summary>
          <textarea
            rows={5}
            disabled={locked}
            value={csv}
            spellCheck={false}
            maxLength={3200}
            aria-label="本次方案表"
            onChange={(e) => setCsv(e.target.value)}
            placeholder={
              "方案,来源,费用(元),覆盖率(%)\n甲,记录A,301,98\n乙,记录B,300,95"
            }
          />
          <p>
            CSV 首两列写方案、来源，后接指标和单位。可填 2 至 8 个方案，最多 16
            行记录。缺值写 ?，冲突保留两条原始记录。
          </p>
        </details>
      )}
      {allowPair && (
        <label className="tableShare">
          <input
            type="checkbox"
            checked={pair}
            disabled={locked}
            onChange={(e) => choosePair(e.target.checked)}
          />
          <span>
            请两名成员独立选型
            <small>
              本机成员各自作答后互看，按分歧追问，最多返工一次。全部不合格时直接说明原因，不调用模型。
            </small>
          </span>
        </label>
      )}
      {pair && (
        <p>
          开工前固定原表、主笔和上限。完成后对照首答和末稿，第二套检查不增加请求，也不会更改正式决定。
        </p>
      )}
      {!pair && (
        <p>
          只在本机按条件筛选、逐对复算，列出值得复测的边界。无需模型，不会把计算结果当作成员意见。
        </p>
      )}
    </div>
  );
}

function Decision({ run, locked, request }: Action & { run: Row }) {
  const records: Row[] = run.decisions;
  const last = records.at(-1);
  const closed = last && last.choice !== "重开";
  const [pick, decide] = useState("");
  const [reason, explain] = useState("");
  const [condition, when] = useState("");
  async function save() {
    const result = await request("selection_decide", {
      run: run.id,
      prior: last?.id ?? null,
      seal: run.artifact.seal,
      choice: pick,
      reason,
      reopen: condition,
    });
    if (result) {
      decide("");
      explain("");
      when("");
    }
  }
  return (
    <details className="selectionDecision" open={!!last}>
      <summary>本人取舍 · {last?.choice ?? "未决定"}</summary>
      {records.map((d) => (
        <div key={d.id} className="ownChoice">
          <small>
            #{d.id} · {d.at.replace("T", " ").slice(0, 16)} UTC
          </small>
          <div>
            <strong>{d.choice}</strong>　{d.reason}
          </div>
          <p>下次复看条件　{d.reopen}</p>
        </div>
      ))}
      {!run.old && (
        <>
          <p>决定单独保存在本项目。重开保留旧决定，不触发模型或对外操作。</p>
          <label>
            我对程序建议的决定
            <select
              aria-label="本人的决定"
              value={pick}
              disabled={locked}
              onChange={(e) => decide(e.target.value)}
            >
              <option value="">请选择</option>
              {(closed ? ["重开"] : ["采纳", "暂缓", "不采纳"]).map((x) => (
                <option value={x} key={x}>
                  {x}
                </option>
              ))}
            </select>
          </label>
          {pick && (
            <>
              <textarea
                rows={2}
                value={reason}
                maxLength={1000}
                aria-label="本人理由"
                placeholder="哪些事实影响了你的决定？"
                disabled={locked}
                onChange={(e) => explain(e.target.value)}
              />
              <textarea
                rows={2}
                value={condition}
                maxLength={1000}
                aria-label="复看条件"
                placeholder="出现什么变化时，再回来核对？"
                disabled={locked}
                onChange={(e) => when(e.target.value)}
              />
              <div className="missionActions">
                <button
                  disabled={locked || !reason.trim() || !condition.trim()}
                  onClick={save}
                >
                  记录{pick}
                </button>
              </div>
            </>
          )}
        </>
      )}
    </details>
  );
}

function Statement({ row, who }: { row: Row; who: string }) {
  const a = row.answer;
  const query = "target" in row;
  return (
    <li>
      <small>
        #{row.id} · {who} · {query ? "选型追问" : row.stage}
        {row.reviewed && " · 复核末稿 #" + row.reviewed}
        {row.assisted && " · 已看程序筛查"}
      </small>
      {query ? (
        <div>
          询问 #{row.about}　{row.text || "提问缺少可核对的原值"}
        </div>
      ) : (
        <>
          {a?.pick && (
            <div>
              <strong>{a.pick}</strong>　{a.dissent && "保留异议。"}
              {a.verdict && "复核意见为" + a.verdict + "。"}引用 {a.cell}，
              {row.assisted ? "选取原值" : "填写"} {a.value}。
            </div>
          )}
          {row.reference && <p>原件　{row.reference}</p>}
          {row.gap && <p>补证依据　{row.gap}</p>}
          {a?.pick && (
            <div>
              {row.accurate ? "原值相符" : "原值不符"} ·{" "}
              {row.position ? "结论相符" : "结论不符"}
            </div>
          )}
          {row.challenge && (
            <p>
              回应 #{row.challenge}　
              {row.addressed ? "所问原值已核对" : "未准确回答所问原值"}
            </p>
          )}
          {row.early && <strong>首轮主动提出了有原始依据的异议。</strong>}
          {row.amendment && (
            <p>
              复查答复 #{row.amendment.response} ·{" "}
              {row.amendment.value || "未给出有效更正"} ·{" "}
              {row.amendment.corrected ? "已更正" : "仍有分歧"}
            </p>
          )}
          {row.problem && <p className="selectionIssue">{row.problem}</p>}
        </>
      )}
    </li>
  );
}

function Comparison({ entry }: { entry: Row }) {
  const e = entry.effort;
  if (!e) return <p role="alert">对照记录不完整，无法判断协作效果。</p>;
  const check = entry.comparison;
  const shown = (record: Row) =>
    (record.pick || "未按约定作答") +
    (record.cell ? " · " + record.cell : "") +
    (record.supported
      ? "，有原表依据"
      : record.correct
        ? "，引文未通过"
        : "，选择未通过");
  const give = () => {
    const a = document.createElement("a");
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(entry, null, 2) + "\n"], {
        type: "application/json",
      }),
    );
    a.href = url;
    a.download = "selection-comparison-" + entry.run + ".json";
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <details
      className="selectionPair"
      open={check?.misapproval || entry.changed}
    >
      <summary>
        协作对照 ·{" "}
        {entry.proof
          ? entry.commitment
            ? "事先约定"
            : "事后复查"
          : "仅保留投入"}
      </summary>
      {entry.finding && (
        <p>
          <strong>{entry.finding}</strong>
        </p>
      )}
      {check && (
        <>
          {entry.crosscheck?.given && (
            <p>两份首答先封存。交叉追问与答复看过程序提供的本轮反例。</p>
          )}
          {entry.assistance && (
            <p>
              返工前已提供程序筛查 #{entry.assistance.receipt}
              ，末稿和复核用过提示。
            </p>
          )}
          {entry.trial?.given && (
            <p>终审前已提供本表的对照证据，复核使用了程序提示。</p>
          )}
          <dl>
            <dt>本机核算</dt>
            <dd>{entry.zero.decision} · 无模型调用</dd>
            <dt>主笔首答</dt>
            <dd>{shown(check.initial[0])}</dd>
            <dt>主笔末稿</dt>
            <dd>{shown(check.final)}</dd>
            <dt>
              {entry.assistance || entry.crosscheck?.given || entry.trial?.given
                ? "复核人的选择"
                : "复核人自答"}
            </dt>
            <dd>{shown(check.reviewer)}</dd>
            <dt>对末稿的裁决</dt>
            <dd>{check.review_verdict || "未给出有效裁决"}</dd>
          </dl>
          <p>
            正式复核{entry.official ? "通过" : "未通过"}。另行检查
            {check.strict ? "通过" : "未通过"}，不改写正式裁决。
          </p>
          <p>另查初选违反硬条件时，有没有成员在互看前主动引用原表指出问题。</p>
          {entry.contract?.witness && !!check.open_questions?.length && (
            <p>另行检查只看追问时的原答。程序提示后的更正单列。</p>
          )}
          {!!check.reasons.length && (
            <ul>
              {check.reasons.map((r: string) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
        </>
      )}
      <p>
        记录 {e.requests} 次请求，收到 {e.replies} 份回件
        {e.reply_ms != null &&
          e.replies > 0 &&
          "，回件用时合计 " + (e.reply_ms / 1000).toFixed(3) + " 秒"}
        。{e.missing.length > 0 ? "未确认的请求也计入上限。" : ""}
        {e.prompt_tokens != null && e.completion_tokens != null
          ? "输入 " +
            e.prompt_tokens +
            "、输出 " +
            e.completion_tokens +
            " 个词元。"
          : "词元用量未报全。"}
      </p>
      <p>
        首答属于本轮工作。没有独立的整轮用时、人时和费用对照，不能据此推算提速。
      </p>
      {entry.proof && (
        <button type="button" onClick={give}>
          <Download size={14} />
          下载本轮对照
        </button>
      )}
    </details>
  );
}

export function SelectionReport({
  run,
  locked,
  request,
  save,
}: Action & { run: Row; save: () => void }) {
  const { artifact: a, selection: s } = run;
  const events: Row[] = run.events;
  const issued = events.filter((x) => x.kind === "request");
  const answered = events.filter((x) => x.kind === "response");
  const phase = issued.at(-1)?.stage;
  const team = a?.team;
  const who = (id: number) =>
    issued.find((x) => x.role === id)?.name ?? "席位 " + id;
  const measured =
    !!answered.length &&
    answered.length === run.calls &&
    answered.every(
      (e) => e.prompt_tokens != null && e.completion_tokens != null,
    );
  const rest: Row[] = team
    ? [...team.questions, ...team.responses, team.revision, team.review]
        .filter(Boolean)
        .sort((x, y) => x.id - y.id)
    : [];
  const state =
    run.status === "running"
      ? phase || "正在核对原件与分工"
      : run.status === "superseded"
        ? "原件已变更"
        : run.old
          ? "历史建议"
          : !a
            ? "选型未完成"
            : team.reason === "calculation"
              ? "本机核算完成"
              : team.approved
                ? "程序核算与成员复核一致"
                : team.reason === "infeasible"
                  ? "程序核算 · 无合格方案"
                  : "仅程序建议 · 成员未通过";
  return (
    <section className="selectionResult" aria-label="选型结果">
      <div className="missionMeta" role="status">
        <strong>{state}</strong>
        <span>
          {run.limit === 0
            ? "未调用模型"
            : run.calls +
              " / " +
              run.limit +
              " 次本机调用 · 返工 " +
              run.reworks +
              " 轮"}
          {run.seconds != null && " · " + run.seconds + " 秒"}
        </span>
      </div>
      <p>
        #{run.id}　{run.goal}
      </p>
      {!a && (
        <p>
          {run.reason ||
            (run.status === "running"
              ? "成对作答期间，各自的答复保持隔离。"
              : "请先核对本机记录。")}
        </p>
      )}
      {run.pairing && run.status !== "running" && (
        <Comparison entry={run.pairing} />
      )}
      {a && s && (
        <>
          <div className="selectionSummary">
            <strong>{s.basis[0]}</strong>
            {a.counter && <div>{a.counter.message}</div>}
            <div>{s.message}</div>
            {s.ruling && <p>{s.ruling}</p>}
            <p>
              {s.evidence
                ? "依据项目原件 #" + s.evidence.id + "　" + s.evidence.label
                : "依据本次提供的原表"}
            </p>
          </div>
          {s.remedy && <ReviewLesson data={s.remedy} />}
          {s.trial && (
            <details open className="selectionTrial">
              <summary>复核前的原件对照 · #{team.trial.receipt}</summary>
              {s.trial.map((line: string, i: number) => (
                <div key={i} className="selectionEvidence">
                  {line}
                </div>
              ))}
            </details>
          )}
          {s.crosscheck && (
            <details open className="selectionMemory">
              <summary>
                {team.crosscheck.phase === "withdraw"
                  ? "撤去提示后独答"
                  : "共同错选复查"}{" "}
                · #{team.crosscheck.receipt}
              </summary>
              {s.crosscheck.map((line: string, i: number) => (
                <div key={i} className="selectionEvidence">
                  {line}
                </div>
              ))}
            </details>
          )}
          {s.lookup && (
            <details open className="selectionLookup">
              <summary>
                追问原值核对{s.lookup.receipt && " · #" + s.lookup.receipt}
              </summary>
              <p>{s.lookup.label}</p>
              {s.lookup.rows.map((line: string, i: number) => (
                <div className="selectionEvidence" key={i}>
                  {line}
                </div>
              ))}
            </details>
          )}
          {s.constraints && (
            <details open className="selectionConstraints">
              <summary>
                {s.constraints.applied
                  ? "返工时的程序筛查"
                  : "事后复查超限依据"}{" "}
                · #{s.constraints.proposal} {s.constraints.pick}
              </summary>
              <p>{s.constraints.label}</p>
              {s.constraints.rows.map((line: string, i: number) => (
                <div className="selectionEvidence" key={i}>
                  {line}
                </div>
              ))}
            </details>
          )}
          <details open>
            <summary>逐项核算与排除依据</summary>
            {s.basis.slice(1).map((line: string, i: number) =>
              line.startsWith("- ") ? (
                <div className="selectionEvidence" key={i}>
                  {line.slice(2)}
                </div>
              ) : (
                <p key={i}>{line}</p>
              ),
            )}
          </details>
          {!!a.examples?.length && (
            <details open>
              <summary>哪些数值值得复测</summary>
              <p>只改变一处的假设，原件和本轮结论保持不变。</p>
              {a.examples.map((e: Row) => (
                <div key={e.cell} className="selectionEvidence">
                  {e.summary} 来源为{e.source}。
                </div>
              ))}
            </details>
          )}
          <details>
            <summary>原始资料与分工</summary>
            <p>
              C 从第一个数值指标开始编号。来源标签共 {a.computed.sources}{" "}
              个，不能据此判断来源彼此独立。
            </p>
            <pre>{s.original}</pre>
            {a.graph.map((item: Row) => (
              <p key={item.key}>
                {item.task} · {item.roles.map(who).join("、") || "本机程序"}
              </p>
            ))}
            {measured && (
              <p>
                实际用量　输入{" "}
                {answered.reduce((n, x) => n + x.prompt_tokens, 0)} · 输出{" "}
                {answered.reduce((n, x) => n + x.completion_tokens, 0)} 个词元
              </p>
            )}
          </details>
          {!!team.first.length && (
            <>
              <details open={!team.approved}>
                <summary>
                  成员首答 ·{" "}
                  {team.early.length
                    ? team.early.length + " 条有依据的异议"
                    : "未核实到主动异议"}
                </summary>
                <ol className="selectionFirst">
                  {team.first.map((x: Row) => (
                    <Statement key={x.id} row={x} who={who(x.role)} />
                  ))}
                </ol>
              </details>
              <details>
                <summary>
                  {team.questions.length ? "交叉质疑与复核" : "独立复核"}
                  {team.unanswered > 0 && " · " + team.unanswered + " 项待回应"}
                </summary>
                <ol>
                  {rest.map((x) => (
                    <Statement key={x.id} row={x} who={who(x.role)} />
                  ))}
                </ol>
              </details>
            </>
          )}
          <div className="missionActions">
            <button onClick={save}>
              <Download size={14} />
              下载当时的建议与原表
            </button>
          </div>
          <Decision
            key={run.decisions.at(-1)?.id ?? "empty"}
            run={run}
            locked={locked}
            request={request}
          />
        </>
      )}
    </section>
  );
}
