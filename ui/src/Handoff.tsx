import type { Row } from "./types";
import { jobLabels as labels, phaseLabels } from "./activityLabels";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, RefreshCw, X } from "lucide-react";
import { ownerRequest, OwnerRejection, type Review } from "./Owner";
import { MemoryPicker } from "./References";
import { Verdict, Lesson, Suggestions } from "./ReviewTrace";
import { ConversationCheck, fingerprintLabel } from "./ConversationCheck";
import "./handoff.css";

type Props = {
  space: string;
  token: string;
  project: Row;
  note: Row;
  people: Row[];
  jobs: Row[];
  lessons: Row[];
  pending: boolean;
  send: (cmd: Row) => Promise<void>;
  refresh: (check?: Row) => Promise<Row | undefined>;
  reuse: (text: string) => void;
};
const channelLabel = (job: Row, phase: string) => {
  if (job.mode === "grok_hook") {
    if (phase === "ready") return "待本人确认";
    if (phase === "draft") return "请求已占用，待核对";
  }
  return phaseLabels[phase];
};
const provider = (j: Row) =>
  j.mode === "grok_hook"
    ? "Grok Bot 例行任务"
    : j.mode === "grok_chat"
      ? "Grok Bot 私聊"
      : j.mode === "grok"
        ? "Grok Bot"
        : "Muse 邮件";
const destination = (j: Row) =>
  j.mode === "grok_hook"
    ? "入口指纹 " + j.recipient.slice(0, 6) + "…" + j.recipient.slice(-6)
    : j.mode === "grok_chat"
      ? fingerprintLabel(j.recipient)
      : j.recipient;

