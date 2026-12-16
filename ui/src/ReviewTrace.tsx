import { Fragment, useState } from "react";
import {
  ArrowRight,
  BookOpenCheck,
  CircleCheck,
  CircleAlert,
  Pause,
  Play,
  ScanText,
} from "lucide-react";

type Row = Record<string, any>;

const messages: Record<string, string> = {
  withheld: "未另选时间依据，预算待核实",
  unverified: "缺少可核对的上限或用时",
  wrong_limit: "答复中的上限与已确认预算不符",
  over_budget: "计划用时超过已确认上限",
  consistent: "复核人标注的数值符合预算",
  ambiguous: "时间口径不明确，暂缓验收",
  annotation_mismatch: "复核标注和原文不一致",
};
const terms: Record<string, string> = {
  limit: "原文上限",
  plan: "计划",
  total: "合计",
  excluded: "不计入",
  ambiguous: "待核",
};
function parts(text: string, spans: Row[]) {
  const chars = Array.from(text);
  let start = 0;
  return (
    <>
      {spans.map((x) => {
        const before = chars.slice(start, x.start).join("");
        start = x.end;
        return (
          <Fragment key={x.start}>
            {before}
            <mark
              className={"part-" + x.kind}
              title={x.day + " · " + terms[x.kind]}
            >
              {chars.slice(x.start, x.end).join("")}
            </mark>
          </Fragment>
        );
      })}
      {chars.slice(start).join("")}
    </>
  );
}

