import { useEffect, useRef, useState } from "react";
import { ArrowRight, Download, Square, UsersRound } from "lucide-react";
import { ownerRequest } from "./Owner";
import type { Row } from "./types";
import "./mission.css";

type Props = { space: string; token: string; project: Row; models: Row[] };
const verdict: Record<string, string> = {
  pass: "通过",
  revise: "退回",
  unknown: "暂缓",
};
const stages: Record<string, string> = {
  拆解: "正在把目标拆成任务",
  执行: "正在撰写分工内容",
  整合: "正在汇总成品",
  复核: "正在独立复核",
  返工: "正在修改整稿",
  局部返工: "正在修改被退回的部分",
};

function download(run: Row) {
  const url = URL.createObjectURL(
    new Blob([run.artifact.text], { type: "text/markdown;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "Nivri-" + run.id + ".md";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Trace({ run, people }: { run: Row; people: Row[] }) {
  const events: Row[] = run.events;
  const last = events.filter((e) => e.kind === "request").at(-1);
  const tasks: Row[] = events.find((e) => e.kind === "plan")?.tasks ?? [];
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
                : "已交付文稿"
              : "未交付"}
        </strong>
        <span>
          {run.calls} / {run.limit} 次调用 · 返工 {run.reworks} 轮
          {run.seconds != null ? " · " + run.seconds + " 秒" : ""}
        </span>
      </div>
      <p className="missionGoal">{run.goal}</p>
      {run.reason && <p className="missionHold">{run.reason}</p>}
      {run.artifact && (
        <section aria-label="最终文稿" className="missionFile">
          <div>
            <strong>文稿 #{run.artifact.draft}</strong>
            <button onClick={() => download(run)}>
              <Download size={14} />
              下载 Markdown
            </button>
          </div>
          <pre>{run.artifact.text}</pre>
          <small>
            复核人 {name(run.reviewer)} · 回执 #{run.artifact.review}
            。仍需本人判断，未代签项目验收。
          </small>
        </section>
      )}
      {!!tasks.length && (
        <ol className="missionTasks" aria-label="自动分工">
          {tasks.map((t) => {
            const complete = events.some(
              (e) => e.kind === "response" && e.part === t.index,
            );
            return (
              <li key={t.index}>
                <b>{name(t.role)}</b> {t.task}
                <small>
                  {t.after ? "接任务 " + t.after + " · " : ""}
                  {complete
                    ? "有回件"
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
          在本项目绑定的本机模型中，优先由项目主责统筹，按任务相关性和负荷分工。复核人不参与实施，另用独立模型。只向复核人提供原目标和当版文稿。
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
          if (e.kind === "request")
            return (
              <p key={e.id}>
                #{e.id} {e.stage} · {e.name} · {e.model}{" "}
                {e.parents.length ? " · 引用 #" + e.parents.join("、#") : ""}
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
          if (e.kind === "decision")
            return (
              <p key={e.id}>
                复核 #{e.review} 对文稿 #{e.draft} 判为
                {verdict[e.check.verdict]}。第 {e.check.line} 行，
                {e.check.reason} {e.defect && "本机检查未通过。" + e.defect}
              </p>
            );
          if (e.kind === "return")
            return (
              <p key={e.id}>
                退回
                {e.part
                  ? "任务 " +
                    e.part +
                    "，重做受影响的任务 " +
                    e.affected.join("、")
                  : "主笔修改整稿"}
                。
              </p>
            );
          if (e.kind === "invalid")
            return (
              <p key={e.id}>
                回件 #{e.source} 不符合{e.stage}要求，未采纳。
              </p>
            );
          return null;
        })}
      </details>
    </>
  );
}

export function Mission({ space, token, project, models }: Props) {
  const [info, setInfo] = useState<Row>();
  const [goal, setGoal] = useState("");
  const [limit, setLimit] = useState(12);
  const [busy, setBusy] = useState(false);
  const [warning, warn] = useState("");
  const [selected, select] = useState(0);
  const [refresh, load] = useState(0);
  const [composing, compose] = useState(false);
  const current = info?.current;
  const running = current?.status === "running";
  const serial = useRef(0);
  const ref = { key: project.key, expected: project.id };
  useEffect(() => {
    let timer: number | undefined;
    const generation = ++serial.current;
    async function update() {
      try {
        const value = await ownerRequest(
          { space, token },
          {
            ...ref,
            op: "mission_status",
            ...(selected ? { run: selected } : {}),
          },
        );
        if (serial.current !== generation) return;
        setInfo(value);
        if (value.busy || value.current?.status === "running")
          timer = window.setTimeout(update, 1100);
      } catch (err) {
        if (serial.current === generation) warn((err as Error).message);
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
    selected,
    refresh,
    models.map((m) => m.model_key).join(","),
  ]);
  async function action(stop: boolean) {
    if (busy || !info) return;
    setBusy(true);
    warn("");
    serial.current++;
    try {
      await ownerRequest(
        { space, token },
        {
          ...ref,
          ...(stop
            ? { op: "mission_stop", run: current?.id }
            : {
                op: "mission_start",
                goal: goal.trim(),
                stamp: info.stamp,
                limit,
              }),
        },
      );
      if (!stop) {
        setGoal("");
        compose(false);
        select(0);
      }
    } catch (err) {
      warn((err as Error).message + " 请先核对进度，未自动重发。");
    } finally {
      setBusy(false);
      load((n) => n + 1);
    }
  }
  if (!info && !warning) return null;
  if (!info?.enabled && !current && !warning && models.length < 2) return null;
  return (
    <section aria-label="自主协作" className="mission">
      <div className="missionBar">
        <strong>
          <UsersRound size={16} />
          自主协作
        </strong>
        {!!info?.history.length && (
          <select
            aria-label="过往目标"
            disabled={busy || running}
            value={selected}
            onChange={(e) => {
              select(Number(e.target.value));
              compose(false);
            }}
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
      {info && !info.enabled && (
        <p>
          {project.mode === "core"
            ? "核心练习保留本人推导，不自动代做。"
            : "请在成员详情为本项目绑定两位使用不同本机模型和端口的成员，其中一位需未参与实施。"}
        </p>
      )}
      {info?.enabled && (!current || composing) && !running && (
        <>
          <textarea
            aria-label="协作目标"
            value={goal}
            disabled={busy}
            rows={3}
            maxLength={1000}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="只写一个目标，例如为大学读书会写一份主持提纲"
          />
          <p>
            自动拆解、分工、撰写、独立复核并交付文稿。最多返工 2 轮、运行{" "}
            {info.seconds / 60} 分钟。只用本机模型，不执行代码或对外发送。
          </p>
          <details>
            <summary>本次可用成员与调用上限</summary>
            {info.seats.map((m: Row) => (
              <p key={m.role}>
                {m.name} · {m.model} · 端口 {m.port} · 每次最多生成 {m.tokens}{" "}
                个词元
              </p>
            ))}
            <label>
              最多调用{" "}
              <select
                aria-label="最多调用"
                value={limit}
                disabled={busy}
                onChange={(e) => setLimit(Number(e.target.value))}
              >
                {[5, 7, 9, 12].map((v) => (
                  <option key={v} value={v}>
                    {v} 次
                  </option>
                ))}
              </select>
            </label>
          </details>
          <div className="missionActions">
            {current && (
              <button disabled={busy} onClick={() => compose(false)}>
                返回记录
              </button>
            )}
            <button
              className="missionLaunch"
              disabled={!goal.trim() || busy || info.busy}
              onClick={() => action(false)}
            >
              {info.busy
                ? "已有任务运行中"
                : "交给团队 · 最多 " + limit + " 次"}
              <ArrowRight size={14} />
            </button>
          </div>
        </>
      )}
      {current && (!composing || running) && (
        <>
          <Trace run={current} people={info.seats} key={current.id} />
          <div className="missionActions">
            {running ? (
              <button disabled={busy} onClick={() => action(true)}>
                <Square size={12} />
                停止本次协作
              </button>
            ) : (
              info.enabled && (
                <button
                  disabled={busy || info.busy}
                  onClick={() => compose(true)}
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
