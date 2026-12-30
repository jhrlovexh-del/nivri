import type { Row } from "./types";
import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, ChevronRight, Clock3, X } from "lucide-react";
import { jobLabels, phaseLabels, runLabels } from "./activityLabels";
import "./owner.css";

type Session = { space: string; token: string };
export type Review = {
  permit: string;
  view: Row;
  change: Row;
  seconds: number;
};

export type ReviewPresentation = {
  heading: string;
  scope: string;
  body: ReactNode;
  confirm: string;
};

export class OwnerRejection extends Error {}

export async function ownerRequest({ space, token }: Session, cmd: Row) {
  const response = await fetch("/api/" + space, {
    method: "POST",
    keepalive: cmd.op === "owner_cancel",
    headers: { "Content-Type": "application/json", "x-nivri": token },
    body: JSON.stringify(cmd),
  });
  if (response.status === 403)
    throw new OwnerRejection("连接已更新，请刷新页面");
  const body = await response.json();
  if (response.status === 422)
    throw new OwnerRejection(body.error || "请核对输入");
  if (!response.ok) throw Error(body.error || "请重新核对");
  return body.result;
}

const localTime = (date: string) =>
  new Date(date).toLocaleString("zh-CN", { hour12: false });
const visibility = (row: Row, name: string) =>
  row.shared ? "团队所有成员" : "仅 " + name;

const useLabels: Record<string, string> = {
  run: "提问",
  job: "派工",
  review: "复核",
  reuse: "复用",
};

function Uses({ rows }: { rows: Row[] }) {
  if (!rows.length) return null;
  const item = (x: Row) => {
    const state = x.kind === "run" ? runLabels[x.state] : jobLabels[x.state];
    const path = x.claims.map(
      (id: number) =>
        "M" + id + (x.archived_claims?.includes(id) ? "（已归档）" : ""),
    );
    if (x.direct) path.unshift("原证据");
    if (x.parent) path.push("派工 #" + x.parent);
    return (
      <li key={x.id}>
        <strong>
          {useLabels[x.kind]} #{x.id}
        </strong>
        {" · 成员 "}
        {x.role}
        {state && " · " + state}
        {x.historical && " · 旧依据"}
        <span>
          {path.length ? "经 " + path.join("、") : "经更正后的材料"}
          {x.sent && " · 有发送记录"}
          {x.phase && " · " + phaseLabels[x.phase]}
          {x.opened && " · 已请求打开草稿"}
        </span>
      </li>
    );
  };
  return (
    <section className="evidenceUses" aria-label="关联使用">
      <h3>关联使用 · {rows.length} 条</h3>
      <ul>{rows.slice(0, 3).map(item)}</ul>
      {rows.length > 3 && (
        <details>
          <summary>展开其余 {rows.length - 3} 条</summary>
          <ul>{rows.slice(3).map(item)}</ul>
        </details>
      )}
    </section>
  );
}

