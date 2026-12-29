import { useEffect, useRef, useState } from "react";
import { ArrowRight, Download, Square, UsersRound } from "lucide-react";
import { ownerRequest, OwnerRejection } from "./Owner";
import { IntentReview } from "./IntentReview";
import { TaskModels, type TaskSelection } from "./TaskModels";
import { ProjectPractice } from "./ProjectPractice";
import { BlindExam } from "./BlindExam";
import { Measurement } from "./Measurement";
import { SelectionInput, SelectionReport } from "./Selection";
import { useGoalPreview, GoalPreview, CalculationReport } from "./GoalPreview";
import { BriefReport } from "./BriefReport";
import { GroupTool } from "./GroupTool";
import { PublicPreview, PublicSheet } from "./PublicTool";
import { ToolScope } from "./ToolScope";
import { UpdateReceipt } from "./ProjectDirection";
import { SourcePicker, SourceReview, SourceNotices } from "./SourceReview";
import type { Row } from "./types";
import "./mission.css";

type Props = {
  space: string;
  token: string;
  project: Row;
  members: Row[];
  models: Row[];
  refreshOwner: () => Promise<Row | undefined>;
};
const verdict: Record<string, string> = {
  pass: "通过",
  revise: "退回",
  unknown: "暂缓",
};
const stages: Record<string, string> = {
  指标规划: "正在规划指标与依赖",
  选择算法: "正在选择计算方法并逐行复算",
  核对数据: "正在独立复核数据与结论",
  盲核分子: "正在独立核对首末行数值",
  项目拆解: "正在确定实验分工",
  编写算法: "正在生成判决算法与复算样本",
  实验解读: "正在分析实测与理论偏差",
  独立核数: "正在单独核对首末计数",
  独立验码: "正在独立检查判决边界",
  实验复核: "正在独立核对报告与判决依据",
  拆解: "正在把目标拆成任务",
  执行: "正在撰写分工内容",
  整合: "正在汇总成品",
  复核: "正在独立复核",
  返工: "正在修改整稿",
  局部返工: "正在修改被退回的部分",
};

function download(run: Row, archive = false) {
  const url = URL.createObjectURL(
    archive
      ? new Blob(
          [Uint8Array.from(atob(run.artifact.archive), (c) => c.charCodeAt(0))],
          { type: "application/zip" },
        )
      : new Blob([run.artifact.text], {
          type:
            run.delivery === "brief"
              ? "text/plain;charset=utf-8"
              : "text/markdown;charset=utf-8",
        }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download =
    (run.historical ? "Nivri-history-" : "Nivri-") +
    run.id +
    (archive
      ? run.delivery === "group_tool"
        ? "-tool.zip"
        : ["table", "calculation"].includes(run.delivery)
          ? "-table.zip"
          : "-BPSK.zip"
      : run.delivery === "brief"
        ? "-brief.txt"
        : ".md");
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ExperimentCurve({ points }: { points: number[][] }) {
  const ceiling = Math.max(
    0.05,
    Math.ceil(Math.max(...points.flatMap((r) => r.slice(3))) * 20) / 20,
  );
  const x = (value: number) =>
    62 +
    (476 * (value - points[0][0])) /
      (points[points.length - 1][0] - points[0][0]);
  const y = (value: number) => 250 - (188 * value) / ceiling;
  return (
    <figure className="experimentFigure">
      <svg
        className="experimentCurve"
        viewBox="0 0 574 310"
        role="img"
        aria-label="横轴为比特信噪比，绿线为实测误码率，棕线为理论误码率。数据见下表。"
      >
        <rect width="574" height="310" rx="10" fill="#fbfcfa" />
        <g fontSize="14" fill="#213738">
          <text x="22" y="33" fontSize="18" fontWeight="600">
            BPSK / AWGN
          </text>
          <text x="287" y="298" textAnchor="middle">
            Eb/N0 (dB)
          </text>
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={t}>
              <line
                x1="62"
                x2="538"
                y1={y(t * ceiling)}
                y2={y(t * ceiling)}
                stroke="#dce5e2"
              />
              <text x="56" y={y(t * ceiling) + 5} textAnchor="end">
                {(100 * t * ceiling).toFixed(2).replace(/\.?0+$/, "") || "0"}%
              </text>
            </g>
          ))}
          {points.map((r) => (
            <text key={r[0]} x={x(r[0])} y="273" textAnchor="middle">
              {r[0]}
            </text>
          ))}
          {[4, 3].map((column, i) => {
            const color = i ? "#007c78" : "#ac5721";
            return (
              <g key={column} fill={color}>
                <text x={342 + 106 * i} y="33" fontSize="16">
                  ● {i ? "实测" : "理论"}
                </text>
                <polyline
                  points={points
                    .map((r) => x(r[0]) + "," + y(r[column]))
                    .join(" ")}
                  fill="none"
                  stroke={color}
                  strokeWidth="2.5"
                />
                {points.map((r) => (
                  <circle key={r[0]} cx={x(r[0])} cy={y(r[column])} r="4" />
                ))}
              </g>
            );
          })}
        </g>
      </svg>
      <figcaption>
        {points.length} 个信噪比点 · 共 {points.reduce((n, r) => n + r[1], 0)}{" "}
        比特 · 误码 {points.reduce((n, r) => n + r[2], 0)} 位
      </figcaption>
    </figure>
  );
}

