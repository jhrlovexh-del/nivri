import { Download } from "lucide-react";
import type { Row } from "./types";
import "./groupTool.css";

function Evidence({ row }: { row: Row }) {
  const value = row.value ?? "分母为零";
  const mismatch = row.target !== null && row.target !== row.value;
  return (
    <div className="toolReading">
      <div>
        <strong>{row.name}</strong>
        <small>
          {row.stage} · 第 {row.lines.join("、")} 行
        </small>
      </div>
      <div>
        <b>{value}</b>
        {row.target === null ? (
          <small>无参考值</small>
        ) : mismatch ? (
          <small>原表为 {row.target}</small>
        ) : (
          <small>与原表相符</small>
        )}
      </div>
    </div>
  );
}

export function GroupTool({
  run,
  save,
}: {
  run: Row;
  save: (archive: boolean) => void;
}) {
  const r = run.group_result;
  const a = run.artifact;
  const pending =
    r?.observations?.filter((row: Row) => row.stage === "待算") ?? [];
  const errors =
    r?.observations?.filter(
      (row: Row) =>
        row.value === null || (row.target !== null && row.value !== row.target),
    ) ?? [];
  return (
    <section className="selectionResult groupTool" aria-label="分组工具">
      <div className="missionMeta" role="status">
        <strong>
          {a
            ? "工具已通过留出核对"
            : run.status === "superseded"
              ? "分组原件已更新"
              : r?.question
                ? "还需要一组样例"
                : "尚未交付工具"}
        </strong>
        <span>本机生成 · 未调用模型</span>
      </div>
      <p>
        #{run.id}　{run.goal}
      </p>
      {!r ? (
        <p>{run.reason}</p>
      ) : (
        <>
          {a && (
            <div className="selectionEvidence">
              <small>
                按{r.header[0]}计算{r.header.at(-1)}
              </small>
              <div>
                <strong>{r.formula}</strong>
              </div>
              <small>
                用 {r.development} 组开发，通过 {r.reserved}{" "}
                组留出核对。仅验证了本表，尚未验证跨项目适用性。
              </small>
            </div>
          )}
          {!a && <p>{r.message}</p>}
          {errors.map((row: Row) => (
            <Evidence key={row.name} row={row} />
          ))}
          {a &&
            pending.map((row: Row) => <Evidence key={row.name} row={row} />)}
          {r.question && (
            <div className="selectionEvidence">
              <strong>哪种算法适合你的数据？</strong>
              <p>
                用下面的数值试算一组。若这种输入有实际意义，请在原表最后两个有答案组之前补入这一组，并附上正确结果。
              </p>
              <pre>
                {r.header.join(",")}
                {"\n"}
                {r.question.rows
                  .map((row: string[]) => ["补充组", ...row, ""].join(","))
                  .join("\n")}
              </pre>
              {r.question.options.map((t: Row) => (
                <p key={t.label}>
                  {t.label}　<strong>{t.value}</strong>
                </p>
              ))}
              <small>这只是能区分两种算法的例子，其他可能性仍需排查。</small>
            </div>
          )}
          {a && (
            <div className="missionActions">
              <button onClick={() => save(true)}>
                <Download size={14} /> 下载工具包
              </button>
              <button onClick={() => save(false)}>下载核对报告</button>
            </div>
          )}
          {r.history.length > 0 && (
            <details>
              <summary>依据哪些反例修改算法</summary>
              <p>
                允许的运算可组成 {r.count}{" "}
                种规则。先比较简单规则，参考值全程不作为输入列。
              </p>
              {r.history.map((step: Row, i: number) => (
                <div className="selectionEvidence" key={i}>
                  <strong>{step.formula}</strong>
                  <div>
                    {step.counter
                      ? step.counter.group +
                        "组算得 " +
                        (step.counter.predicted ?? "无定义") +
                        "，原表为 " +
                        step.counter.reference +
                        "。已排除。"
                      : r.state === "ambiguous"
                        ? "仍有多种算法同样符合。"
                        : "已固定程序，按源码中的计算式另行复算。"}
                  </div>
                </div>
              ))}
            </details>
          )}
          {r.observations && (
            <details>
              <summary>逐组核对原始行</summary>
              {r.observations.map((row: Row) => (
                <Evidence key={row.name} row={row} />
              ))}
            </details>
          )}
          {a && (
            <details>
              <summary>查看 Python 源码与用法</summary>
              <p>
                解压后在命令提示符运行 <code>python -I tool.py --check</code>{" "}
                进行自检。再用 <code>python -I tool.py &lt; example.csv</code>{" "}
                比较示例结果。工具包包含这次的分组名称和结果，源码只保留表头和合成自检样例。
              </p>
              <pre>{a.source}</pre>
            </details>
          )}
        </>
      )}
    </section>
  );
}