export function BudgetSuggestion({
  session,
  target,
  source,
  apply,
}: {
  session: Session;
  target: Row;
  source: string;
  apply: (minutes: number) => void;
}) {
  const [result, setResult] = useState<Row>();
  const [busy, setBusy] = useState(false);
  async function read() {
    setBusy(true);
    try {
      setResult(
        await ownerRequest(session, {
          op: "budget_suggest",
          key: target.key,
          expected: target.expected,
          previous: target.previous,
          source,
        }),
      );
    } catch (e) {
      setResult({ message: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="budgetSuggest" role="status">
      {result?.minutes ? (
        <button type="button" onClick={() => apply(result.minutes)}>
          填入每天 {result.minutes} 分钟
        </button>
      ) : result?.message ? (
        <span>{result.message}</span>
      ) : (
        <button type="button" onClick={read} disabled={busy || !source.trim()}>
          从原句提取时长
        </button>
      )}
      {!result?.message && <span>仅在本机核对，填入后仍需确认。</span>}
    </div>
  );
}

export function BudgetHistory({
  snapshot,
  project,
  stop,
}: {
  snapshot: Row;
  project: Row;
  stop: () => void;
}) {
  const current = snapshot.current;
  const history = snapshot.history.filter((r: Row) => r.state === "archived");
  return (
    <div className="budgetInfo">
      <div>
        <Clock3 size={16} />
        <strong>{current ? current.fact : "尚未设置"}</strong>
        {current && (
          <button type="button" onClick={stop}>
            停用
          </button>
        )}
      </div>
      {current && (
        <>
          <p>
            #{current.id} ·{" "}
            {current.state === "active" ? "复查时间" : "已暂停使用，请核对"}{" "}
            {localTime(current.until)}
          </p>
          {current.version_returned && (
            <p>
              项目曾切换版本，现已回到 {project.version}
              。请重新确认可用时间，或停用原记录。
            </p>
          )}
          {current.version !== project.version && (
            <p>
              原记录适用于 {current.version}，当前项目为 {project.version}
              。请重新填写并确认可用时间，或停用原记录。
            </p>
          )}
          <p>{current.source}</p>
          {current.state === "active" && project.minutes > 0 && (
            <p>
              按评估时预计的 {project.minutes} 分钟计算，约需{" "}
              {Math.ceil(project.minutes / current.minutes)} 天。
            </p>
          )}
        </>
      )}
      {history.length > 0 && (
        <details>
          <summary>查看历史（{history.length}）</summary>
          {history
            .slice()
            .reverse()
            .map((item: Row) => (
              <section key={item.id}>
                <strong>
                  #{item.id} · {item.fact} · {item.version}
                </strong>
                <p>
                  {localTime(item.at)} · {item.source}
                </p>
                <p>停用原因 · {item.inactive}</p>
              </section>
            ))}
        </details>
      )}
    </div>
  );
}

export function OwnerReview({
  review,
  session,
  send,
  close,
  edit,
  presentation,
}: {
  review: Review;
  session: Session;
  send: (o: Row) => Promise<void>;
  close: () => void;
  edit: () => void;
  presentation?: ReviewPresentation;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [cancelError, setCancelError] = useState("");
  const error = saveError || cancelError;
  const [expired, expire] = useState(false);
  const [checked, check] = useState(false);
  const { permit, change, view, seconds } = review;
  const { before, after } = view;
  const blocked = view.suggestion?.kind === "discussion";
  const mismatch =
    view.suggestion?.kind === "candidate" &&
    view.suggestion.minutes !== after.minutes;
  const withdrawing = change.op === "withdraw_evidence";
  const heading =
    presentation?.heading ?? (withdrawing ? "核对撤回影响" : "核对个人记忆");
  const { space, token } = session;
  const consumed = useRef(false);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    const cancel = () => {
      if (!consumed.current)
        ownerRequest({ space, token }, { op: "owner_cancel", permit }).catch(
          () => {},
        );
    };
    const timer = window.setTimeout(() => expire(true), seconds * 1000);
    window.addEventListener("pagehide", cancel);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("pagehide", cancel);
      cancel();
      el.close();
    };
  }, [permit, space, token, seconds]);
  async function dismiss(next: () => void) {
    if (busy) return;
    if (saveError || expired) {
      next();
      return;
    }
    setBusy(true);
    try {
      const answer = await ownerRequest(session, {
        op: "owner_cancel",
        permit,
      });
      if (answer?.cancelled !== true) throw Error();
      consumed.current = true;
      next();
    } catch {
      setCancelError("未收到取消回执，请重试。预览到期后自动失效。");
      setBusy(false);
    }
  }
  async function confirm() {
    if (!checked || busy || expired || error || blocked) return;
    setBusy(true);
    try {
      await send({ op: "owner_confirm", permit, change });
      consumed.current = true;
    } catch (e) {
      setSaveError((e as Error).message + "。请先核对现有记录。");
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={ref}
      className="modal ownerDialog"
      aria-label={heading}
      onKeyDown={(e) => e.stopPropagation()}
      onCancel={(e) => {
        e.preventDefault();
        dismiss(close);
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) dismiss(close);
      }}
    >
      <header>
        <h2>{heading}</h2>
        <button
          aria-label="关闭"
          disabled={busy}
          onClick={() => dismiss(close)}
        >
          <X />
        </button>
      </header>
      <div className="mbody">
        <p className="ownerWhere">
          <span style={{ whiteSpace: "nowrap" }}>
            {space === "demo" ? "演示区" : "个人区"}
          </span>{" "}
          <ChevronRight size={13} />
          {presentation?.scope ??
            (view.project ? view.title + " · " + view.version : view.key)}
        </p>
        {presentation ? (
          presentation.body
        ) : withdrawing ? (
          <>
            <div className="budgetInfo">
              <strong>证据 [{view.id}]</strong>
              <p>{view.message}</p>
              <p>撤回原因 · {view.why}</p>
            </div>
            <dl>
              <div>
                <dt>待复查</dt>
                <dd>
                  {view.affected.length
                    ? view.affected
                        .map((c: Row) => "M" + c.id + " · 成员 " + c.role)
                        .join("，")
                    : "没有直接关联的在用结论"}
                </dd>
              </div>
            </dl>
            {view.linked_goals?.length > 0 && (
              <p>
                以下表格交付将转为历史版本，停止借用其方法。目标 #
                {view.linked_goals.join("、#")}。
              </p>
            )}
            <Uses rows={view.uses} />
            <p className="ownerHelp">
              原文和使用记录会保留。关联结论和回答需重新核实，依赖它们的派工将停用。已送出的内容无法收回。
            </p>
          </>
        ) : (
          <>
            <div className="ownerDiff">
              <div>
                原值<strong>{before?.fact || "未设置"}</strong>
                {before && (
                  <small>
                    #{before.id} ·{" "}
                    {before.state === "recheck"
                      ? "已到期"
                      : before.state === "conflict"
                        ? "有冲突"
                        : visibility(before, view.name)}
                  </small>
                )}
              </div>
              <ArrowRight size={17} />
              <div>
                确认后<strong>{after?.fact || "停用并保留历史"}</strong>
                {after && <small>{visibility(after, view.name)}</small>}
              </div>
            </div>
            <dl>
              <div>
                <dt>{view.project && after ? "本人原句" : "来源"}</dt>
                <dd>{(after || before).source}</dd>
              </div>
              {view.why && (
                <div>
                  <dt>{after ? "更正原因" : "停用原因"}</dt>
                  <dd>{view.why}</dd>
                </div>
              )}
              <div>
                <dt>范围</dt>
                <dd>
                  {(after || before).scope} · {view.name}（成员 {view.role}）
                </dd>
              </div>
              {after && (
                <div>
                  <dt>复查时间</dt>
                  <dd>
                    {localTime(after.until)}
                    <br />
                    {after.recheck}
                  </dd>
                </div>
              )}
              {!view.project && after && (
                <div>
                  <dt>确认依据</dt>
                  <dd>{after.authority}</dd>
                </div>
              )}
            </dl>
            <p className="ownerHelp">
              预览 {seconds / 60} 分钟内有效。
              {after
                ? "到期未复查的记忆将暂停使用。"
                : "停用后不再用于上下文。"}
              保存不发送给模型，也不调整排程。提问时可另行选择引用。
            </p>
          </>
        )}
        {blocked && (
          <p role="alert" className="error">
            {view.suggestion.message}
          </p>
        )}
        {mismatch && (
          <p role="alert" className="error">
            原句读作每天 {view.suggestion.minutes} 分钟，手填为 {after.minutes}{" "}
            分钟。请核对差异。
          </p>
        )}
        <label className="ownerConsent">
          <input
            type="checkbox"
            checked={checked}
            disabled={busy || expired || !!error || blocked}
            onChange={(e) => check(e.target.checked)}
          />
          {mismatch
            ? "已核对差异，按手填的分钟数保存"
            : "这是我的决定，已核对内容和范围"}
        </label>
        {(error || expired) && (
          <p className="error" role="alert">
            {error || "预览已过期，请返回重新核对。"}
          </p>
        )}
      </div>
      <footer>
        <button disabled={busy} onClick={() => dismiss(close)}>
          取消
        </button>
        <button disabled={busy} onClick={() => dismiss(edit)}>
          返回修改
        </button>
        <button
          className="primary"
          disabled={!checked || busy || expired || !!error || blocked}
          onClick={confirm}
        >
          {presentation?.confirm ??
            (withdrawing ? "确认撤回" : after ? "确认保存" : "确认停用")}
        </button>
      </footer>
    </dialog>
  );
}