function Trace({ run, people }: { run: Row; people: Row[] }) {
  const events: Row[] = run.events;
  const trial = events.find((e) => e.kind === "trial_compared");
  const lab = run.delivery === "bpsk";
  const data = run.delivery === "table";
  const project = lab || data;
  const last = events.filter((e) => e.kind === "request").at(-1);
  const tasks: Row[] = events.find((e) => e.kind === "plan")?.tasks ?? [];
  const brief = events.find((e) => e.kind === "brief")?.brief;
  const traces: Row[] = run.artifact
    ? (events.find((e) => e.kind === "contributions")?.rows ?? [])
    : [];
  const name = (n: number) =>
    events.find((e) => e.role === n)?.name ??
    people.find((m) => m.role === n)?.name ??
    "#" + n;
  const tokens = events.filter((e) => e.kind === "response");
  const metered =
    tokens.length === run.calls &&
    tokens.every((e) => e.prompt_tokens != null && e.completion_tokens != null);
  return (
    <>
      <div className="missionMeta" role="status">
        <strong>
          {run.status === "running"
            ? last
              ? stages[last.stage]
              : "正在分工"
            : run.artifact
              ? run.old
                ? "历史交付"
                : lab
                  ? "已交付实验"
                  : data
                    ? "已交付数据分析"
                    : "已交付文稿"
              : run.status === "superseded"
                ? "历史交付 · 原依据已失效"
                : "未交付"}
        </strong>
        <span>
          {run.calls} / {run.limit} 次调用 · 返工 {run.reworks} 轮
          {run.seconds != null ? " · " + run.seconds + " 秒" : ""}
        </span>
      </div>
      <p className="missionGoal">{run.goal}</p>
      {run.reason && <p className="missionHold">{run.reason}</p>}
      {run.diagnosis && (
        <details className="missionDiagnosis">
          <summary>查看停止依据 · {run.diagnosis.title}</summary>
          {run.diagnosis.verified && (
            <p>
              已核对 {name(run.diagnosis.role)} 的回件 #
              {run.diagnosis.receipts.join("、#")}，合计 {run.diagnosis.seconds}{" "}
              秒。仅指本次回件。
            </p>
          )}
          {run.diagnosis.also && <p>{run.diagnosis.also.action}</p>}
          <p>{run.diagnosis.action}</p>
        </details>
      )}
      {run.artifact && (
        <section
          aria-label={lab ? "实验成果" : data ? "表格成果" : "最终文稿"}
          className="missionFile"
        >
          <div>
            <strong>
              {lab ? "实验报告" : data ? "数据分析报告" : "文稿"} #
              {run.artifact.draft}
            </strong>
            {project && (
              <button onClick={() => download(run, true)}>
                <Download size={14} />
                {data ? "下载复算包" : "下载实验包"}
              </button>
            )}
            <button onClick={() => download(run)}>
              <Download size={14} />
              下载 Markdown
            </button>
          </div>
          {lab && (
            <>
              <ExperimentCurve points={run.artifact.points} />
              {trial && (
                <section
                  className="trialEvidence"
                  aria-label="同一批数据的判决对照"
                >
                  <strong>
                    {trial.switch
                      ? "程序纠正了复发的判决错误"
                      : trial.actual === "passed"
                        ? "成员首次判决就通过"
                        : "保留常规返工"}
                  </strong>
                  <p>
                    依据来自本项目实验 #{run.learned_from}
                    。执行成员先独立作答，历史方法没有写进提示。
                  </p>
                  {trial.checked > 0 && (
                    <p>
                      同一批 {trial.checked}{" "}
                      个接收值，对照最近符号规则，旧方法比成员初答纠正{" "}
                      {trial.fixed} 位，新增错误 {trial.lost}{" "}
                      位。这里比较算法的判决，不计信道噪声造成的误码。
                    </p>
                  )}
                  {trial.switch && (
                    <small>
                      程序在隔离环境实跑了修复方案。此次修复不计为成员独立答对。
                    </small>
                  )}
                </section>
              )}
              <small>
                实验包包含复跑代码、原始样本、逐点计数、曲线和报告。请在空目录运行。
              </small>
              {events.some((e) => e.kind === "synthesis") && (
                <p>
                  模型判决未通过。Nivri
                  根据校准样本重新推导了判决规则，再在容器中复算。
                </p>
              )}
            </>
          )}
          {lab ? (
            <>
              <table className="experimentTable" aria-label="逐点误码率">
                <thead>
                  <tr>
                    <th>dB</th>
                    <th>错误 / 比特</th>
                    <th>实测</th>
                    <th>理论</th>
                  </tr>
                </thead>
                <tbody>
                  {run.artifact.points.map(
                    ([db, n, errors, observed, reference]: number[]) => (
                      <tr key={db}>
                        <th scope="row">{db}</th>
                        <td>
                          {errors} / {n}
                        </td>
                        <td>{(observed * 100).toFixed(2)}%</td>
                        <td>{(reference * 100).toFixed(2)}%</td>
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
              <p>
                {
                  run.artifact.text
                    .split("## 结果解读\n\n")[1]
                    ?.split("\n\n")[0]
                }
              </p>
              <details>
                <summary>查看完整报告与复跑说明</summary>
                <pre>{run.artifact.text}</pre>
              </details>
            </>
          ) : data ? (
            <>
              <small>{run.artifact.rows} 行原始记录 · 逐行复算一致</small>
              <dl className="tableResults" aria-label="已核对的分析结果">
                {run.artifact.findings.map((row: Row, i: number) => (
                  <div key={i}>
                    <dt>
                      {row.formula} · {row.operation}
                    </dt>
                    <dd>{row.result}</dd>
                  </div>
                ))}
              </dl>
              <details>
                <summary>查看完整报告和复算方法</summary>
                <pre>{run.artifact.text}</pre>
              </details>
            </>
          ) : (
            <pre>{run.artifact.text}</pre>
          )}
          <small>
            复核人 {name(run.reviewer)} · 回执 #{run.artifact.review}
            。仍需本人判断，未代签项目验收。
          </small>
        </section>
      )}
      {brief && (
        <p>
          程序按指定栏目编排 · {brief.serial ? "依次撰写" : "各组独立撰写"} ·{" "}
          {brief.labels.join("、")}
        </p>
      )}
      {!!traces.length && (
        <details>
          <summary>核对各组内容在成稿中的去向</summary>
          <p>
            仅列出在该组最后一份回件和成稿中都能找到、在目标和其他组回件中未找到的连续原文。改写内容的贡献仍未知。
          </p>
          {traces.map((x) => (
            <div className="selectionEvidence" key={x.part}>
              {name(x.role)} · 任务 {x.part} · 回件 #{x.receipt}
              <p>
                {x.quote
                  ? "可核原文「" + x.quote + "」"
                  : "未找到可单独归属的原文"}
              </p>
            </div>
          ))}
        </details>
      )}
      {!!tasks.length && (
        <ol className="missionTasks" aria-label="自动分工">
          {tasks.map((t) => {
            const change = events.find(
              (e) =>
                ["writer_change", "method_change"].includes(e.kind) &&
                e.part === t.index,
            );
            const repaired = events.some(
              (e) => e.kind === "method_repair" && e.part === t.index,
            );
            const complete = project
              ? events
                  .filter(
                    (e) =>
                      (e.kind === "checked" && e.part === t.index) ||
                      (e.kind === "return" && e.affected.includes(t.index)),
                  )
                  .at(-1)?.kind === "checked"
              : events.some(
                  (e) =>
                    e.kind === "response" &&
                    e.finish !== "length" &&
                    e.part === t.index,
                );
            return (
              <li key={t.index}>
                <b>
                  {repaired
                    ? "本机程序补救"
                    : t.role
                      ? name(change?.to_role ?? t.role)
                      : "本机程序"}
                </b>{" "}
                {t.task}
                {change && (
                  <small>
                    {change.kind === "writer_change"
                      ? name(change.from_role) +
                        " → " +
                        name(change.to_role) +
                        " 接手"
                      : "调整写法 · 核对邀请原文"}
                    {"　"}
                    {change.previous
                      ? "依据任务 #" + change.previous
                      : "本轮返工"}
                    {"　回件 #"}
                    {change.receipts.join("、#")}
                  </small>
                )}
                <small>
                  {project
                    ? t.after.length
                      ? "依赖 " + t.after.join("、") + " · "
                      : ""
                    : t.after
                      ? "接任务 " + t.after + " · "
                      : ""}
                  {complete
                    ? project
                      ? "已核对"
                      : "有回件"
                    : last?.part === t.index && run.status === "running"
                      ? "执行中"
                      : "未完成"}
                </small>
              </li>
            );
          })}
        </ol>
      )}
      <details className="missionTrace">
        <summary>查看分工依据、回件与复核</summary>
        <p>
          {run.subscription
            ? "本次已授权使用 ChatGPT 订阅。"
            : "本次只用本机模型。"}
          {data
            ? "表格保存在本机，成员只选计算方法。程序逐行复算并核对并列值，另一模型核对报告和抽查点。"
            : lab
              ? "主责提出分工。本机程序检查每位判决、计数与文件版本。另一模型单独查看目标、判决代码和当版报告。"
              : "优先由项目主责统筹，按任务相关性和负荷分工。复核人不参与实施，使用不同模型，只看到原目标和当版文稿。"}
        </p>
        <p>
          {metered
            ? "模型报告 " +
              tokens.reduce(
                (n, e) => n + e.prompt_tokens + e.completion_tokens,
                0,
              ) +
              " 个词元"
            : "用量尚未完整报告"}
        </p>
        {events.map((e) => {
          if (e.kind === "method_repair")
            return (
              <p key={e.id}>
                任务 {e.part} ·
                当前成员的选法未通过。程序在新数据上比较后，改用已复核的
                {e.operation}方法（{e.method}），不计为成员独立完成。
              </p>
            );
          if (e.kind === "witness")
            return (
              <p key={e.id}>
                复核专用容器 #{e.id} · 边界样本 {e.probes.join("、")} →{" "}
                {e.bits?.join("、") ?? "未完成"}
              </p>
            );
          if (e.kind === "checked")
            return (
              <p key={e.id}>
                任务 {e.part} · 已核对回执 #{e.receipt}
              </p>
            );
          if (e.kind === "measurement")
            return (
              <p key={e.id}>
                隔离运行 #{e.id} · {e.failure || "取得判决序列"}
              </p>
            );
          if (e.kind === "synthesis")
            return (
              <p key={e.id}>本机程序根据校准符号推导判决 · {e.expression}</p>
            );
          if (e.kind === "trial_frozen")
            return (
              <p key={e.id}>
                作答前锁定实验 #{e.origin} 的 {e.probes}{" "}
                个反例，不增加模型调用。
              </p>
            );
          if (e.kind === "trial_compared")
            return (
              <p key={e.id}>
                同输入比较 ·{" "}
                {e.switch ? "发现同类错误，准备实测历史方法" : "保留当前流程"}
              </p>
            );
          if (e.kind === "lesson_used")
            return (
              <p key={e.id}>采用反例修正 · {e.expression} · 仍需重新运行复核</p>
            );
          if (e.kind === "recount")
            return (
              <p key={e.id}>
                按原始 CSV 逐位复核 · {e.totals.join("、")} 位出错
              </p>
            );
          if (e.kind === "inspection")
            return (
              <p key={e.id}>
                复核 #{e.review} · {e.verdict} · {e.reason}
              </p>
            );
          if (e.kind === "request")
            return (
              <p key={e.id}>
                #{e.id} {e.stage} · {e.name} ·{" "}
                {e.provider === "codex" ? "ChatGPT · " : ""}
                {e.model}{" "}
                {e.parents.length ? " · 引用 #" + e.parents.join("、#") : ""}
              </p>
            );
          if (e.kind === "response" && e.finish === "length")
            return (
              <p key={e.id}>
                回件 #{e.id} 达到输出上限 · {e.seconds}{" "}
                秒。已计入本次调用，未保留残文。
              </p>
            );
          if (e.kind === "response")
            return (
              <details key={e.id}>
                <summary>
                  回件 #{e.id} · {e.seconds} 秒
                </summary>
                <pre>{e.text}</pre>
              </details>
            );
          if (e.kind === "assembly")
            return (
              <details key={e.id}>
                <summary>
                  合并互补段落 #{e.parents.join("、#")} → 文稿 #{e.id}
                </summary>
                <pre>{e.text}</pre>
              </details>
            );
          if (e.kind === "decision" && e.check.findings)
            return (
              <div key={e.id}>
                <p>
                  复核 #{e.review} 对文稿 #{e.draft} 判为
                  {verdict[e.check.verdict]}
                </p>
                {e.check.findings.map(
                  (f: { label: string; line: number; reason: string }) => (
                    <p key={f.line}>
                      <strong>
                        {f.label} · 第 {f.line} 行
                      </strong>
                      <br />
                      {f.reason}
                    </p>
                  ),
                )}
              </div>
            );
          if (e.kind === "decision")
            return (
              <p key={e.id}>
                复核 #{e.review} 对文稿 #{e.draft} 判为
                {verdict[e.check.verdict]}。第 {e.check.line} 行，
                {e.check.reason} {e.defect && "本机检查未通过。" + e.defect}
              </p>
            );
          if (e.kind === "return" && e.part && e.source) {
            const cut = events.some(
              (x) => x.id === e.source && x.finish === "length",
            );
            return (
              <p key={e.id}>
                {e.review === null ? "本机检查退回" : "复核退回"}
                ，重做受影响的任务 {e.affected.join("、")}。
                {cut ? "请原作者缩短重写。" : e.review === null && e.reason}
              </p>
            );
          }
          if (e.kind === "return")
            return (
              <p key={e.id}>
                {e.review === null ? "本机检查退回" : "退回"}
                {e.part
                  ? "任务 " +
                    e.part +
                    "，重做受影响的任务 " +
                    e.affected.join("、")
                  : "主笔修改整稿"}
                。{e.reason}
              </p>
            );
          if (
            e.kind === "invalid" &&
            events.some(
              (x) =>
                x.kind === "return" &&
                x.source === e.source &&
                x.reason === e.issue,
            )
          )
            return null;
          if (e.kind === "invalid")
            return (
              <p key={e.id}>
                回件 #{e.source} 不符合{e.stage}要求，未采纳。{e.issue}
              </p>
            );
          return null;
        })}
      </details>
    </>
  );
}

export function Mission({
  space,
  token,
  project,
  members,
  models,
  refreshOwner,
}: Props) {
  // Keep the editor mounted. A cached team is usable only for the same project bindings.
  const roster = JSON.stringify(
    members
      .filter(
        ({ binding }) =>
          binding?.mode === "model" &&
          binding.project === project.key &&
          binding.project_id === project.id,
      )
      .map(({ number, id, binding }) => [
        number,
        id,
        binding.id,
        binding.model_revision,
      ]),
  );
  const [snapshot, setSnapshot] = useState<{ roster: string; info: Row }>();
  const info = snapshot?.roster === roster ? snapshot.info : undefined;
  const [goal, setGoal] = useState("");
  const drafts = useRef<Record<string, string>>({});
  const [limit, setLimit] = useState(12);
  const [fourOnly, setFourOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [warning, warn] = useState("");
  const [selected, select] = useState(0);
  const [missing, setMissing] = useState(false);
  const [readError, setReadError] = useState("");
  const [refresh, load] = useState(0);
  const [composing, compose] = useState(false);
  const [useChat, setUseChat] = useState(false);
  const [taskChoice, setTaskChoice] = useState<TaskSelection>();
  const taskModels = taskChoice?.keys;
  const picking = taskChoice !== undefined;
  const awaitingChoice = picking && taskChoice.keys.length !== 2;
  const [delivery, setDelivery] = useState("auto");
  const [csv, setCsv] = useState("");
  const [citation, cite] = useState<Row>();
  const [share, setShare] = useState(false);
  const [fresh, setFresh] = useState(false);
  const experiment = delivery === "bpsk";
  const dataProject = delivery === "table";
  const selection = delivery === "selection";
  const [pair, setPair] = useState(false);
  const calculate = selection && !pair && !useChat && !info?.with_chatgpt;
  const initialSource = useRef(true);
  const [grant, approve] = useState<Row>();
  const [refreshing, setRefreshing] = useState(false);
  const current = info?.current;
  const running = current?.status === "running";
  const serial = useRef(0);
  const ref = { key: project.key, expected: project.id };
  const source =
    useChat && !awaitingChoice
      ? { with_chatgpt: true, ...(picking ? { model_pair: taskModels } : {}) }
      : {};
  const subscribed = !!info?.with_chatgpt;
  const publicTask = useChat && subscribed && delivery === "public";
  const samples = publicTask ? { public_samples: csv } : {};
  const automatic = delivery === "auto" && !useChat && !subscribed;
  const cap = publicTask || (automatic && fourOnly) ? 4 : limit;
  const draftAvailable = !!(info?.enabled || (info?.can_compute && composing));
  const preview = useGoalPreview({
    active: draftAvailable && !running && (!current || composing),
    screenOnly: !automatic,
    project,
    space,
    token,
    goal,
    limit: cap,
    stamp: info?.stamp,
    revision: refresh,
  });
  const zero = automatic && preview.plan?.limit === 0;
  function intentChanged() {
    approve(undefined);
    load((n) => n + 1);
  }
  function switchDraft(external: boolean, kind: string) {
    // Keep local data descriptions out of the subscription form. A draft never carries a permit.
    drafts.current[
      useChat && delivery !== "public" ? "subscription" : delivery
    ] = goal;
    approve(undefined);
    setGoal(
      drafts.current[external && kind !== "public" ? "subscription" : kind] ??
        "",
    );
    setDelivery(kind);
    setPair(false);
    cite(undefined);
    setCsv("");
    setShare(false);
    setFresh(false);
    warn("");
  }
  const signed = JSON.stringify([
    roster,
    info?.stamp,
    goal.trim(),
    cap,
    source,
    samples,
  ]);
  const reviewed =
    !!grant && grant.signed === signed && !!grant.public_scope === publicTask;
  function resetTemporary() {
    if (!picking) return;
    switchDraft(false, "auto");
    setTaskChoice(undefined);
    setUseChat(false);
  }
  useEffect(() => {
    approve(undefined);
  }, [roster]);
  useEffect(() => {
    if (missing) return;
    let timer: number | undefined;
    const generation = ++serial.current;
    async function update() {
      try {
        const value = await ownerRequest(
          { space, token },
          {
            ...ref,
            ...source,
            op: "mission_status",
            ...(selected ? { run: selected } : {}),
          },
        );
        if (serial.current !== generation) return;
        if (
          selected &&
          (value?.current?.id !== selected ||
            !value?.history?.some((r: Row) => r.id === selected))
        )
          throw new OwnerRejection("任务编号不符。");
        setSnapshot({ roster, info: value });
        setReadError("");
        setRefreshing(false);
        const initial = initialSource.current;
        initialSource.current = false;
        if (initial && !useChat && !value.enabled && value.has_chatgpt) {
          setUseChat(true);
          return;
        }
        if (value.busy || value.current?.status === "running")
          timer = window.setTimeout(update, 1100);
      } catch (err) {
        if (serial.current === generation) {
          setRefreshing(false);
          setSnapshot(undefined);
          setReadError(
            "进度读取失败。" +
              (err instanceof OwnerRejection
                ? err.message
                : "请检查本机连接后再试。"),
          );
        }
      }
    }
    void update();
    return () => {
      serial.current++;
      window.clearTimeout(timer);
    };
  }, [
    space,
    token,
    project.id,
    roster,
    selected,
    missing,
    refresh,
    useChat,
    taskModels,
    models.map((m) => m.model_key).join(","),
  ]);
  const sourceLocked =
    busy || refreshing || !!info?.busy || subscribed || useChat;
  function navigate(id: number) {
    serial.current++;
    resetTemporary();
    setSnapshot(undefined);
    select(id);
    compose(false);
    approve(undefined);
    warn("");
    load((n) => n + 1);
  }
  function follow(result: Row, resume = false) {
    const id = result?.run;
    if (
      !Number.isSafeInteger(id) ||
      id < 1 ||
      (resume
        ? id !== current?.id
        : info?.history.some((r: Row) => r.id === id))
    )
      throw Error("没有收到预期的任务编号。");
    navigate(id);
  }
  function unknownReceipt() {
    navigate(0);
    setMissing(true);
  }
  async function sourceAction(op: string, data: Row = {}) {
    if (sourceLocked) return;
    const writes = [
      "correct",
      "recheck",
      "defer_source",
      "calculation_correct",
      "calculation_recheck",
    ].includes(op);
    warn("");
    setBusy(true);
    try {
      const result = await ownerRequest(
        { space, token },
        { ...ref, op: "mission_" + op, ...data },
      );
      if (writes && op !== "defer_source") follow(result);
      if (op === "defer_source") navigate(current?.id ?? selected);
      if (op === "writer_memory" || op === "selection_memory")
        load((n) => n + 1);
      if (op.startsWith("study_") || op === "selection_decide" || writes) {
        load((n) => n + 1);
        void refreshOwner().catch(() =>
          warn("更改已经保存在本机，刷新工作区后可核对。"),
        );
      }
      return result;
    } catch (err) {
      if (writes && op !== "defer_source" && !(err instanceof OwnerRejection))
        unknownReceipt();
      warn((err as Error).message + " 请核对当前版本，未自动重发。");
      if (
        writes ||
        op === "selection_decide" ||
        op === "writer_memory" ||
        op === "selection_memory"
      )
        load((n) => n + 1);
    } finally {
      setBusy(false);
    }
  }
  async function retract() {
    if (
      busy ||
      !info ||
      !(current?.sharing || current?.teaches || current?.reusable)
    )
      return;
    setBusy(true);
    warn("");
    try {
      await ownerRequest(
        { space, token },
        {
          ...ref,
          op: current.teaches ? "mission_forget_lesson" : "mission_retract",
          run: current.id,
          stamp: info.stamp,
        },
      );
    } catch (error) {
      warn((error as Error).message);
    } finally {
      setBusy(false);
      load((n) => n + 1);
    }
  }
  async function action(stop: boolean, resume = false) {
    if (busy || !info) return;
    setBusy(true);
    warn("");
    const generation = ++serial.current;
    const previewOnly = !stop && !resume && subscribed && !reviewed;
    try {
      if (previewOnly) {
        const data = await ownerRequest(
          { space, token },
          {
            ...ref,
            ...source,
            op: "mission_preview",
            goal: goal.trim(),
            stamp: info.stamp,
            ...samples,
            limit: cap,
          },
        );
        if (serial.current === generation) approve({ ...data, signed });
        return;
      }
      const result = await ownerRequest(
        { space, token },
        {
          ...ref,
          ...(stop
            ? { op: "mission_stop", run: current?.id }
            : resume
              ? { op: "mission_resume", run: current?.id, stamp: info.stamp }
              : {
                  op: "mission_start",
                  ...(automatic
                    ? {
                        delivery: "auto",
                        source_ref: preview.source,
                        ...(preview.fixed ? { keep_writers: true } : {}),
                        proof: preview.plan?.proof,
                      }
                    : {}),
                  ...(selection && !subscribed
                    ? {
                        delivery: "selection",
                        strategy: calculate ? "calculation" : "witnessed",
                        table: csv,
                        option_ref: citation?.hash ?? null,
                      }
                    : {}),
                  ...(experiment && !subscribed
                    ? {
                        delivery: "bpsk",
                        ...(fresh ? { without_lesson: true } : {}),
                      }
                    : {}),
                  ...(dataProject && !subscribed
                    ? {
                        delivery: "table",
                        table: csv,
                        share,
                        ...(citation ? { citation } : {}),
                      }
                    : {}),
                  ...source,
                  ...(subscribed ? { subscription_permit: grant!.permit } : {}),
                  goal: goal.trim(),
                  stamp: info.stamp,
                  ...samples,
                  limit: selection && !subscribed ? (calculate ? 0 : 8) : cap,
                }),
        },
      );
      if (!stop) {
        follow(result, resume);
        drafts.current = {};
        setPair(false);
        setGoal("");
        setCsv("");
        cite(undefined);
        setShare(false);
      }
    } catch (err) {
      if (previewOnly && serial.current !== generation) return;
      approve(undefined);
      if (!stop && !previewOnly && !(err instanceof OwnerRejection))
        unknownReceipt();
      warn((err as Error).message + " 请先核对进度，未自动重发。");
    } finally {
      setBusy(false);
      if (!previewOnly || serial.current === generation) load((n) => n + 1);
    }
  }
  if (missing || readError || (!info && (selected || refreshing))) {
    const pending = selected ? "任务 #" + selected : "最近一次协作";
    return (
      <section
        aria-label="自主协作"
        className="mission"
        data-pending-run={selected || undefined}
        aria-busy={!missing && !readError}
      >
        <strong>自主协作</strong>
        {missing || readError ? (
          <>
            <p role="alert">
              {missing
                ? "未取得可靠的任务编号，执行结果未知。最近一次记录可能属于其他任务。"
                : pending + " · " + readError}
              未重新派工。
            </p>
            <button
              onClick={() => {
                setMissing(false);
                setReadError("");
                resetTemporary();
                setRefreshing(true);
                if (missing) warn("上次提交结果未知，请核对目标和任务编号。");
                load((n) => n + 1);
              }}
            >
              {missing ? "查看最近一次记录" : "只核对进度"}
            </button>
          </>
        ) : (
          <p role="status">{pending} · 正在核对回执…</p>
        )}
      </section>
    );
  }
  if (!info && !warning) return null;
  const measure = (
    <Measurement
      project={project}
      space={space}
      token={token}
      locked={busy || refreshing || !!info?.busy}
    />
  );
  const offlineOnly =
    info?.can_compute && !info.enabled && !useChat && !subscribed;
  const offerCalculation = offlineOnly && !composing && !current && (
    <div className="missionActions">
      <button
        disabled={sourceLocked}
        onClick={() => {
          switchDraft(false, "auto");
          compose(true);
        }}
      >
        写下本机目标
      </button>
      <button
        disabled={sourceLocked}
        onClick={() => {
          switchDraft(false, "selection");
          compose(true);
        }}
      >
        用本机核算方案
      </button>
    </div>
  );
  if (
    !info?.enabled &&
    !current &&
    !warning &&
    !info?.has_chatgpt &&
    !composing &&
    models.length < 2
  )
    return (
      <section className="mission measureOnly" aria-label="本机核对">
        {measure}
        {offerCalculation}
      </section>
    );
  return (
    <section
      aria-label="自主协作"
      className="mission"
      data-run-id={composing ? undefined : current?.id}
      data-run-status={composing ? undefined : current?.status}
      data-run-closed={composing ? undefined : current?.closed}
    >
      <div className="missionBar">
        <strong>
          <UsersRound size={16} />
          自主协作
        </strong>
        {!!info?.history.length && (
          <select
            aria-label="过往目标"
            disabled={busy || running}
            value={selected === info.history[0]?.id ? 0 : selected}
            onChange={(e) =>
              navigate(Number(e.target.value) || info.history[0].id)
            }
          >
            <option value={0}>最近一次</option>
            {info.history.slice(1).map((r: Row) => (
              <option key={r.id} value={r.id}>
                #{r.id} {r.title}
              </option>
            ))}
          </select>
        )}
      </div>
      {warning && (
        <p role="alert">
          {warning}{" "}
          <button
            onClick={() => {
              warn("");
              load((n) => n + 1);
            }}
          >
            核对进度
          </button>
        </p>
      )}
      {info &&
        !running &&
        !useChat &&
        !subscribed &&
        (info.enabled || info.examining) && (
          <BlindExam
            space={space}
            token={token}
            project={project}
            busy={info.busy}
            running={!!info.examining}
            locked={busy || refreshing}
            refresh={() => load((n) => n + 1)}
          />
        )}
      {info &&
        !running &&
        !useChat &&
        !subscribed &&
        !info.examining &&
        !composing &&
        measure}
      {!!info?.corrections?.length &&
        !subscribed &&
        !useChat &&
        !running &&
        !composing && (
          <SourceNotices
            items={info.corrections}
            go={navigate}
            locked={sourceLocked}
            request={sourceAction}
          />
        )}
      {!!info?.study_due?.length &&
        !running &&
        !subscribed &&
        !useChat &&
        !composing && (
          <div className="sourceNotices">
            {info.study_due.map((row: Row) => (
              <div className="sourceNotice" key={row.run}>
                <span>
                  #{row.run} · {row.kind === "bpsk" ? "通信实验" : "表格分析"}　
                  {row.stage ? "第 " + row.stage + " 天可复测" : "可以再练"}
                </span>
                {row.run === current?.id ? (
                  <span>见交付下方的独答入口</span>
                ) : (
                  <button
                    disabled={sourceLocked}
                    onClick={() => navigate(row.run)}
                  >
                    查看对应交付
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      {info &&
        (info.has_chatgpt || info.can_select_pair || picking) &&
        !running &&
        (!current || composing) && (
          <div className="missionSource">
            <label>
              本次来源{" "}
              <select
                aria-label="本次来源"
                disabled={busy || refreshing || !!info.examining}
                value={picking ? "temporary" : useChat ? "codex" : "local"}
                onChange={(e) => {
                  const mode = e.target.value;
                  serial.current++;
                  setRefreshing(true);
                  switchDraft(
                    mode !== "local",
                    mode !== "local" ? "text" : "auto",
                  );
                  setUseChat(mode !== "local");
                  setTaskChoice(
                    mode === "temporary"
                      ? { keys: [], options: [] }
                      : undefined,
                  );
                  if (mode === "temporary") setLimit((v) => Math.min(8, v));
                }}
              >
                <option value="local">仅本机模型</option>
                {info.has_chatgpt && (
                  <option value="codex">包含 ChatGPT 订阅</option>
                )}
                {(info.can_select_pair || picking) && (
                  <option value="temporary">仅本次用 ChatGPT</option>
                )}
              </select>
            </label>
            {picking && (
              <TaskModels
                space={space}
                token={token}
                selection={taskChoice}
                locked={busy || refreshing || !!info.busy}
                choose={(choice) => {
                  serial.current++;
                  approve(undefined);
                  setRefreshing(true);
                  warn("");
                  setTaskChoice(choice);
                }}
              />
            )}
            {subscribed && useChat && !awaitingChoice && (
              <small>通过 Codex 使用当前登录，由同一账号的不同会话协作。</small>
            )}
          </div>
        )}
      {offerCalculation}
      {info && !info.enabled && !calculate && !(automatic && composing) && (
        <p>
          {project.mode === "core"
            ? "核心练习保留本人推导，不自动代做。"
            : "如需模型团队协作，请绑定两位使用不同模型的成员，其中一位须未参与实施。本机模型还需要不同端口。"}
        </p>
      )}
      {info &&
        !info.enabled &&
        !running &&
        !calculate &&
        !(automatic && composing) && (
          <IntentReview
            key={project.id}
            space={space}
            token={token}
            project={project}
            locked={busy || refreshing}
            changed={intentChanged}
          />
        )}
      {info &&
        !awaitingChoice &&
        (!picking || subscribed) &&
        (info.enabled ||
          (offlineOnly && (selection || automatic) && composing)) &&
        (!current || composing) &&
        !running && (
          <>
            {!subscribed && !useChat && (
              <div className="missionSource">
                <label>
                  交付类型
                  <select
                    aria-label="交付类型"
                    value={delivery}
                    disabled={busy}
                    onChange={(e) => {
                      switchDraft(false, e.target.value);
                    }}
                  >
                    <option value="auto">自动分工</option>
                    {info.enabled && (
                      <>
                        <option value="text">协作文稿</option>
                        <option value="bpsk">BPSK 仿真实验</option>
                        <option value="table">本机表格分析</option>
                      </>
                    )}
                    <option value="selection">方案选型</option>
                  </select>
                </label>
                {experiment && (
                  <small>
                    只使用本机模型。运行生成的判决算法需本机 Docker
                    和指定镜像，不联网或安装依赖。默认 −2、0、2、4 dB，每点 512
                    比特，种子 115。
                  </small>
                )}
              </div>
            )}
            {subscribed && useChat && (
              <div className="missionSource">
                <label>
                  订阅任务
                  <select
                    aria-label="订阅任务"
                    disabled={busy || refreshing}
                    value={publicTask ? "public" : "text"}
                    onChange={(e) => switchDraft(true, e.target.value)}
                  >
                    <option value="text">公开文稿</option>
                    <option value="public">公开样例 · 生成计算工具</option>
                  </select>
                </label>
              </div>
            )}
            <textarea
              aria-label="协作目标"
              value={goal}
              disabled={busy}
              rows={3}
              maxLength={automatic ? 7100 : dataProject ? 600 : 1000}
              onChange={(e) => {
                approve(undefined);
                warn("");
                setGoal(e.target.value);
              }}
              placeholder={
                automatic
                  ? offlineOnly
                    ? "例如，找出时延最低的站点，求时延的平均值"
                    : "写下目标，例如为班会写一份读书会提纲，或求时延的平均值"
                  : experiment
                    ? "例如，完成 BPSK 误码率仿真，交付代码、数据、曲线和结论"
                    : dataProject
                      ? "找出丢包数/发包数最高的站点，求时延的平均值"
                      : selection
                        ? "请选出费用不超过300元且覆盖率最高的方案。初选甲。"
                        : publicTask
                          ? "找出计算规律，做成以后能用的工具。"
                          : "只写一个目标，例如为大学读书会写一份主持提纲"
              }
            />
            {(delivery === "text" ||
              (automatic && info.enabled && !goal.includes("\n"))) && (
              <IntentReview
                key={project.id}
                space={space}
                token={token}
                project={project}
                goal={goal}
                locked={busy || refreshing}
                changed={intentChanged}
              />
            )}
            {experiment && !subscribed && (
              <label className="tableShare">
                <input
                  type="checkbox"
                  checked={fresh}
                  disabled={busy}
                  onChange={(e) => setFresh(e.target.checked)}
                />
                <span>
                  本次独立运行，不读写实验经验
                  <small>
                    默认仅在同一项目和成员绑定下，参考已复核的分工和判决反例。可在原实验中停用。
                  </small>
                </span>
              </label>
            )}
            {selection && !subscribed && !useChat ? (
              <SelectionInput
                pair={pair}
                allowPair={!!info.enabled}
                choosePair={setPair}
                locked={sourceLocked}
                request={sourceAction}
                csv={csv}
                setCsv={setCsv}
                choice={citation}
                choose={cite}
              />
            ) : dataProject && !subscribed ? (
              <div className="tableSource">
                <SourcePicker
                  locked={sourceLocked}
                  request={sourceAction}
                  choice={citation}
                  choose={cite}
                  fill={setCsv}
                />
                <label htmlFor="goal-table">
                  原始数据 <small>CSV · 仅在本机处理</small>
                </label>
                <textarea
                  id="goal-table"
                  aria-label="原始 CSV 表格"
                  readOnly={!!citation && "id" in citation}
                  value={csv}
                  disabled={busy}
                  maxLength={citation ? 1000 : 6000}
                  rows={5}
                  placeholder={
                    "站点,发包数,丢包数,时延\n北,100,5,20\n东,40,4,32"
                  }
                  onChange={(e) => {
                    warn("");
                    setCsv(e.target.value);
                  }}
                  spellCheck={false}
                />
                <p>
                  首行填列名，下面填 2 至 128
                  行。首列可以是唯一标识，其余填数字。按列名写目标，支持加减乘除、绝对差、最大值、最小值、合计、平均值、中位数、极差和趋势。
                </p>
                <label className="tableShare">
                  <input
                    type="checkbox"
                    checked={share}
                    onChange={(e) => setShare(e.target.checked)}
                    disabled={busy}
                  />
                  <span>
                    允许本次借用并共享已核验的方法
                    <small>
                      仅限此本机工作区内也选择共享的项目。原表、原话和成员身份不随方法传递。可在成果下停止分享。
                    </small>
                  </span>
                </label>
              </div>
            ) : automatic ? (
              <GoalPreview
                {...preview}
                follow={(text) => {
                  approve(undefined);
                  warn("");
                  setGoal(text);
                }}
                remember={(memory) =>
                  void sourceAction(
                    memory.kind === "selection"
                      ? "selection_memory"
                      : "writer_memory",
                    {
                      goal: goal.trim(),
                      limit,
                      source_ref:
                        memory.kind === "selection" ? preview.source : null,
                      proof: preview.plan?.proof,
                      stamp: info.stamp,
                      previous: memory.previous,
                      enabled: !memory.enabled,
                    },
                  )
                }
                locked={sourceLocked}
                hasGoal={!!goal.trim()}
              />
            ) : publicTask ? (
              <PublicSheet
                value={csv}
                edit={(v) => {
                  approve(undefined);
                  warn("");
                  setCsv(v);
                }}
                locked={busy || refreshing}
              />
            ) : experiment && !subscribed ? (
              <p>
                团队拆解、编写算法并独立复核，最多返工 2 轮。可指定 0,2,4
                dB、每点 512 比特、种子 115。
              </p>
            ) : (
              <p>
                自动拆解、分工、撰写、独立复核并交付文稿。最多返工 2 轮、运行{" "}
                {info.seconds / 60} 分钟。
                {subscribed
                  ? "会向 ChatGPT 发送本次公开目标、任务片段、必要的前序回件与复核意见。不会附上项目文件、记忆或历史。"
                  : "只用本机模型，不执行代码或对外发送。"}
              </p>
            )}
            {!automatic && goal.trim() && !preview.plan?.ready && (
              <p aria-live="polite" className="missionScope">
                {preview.plan?.message || "正在本机核对目标…"}
              </p>
            )}
            {!calculate && !zero && !offlineOnly && (
              <details>
                <summary>本次可用成员与调用上限</summary>
                {info.seats
                  .filter(
                    (m: Row) =>
                      (!selection && !publicTask) ||
                      m.role === info.lead ||
                      m.role === info.reviewer,
                  )
                  .map((m: Row) => (
                    <p key={m.role}>
                      {m.name} · {m.model} ·{" "}
                      {m.provider === "codex"
                        ? "ChatGPT 订阅"
                        : "端口 " +
                          m.port +
                          " · 每次最多生成 " +
                          m.tokens +
                          " 个词元"}
                    </p>
                  ))}
                <label>
                  最多调用{" "}
                  <select
                    aria-label="最多调用"
                    value={selection ? 8 : cap}
                    disabled={busy || selection || publicTask}
                    onChange={(e) => {
                      approve(undefined);
                      const next = Number(e.target.value);
                      setFourOnly(next === 4);
                      if (next !== 4) setLimit(next);
                    }}
                  >
                    {(publicTask
                      ? [4]
                      : selection
                        ? [8]
                        : automatic &&
                            (fourOnly ||
                              (preview.plan?.kind === "group_tool" &&
                                preview.plan.limit === 4))
                          ? [4, 5, 7, 8, 9, 12]
                          : [5, 7, 8, 9, 12]
                    ).map((v) => (
                      <option key={v} value={v}>
                        {v} 次
                      </option>
                    ))}
                  </select>
                </label>
              </details>
            )}
            {subscribed && (
              <div className="missionScope">
                {info.seats
                  .filter(
                    (m: Row) =>
                      !publicTask ||
                      m.role === info.lead ||
                      m.role === info.reviewer,
                  )
                  .map((m: Row) => (
                    <p key={m.role}>
                      {m.role === info.reviewer ? "复核" : "执行"} · {m.name} ·{" "}
                      {m.model} · {m.provider === "codex" ? "订阅" : "本机"}
                    </p>
                  ))}
                {publicTask && reviewed && (
                  <PublicPreview scope={grant!.public_scope} />
                )}
                {reviewed ? (
                  <p role="status">
                    已核对账号。用量窗口已用 {grant!.used.join("%、")}%
                    。本次最多 {cap}{" "}
                    次团队调用，含复核与返工。订阅用量按平台计算，不使用 API
                    密钥。
                  </p>
                ) : (
                  <p>先检查模型和用量，不发送目标。确认后仅授权本次协作。</p>
                )}
              </div>
            )}
            <div className="missionActions">
              {current && (
                <button
                  disabled={busy}
                  onClick={() => {
                    resetTemporary();
                    compose(false);
                  }}
                >
                  返回记录
                </button>
              )}
              <button
                className="missionLaunch"
                disabled={
                  !goal.trim() ||
                  (delivery === "public" && (!publicTask || !csv.trim())) ||
                  !preview.plan?.ready ||
                  (dataProject &&
                    (!csv.trim() ||
                      (citation &&
                        (csv.trim().length > 1000 ||
                          ("label" in citation
                            ? !citation.label.trim()
                            : !citation.id))))) ||
                  busy ||
                  info.busy ||
                  refreshing ||
                  subscribed !== useChat ||
                  (selection && pair && !info.enabled)
                }
                onClick={() => action(false)}
              >
                {info.busy
                  ? "已有任务运行中"
                  : subscribed
                    ? busy
                      ? "正在核对…"
                      : reviewed
                        ? "确认外发 · 最多 " + cap + " 次"
                        : "检查 ChatGPT 额度"
                    : automatic
                      ? preview.plan?.kind === "project_updates"
                        ? "按新原件整批复算"
                        : preview.plan?.kind === "group_tool"
                          ? preview.plan.reuse
                            ? "用原程序计算"
                            : preview.plan.transfer
                              ? "核验借入方法"
                              : zero
                                ? preview.plan.challenge
                                  ? "生成并核对候选"
                                  : "生成并核对工具"
                                : "团队研发 · 最多 " +
                                  preview.plan.limit +
                                  " 次"
                          : preview.plan?.kind === "brief"
                            ? zero
                              ? "按原件对照"
                              : "团队核对 · 最多 " + preview.plan.limit + " 次"
                            : zero
                              ? "按原件核算"
                              : preview.plan?.kind === "bpsk"
                                ? "运行本机实验 · 最多 " + limit + " 次"
                                : preview.plan?.kind === "text" ||
                                    preview.plan?.kind === "selection"
                                  ? "交给团队 · 最多 " +
                                    preview.plan.limit +
                                    " 次"
                                  : preview.plan?.kind === "project_direction"
                                    ? "仅查看项目"
                                    : "等待明确目标"
                      : selection
                        ? calculate
                          ? "核算方案 · 不调用模型"
                          : "核对方案 · 最多 8 次"
                        : dataProject
                          ? "分析本机数据 · 最多 " + limit + " 次"
                          : experiment
                            ? "运行本机实验 · 最多 " + limit + " 次"
                            : "交给团队 · 最多 " + limit + " 次"}
                <ArrowRight size={14} />
              </button>
            </div>
          </>
        )}
      {current && (!composing || running) && (
        <>
          {!!info?.project_updates?.length && (
            <UpdateReceipt
              rows={info.project_updates}
              current={current.id}
              select={navigate}
              locked={sourceLocked}
            />
          )}
          {current.delivery === "group_tool" ? (
            <GroupTool
              run={current}
              save={(archive) => download(current, archive)}
            />
          ) : current.delivery === "brief" ? (
            <BriefReport run={current} save={() => download(current)} />
          ) : current.delivery === "calculation" ? (
            <CalculationReport
              run={current}
              save={(archive) => download(current, archive)}
            />
          ) : current.delivery === "selection" ? (
            <SelectionReport
              key={current.id}
              run={current}
              locked={sourceLocked}
              request={sourceAction}
              save={() => download(current)}
            />
          ) : (
            <Trace run={current} people={info.seats} key={current.id} />
          )}
          {current.citation && !current.old && !subscribed && !useChat && (
            <SourceReview
              key={
                current.id +
                "-" +
                current.citation.target +
                "-" +
                current.citation.state
              }
              go={navigate}
              locked={sourceLocked}
              request={sourceAction}
              run={current}
              enabled={current.citation.local ? info.can_compute : info.enabled}
              stamp={info.stamp}
              save={(archive) =>
                download(
                  { ...current, historical: true, artifact: { archive } },
                  true,
                )
              }
            />
          )}
          {!!current.artifact &&
            !current.old &&
            !subscribed &&
            !useChat &&
            ["table", "bpsk"].includes(current.delivery) && (
              <ProjectPractice
                key={"study-" + current.id}
                run={current.id}
                locked={sourceLocked}
                request={sourceAction}
              />
            )}
          {current.teaches && !subscribed && !current.old && (
            <div className="missionActions">
              <span>本项目可在新实验检验这次反例。</span>
              <button disabled={busy || info.busy} onClick={retract}>
                停用实验反例
              </button>
            </div>
          )}
          {current.reusable !== undefined && info.can_compute && !useChat && (
            <div className="missionActions">
              {current.reusable ? (
                <>
                  <span>同项目可直接算新数据。停用后保留既有结果。</span>
                  <button
                    disabled={
                      sourceLocked ||
                      !!goal.trim() ||
                      !!drafts.current.auto?.trim()
                    }
                    onClick={() => {
                      const header = current.group_result.header;
                      switchDraft(false, "auto");
                      setGoal(
                        "请用项目工具，按" +
                          header[0] +
                          "计算" +
                          header.at(-1) +
                          "。\n" +
                          header.slice(0, -1).join(",") +
                          "\n",
                      );
                      compose(true);
                    }}
                  >
                    填入新数据
                  </button>
                  <button disabled={sourceLocked} onClick={retract}>
                    停用此版工具
                  </button>
                </>
              ) : (
                <span>此版已停用，既有交付仍可核对。</span>
              )}
            </div>
          )}
          {current.reusable &&
            !current.old &&
            !current.group_result?.transfer &&
            info.can_compute &&
            !useChat && (
              <ToolScope
                key={current.id}
                run={current.id}
                locked={sourceLocked}
                request={sourceAction}
              />
            )}
          {current.reuse && !subscribed && !useChat && (
            <div className="missionActions">
              <button
                disabled={sourceLocked}
                onClick={() => navigate(current.reuse.origin)}
              >
                查看来源任务 #{current.reuse.origin}
              </button>
            </div>
          )}
          {current.sharing && !subscribed && (
            <div className="missionActions">
              <span>后续项目可以借用本次已核验的方法</span>
              <button disabled={busy || info.busy} onClick={retract}>
                停止分享方法
              </button>
            </div>
          )}
          <div className="missionActions">
            {current.resumable &&
              !subscribed &&
              !useChat &&
              info?.enabled &&
              info.history[0]?.id === current.id && (
                <button
                  disabled={busy || info.busy}
                  onClick={() => action(false, true)}
                >
                  {current.delivery === "text"
                    ? "核对回执并接续本机文稿"
                    : current.delivery === "brief"
                      ? "核对回执并接续交接简报"
                      : current.delivery === "selection"
                        ? "核对回执并接续本机选型"
                        : current.delivery === "table"
                          ? "核对回执并接续本机表格"
                          : "核对回执并接续本机实验"}
                </button>
              )}
            {running ? (
              <button disabled={busy} onClick={() => action(true)}>
                <Square size={12} />
                停止本次协作
              </button>
            ) : (
              (info.enabled || info.has_chatgpt || offlineOnly) && (
                <button
                  disabled={busy || info.busy}
                  onClick={() => {
                    if (offlineOnly)
                      switchDraft(
                        false,
                        delivery === "selection" ? "selection" : "auto",
                      );
                    compose(true);
                  }}
                >
                  写下新目标
                </button>
              )
            )}
          </div>
        </>
      )}
    </section>
  );
}