function ManualChannel({
  job,
  space,
  token,
  refresh,
  busy,
  perform,
}: Pick<Props, "space" | "token" | "refresh"> & {
  job: Row;
  busy: boolean;
  perform: (task: () => Promise<void>) => Promise<void>;
}) {
  const [proof, setProof] = useState("");
  const [text, setText] = useState("");
  const [checked, check] = useState(false);
  const [failure, fail] = useState(false);
  const [conversation, compare] = useState("");
  const privateChat = job.mode === "grok_chat";
  const routine = job.mode === "grok_hook";
  const body = job.channel.message;
  const phase = job.channel.phase;
  const step = failure
    ? "failed"
    : phase === "draft"
      ? "ack"
      : phase === "ack"
        ? "running"
        : "done";
  const final = step === "done" || failure;
  const field =
    step === "ack"
      ? "受理凭据编号"
      : step === "running"
        ? "运行凭据编号"
        : failure
          ? "失败凭据编号"
          : "回信凭据编号";
  const prompt =
    step === "ack"
      ? "登记受理"
      : step === "running"
        ? "登记运行"
        : "登记" + (failure ? "失败" : "原始回信");
  const session = { space, token };
  const common = { job: job.id, reference: job.reference, checked };
  async function prepare() {
    await ownerRequest(session, {
      op: "channel_draft",
      ...(privateChat ? { conversation } : {}),
      job: job.id,
    });
    await refresh();
  }
  async function launch() {
    const packet = await ownerRequest(session, {
      op: "channel_open",
      ...common,
    });
    if (
      !packet.uri.startsWith(
        job.mode === "grok" ? "grokbot://app/v1/prompt?" : "mailto:",
      )
    )
      throw Error("请核对渠道");
    check(false);
    window.location.assign(packet.uri);
    await refresh();
  }
  const [reading, inform] = useState("");
  const [pending, hold] = useState<{ packet: Row; id?: number }>();
  const command = {
    ...common,
    recipient: job.recipient,
    phase: step,
    proof,
    ...(final ? { text } : {}),
  };
  async function inspect(packet: Row, expected?: number) {
    inform("");
    const outcome = await refresh({ ...packet, op: "channel_check" });
    if (
      outcome?.state === "recorded" &&
      (!expected || outcome.id === expected)
    ) {
      hold(undefined);
      setProof("");
      setText("");
      check(false);
      fail(false);
      inform(`已从本机读回记录 #${outcome.id}。平台执行情况请以原渠道为准。`);
      return;
    }
    if (outcome?.state === "available" && !expected) {
      hold(undefined);
      inform("未查到相同登记。当前条件符合要求，本次检查没有写入。");
      return;
    }
    throw Error("未能读回同一条记录。请核对原任务，不要重发。");
  }
  async function record() {
    inform("");
    let id: number | undefined;
    try {
      const result = await ownerRequest(session, {
        op: "channel_record",
        ...command,
      });
      id = result.id;
    } catch (error) {
      if (error instanceof OwnerRejection) throw error;
      // A lost HTTP response must never trigger another write.
    }
    hold({ packet: command, id });
    try {
      await inspect(command, id);
    } catch {
      throw Error("登记结果未核实。请只查本机记录，不要重复发送或登记。");
    }
  }
  return (
    <section className="manualChannel">
      <strong>
        {provider(job)} · {destination(job)}
      </strong>
      <small>
        {job.reference} · 来源由本人核对。平台身份与执行未自动验证。
      </small>
      {routine && phase === "ready" ? (
        <p>已保存原文。只可由本人通过本机命令确认一次。未联系例行任务。</p>
      ) : phase === "ready" ? (
        <>
          {privateChat && (
            <ConversationCheck
              key={job.id}
              value={conversation}
              change={compare}
              expected={job.recipient}
            />
          )}
          <button
            type="button"
            className="small"
            disabled={busy || (privateChat && conversation !== job.recipient)}
            onClick={() => perform(prepare)}
          >
            生成一次草稿
          </button>
        </>
      ) : (
        <>
          {body && phase === "draft" && (
            <div className="channelText">{body}</div>
          )}
          {privateChat && phase === "draft" && (
            <p>
              仅在本机显示。已核对对话指纹，不打开应用。费用或私聊上下文不符合任务要求时，请保留草稿。
            </p>
          )}
          {!routine &&
            !privateChat &&
            phase === "draft" &&
            !job.channel.opened && (
              <>
                <p>
                  {job.mode === "grok"
                    ? "先核对登录账号、目标 Bot 和空输入框，确认按量付费与超额设置符合预算。"
                    : "请核对 Muse 专属邮箱、已验证的发件地址和用量。主聊天与分支可能共享上下文。"}
                  打开会把完整草稿交给本机应用，可能同步到平台。请在应用内复查目标和原文，再决定是否发送。
                </p>
                <button
                  type="button"
                  className="small"
                  disabled={busy || !!pending || !checked}
                  onClick={() => perform(launch)}
                >
                  打开 {provider(job)} 草稿
                </button>
              </>
            )}
          {routine && phase === "draft" && (
            <p>
              {job.channel.transport === "accepted"
                ? "接口已接收，尚未核实运行。"
                : job.channel.transport === "rejected"
                  ? "请求未获接收。"
                  : "结果未知。"}
              请到原私聊核对，不要重发。
            </p>
          )}
          {!routine && phase === "draft" && job.channel.opened && (
            <small>已请求打开草稿。尚未确认受理，先查原任务，避免重发。</small>
          )}
          <details>
            <summary>登记原渠道进度</summary>
            <p>
              按同一编号回查原任务。仅登记可定位的凭据，勿填密钥。无回信、仅有链接或
              HTTP 状态时请保留待核实。
            </p>
            <label className="inlineTick">
              <input
                type="checkbox"
                disabled={busy || !!pending}
                checked={failure}
                onChange={(e) => {
                  inform("");
                  fail(e.target.checked);
                  setProof("");
                  check(false);
                }}
              />
              记录失败
            </label>
            <label>
              {field}
              <input
                disabled={busy || !!pending}
                value={proof}
                maxLength={180}
                autoComplete="off"
                onChange={(e) => {
                  inform("");
                  setProof(e.target.value);
                  check(false);
                }}
              />
            </label>
            {final && (
              <label>
                {failure ? "原始失败说明" : "原始回信"}
                <textarea
                  rows={4}
                  disabled={busy || !!pending}
                  value={text}
                  onChange={(e) => {
                    inform("");
                    setText(e.target.value);
                    check(false);
                  }}
                />
              </label>
            )}
            <button
              type="button"
              className="small"
              disabled={
                busy ||
                (!pending &&
                  (!checked || !proof.trim() || (final && !text.trim())))
              }
              onClick={() =>
                perform(() => inspect(pending?.packet || command, pending?.id))
              }
            >
              {pending ? "只查本机记录" : "先检查登记条件"}
            </button>
            <button
              type="button"
              className="small"
              disabled={
                busy ||
                !!pending ||
                !checked ||
                !proof.trim() ||
                (final && !text.trim())
              }
              onClick={() => perform(record)}
            >
              {prompt}
            </button>
          </details>
          {reading && <p role="status">{reading}</p>}
          {pending && !busy && (
            <p>登记状态待查。已保留这次输入，请先核对原记录。</p>
          )}
          <label className="inlineTick">
            <input
              type="checkbox"
              disabled={busy || !!pending}
              checked={checked}
              onChange={(e) => {
                inform("");
                check(e.target.checked);
              }}
            />
            我已核对渠道、收件人、任务编号和本次内容
          </label>
        </>
      )}
    </section>
  );
}

