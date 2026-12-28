import { useRef, useState } from "react";
import { ownerRequest, OwnerRejection } from "./Owner";
import "./clockSheet.css";

type Session = { space: string; token: string };
type Span = { line: number; start: number; end: number; minutes: number };
type Sheet = { rows: Span[]; total: number; longest: number };

function time(value: number) {
  return (
    String(Math.floor(value / 60)).padStart(2, "0") +
    ":" +
    String(value % 60).padStart(2, "0")
  );
}

function Work({ session }: { session: Session }) {
  const [text, edit] = useState("");
  const [result, show] = useState<Sheet>();
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const revision = useRef(0);
  const change = (v: string) => {
    revision.current++;
    edit(v);
    show(undefined);
    warn("");
    wait(false);
  };
  const run = async () => {
    const id = ++revision.current;
    wait(true);
    show(undefined);
    warn("");
    try {
      const answer = await ownerRequest(session, { op: "clock_sheet", text });
      if (id === revision.current) show(answer);
    } catch (e) {
      if (id === revision.current)
        warn(
          e instanceof OwnerRejection
            ? e.message
            : "本机核算未完成，请保留原安排。",
        );
    } finally {
      if (id === revision.current) wait(false);
    }
  };
  return (
    <div>
      <label>
        同一天的起止时刻
        <textarea
          rows={3}
          spellCheck={false}
          autoComplete="off"
          value={text}
          placeholder={"08:10—08:50\n09:00—09:25"}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      <p>
        每行只填一段。点核算后交给本机检查，收起清空。不会保存或改写时间上限。
      </p>
      <div className="clockButtons">
        <button type="button" className="primary" disabled={busy} onClick={run}>
          {busy ? "核算中…" : "核算时段"}
        </button>
        {text && (
          <button type="button" onClick={() => change("")}>
            清空时段
          </button>
        )}
      </div>
      {error && (
        <p className="clockWarning" role="alert">
          {error}
        </p>
      )}
      <div role="status" aria-live="polite">
        {result && (
          <>
            <div className="clockTotal">
              <strong>合计 {result.total} 分钟</strong>
              <span>最长连续 {result.longest} 分钟</span>
            </div>
            <ol>
              {result.rows.map((r) => (
                <li key={r.line}>
                  <span>第 {r.line} 行</span>
                  <span>
                    {time(r.start)}–{time(r.end)}
                  </span>
                  <b>{r.minutes} 分钟</b>
                </li>
              ))}
            </ol>
            <p>仅合计填入的时段。空档可能还有通勤或休息安排。</p>
          </>
        )}
      </div>
    </div>
  );
}

export function ClockSheet({ session }: { session: Session }) {
  const [open, expand] = useState(false);
  return (
    <section className="clockSheet" aria-label="同日时段核算">
      <button
        type="button"
        className="clockToggle"
        aria-expanded={open}
        onClick={() => expand(!open)}
      >
        {open ? "收起时段核算" : "先算一算当天安排"}
        <span aria-hidden="true">{open ? "−" : "＋"}</span>
      </button>
      {open && <Work session={session} />}
    </section>
  );
}
