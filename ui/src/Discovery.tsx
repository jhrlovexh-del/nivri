import { useState } from "react";
import { FileWitness } from "./FileWitness";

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
  return rows
    .map(([k, v]) => {
      if (k === "memory")
        return v === "without" ? "没有附带记忆" : "附带了记忆";
      if (k === "role") return "由成员 #" + v + " 处理";
      if (k === "stage") return "处于" + (values[v] || v) + "阶段";
      return "通过" + (values[v] || v) + "执行";
    })
    .join("且");
}
function OpenCheck({ test, outcome }: { test: Row; outcome?: string }) {
  const display = (group: string[][][]) => group.map(rule).join(" 或 ");
  return (
    <section className="budgetInfo">
      <strong>两种预测 · 已有派工 #{test.job}</strong>
      <p>
        如果关键在于「{display(test.expected)}」，这次预计还会遇到同样的问题。
      </p>
      <p>如果关键在于「{display(test.alternative)}」，这次预计不会遇到。</p>
      <p>
        {!outcome
          ? "选择「保留复查」后，只等这件任务出结果，不会加派。"
          : outcome === "pending"
            ? "等待原任务结果。"
            : outcome === "expired"
              ? "记录已过期，停止观察。"
              : outcome === "observed"
                ? "原任务也出现了这个问题，第二种预测遇到反例。"
                : outcome === "other"
                  ? "已收到提交，第一种预测遇到反例。提交质量仍需独立核实。"
                  : "原任务无法比较，保留分歧。"}
        单次结果不能确定原因。
      </p>
    </section>
  );
}

const seconds = (ns: number) => (ns / 1e9).toFixed(3) + " 秒";

const reasons: Record<string, string> = {
  shadow: "可安排一次独立对照",
  mixed_results: "早期和近期结果不一致，继续用原方法",
  retain: "重复核查没有稳定节省，继续用原方法",
  expensive: "候选开销过高，当前规模继续用原方法",
  quality: "出现错误或遗漏，停止建议",
  source_size: "代码量和查询数会分别变化，不能按查询数估计遍历耗时",
  unmeasured: "缺少可用的执行计时",
  repeated: "同一提交或同一批关系重复出现，暂停估算",
  shared: "多份报告共用同一批关系，暂停估算",
  clock: "有记录晚于当前时间，请核实",
  mixed: "任务类型不同，分别复查",
};
const replay: Record<string, string> = {
  supported: "上一批资料支持对照，本批仍有节省。",
  regressed: "上一批资料支持对照，但本批未通过，已停止建议。",
  missed: "按之前的资料会沿用原法，本批却有节省。",
  retained: "之前的资料和这次结果都支持保留原法。",
};
function Forecast({ value }: { value: Row }) {
  return (
    <section className="budgetInfo">
      <strong>{reasons[value.state] || "请复核依据"}</strong>
      {value.state === "shadow" && (
        <p>
          仅限相同工具与任务，下一批有 {value.minimum} 至 {value.maximum}{" "}
          个关系时可比较两种方法。
        </p>
      )}
      {value.replay && <p>按导入顺序回看。{replay[value.replay]}</p>}
      {value.review && (
        <p>最近两批均有节省。可另做独立复查，早期退化仍保留。</p>
      )}
      <details>
        <summary>这项建议依据什么</summary>
        <p>
          只看近七天在本机保留的同类摘要，按提交和问题摘要核对。版本间可能有共同问题。尚未独立核实原件或启用新方法。
        </p>
        {value.floor != null && (
          <p>
            已比较 {value.batches}{" "}
            批。按原法每条执行耗时的最低批均值和候选每批开销的最高观察值估算。
            {value.floor > value.maximum
              ? "估算的起点超过邻近规模。"
              : `估算起点为 ${value.floor} 条，还要限制在邻近规模。`}
          </p>
        )}
      </details>
    </section>
  );
}

function Outcome({ row }: { row: Row }) {
  return (
    <section>
      <strong>
        {row.label} · {row.revision.slice(0, 8)} ·{" "}
        {row.earlier
          ? "先前批次，仅供对照"
          : row.expired
            ? "记录已过期"
            : (row.decision || row.verdict) === "stop"
              ? "停止试用"
              : row.forecast
                ? "本批待独立复查"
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
      {row.scan_mode && (
        <p>
          {row.scan_mode === "derived"
            ? "按当前语法生成遍历范围，保留逐项查询。"
            : "当前运行时退回通用遍历，不能据此判定新方法有效。"}
          报告中的导入位置与依赖边摘要一致。实际测试仍须完整运行。
        </p>
      )}
      {row.new_method && <p>方法已变。保留以前的结果，不沿用旧估算。</p>}
      {row.forecast && <Forecast value={row.forecast} />}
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
        {row.scan_mode && (
          <p style={{ overflowWrap: "anywhere" }}>
            导入与位置 {row.import_digest}
            <br />
            依赖关系 {row.edge_digest}
          </p>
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
            近七天有 {item.observations} 次，涉及 {item.count}{" "}
            份不同输入。示例派工{" "}
            {item.ids.map((i: number) => "#" + i).join("、")}。请在 {item.until}{" "}
            前复查。
          </p>
          {item.challenge ? (
            <OpenCheck test={item.challenge} />
          ) : (
            <p>
              {item.rule.length
                ? "与 " +
                  item.controls +
                  " 份其他输入的提交记录相比，可先查这个条件。" +
                  rule(item.rule) +
                  "。尚不能认定因果。"
                : "缺少能区分失败和正常情况的唯一条件，先核对原件。"}
            </p>
          )}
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
      {data.tracking.map((r: Row, i: number) =>
        r.challenge ? (
          <article key={i}>
            <h3>
              {r.title} · {r.project}
            </h3>
            <OpenCheck test={r.challenge} outcome={r.state} />
          </article>
        ) : (
          <p key={i}>
            {r.project} · {rule(r.rule)} ·{" "}
            {r.state === "expired"
              ? "已过期"
              : r.state === "stop"
                ? "出现反例，已停止"
                : "等待独立复核"}
            。后续 {r.observations} 次，
            {r.state !== "expired" && <>新输入 {r.checked} 份，</>}误报{" "}
            {r.wrong.length} 次，漏报 {r.missed.length}{" "}
            次。重复输入也会触发停止。
          </p>
        ),
      )}
      <FileWitness />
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