const ruleStatus: Record<string, string> = {
  shadow:
    "仅在本机试验。等新任务各有一次签收和退回，与事先记录的判断一致后才可选用。",
  available: "已对照新的签收和退回。默认不附加，可单独借用这条关系。",
  applied: "已加入本次自查。只带入下面的字段关系，复核人不会收到提示。",
  repeat: "与旧样本重复。本次不借用，也不作为新验证。",
  paused: "本人已暂停。按原任务派工。",
  stale: "方法或来源已失效，已停止借用。",
  stopped: "出现反例，已停止借用。",
  unsupported: "数值超出检查范围，无法推导。",
  conflict: "相同数据的复核结论冲突，暂不借用。",
  ambiguous: "现有样本支持多种解释，暂不选用。",
  unexplained: "现有方法无法解释退回原因。",
  scope_limit: "样本超过检查上限，没有得出结论。",
};
const probeStatus: Record<string, string> = {
  consistent: "符合假设，仍需核对事实",
  challenge: "与假设不符，请复核原始依据",
  failed: "未收到可检查的答复",
  format_error: "答复格式有误，未检验关系",
  unsupported: "数值超出范围，未得出结论",
  stale: "依据已失效，未得出结论",
  paused: "开关已变化，本次未检查",
  stopped: "已有反例，未继续检查",
};

function RuleOrigin({ rule, people }: { rule: Row; people: Row[] }) {
  if (!rule.check) return null;
  return (
    <>
      <code>{rule.check}</code>
      <details>
        <summary>查看来源与适用条件</summary>
        <p>
          来自{" "}
          {rule.authors
            .map(
              (n: number) =>
                people.find((m) => m.number === n)?.name ?? "#" + n,
            )
            .join("、")}{" "}
          的交付。依据复核 #{rule.basis.join("、#")}。
        </p>
        {!!rule.witnesses.length && (
          <p>先预测再对照的复核 #{rule.witnesses.join("、#")}。</p>
        )}
        <p>
          仅适用于本项目同一范围和相同字段。等式可能偶然成立，不能据此通过验收或评定成员能力。
        </p>
      </details>
    </>
  );
}

