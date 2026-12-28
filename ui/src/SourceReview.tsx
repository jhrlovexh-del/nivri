import { useState } from "react";
import type { Row } from "./types";

type Context = {
  locked: boolean;
  request: (op: string, data?: Row) => Promise<Row | undefined>;
};
type Navigation = { go: (id: number) => void };

export function SourcePicker({
  locked,
  request,
  choice,
  choose,
  fill,
}: Context & {
  choice: Row | undefined;
  choose: (row?: Row) => void;
  fill: (value: string) => void;
}) {
  const [sources, set] = useState<Row[]>([]);
  const mode = !choice ? "once" : "label" in choice ? "record" : "select";
  async function change(value: string) {
    if (mode === "select") fill("");
    if (value === "once") choose();
    else if (value === "record") choose({ label: "" });
    else {
      choose({ id: 0 });
      fill("");
      set([]);
      const found = await request("sources");
      if (found) set(found.sources);
    }
  }
  return (
    <div className="sourcePicker">
      <label>
        数据来源
        <select
          aria-label="数据来源"
          disabled={locked}
          value={mode}
          onChange={(e) => void change(e.target.value)}
        >
          <option value="once">仅用于本次分析</option>
          <option value="record">同时登记项目证据</option>
          <option value="select">引用已有证据</option>
        </select>
      </label>
      {mode === "record" && (
        <>
          <input
            aria-label="表格出处"
            value={choice?.label}
            maxLength={120}
            disabled={locked}
            onChange={(e) => choose({ label: e.target.value })}
            placeholder="出处，例如仪表记录第 4 页"
          />
          <small>
            登记后可追溯更正对各次交付的影响。表格限 1000 字符，出处留在本机。
          </small>
        </>
      )}
      {mode === "select" &&
        (sources.length ? (
          <select
            aria-label="选择项目证据"
            value={choice?.id}
            disabled={locked}
            onChange={(e) => {
              const row = sources.find((r) => r.id === Number(e.target.value));
              choose(row ? { id: row.id, hash: row.hash } : { id: 0 });
              fill(row?.table ?? "");
            }}
          >
            <option value={0}>请核对出处与数据</option>
            {sources.map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} {r.label} · {r.rows} 行
              </option>
            ))}
          </select>
        ) : (
          <small>
            {locked ? "正在查找本项目证据…" : "本项目暂无可用的表格证据。"}
          </small>
        ))}
    </div>
  );
}

const states: Record<string, string> = {
  superseded: "依据有更正",
  withdrawn: "依据已撤回",
  incompatible: "需重新核对表格含义",
};

export function SourceNotices({
  items,
  go,
  locked,
  request,
}: Context & Navigation & { items: Row[] }) {
  if (!items.length) return null;
  const open = items.filter((t) => !t.deferred);
  const held = items.filter((t) => t.deferred);
  function item(r: Row) {
    return (
      <div key={r.run} className="sourceNotice">
        <div>
          <strong>{states[r.state]}</strong>
          {r.state === "superseded" && " · " + r.changed + " 项结论改变"}
          <br />#{r.run} {r.title}
        </div>
        <button disabled={locked} onClick={() => go(r.run)}>
          查看影响
        </button>
        {!r.deferred && (
          <button
            disabled={locked}
            onClick={() =>
              void request("defer_source", {
                run: r.run,
                state: r.state,
                target: r.target,
              })
            }
          >
            这次稍后看
          </button>
        )}
      </div>
    );
  }
  return (
    <div className="sourceNotices">
      {open.map(item)}
      {held.length > 0 && (
        <details>
          <summary>暂缓查看的变更 · {held.length}</summary>
          {held.map(item)}
        </details>
      )}
    </div>
  );
}

function Impact({ data }: { data: Row }) {
  return (
    <div className="sourceImpact" aria-label="更正影响">
      {data.affected && (
        <p>
          受影响的交付 #{data.affected.join("、#")}
          。只重做当前目标，其他目标保留待复核提示。
        </p>
      )}
      {data.cells.length > 0 && (
        <details>
          <summary>原始数据变更 · {data.cells.length} 处</summary>
          {data.cells.map((c: Row, index: number) => (
            <p key={index}>
              {c.row} · {c.column}　{c.before ?? "新增"} → {c.after ?? "移除"}
            </p>
          ))}
        </details>
      )}
      {data.changes.map((c: Row, index: number) => (
        <div key={index} className="sourceChange">
          <span>{c.formula}</span>
          <strong>
            {c.changed
              ? "结论改变"
              : c.inputs_changed
                ? "输入变了，结论相同"
                : "结论相同"}
          </strong>
          <div>{c.changed ? c.before + " → " + c.after : c.after}</div>
        </div>
      ))}
    </div>
  );
}

