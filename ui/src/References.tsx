import React, { useEffect, useState } from "react";
import { ownerRequest } from "./Owner";
type Row = Record<string, any>;

export function MemoryPicker({
  space,
  token,
  project,
  role,
  selected,
  change,
  busy,
}: {
  space: string;
  token: string;
  project: Row;
  role: number;
  selected: number[];
  change: (v: number[]) => void;
  busy: boolean;
}) {
  const [open, toggle] = useState(false);
  const [items, setItems] = useState<Row[]>();
  const [error, fail] = useState("");
  useEffect(() => {
    if (!open) return;
    const ctl = new AbortController();
    async function fetchChoices() {
      try {
        const response = await fetch("/api/" + space, {
          method: "POST",
          signal: ctl.signal,
          headers: { "x-nivri": token, "content-type": "application/json" },
          body: JSON.stringify({
            op: "model_options",
            key: project.key,
            expected: project.id,
            role,
          }),
        });
        const doc = await response.json();
        if (!response.ok) throw Error(doc.error || "无法读取记录");
        if (!ctl.signal.aborted) setItems(doc.result.choices);
      } catch (e) {
        if (!ctl.signal.aborted) fail((e as Error).message);
      }
    }
    fetchChoices();
    return () => ctl.abort();
  }, [open, token, space, project.key, project.id, role]);
  return (
    <section className="referencePicker" aria-label="本次参考记忆">
      <button
        type="button"
        disabled={busy}
        aria-expanded={open}
        onClick={() => {
          if (open) {
            change([]);
            setItems(undefined);
            fail("");
          }
          toggle(!open);
        }}
      >
        {open ? "收起并清空" : "选择本次参考记忆"}
      </button>
      <span>
        {selected.length ? "已选 " + selected.length + " / 3" : "默认不发送"}
      </span>
      {open && (
        <>
          <p>
            仅本次发送所选记录。回复会留在项目中，其他查看本项目的人也可能从答复中得知这些内容。
          </p>
          {error ? (
            <p role="alert">{error}</p>
          ) : !items ? (
            <p>正在核对记录…</p>
          ) : !items.length ? (
            <p>这位成员暂无适用于本项目的有效记录。</p>
          ) : (
            <fieldset disabled={busy}>
              <legend>已确认的个人设置、知识与经验</legend>
              {items.map((item) => {
                const on = selected.includes(item.id);
                return (
                  <label className="memoryOption" key={item.id}>
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={!on && selected.length >= 3}
                      onChange={() =>
                        change(
                          on
                            ? selected.filter((n) => n !== item.id)
                            : [...selected, item.id],
                        )
                      }
                    />
                    <span>
                      <strong>{item.fact}</strong>
                      {item.correction && item.correction !== item.fact && (
                        <span>修正　{item.correction}</span>
                      )}
                      {item.limitation && <span>限制　{item.limitation}</span>}
                      <small>
                        M{item.id} · {item.scope}
                        {item.version ? " · " + item.version : ""} · 有效至{" "}
                        {new Date(item.until).toLocaleDateString()}
                      </small>
                    </span>
                  </label>
                );
              })}
            </fieldset>
          )}
        </>
      )}
    </section>
  );
}

export function QuickCheck({ space, token }: { space: string; token: string }) {
  const [old, setOld] = useState("");
  const [fresh, setFresh] = useState("");
  const [aligned, setAligned] = useState(false);
  const [result, setResult] = useState<Row>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  function clear() {
    setResult(undefined);
    setError("");
  }
  async function compare() {
    setPending(true);
    clear();
    try {
      const a = old.trim() || null,
        b = fresh.trim() || null;
      const exercise = {
        stage: "both",
        old: a,
        new: b,
        ...(a && b && !aligned ? { mismatch: true } : {}),
      };
      setResult(
        await ownerRequest({ space, token }, { op: "check_values", exercise }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <details className="quickCompare">
      <summary>核对两个值 · 仅本机</summary>
      <p>留空表示未核定。确认口径一致后逐字比较，不换算单位，不向模型发送。</p>
      <fieldset disabled={pending}>
        <div>
          <input
            aria-label="本机旧值"
            maxLength={120}
            placeholder="旧值"
            value={old}
            onChange={(e) => {
              clear();
              setOld(e.target.value);
              setAligned(false);
            }}
          />
          <input
            aria-label="本机新值"
            maxLength={120}
            placeholder="新值"
            value={fresh}
            onChange={(e) => {
              clear();
              setFresh(e.target.value);
              setAligned(false);
            }}
          />
        </div>
        <label>
          <input
            type="checkbox"
            checked={aligned}
            onChange={(e) => {
              clear();
              setAligned(e.target.checked);
            }}
          />
          已确认口径一致
        </label>
        <button type="button" onClick={compare}>
          本机核对
        </button>
      </fieldset>
      {result && <RuleResult rule={result} local />}
      {error && <p role="alert">{error}</p>}
    </details>
  );
}

export function RuleResult({
  rule,
  preview = false,
  local = false,
}: {
  rule: Row;
  local?: boolean;
  preview?: boolean;
}) {
  return (
    <div className={"localRule" + (rule.hold ? " hold" : "")} role="status">
      <strong>
        本机规则　{rule.relation} · {rule.action}
      </strong>
      <span>{rule.reason}。仅核对你填写的条件。</span>
      <small>
        {local
          ? "未写入项目，也未更改已有判断。"
          : preview
            ? "已在本机算出。可直接关闭，发送只用于对照模型。"
            : "以下是独立模型答复，不能覆盖上面的规则结果。"}
      </small>
    </div>
  );
}