export function Handoff(props: Props) {
  const { space, token, project, note, jobs, pending, send, refresh, reuse } =
    props;
  const job = jobs.at(-1);
  const status = job?.status;
  const review = status === "submitted";
  const author = job?.parent ? jobs.find((j) => j.id === job.parent) : job;
  const showReply =
    job?.reply &&
    !["stale", "cancelled", "closed", "disputed"].includes(status);
  const relevant = props.lessons.filter(
    (h) =>
      h.note === note.id ||
      jobs.some(
        (j) => j.lesson?.source === h.source || h.failures.includes(j.id),
      ),
  );
  const active = status === "ready" || status === "claimed";
  const assignable =
    pending &&
    project.id === note.project_id &&
    (!job ||
      [
        "format_error",
        "expired",
        "cancelled",
        "failed",
        "stale",
        "fail",
        "unknown",
      ].includes(status));
  const [open, show] = useState<"assign" | "review">();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  async function perform(f: () => Promise<void>) {
    warn("");
    lock(true);
    try {
      await f();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      lock(false);
    }
  }
  if (!job && !assignable)
    return <small>{pending ? "项目已更新，请另建待办" : "已处理"}</small>;
  return (
    <div className="handoff" data-status={status || "draft"}>
      {job && (
        <div className="jobSummary" aria-live="polite">
          <span className="jobState">
            {status === "format_error" && job.format_check?.fields === false
              ? "回信字段未通过"
              : active && job.channel
                ? channelLabel(job, job.channel.phase)
                : labels[status]}
          </span>
          {active && (
            <span>
              {job.name} ·{" "}
              {job.mode === "orca" && "仅限 Orca " + job.recipient + " · "}{" "}
              {new Date(job.deadline).toLocaleTimeString("zh-CN", {
                hour12: false,
              })}{" "}
              截止
            </span>
          )}
        </div>
      )}
      {job?.accepted && status === "stale" && (
        <div className="metaLine">
          曾由本人验收 · #{job.accepted}。历史回执仍在，不能直接复用。
        </div>
      )}
      {status === "disputed" && (
        <div className="metaLine">
          原任务和回执无法唯一对应。请在原终端核对收件人、请求和回信。已暂停复核与复用，请勿重发。
        </div>
      )}
      {job?.awaiting_mail && (
        <div className="metaLine">
          Orca 已登记投递，尚未核实回信。若等待超时，请在原终端用 --resume-here
          核对，不要重发。
        </div>
      )}
      {showReply && job?.format_error && (
        <div className="parseIssue">
          {job.format_error} 原回信已保留。可重新派工，没有自动重发。
        </div>
      )}
      {showReply && job.coverage?.missing.length > 0 && (
        <div className="parseIssue" role="status">
          {job.coverage.unresolved.length ? (
            <>
              未找到「{job.coverage.unresolved.join("、")}」的完整答复。
              {job.parent && job.reply.result === "pass"
                ? "复核人判为通过，但缺少对应原文，暂不能验收或复用。"
                : "可能是漏答、空标题或不同说法，请按原文复核。"}
            </>
          ) : (
            <>
              复核人已标出{job.coverage.missing.join("、")}
              的原文。仍需核对内容是否正确。
            </>
          )}
        </div>
      )}
      {showReply && author?.source_match && (
        <div className="metaLine">
          整条答复已出现在原任务第 {author.source_match.line} 行。
          {author.source_match.count > 1 &&
            "共出现 " + author.source_match.count + " 次。"}
          请核对任务是否要求摘录。若答复沿用了示例，请另查实际结果。
        </div>
      )}
      {showReply && <Verdict job={job} author={author!} task={note.message} />}
      {author?.team_rule?.program && project.id === author.project_id && (
        <details className="teamRule">
          <summary>
            团队自查 ·{" "}
            {author.rule_blocker
              ? "反例已停用"
              : author.rule_switch?.paused
                ? "已暂停"
                : author.team_rule.status === "applied"
                  ? "已随任务附加"
                  : "本机记录"}
          </summary>
          <RuleOrigin rule={author.team_rule} people={props.people} />
          {author.rule_probe && (
            <p>
              回件 #{author.rule_probe.receipt} ·{" "}
              {probeStatus[author.rule_probe.status]}
            </p>
          )}
          {author.rule_outcome && (
            <p>
              复核 #{author.rule_outcome.review} 与事先判断
              {author.rule_outcome.agrees ? "一致" : "不一致"}。
              {author.rule_outcome.assisted && "成员见过提示，不计入验证。"}
            </p>
          )}
          {author.rule_blocker ? (
            <p>复核 #{author.rule_blocker} 已推翻这条方法，历史回执保留。</p>
          ) : (
            <>
              <p>暂停会使尚未领取且附加此方法的派工失效。恢复后需重新预览。</p>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  perform(() =>
                    send({
                      op: "rule_switch",
                      job: author.id,
                      previous: author.rule_switch?.id ?? 0,
                      paused: !author.rule_switch?.paused,
                    }),
                  )
                }
              >
                {author.rule_switch?.paused ? "恢复这条自查" : "暂停这条自查"}
              </button>
            </>
          )}
        </details>
      )}
      <div className="jobActions">
        {(assignable || review) && (
          <button
            disabled={busy}
            onClick={() => show(review ? "review" : "assign")}
          >
            {review ? "选择复核人" : job ? "重新派工" : "准备派工"}{" "}
            <ArrowRight size={14} />
          </button>
        )}
        {status === "unknown" &&
          pending &&
          (!!job?.source_budget || !job?.budget_review) && (
            <button disabled={busy} onClick={() => show("review")}>
              补充复核
            </button>
          )}
        {active && (
          <button
            disabled={busy}
            onClick={() =>
              perform(async () => {
                await refresh();
              })
            }
          >
            <RefreshCw size={13} />
            刷新进度
          </button>
        )}
        {status === "pass" && (
          <button
            disabled={busy}
            onClick={() =>
              perform(() => send({ op: "handoff_accept", job: job!.id }))
            }
          >
            本人验收并完成待办
          </button>
        )}
        {status === "accepted" && (
          <button
            disabled={busy}
            onClick={() =>
              perform(async () => {
                const result = await ownerRequest(
                  { space, token },
                  { op: "handoff_reuse", job: job!.id },
                );
                reuse(result.text);
              })
            }
          >
            带入新草稿
          </button>
        )}
        {(active || review || status === "pass") && (
          <button
            disabled={busy}
            onClick={() =>
              perform(() => send({ op: "handoff_stop", job: job!.id }))
            }
          >
            撤回派工
          </button>
        )}
      </div>
      {active && job?.channel && (
        <ManualChannel
          key={job.id}
          job={job}
          space={space}
          token={token}
          busy={busy}
          perform={perform}
          refresh={refresh}
        />
      )}
      {job?.channel && status === "expired" && (
        <small>已停止领取和登记。请只核对原任务，不要重复发送。</small>
      )}
      {active && !job?.channel && (
        <small>
          {status === "ready"
            ? "仅开放本机领取，尚未收到领取回执。"
            : "成员已领取，等待回报。"}
          撤回会拒收后续答复，已读内容无法收回。
        </small>
      )}
      {relevant.map((h) => (
        <Lesson
          hint={h}
          act={(d) => perform(() => send(d))}
          key={h.source}
          busy={busy}
          change={() =>
            perform(() =>
              send({
                op: "lesson_switch",
                source: h.source,
                expected: h.revision,
                enabled: !h.enabled,
              }),
            )
          }
        />
      ))}
      {jobs.length > 0 && (
        <details className="jobLog" key={job?.id + status}>
          <summary>查看派工与回执 · {jobs.length}</summary>
          {jobs.map((j) => (
            <div key={j.id} className="jobReply">
              <small>
                #{j.id} · {j.parent ? "复核 #" + j.parent : "执行"} · {j.name} ·{" "}
                {j.version} · {new Date(j.at).toLocaleString("zh-CN")}
              </small>
              {j.binding_id && (
                <small>
                  档案 #{j.member_id} · 绑定 #{j.binding_id} ·{" "}
                  {j.channel
                    ? provider(j) + " · 人工核对"
                    : j.mode === "orca"
                      ? "Orca " + j.recipient
                      : "本机领取"}
                </small>
              )}
              {j.channel && (
                <>
                  <small>
                    {j.reference} · {destination(j)} ·{" "}
                    {channelLabel(j, j.channel.phase)} · 平台身份未自动核实
                  </small>
                  {j.channel.events.map((e: Row) => (
                    <small key={e.id}>
                      {new Date(e.at).toLocaleString("zh-CN")} ·{" "}
                      {channelLabel(j, e.phase)} {e.proof}
                    </small>
                  ))}
                </>
              )}
              {!!j.memory_ids.length && (
                <small>
                  选入记录{" "}
                  {j.memory_ids.map((id: number) => "M" + id).join("、")}
                </small>
              )}
              {j.lesson && (
                <small>
                  试用提示 #{j.lesson.source} · {j.lesson.text}
                </small>
              )}
              {j.reply ? (
                <>
                  <small>
                    {j.status === "disputed"
                      ? "来源待核对"
                      : j.channel
                        ? "人工登记"
                        : j.matched
                          ? "Orca 回执记录已匹配"
                          : "本地成员回报"}{" "}
                    #{j.reply.id} ·{" "}
                    {j.reply.result === "pass"
                      ? "成员判为通过"
                      : j.reply.result === "done"
                        ? "已答复"
                        : labels[j.reply.result]}
                  </small>
                  <div>{j.reply.text}</div>
                  {j.reply.counterexample && (
                    <div>反例 · {j.reply.counterexample}</div>
                  )}
                  {j.review_budget && (
                    <small>本人另选依据 M{j.review_budget}</small>
                  )}
                  {j.reply.stated_limit != null && (
                    <small>复核标注上限 {j.reply.stated_limit} 分钟</small>
                  )}
                  {j.reply.planned_minutes != null && (
                    <small>复核标注用时 {j.reply.planned_minutes} 分钟</small>
                  )}
                  {j.budget_review?.reasons.map((r: string) => (
                    <small key={r}>{r}</small>
                  ))}
                </>
              ) : (
                <small>{labels[j.status]} · 无答复</small>
              )}
              {j.accepted && (
                <small>
                  本人验收 #{j.accepted}
                  {j.status !== "accepted" ? " · 已失效" : ""}
                </small>
              )}
            </div>
          ))}
        </details>
      )}
      {error && <div role="alert">{error}</div>}
      {open && (
        <Prepare
          {...props}
          close={() => show(undefined)}
          previousJSON={author?.json_object}
          previousFields={author?.json_fields}
          source={open === "review" ? job : undefined}
        />
      )}
    </div>
  );
}