export function SourceReview({
  locked,
  request,
  go,
  run,
  enabled,
  stamp,
  save,
}: Context &
  Navigation & {
    run: Row;
    enabled: boolean;
    stamp: string;
    save: (archive: string) => void;
  }) {
  const source = run.citation;
  const [table, set] = useState(source.table ?? "");
  const [locator, locate] = useState("");
  const [reason, why] = useState("");
  const [review, show] = useState<Row>();
  const change = { run: run.id, table, locator, reason };
  const permit = { run: run.id, limit: run.limit, stamp };
  const current = source.state === "current";
  const local = !!source.local;
  return (
    <div className="sourceReview">
      <div className="sourceByline">
        <div>
          <strong>证据 #{source.id}</strong>　{source.label}
        </div>
        {source.previous_run && (
          <button disabled={locked} onClick={() => go(source.previous_run)}>
            查看上版 #{source.previous_run}
          </button>
        )}
      </div>
      {source.revised && (
        <details>
          <summary>
            与上版比较 ·{" "}
            {source.revised.changes.filter((r: Row) => r.changed).length}{" "}
            项结论改变
          </summary>
          <Impact data={source.revised} />
        </details>
      )}
      {current ? (
        <details>
          <summary>更正数据并检查影响</summary>
          <p>在本机预览，不调用模型，不改动原记录。</p>
          <label>
            更正后的 CSV
            <textarea
              value={table}
              rows={5}
              maxLength={1000}
              spellCheck={false}
              disabled={locked}
              onChange={(e) => {
                set(e.target.value);
                show(undefined);
              }}
            />
          </label>
          <label>
            新出处
            <input
              value={locator}
              maxLength={120}
              disabled={locked}
              onChange={(e) => {
                locate(e.target.value);
                show(undefined);
              }}
              placeholder="例如，复核记录第 2 页"
            />
          </label>
          <label>
            更正原因
            <input
              value={reason}
              maxLength={240}
              disabled={locked}
              onChange={(e) => {
                why(e.target.value);
                show(undefined);
              }}
              placeholder="说明哪一处记录有误"
            />
          </label>
          {!review ? (
            <button
              disabled={
                locked ||
                !reason.trim() ||
                !locator.trim() ||
                !table.trim() ||
                table.trim() === source.table
              }
              onClick={async () =>
                show(
                  await request(
                    local ? "calculation_preview" : "source_preview",
                    change,
                  ),
                )
              }
            >
              预览更正影响
            </button>
          ) : (
            <>
              <Impact data={review} />
              {local ? (
                <p>
                  保留原成果。确认后按原目标在本机重新核算并交付，不调用模型，不沿用采纳决定。
                </p>
              ) : (
                <p>
                  确认后原成果转为历史记录。团队按原目标在本机重新分析并独立复核，最多{" "}
                  {run.limit} 次调用。本次不借用或分享方法。
                </p>
              )}
              <button
                className="missionLaunch"
                disabled={locked || !enabled}
                onClick={() =>
                  void request(local ? "calculation_correct" : "correct", {
                    ...change,
                    ...permit,
                    proof: review.proof,
                  })
                }
              >
                {local ? "确认更正并重算" : "确认更正并重审"}
              </button>
            </>
          )}
        </details>
      ) : (
        <>
          <p>
            <strong>{states[source.state]}。</strong> {source.locator}{" "}
            {source.reason} {source.problem}
          </p>
          {source.changes.length > 0 && <Impact data={source} />}
          <div className="sourceByline">
            {source.replacement ? (
              <button
                className="missionLaunch"
                disabled={locked}
                onClick={() => go(source.replacement)}
              >
                {local ? "查看后续重算" : "查看后续复核"} #{source.replacement}
              </button>
            ) : (
              source.state === "superseded" && (
                <button
                  className="missionLaunch"
                  disabled={locked || !enabled}
                  onClick={() =>
                    void request(local ? "calculation_recheck" : "recheck", {
                      ...permit,
                      target: source.target,
                      ...(local ? { proof: source.proof } : {}),
                    })
                  }
                >
                  按证据 #{source.target}{" "}
                  {local
                    ? "本机重算 · 无模型调用"
                    : "本机重审 · 最多 " + run.limit + " 次"}
                </button>
              )
            )}
            {!local && (
              <button
                disabled={locked}
                onClick={async () => {
                  const result = await request("source_archive", {
                    run: run.id,
                  });
                  if (result) save(result.archive);
                }}
              >
                下载历史复算包
              </button>
            )}
          </div>
          <small>
            {local
              ? "旧版仅供追溯，不能用于确认当前结论。"
              : "历史包保留当时的依据，不能用于确认当前结论。"}
          </small>
        </>
      )}
    </div>
  );
}
