import { useEffect, useRef, useState } from "react";
import { ArrowRight, ChevronRight, Clock3, X } from "lucide-react";
import "./owner.css";

type Row = Record<string, any>;
type Session = { space: string; token: string };
export type Review = {
  permit: string;
  view: Row;
  change: Row;
  seconds: number;
};

export async function ownerRequest({ space, token }: Session, cmd: Row) {
  const response = await fetch("/api/" + space, {
    method: "POST",
    keepalive: cmd.op === "owner_cancel",
    headers: { "Content-Type": "application/json", "x-nivri": token },
    body: JSON.stringify(cmd),
  });
  if (response.status === 403) throw Error("连接已更新，请刷新页面");
  const body = await response.json();
  if (!response.ok) throw Error(body.error || "请重新核对");
  return body.result;
}

const localTime = (date: string) =>
  new Date(date).toLocaleString("zh-CN", { hour12: false });
const visibility = (row: Row, name: string) =>
  row.shared ? "团队所有成员" : "仅 " + name;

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
}: {
  review: Review;
  session: Session;
  send: (o: Row) => Promise<void>;
  close: () => void;
  edit: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expired, expire] = useState(false);
  const [checked, check] = useState(false);
  const { permit, change, view, seconds } = review;
  const { before, after } = view;
  const withdrawing = change.op === "withdraw_evidence";
  const heading = withdrawing ? "核对撤回影响" : "核对个人记忆";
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
    if (error || expired) {
      next();
      return;
    }
    setBusy(true);
    try {
      await ownerRequest(session, { op: "owner_cancel", permit });
      consumed.current = true;
      next();
    } catch {
      setError("未收到取消回执，请重试。预览到期后自动失效。");
      setBusy(false);
    }
  }
  async function confirm() {
    if (!checked || busy || expired || error) return;
    setBusy(true);
    try {
      await send({ op: "owner_confirm", permit, change });
      consumed.current = true;
    } catch (e) {
      setError((e as Error).message + "。请先核对现有记录。");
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
          {space === "demo" ? "演示区" : "个人区"} <ChevronRight size={13} />
          {view.project ? view.title + " · " + view.version : view.key}
        </p>
        {withdrawing ? (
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
            <p className="ownerHelp">
              将保留原文和历史回答，停用关联结论与依赖它们的派工。已送出的内容无法收回。若要恢复使用，请补录新证据并重新核实结论。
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
        <label className="ownerConsent">
          <input
            type="checkbox"
            checked={checked}
            disabled={busy || expired}
            onChange={(e) => check(e.target.checked)}
          />
          这是我的决定，已核对内容和范围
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
          disabled={!checked || busy || expired || !!error}
          onClick={confirm}
        >
          {withdrawing ? "确认撤回" : after ? "确认保存" : "确认停用"}
        </button>
      </footer>
    </dialog>
  );
}