function ReviewAdvice({
  space,
  token,
  project,
  job,
  pick,
  disabled,
}: Pick<Props, "space" | "token" | "project"> & {
  job: number;
  pick: (id: number) => void;
  disabled: boolean;
}) {
  const [advice, setAdvice] = useState<Row>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  async function request() {
    setLoading(true);
    setError("");
    try {
      const result = await ownerRequest(
        { space, token },
        { op: "next_step", key: project.key, expected: project.id, job },
      );
      setAdvice(result);
    } catch (err) {
      setError(
        err instanceof OwnerRejection
          ? err.message
          : "暂时无法获取建议，可手动选择。",
      );
    } finally {
      setLoading(false);
    }
  }
  const reviewer = advice?.reviewers?.[0];
  const method = advice?.method;
  return (
    <div
      role="region"
      className="reviewAdvice"
      aria-label="本机复核建议"
      aria-live="polite"
    >
      {!advice ? (
        <button type="button" onClick={request} disabled={loading || disabled}>
          {loading ? "正在查阅本项目记录…" : "根据已有回执建议复核人和疑点"}
        </button>
      ) : (
        <>
          {reviewer && (
            <button
              type="button"
              onClick={() => pick(reviewer.role)}
              disabled={disabled}
            >
              选用 {reviewer.name} · 本项目待处理 {reviewer.pending} 项
            </button>
          )}
          <p>{advice.reason}</p>
          {method?.code && (
            <details>
              <summary>
                {method.status === "challenge" ? "有疑点" : "未触发疑点"}
                {" · 查看推导出的候选规则"}
              </summary>
              <p>
                依据本轮已验收复核 #{method.basis.accepted.join("、#")}{" "}
                与未通过复核
                {" #"}
                {method.basis.rejected.join("、#")}
                。只供本人参考，不随任务发送。
              </p>
              <pre>{method.code}</pre>
            </details>
          )}
        </>
      )}
      {error && <span role="alert">{error}</span>}
    </div>
  );
}

