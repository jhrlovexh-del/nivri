import { useState } from "react";
import type { Row } from "./types";

type Props = {
  run: number;
  locked: boolean;
  request: (op: string, data: Row) => Promise<Row | undefined>;
};

export function ToolScope({ run, locked, request }: Props) {
  const [scope, setScope] = useState<Row>();
  const [target, choose] = useState("");
  const [notice, say] = useState("");

  async function read() {
    choose("");
    setScope(await request("tool_scope", { run }));
  }

  async function update(op: string, fields: Row) {
    if (locked || !scope) return;
    const res = await request(op, { ...fields, run, stamp: scope.stamp });
    choose("");
    setScope(undefined);
    if (res) {
      say(
        res.grant
          ? "已允许接收项目独立核验。"
          : "已撤销。旧交付保留，不能再借用或接着计算。",
      );
      await read();
    } else say("请重新核对授权记录。");
  }

  return (
    <details
      className="toolScope groupTool"
      onToggle={(event) => {
        if (event.currentTarget.open && !locked) {
          say("");
          void read();
        }
      }}
    >
      <summary>借给其他项目</summary>
      <p>
        仅在本机借出这版计算规则。接收项目看不到原表、原列名、成员信息或原始答案，须另备至少五组有答案的样例。
      </p>
      {notice && <p role="status">{notice}</p>}
      {scope ? (
        <>
          {scope.loans.map((r: Row) => (
            <div className="missionActions" key={r.grant}>
              <span>
                已授权　{r.title} · {r.version} · #{r.id}
              </span>
              <button
                disabled={locked}
                onClick={() => void update("tool_revoke", { grant: r.grant })}
              >
                撤销借用
              </button>
            </div>
          ))}
          {scope.targets.length ? (
            <div className="missionActions">
              <select
                value={target}
                aria-label="接收项目与版本"
                onChange={(event) => choose(event.target.value)}
                disabled={locked}
              >
                <option value="">选择接收项目与版本</option>
                {scope.targets.map((t: Row) => (
                  <option value={t.id} key={t.id}>
                    {t.title} · {t.version} · #{t.id}
                  </option>
                ))}
              </select>
              <button
                disabled={locked || !target}
                onClick={() =>
                  void update("tool_lend", { target: Number(target) })
                }
              >
                只借出计算规则
              </button>
            </div>
          ) : !scope.loans.length ? (
            <p>暂无其他可接收的项目。</p>
          ) : null}
          {!!scope.loans.length && (
            <p>
              在接收项目写「请用已授权方法，按区域计算上界」，换成本项目的列名，再附上新样例。失败会保留原因，不能转借。
            </p>
          )}
        </>
      ) : (
        <button disabled={locked} onClick={() => void read()}>
          核对授权记录
        </button>
      )}
    </details>
  );
}