export function Verdict({ job, author }: { job: Row; author: Row }) {
  const info = job.budget_review;
  const text = author?.reply?.text;
  const ok = info?.check === "consistent";
  const spent = info?.planned_minutes;
  const max = info?.minutes;
  const risk = info?.check === "over_budget";
  const difference =
    max != null && spent != null ? Math.round((spent - max) * 100) / 100 : null;
  const label = info?.reviewer.planned_minutes;
  const stated = info?.reviewer.stated_limit;
  const decision = job.reply?.result;
  if (!job.reply) return null;
  return (
    <section
      className={"currentReply " + (info && !ok ? "attention" : "")}
      aria-label="最新答复"
    >
      {text && (
        <div className="authorQuote">
          <div className="metaLine">
            {author.name} · {author.matched ? "Orca 已核实会话" : "本机回报"}
          </div>
          <div>{parts(text, info?.spans ?? [])}</div>
        </div>
      )}
      {info && (
        <div className="receiptAnalysis">
          <div className="auditTitle">
            {ok ? <CircleCheck size={16} /> : <CircleAlert size={16} />}
            <strong>{messages[info.check]}</strong>
          </div>
          {difference !== null && (
            <div className="meterWrap">
              <div className="auditNumbers">
                <span>
                  单日最高 <b>{spent}</b> / {max} 分钟
                </span>
                <strong>
                  {difference > 0
                    ? "超出 " + difference + " 分钟"
                    : difference === 0
                      ? "刚好用完"
                      : "剩余 " + -difference + " 分钟"}
                </strong>
              </div>
              <div className="timeMeter" aria-hidden="true">
                <span
                  style={{
                    width:
                      (Math.min(spent, max) / Math.max(spent, max, 1)) * 100 +
                      "%",
                  }}
                />
                {risk && (
                  <i
                    style={{
                      width: ((spent - max) / Math.max(spent, 1)) * 100 + "%",
                    }}
                  />
                )}
              </div>
            </div>
          )}
          <div className="compareLabels">
            <span>
              复核标注 ·{" "}
              {label == null ? "未标用时" : "用时 " + label + " 分钟"}
              {stated != null ? "，上限 " + stated + " 分钟" : ""}
            </span>
            {job.review_budget && <span>独立依据 M{job.review_budget}</span>}
          </div>
          {!ok && (
            <div className="nextAction">
              {job.accepted
                ? "旧验收已失效，请用有效依据新建任务。"
                : job.status === "fail"
                  ? "请调整方案后重新派工。"
                  : !job.source_budget
                    ? "请新建带有本人时间依据的任务。"
                    : "请补充复核，原标注会保留。"}
            </div>
          )}
          <details className="numberDetail">
            <summary>
              <ScanText size={13} /> 查看计算依据
            </summary>
            <ul>
              {info.reasons.map((r: string) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            {info.spans.map((x: Row) => (
              <div key={x.start}>
                {x.day} · {terms[x.kind]}　{x.text}
              </div>
            ))}
          </details>
        </div>
      )}
      {job.parent && (
        <div className="reviewComment">
          <div className="metaLine">
            {job.name} · {job.matched ? "Orca 已核实会话" : "本机回报"} ·{" "}
            {decision === "pass"
              ? "成员判为通过"
              : decision === "fail"
                ? "成员未通过"
                : "成员暂缓"}
          </div>
          <div>{job.reply.text}</div>
          {job.reply.counterexample && (
            <div className="counter">反例 · {job.reply.counterexample}</div>
          )}
        </div>
      )}
    </section>
  );
}

function Drill({
  hint,
  busy,
  act,
}: {
  hint: Row;
  busy: boolean;
  act: (d: Row) => void;
}) {
  const q = hint.drill;
  const [value, write] = useState("");
  const [mode, select] = useState("");
  const next = () => act({ op: "lesson_drill", source: hint.source });
  if (!q)
    return (
      <button className="drillStart" onClick={next} disabled={busy}>
        亲手练一道变式 <ArrowRight size={14} />
      </button>
    );
  if (q.correct != null)
    return (
      <div className="miniDrill">
        <strong>
          {q.correct ? "答对了" : "再核对一下"} ·{" "}
          {q.assisted ? "借助了提示" : "本人独立作答"}
        </strong>
        <div>
          你的答案 {q.minutes} 分钟。{q.explanation}
        </div>
        <span className="metaLine">
          独立答对 {q.independent} / 共 {q.attempts} 次 · 不计入能力等级
        </span>
        {q.due ? (
          <button className="drillStart" onClick={next} disabled={busy}>
            换题再测 <ArrowRight size={14} />
          </button>
        ) : (
          <span className="metaLine">
            参考依据仍有效时，{new Date(q.again).toLocaleDateString("zh-CN")}{" "}
            可复测
          </span>
        )}
      </div>
    );
  return (
    <form
      className="miniDrill"
      onSubmit={(e) => {
        e.preventDefault();
        act({
          op: "lesson_answer",
          source: hint.source,
          drill: q.id,
          minutes: Number(value),
          assisted: mode === "help",
        });
      }}
    >
      <strong>换个情境试试</strong>
      <div>{q.question}</div>
      <div className="drillControls">
        <input
          required
          type="number"
          min={0}
          max={1440}
          placeholder="分钟"
          aria-label="我的答案（分钟）"
          value={value}
          onChange={(e) => write(e.target.value)}
        />
        <select
          required
          aria-label="作答方式"
          value={mode}
          onChange={(e) => select(e.target.value)}
        >
          <option value="">选择作答方式</option>
          <option value="alone">独立完成</option>
          <option value="help">借助提示</option>
        </select>
        <button disabled={busy || !mode || !value}>核对答案</button>
      </div>
      <div className="metaLine">只记首次作答，留在本机。</div>
    </form>
  );
}

export function Lesson({
  hint,
  busy,
  change,
  act,
}: {
  act: (d: Row) => void;
  hint: Row;
  busy: boolean;
  change: () => void;
}) {
  return (
    <details className="keepLesson">
      <summary>
        <BookOpenCheck size={15} />
        <span>
          {hint.enabled ? "下次核对" : "提示已暂停"} · {hint.title}
        </span>
        {hint.drill?.due && <span>可复测</span>}
        <ArrowRight size={13} />
      </summary>
      <div>{hint.text}</div>
      <div className="metaLine">
        源自{hint.code === "json" ? "执行" : "复核"} #{hint.source} · 方法 v
        {hint.version} · 仅用于本项目
        {hint.budget ? "的同一时间依据" : ""}
      </div>
      <div className="lessonScore">
        已试 {hint.used} 次　原题修复 {hint.repairs}　异题验收 {hint.wins}　复发{" "}
        {hint.recurrences}
      </div>
      {!!hint.recurrences && !hint.enabled && (
        <div>试用后同类问题再次出现，已暂停推荐。</div>
      )}
      {hint.budget && hint.enabled && (
        <Drill key={hint.drill?.id ?? 0} hint={hint} busy={busy} act={act} />
      )}
      <div className="lessonFoot">
        <span>
          {hint.enabled
            ? "下次预览时可选，不会自动发送。"
            : "可在重新评估后恢复试用。"}
        </span>
        <button onClick={change} disabled={busy}>
          {hint.enabled ? <Pause size={13} /> : <Play size={13} />}
          {hint.enabled ? "暂停提示" : "恢复试用"}
        </button>
      </div>
    </details>
  );
}

export function Suggestions({
  hints,
  picked,
  select,
  busy,
}: {
  hints: Row[];
  picked?: number;
  select: (id?: number) => void;
  busy: boolean;
}) {
  if (!hints.length) return null;
  return (
    <div className="jobSuggestions">
      <div className="metaLine">
        <BookOpenCheck size={14} /> 从上次复核中学到 · 仅附上勾选的提示
      </div>
      {hints.map((h) => (
        <label key={h.source}>
          <input
            type="checkbox"
            checked={picked === h.source}
            disabled={busy}
            onChange={(e) => select(e.target.checked ? h.source : undefined)}
          />
          <span>
            <b>{h.title}</b>　
            <small>
              {h.code === "json" ? "执行" : "复核"} #{h.source}
            </small>
            <br />
            {h.text}
          </span>
        </label>
      ))}
    </div>
  );
}