export function Prepare({
  space,
  token,
  project,
  note,
  people,
  send,
  source,
  close,
  lessons,
  previousJSON,
  previousFields,
  compose,
}: Pick<
  Props,
  "space" | "token" | "project" | "people" | "note" | "send" | "lessons"
> & {
  source?: Row;
  previousJSON?: boolean;
  previousFields?: string;
  close: () => void;
  compose?: { edit: (val: string) => void; created: () => void };
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [recipient, setRecipient] = useState<number>(note.role);
  const [pinned, pin] = useState(false);
  const [hash, setHash] = useState("");
  const mode = people.find((m) => m.number === recipient)?.binding?.mode;
  const routine = mode === "grok_hook" && !source;
  const external = ["muse", "grok", "grok_chat", "grok_hook", "orca"].includes(
    mode,
  );
  const [lesson, selectLesson] = useState<number>();
  const [reviewer, choose] = useState(0);
  const [transferMethod, setTransferMethod] = useState(false);
  const [jsonObject, setJSON] = useState(!!previousJSON && !source);
  const [fields, setFields] = useState(previousFields ?? "");
  const [share, setShare] = useState(false);
  const [selected, select] = useState<number[]>([]);
  const [preview, setPreview] = useState<Review>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const eligible = lessons.filter(
    (h) =>
      h.enabled &&
      (h.code !== "json" || jsonObject) &&
      (h.code !== "fields" || (jsonObject && fields.trim())) &&
      h.review === !!source &&
      (!h.budget ||
        (source
          ? share && source.source_budget === h.budget
          : selected.includes(h.budget))),
  );
  const chosen = eligible.some((h) => h.source === lesson) ? { lesson } : {};
  const available = people.filter((m) => {
    const route = m.binding;
    const permitted =
      route?.mode === "legacy" ||
      ((route?.mode === "adapter" || route?.mode === "model") &&
        route.project_id === project.id &&
        route.project === project.key);
    return (
      permitted &&
      ![note.role, project.owner, ...project.contributors].includes(m.number)
    );
  });
  const pickReviewer = (id: number) => {
    choose(id);
    setShare(false);
    selectLesson(undefined);
  };
  const permit = useRef<string | undefined>(undefined);
  const cancel = () => {
    if (permit.current) {
      void ownerRequest(
        { space, token },
        { op: "owner_cancel", permit: permit.current },
      ).catch(() => {});
      permit.current = undefined;
    }
  };
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => {
      el.close();
      cancel();
    };
  }, []);
  async function submit(revise?: boolean) {
    lock(true);
    warn("");
    try {
      if (preview && revise === undefined) {
        await send({
          op: "owner_confirm",
          permit: preview.permit,
          change: preview.change,
        });
        permit.current = undefined;
        compose?.created();
        close();
      } else {
        if (preview) cancel();
        const change = source
          ? {
              op: "handoff_review",
              job: source.id,
              reviewer,
              ...(available.find((m) => m.number === reviewer)?.binding
                ?.mode === "model"
                ? { local_review: true }
                : {}),
              ...chosen,
              ...(share ? { budget_id: source.source_budget } : {}),
            }
          : {
              ...chosen,
              ...(pinned ? { wire_sha256: hash } : {}),
              ...(revise ? { use_team_rule: true } : {}),
              ...(jsonObject ? { json_object: true } : {}),
              ...(jsonObject && fields.trim() && transferMethod
                ? { transfer_method: true }
                : {}),
              ...(jsonObject && fields.trim()
                ? { json_fields: fields.trim() }
                : {}),
              ...(compose
                ? {
                    op: "handoff_draft",
                    role: recipient,
                    message: pinned ? note.message : note.message.trim(),
                  }
                : { op: "handoff", note: note.id }),
              key: project.key,
              expected: project.id,
              memory_ids: selected,
            };
        const p = await ownerRequest(
          { space, token },
          { op: "owner_preview", change },
        );
        permit.current = p.permit;
        if (!dialog.current?.open) {
          cancel();
          return;
        }
        setPreview({ ...p, change });
        dialog.current.scrollTop = 0;
      }
    } catch (e) {
      cancel();
      setPreview(undefined);
      warn((e as Error).message);
    } finally {
      lock(false);
    }
  }
  return (
    <dialog
      className="jobDialog"
      ref={dialog}
      aria-label="核对派工"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="jobTitle">
        <h2>
          {preview
            ? "确认交给 " + preview.view.name
            : source
              ? "选择独立复核人"
              : compose
                ? "安排任务"
                : "交给 " + people.find((m) => m.number === note.role)?.name}
        </h2>
        <button disabled={busy} aria-label="关闭派工" onClick={close}>
          <X size={18} />
        </button>
      </div>
      <small>
        {project.title} · {project.version}
        {compose ? " · 确认后才建立待办" : " · 待办 #" + note.id}
      </small>
      {preview ? (
        <>
          {preview.view.job.binding_id && (
            <p>
              绑定 #{preview.view.job.binding_id} ·{" "}
              {preview.view.job.reference
                ? provider(preview.view.job) +
                  " · " +
                  destination(preview.view.job) +
                  (preview.view.job.mode === "grok_hook"
                    ? " · 本机保存，仍需命令确认"
                    : preview.view.job.mode === "grok_chat"
                      ? " · 仅本机核对，不会发送"
                      : " · 待本人打开草稿，尚未发送")
                : preview.view.job.mode === "orca"
                  ? "仅限转交给 Orca " +
                    preview.view.job.recipient +
                    "，需另行核对，尚未发送"
                  : "仅限本机领取"}
            </p>
          )}
          {preview.view.job.wire_sha256 && (
            <p className="wireHash">
              原文已核对 · {preview.view.job.wire_ref}
              <code>{preview.view.job.wire_sha256}</code>
              标识和正文保持原样。尚未核实平台身份、额度或投递结果。
            </p>
          )}
          {preview.view.job.team_rule && (
            <section
              className="teamRule"
              aria-label="团队自查"
              aria-live="polite"
            >
              <strong>团队自查</strong>
              <p>
                {ruleStatus[preview.view.job.team_rule.status]}
                {preview.view.job.team_rule.blocker &&
                  " 复核 #" + preview.view.job.team_rule.blocker}
              </p>
              <RuleOrigin rule={preview.view.job.team_rule} people={people} />
              {["available", "applied"].includes(
                preview.view.job.team_rule.status,
              ) && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    submit(preview.view.job.team_rule.status === "available")
                  }
                >
                  {preview.view.job.team_rule.status === "available"
                    ? "加入自查并重新预览"
                    : "移除自查并重新预览"}
                </button>
              )}
            </section>
          )}
          <h3>本次可领取的完整内容</h3>
          <div className="jobText">{preview.view.message}</div>
          <div>
            请在 5 分钟内确认。成员须在{" "}
            {new Date(preview.view.job.deadline).toLocaleString("zh-CN")}{" "}
            前领取并回报。答复可能复述所选内容。
          </div>
        </>
      ) : (
        <>
          {compose ? (
            <div className="draftEditor">
              <label>
                交给谁
                <select
                  aria-label="任务成员"
                  value={recipient}
                  disabled={busy || pinned}
                  onChange={(e) => {
                    setRecipient(Number(e.target.value));
                    select([]);
                    selectLesson(undefined);
                  }}
                >
                  {people.map((m) => (
                    <option key={m.id} value={m.number}>
                      {m.name} · {m.lens_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                任务与验收要求
                <textarea
                  aria-label="任务与验收要求"
                  autoFocus
                  maxLength={1000}
                  value={note.message}
                  disabled={busy}
                  onChange={(e) => compose.edit(e.target.value)}
                  placeholder="希望交付什么？需要哪些证据？"
                />
              </label>
            </div>
          ) : (
            <div className="jobText">{note.message}</div>
          )}
          {!source && (external || pinned) && (
            <section className="wirePin">
              <label className="answerFormat">
                <input
                  type="checkbox"
                  checked={pinned}
                  disabled={busy}
                  onChange={(e) => {
                    pin(e.target.checked);
                    select([]);
                    selectLesson(undefined);
                    setJSON(false);
                    setFields("");
                    setHash("");
                    warn("");
                  }}
                />
                核对已编号的任务原文
              </label>
              {pinned && (
                <label className="fieldContract">
                  原文 SHA-256
                  <input
                    aria-label="原文 SHA-256"
                    autoComplete="off"
                    spellCheck={false}
                    value={hash}
                    disabled={busy}
                    onChange={(e) => {
                      setHash(e.target.value);
                      warn("");
                    }}
                  />
                  <small>
                    粘贴原始摘要。开头用 8 至 64
                    位英文编号，至少含一位数字，空格后写正文。不附加资料。
                  </small>
                </label>
              )}
            </section>
          )}
          {source ? (
            <>
              {source.status === "submitted" && (
                <ReviewAdvice
                  key={[space, project.id, source.id].join("/")}
                  space={space}
                  token={token}
                  project={project}
                  job={source.id}
                  pick={pickReviewer}
                  disabled={busy}
                />
              )}
              <label>
                复核人
                <select
                  aria-label="复核人"
                  value={reviewer}
                  disabled={busy}
                  onChange={(e) => pickReviewer(Number(e.target.value))}
                >
                  <option value={0}>请选择其他成员</option>
                  {available.map((m) => (
                    <option key={m.id} value={m.number}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
              <div>
                {available.length
                  ? "默认只提供任务和成员答复。请检查答复中是否包含不宜共享的内容。"
                  : "没有符合条件的复核人。请选择未参与实施、允许逐次确认或已绑定本项目本机领取的成员。"}
              </div>
              {available.find((m) => m.number === reviewer)?.binding?.mode ===
                "model" && (
                <p>
                  仅为此复核授权本机适配器领取，不调用绑定模型。请确认本机接收人可查看任务与答复。
                </p>
              )}
              {source.source_budget && (
                <section className="referencePicker">
                  <label className="memoryOption">
                    <input
                      type="checkbox"
                      checked={share}
                      disabled={!reviewer || busy}
                      onChange={(e) => {
                        setShare(e.target.checked);
                        selectLesson(undefined);
                      }}
                    />
                    <span>本次另选项目时间上限 M{source.source_budget}</span>
                  </label>
                  <small>
                    未选时，复核人无法单凭作者答复确认预算。其他记忆不会随任务转交。
                  </small>
                </section>
              )}
            </>
          ) : pinned ? null : (
            <MemoryPicker
              space={space}
              token={token}
              project={project}
              key={recipient}
              role={recipient}
              selected={selected}
              change={(ids) => {
                select(ids);
                selectLesson(undefined);
              }}
              busy={busy}
            />
          )}
        </>
      )}
      {!preview && !source && !pinned && (
        <label className="answerFormat">
          <input
            type="checkbox"
            checked={jsonObject}
            disabled={busy}
            onChange={(e) => {
              setJSON(e.target.checked);
              selectLesson(undefined);
              warn("");
            }}
          />
          要求单行 JSON 对象 <span>用于程序读取</span>
        </label>
      )}
      {!preview && !source && jsonObject && (
        <div className="fieldContract">
          <label>
            <input
              type="checkbox"
              checked={transferMethod}
              onChange={(e) => setTransferMethod(e.target.checked)}
            />
            允许该成员跨项目复用相同字段检查，不带入原文
          </label>
          <label>
            约定字段和类型（可选）
            <input
              value={fields}
              disabled={busy}
              maxLength={480}
              placeholder="total:int, ok:bool, why:text"
              onChange={(e) => {
                setFields(e.target.value);
                selectLesson(undefined);
                warn("");
              }}
            />
          </label>
          <small>
            留空只查格式。最多 12 项，用英文逗号隔开。int 是整数，bool
            是真假值，text 是非空文字。 加 ? 允许空值，如
            total:int?。每项都要有，不能多填。
          </small>
        </div>
      )}
      {!preview && !pinned && (
        <Suggestions
          hints={eligible}
          picked={lesson}
          select={selectLesson}
          busy={busy}
        />
      )}
      <div className="jobNotice">
        {routine
          ? pinned
            ? "只保存在本机。另行确认入口、公开范围和费用后才可调用。"
            : "此渠道需要勾选「核对已编号的任务原文」并填入原文摘要。"
          : preview?.view.job.reference
            ? "确认只保存本机任务。须另行打开草稿、人工发送、按原编号核实来源与回信。"
            : external && !source
              ? "仅在本机准备任务。不会自动唤醒助手或向外发送。"
              : "只开放一次本机领取。不会自动唤醒 Bot 或向外发送。"}
      </div>
      {error && <div role="alert">{error}</div>}
      <div className="jobFooter">
        <button
          disabled={busy}
          onClick={() => {
            if (preview) {
              cancel();
              setPreview(undefined);
            } else close();
          }}
        >
          {preview ? "返回修改" : "取消"}
        </button>
        <button
          disabled={
            busy ||
            (routine && !pinned) ||
            (!!source && !available.some((m) => m.number === reviewer)) ||
            (!!compose && !note.message.trim())
          }
          onClick={() => submit()}
        >
          {preview
            ? preview.view.job.reference
              ? "确认保留草稿"
              : "确认开放领取"
            : "预览派工"}
        </button>
      </div>
    </dialog>
  );
}
