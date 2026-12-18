import { useState } from "react";

type Row = Record<string, any>;

const fields: Record<string, string> = {
  role: "成员编号",
  stage: "阶段",
  memory: "附带记忆",
  mode: "执行方式",
};
const values: Record<string, string> = {
  review: "复核",
  author: "交付",
  with: "是",
  without: "否",
  legacy: "原有本机方式",
  adapter: "本机协作",
  grok_hook: "例行任务",
  grok_chat: "私聊核对",
};
function rule(rows: string[][]) {
  return rows.map(([k, v]) => fields[k] + " " + (values[v] || v)).join("，");
}
const seconds = (ns: number) => (ns / 1e9).toFixed(3) + " 秒";

function Outcome({ row }: { row: Row }) {
  return (
    <section>
      <strong>
        {row.label} · {row.revision.slice(0, 8)} ·{" "}
        {row.expired
          ? "记录已过期"
          : (row.decision || row.verdict) === "stop"
            ? "停止试用"
            : "待独立复查"}
      </strong>
      <p>
        {row.questions} 个关系，四次交叉对照。原方法累计{" "}
        {seconds(row.totals[0])}，候选 {seconds(row.totals[1])}。
        {row.failed
          ? row.failed + " 次失败，耗时不能判优。"
          : "报告内两种答案一致，原始材料仍需核实。"}
      </p>
      {row.pivots?.length > 0 && (
        <p>
          结果依赖单组。去掉第 {row.pivots.join("、")}{" "}
          组后，剩余配对不再支持节时。原始计时全部保留。
        </p>
      )}
      <details>
        <summary>逐对耗时差与来源</summary>
        <p style={{ overflowWrap: "anywhere" }}>
          方法版本 {row.implementation || "旧报告，方法版本未知"}
        </p>
        <p>
          {row.saved_ns
            .map(
              (v: number) => (v < 0 ? "多用 " : "少用 ") + seconds(Math.abs(v)),
            )
            .join(" · ")}
        </p>
        {row.stages && (
          <>
            <p>各阶段累计，仅列出完整记录。启动含输入输出，执行含隔离开销。</p>
            {["启动", "读入", "准备", "执行", "核验"].map((title, i) => (
              <p key={title}>
                {title} · 原 {seconds(row.stages.baseline[i])}，候选{" "}
                {seconds(row.stages.candidate[i])}
              </p>
            ))}
          </>
        )}
        <p style={{ overflowWrap: "anywhere" }}>判据摘要 {row.frozen}</p>
      </details>
    </section>
  );
}

export function Discovery({
  data,
  run,
}: {
  data: Row;
  run: (cmd: Row) => Promise<any>;
}) {
  const item = data.offer;
  const [preview, show] = useState<Row>();
  const [busy, lock] = useState(false);
  const [message, say] = useState("");
  async function act(fn: () => Promise<void>) {
    lock(true);
    say("");
    try {
      await fn();
    } catch (e) {
      say(e instanceof Error ? e.message : "操作未完成，请刷新后核对。");
    } finally {
      lock(false);
    }
  }
  return (
    <section className="panel examReserve discovery">
      {item && (
        <article>
          <h3>
            {item.title} · {item.project}
          </h3>
          <p>
            近七天有 {item.count} 项。派工{" "}
            {item.ids.map((i: number) => "#" + i).join("、")}。本次线索到{" "}
            {item.until} 复查。
          </p>
          <p>
            {item.rule.length
              ? "与 " +
                item.controls +
                " 个正常样例相比，可先查这个条件。" +
                rule(item.rule) +
                "。尚不能认定因果。"
              : "缺少能区分失败和正常情况的唯一条件，先核对原件。"}
          </p>
          <p>{item.check}只复查这一组，暂缓其他探索。后续出现反例就停止。</p>
          <div className="jobActions">
            {[
              ["review", "保留复查"],
              ["decline", "暂不处理"],
              ["false_positive", "这是误报"],
            ].map(([decision, label]) => (
              <button
                key={decision}
                disabled={busy}
                onClick={() =>
                  act(async () => {
                    await run({
                      op: "probe_feedback",
                      snapshot: item.snapshot,
                      decision,
                    });
                    say("已记录判断。本次未发起任务。");
                  })
                }
              >
                {label}
              </button>
            ))}
          </div>
        </article>
      )}
      {data.tracking.map((r: Row, i: number) => (
        <p key={i}>
          {r.project} · {rule(r.rule)} ·{" "}
          {r.state === "expired"
            ? "已过期"
            : r.state === "stop"
              ? "出现反例，已停止"
              : "等待独立复核"}
          。后续 {r.checked} 项，误报 {r.wrong.length}，漏报 {r.missed.length}。
        </p>
      ))}
      <details>
        <summary>核对工程实验</summary>
        <p>
          选择本机生成的对照报告。仅检查报告中的计时、分组和答案摘要。原始来源、人工投入与线上助手表现须另行核实。
        </p>
        <label>
          选择本机报告
          <input
            key={message}
            aria-label="选择本机报告"
            type="file"
            accept="application/json,.json"
            disabled={busy}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) e.target.value = "";
              show(undefined);
              if (file)
                void act(async () => {
                  if (file.size > 15000)
                    throw Error("报告过大。只选用本机工具生成的摘要。");
                  let report;
                  try {
                    report = JSON.parse(await file.text());
                  } catch {
                    throw Error("请核对报告格式。");
                  }
                  const view = await run({ op: "probe_report", report });
                  show({ view, report });
                });
            }}
          />
        </label>
        {preview && (
          <>
            <Outcome row={preview.view} />
            <div className="jobActions">
              <button
                disabled={busy}
                onClick={() =>
                  act(async () => {
                    const r = await run({
                      op: "keep_report",
                      report: preview.report,
                    });
                    show(undefined);
                    say(
                      r.duplicate
                        ? "同一来源已记录。"
                        : "已保留本次摘要，未启用候选方法。",
                    );
                  })
                }
              >
                只保留核对摘要
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  show(undefined);
                  say("已放弃预览。");
                }}
              >
                放弃
              </button>
            </div>
          </>
        )}
        {data.reports.map((r: Row) => (
          <Outcome key={r.id} row={r} />
        ))}
      </details>
      {message && <p role="status">{message}</p>}
    </section>
  );
}
