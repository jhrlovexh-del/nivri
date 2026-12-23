import type { Row } from "./types";
import { useEffect, useRef, useState } from "react";
import { ownerRequest } from "./Owner";
import "./projectWork.css";
const lanes: Row = { team: "自主团队", bare: "不读经验", tool: "纯程序" };
const states: Row = {
  running: "执行中",
  done: "已结束",
  failed: "中止",
  paused: "已暂停",
  cancelled: "已撤销",
};
type Action = (op: string, data: Row) => void;

function WorkRecord({
  record,
  action,
  project,
  submit,
}: {
  record: Row;
  action: Action;
  project: Row;
  submit: (event: Row) => void;
}) {
  const {
    order: o,
    status: t,
    events,
    methods,
    credits,
    active,
    overlap,
    can_finalize,
  } = record;
  const pending = ["running", "paused"].includes(t.state);
  const blocked = t.state === "failed" && record.preflight?.reason;
  const linked = project.work?.order === o.id;
  const canSubmit =
    t.state === "done" && project.stage === 4 && o.version === project.id;
  const label = linked
    ? project.stage >= 6
      ? "已交付"
      : project.review?.result === "pass"
        ? "复核通过，待交付"
        : project.review?.result === "fail"
          ? "复核未通过"
          : "待独立复核"
    : "抽样一致";
  if (o.upstream) {
    const x = o.upstream;
    const e = events[0];
    const plan = x.plan;
    const passed = !!e?.passed && !record.changed_source;
    return (
      <section className="releaseCheck">
        <h3>
          {x.versions[0]} → {x.versions[1]} ·{" "}
          {record.changed_source
            ? "上游已变化，暂停交付"
            : passed
              ? "兼容候选已生成"
              : "校验未通过"}
        </h3>
        <p>
          旧版本在新版维护者测试中有 {x.failed} 项失败。程序根据上游变更生成{" "}
          {x.edits} 处语法树编辑，保留旧包的其他文件。
        </p>
        <div className="checkResults">
          {(["old", "new"] as const).map((k) => {
            const run = x.checks[k];
            return (
              <div key={k}>
                <strong>{k === "old" ? "旧版" : "新版"}用例</strong>
                <span>
                  参照通过 {k === "old" ? x.original : x.reference} 项
                </span>
                {run.blocked ? (
                  <span>验证受阻</span>
                ) : (
                  <span>
                    候选通过 {run.passed} 项 · 跳过 {run.skipped} 项
                  </span>
                )}
              </div>
            );
          })}
        </div>
        <p>
          {plan.workers === 2
            ? "根据 " +
              plan.learned_from +
              " 的独立安装耗时，本次并行核对两套用例。"
            : "本次分开核对两套用例。"}
          验证在断网容器完成，未调用模型。
        </p>
        {passed && (
          <>
            <div className="releaseFiles">
              {[
                ["patch", "源码差异"],
                ["wheel", "候选包"],
                ["original", "回退包"],
              ].map(([part, text]) => (
                <button
                  key={part}
                  onClick={() =>
                    action("file", { job: o.key, event: e.id, part })
                  }
                >
                  {text}
                </button>
              ))}
            </div>
            {linked ? (
              <p>{label}</p>
            ) : (
              canSubmit &&
              (record.reviewers.length ? (
                <>
                  <p>可独立复核 · {record.reviewers.join("、")}</p>
                  <button className="submitWork" onClick={() => submit(e)}>
                    提交候选复核
                  </button>
                </>
              ) : (
                <p>
                  等待独立复核。请从「智能体」添加或导入可复核的成员。当前安装未改动。
                </p>
              ))
            )}
          </>
        )}
        <details>
          <summary>一手资料与修改范围</summary>
          <p>{x.repo}</p>
          <p>{x.index}</p>
          {x.modules.map((path: string) => (
            <code key={path}>{path}</code>
          ))}
          <p>用于需要保留旧版本的项目。优先考虑直接升级到维护者发布的版本。</p>
        </details>
      </section>
    );
  }
  const outcome =
    blocked ||
    (events.some((e: Row) => e.passed)
      ? linked
        ? label
        : canSubmit
          ? "可提交复核"
          : "有候选"
      : events.some((e: Row) => e.baseline?.blocked === "missing dependency")
        ? "缺少依赖"
        : t.state === "done"
          ? "未通过"
          : "");
  const state = blocked
    ? "未派工"
    : t.state === "running" && !active
      ? "已中断"
      : states[t.state];
  const member = (seat: string) =>
    o.members.find((m: Row) => String(m.number) === String(seat))?.name ??
    "#" + seat;
  return (
    <details className="run" open={pending || can_finalize}>
      <summary>
        <strong>
          {o.scope.project} {o.scope.version}
        </strong>
        <span>
          {[state, outcome, t.elapsed != null && Math.round(t.elapsed) + " 秒"]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </summary>
      {t.reason && !blocked && <p role="alert">{t.reason}</p>}
      {record.requests?.reserved > 0 && (
        <p>
          登记请求 {record.requests.reserved} · 已收回执{" "}
          {record.requests.receipts}
          {record.requests.uncertain > 0 &&
            (active ? " · 等待回执" : " · 回执未齐，不会重发")}
        </p>
      )}
      {record.preflight && (
        <p>
          派工前检查 · {record.preflight.seconds.toFixed(1)} 秒 · 随包测试
          {record.preflight.suite}
        </p>
      )}
      {overlap && <p role="alert">同批源码含相似函数，不计为陌生项目迁移。</p>}
      {o.shared && <p>成员共用服务，不能视作独立模型复核。</p>}
      {pending && (
        <>
          {active ? (
            t.state === "running" && (
              <button onClick={() => action("pause", { job: o.key })}>
                暂停后续步骤
              </button>
            )
          ) : (
            <button
              disabled={record.busy}
              onClick={() => action("resume", { job: o.key })}
            >
              继续
            </button>
          )}
          <button onClick={() => action("cancel", { job: o.key })}>
            撤销后续步骤
          </button>
        </>
      )}
      {can_finalize && (
        <button onClick={() => action("finalize", { job: o.key })}>
          从记录恢复，不重发
        </button>
      )}
      {t.recovered && <p>已从完整记录恢复，含等待时间</p>}
      {o.members.map((m: Row) => {
        const c = credits.find((c: Row) => c.key === String(m.number));
        const method = methods.find((x: Row) => x.key === String(m.number));
        return (
          <p key={m.number}>
            <b>{m.name}</b> · {m.role === "lead" ? "主责" : "质疑"} ·{" "}
            {m.target.model} ·{" "}
            {m.selection === "default"
              ? "默认"
              : m.selection === "auto"
                ? "授权自动选择"
                : "临时指定"}
            {m.prior && " · 参考 #" + m.prior.id}
            {c &&
              (c.pick == null
                ? " · 无可用编号"
                : " · 建议第 " + (c.pick + 1) + " 项")}
            {c?.accepted && " · 主责建议与通过项一致"}
            {method &&
              (method.enabled ? (
                <>
                  <br />
                  {method.strategy === "short_vote"
                    ? "短答编号可读取，效果待验"
                    : method.dependency + " 候选方法"}
                  <button
                    onClick={() =>
                      action("retire", { job: o.key, number: m.number })
                    }
                  >
                    停用经验
                  </button>
                </>
              ) : (
                " · 经验已停用"
              ))}
          </p>
        );
      })}
      {o.lanes.map((lane: string) => {
        const steps = events.filter((e: Row) => e.lane === lane);
        if (!steps.length) return null;
        const [first, ...attempts] = steps;
        const elapsed = steps.at(-1)?.seconds;
        return (
          <div className="lane" key={lane}>
            <b>{lanes[lane]}</b> ·{" "}
            {elapsed != null ? elapsed.toFixed(2) + " 秒" : "未计时"} ·{" "}
            {attempts.length} 项尝试
            {first && (
              <details>
                <summary>
                  {lane === "tool" ? "程序顺序" : "成员初答"} ·{" "}
                  {first.order.map((i: number) => i + 1).join(" → ")}
                </summary>
                {first.options.map((q: Row) => (
                  <p key={q.id}>
                    {q.id}. {q.module} · {q.dependency} · L{q.line}
                  </p>
                ))}
                {first.replies.map((r: Row) => (
                  <p key={r.number}>
                    {member(r.number)} · {r.model || "服务未声明"} ·{" "}
                    {r.seconds.toFixed(1)} 秒<br />
                    {r.text}
                  </p>
                ))}
              </details>
            )}
            {attempts.map((e: Row) => (
              <div key={e.id}>
                <p>
                  {e.index + 1}. {e.dependency} ·{" "}
                  {e.passed
                    ? project.work?.event === e.id
                      ? label
                      : "抽样一致"
                    : e.baseline.blocked === "missing dependency"
                      ? "缺少依赖"
                      : "未通过"}{" "}
                  · 随包测试{e.suite}
                  <br />
                  新加载模块 {e.baseline.public?.modules ?? "未知"} →{" "}
                  {e.edited.public?.modules ?? "未执行"} · 回退{" "}
                  {e.rollback.public?.modules ?? "未执行"}
                </p>
                {e.passed && canSubmit && (
                  <button className="submitWork" onClick={() => submit(e)}>
                    提交候选复核
                  </button>
                )}
                {e.passed &&
                  [
                    ["patch", "源码差异"],
                    ["wheel", "候选包"],
                    ["original", "回退包"],
                  ].map(([part, title]) => (
                    <button
                      key={part}
                      onClick={() =>
                        action("file", { job: o.key, event: e.id, part })
                      }
                    >
                      {title}
                    </button>
                  ))}
              </div>
            ))}
          </div>
        );
      })}
      {events.length > 0 && (
        <p>
          分组耗时含暂停，不含派工前检查、目录准备和人工投入，无法据此推算团队提速。
        </p>
      )}
      <details>
        <summary>原始记录</summary>
        <pre>{JSON.stringify(record, null, 2)}</pre>
      </details>
    </details>
  );
}

export function ProjectWork({
  space,
  token,
  p,
  s,
  review,
}: {
  space: string;
  token: string;
  p: Row;
  s: Row;
  review: (p: Row, event: Row) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, show] = useState(false),
    [preview, setPlan] = useState<Row>(),
    [records, list] = useState<Row[]>([]),
    [error, warn] = useState(""),
    [busy, wait] = useState(false);
  const occupied = records.some((row) => row.busy);
  const eligible: Row[] = s.members.filter(
    (m: Row) =>
      m.binding?.mode === "model" &&
      !m.binding.target?.host &&
      m.binding.project_id === p.id,
  );
  const request = (op: string, data: Row = {}) =>
    ownerRequest({ space, token }, { op: "work_" + op, ...data });
  const [memory, setMemory] = useState(true);
  useEffect(() => {
    if (!open || busy) return;
    let live = true,
      timer: number | undefined;
    async function poll() {
      try {
        const rows: Row[] = await request("list", { key: p.key });
        if (!live) return;
        list(rows);
        if (rows.some((r) => r.busy)) timer = window.setTimeout(poll, 2500);
      } catch (e) {
        if (live) warn((e as Error).message);
      }
    }
    poll();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [open, busy, p.key, space, token]);
  async function action(op: string, d: Row) {
    wait(true);
    warn("");
    try {
      const result = await request(op, d);
      if (op === "preview") setPlan(result);
      else if (op === "file") {
        const a = document.createElement("a");
        a.download = result.name;
        a.href = "data:application/octet-stream;base64," + result.data;
        a.click();
      } else {
        setPlan(undefined);
      }
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <button
        className="workopen"
        onClick={() => {
          dialog.current?.showModal();
          warn("");
          show(true);
        }}
      >
        {s.release_view ? "查看研究结果" : "自主研发"}
      </button>
      <dialog
        className="projectwork"
        ref={dialog}
        onClose={() => {
          show(false);
          setPlan(undefined);
        }}
      >
        <header>
          <strong>{p.title} · 自主研发</strong>
          <button onClick={() => dialog.current?.close()}>关闭</button>
        </header>
        {!s.release_view && (
          <>
            <h3>优化 Python 包启动速度</h3>
            <p>
              成员独立评估导入项。程序在断网容器中修改并验证新项目，保留回退包，不改动当前安装。
            </p>
            {!eligible.length ? (
              <p>在成员详情为此项目绑定本机模型即可开始。</p>
            ) : (
              <form
                hidden={!!preview}
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  action("preview", {
                    key: p.key,
                    expected: p.id,
                    budget: Number(f.get("budget")),
                    memory: f.has("memory"),
                    compare: f.has("compare"),
                    members: eligible
                      .filter((m) => f.has("use" + m.number))
                      .map((m) => ({
                        number: m.number,
                        model: f.get("model" + m.number),
                        role: f.get("role" + m.number),
                      })),
                  });
                }}
              >
                {eligible.map((m) => (
                  <div className="workrow" key={m.number}>
                    <label>
                      <input
                        type="checkbox"
                        name={"use" + m.number}
                        defaultChecked
                      />{" "}
                      {m.name}
                    </label>
                    <select
                      aria-label={m.name + "职责"}
                      name={"role" + m.number}
                    >
                      <option value="auto">自动分工</option>
                      <option value="lead">主责</option>
                      <option value="review">质疑</option>
                    </select>
                    <select
                      aria-label={m.name + "本次模型"}
                      name={"model" + m.number}
                    >
                      <option value="">默认 · {m.binding.target.model}</option>
                      <option value="auto">授权按经验选择本机模型</option>
                      {s.local_models.map((x: Row) => (
                        <option key={x.model_key} value={x.model_key}>
                          {x.model} · {x.port}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
                <label>
                  每组最多尝试{" "}
                  <input
                    type="number"
                    min="1"
                    max="8"
                    defaultValue="3"
                    name="budget"
                  />{" "}
                  项
                </label>
                <label>
                  <input
                    type="checkbox"
                    name="memory"
                    checked={memory}
                    onChange={(e) => setMemory(e.target.checked)}
                  />{" "}
                  参考成员的历史方法
                </label>
                <label>
                  <input type="checkbox" name="compare" disabled={!memory} />{" "}
                  另跑无经验组和纯程序组
                </label>
                <button disabled={busy || occupied}>
                  {occupied ? "等待当前任务结束" : "预览分工"}
                </button>
              </form>
            )}
          </>
        )}
        {preview && (
          <section>
            <strong>
              {preview.scope.project} · {preview.scope.version}
            </strong>
            <p>
              先在断网容器检查原包安装和随包测试，检查失败不派工。离线依赖包{" "}
              {preview.assets?.length ?? 0}{" "}
              个。只向下列本机端口提供公开模块名、函数名、依赖和行号。最多{" "}
              {preview.requests} 次请求，每组最多 {preview.budget}{" "}
              次改动。无云端调用，本机电费未知。
            </p>
            {preview.members.map((m: Row) => (
              <p key={m.number}>
                {m.name} · {m.role === "lead" ? "主责" : "质疑"} ·{" "}
                {m.target.model} · {m.target.port} ·{" "}
                {m.prior
                  ? "参考经验 #" +
                    m.prior.id +
                    ((m.prior.strategy ?? m.prior.kind) === "short_vote"
                      ? " · 曾有编号无法采用，尝试只答数字"
                      : " · 优先验证 " + m.prior.dependency)
                  : "无经验输入"}
              </p>
            ))}
            {preview.shared && <p>成员共用服务，不能视作独立模型复核。</p>}
            <button
              disabled={busy || occupied}
              onClick={() => action("start", { ticket: preview.ticket })}
            >
              确认执行
            </button>
            <button disabled={busy} onClick={() => setPlan(undefined)}>
              调整
            </button>
          </section>
        )}
        {error && <p role="alert">{error}</p>}
        {!s.release_view && records.length > 0 && <h3>项目记录</h3>}
        {records.map((record) => (
          <WorkRecord
            key={record.order.key}
            record={record}
            action={action}
            project={p}
            submit={(event) => {
              dialog.current?.close();
              review(p, event);
            }}
          />
        ))}
      </dialog>
    </>
  );
}
