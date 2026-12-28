import { useEffect, useRef, useState } from "react";

export function FileWitness() {
  const left = useRef<HTMLInputElement>(null);
  const right = useRef<HTMLInputElement>(null);
  const version = useRef(0);
  const [result, setResult] = useState("");
  const [selected, setSelected] = useState(false);
  useEffect(
    () => () => {
      version.current++;
    },
    [],
  );

  function reset() {
    version.current++;
    if (left.current) left.current.value = "";
    if (right.current) right.current.value = "";
    setResult("");
    setSelected(false);
  }

  async function compare() {
    const token = ++version.current;
    const a = left.current?.files?.[0],
      b = right.current?.files?.[0];
    setSelected(Boolean(a || b));
    if (!a || !b) {
      setResult(a || b ? "再选另一份文件。" : "");
      return;
    }
    const sameName = a.name === b.name;
    const changed = sameName ? "同名，内容不同。" : "文件名和内容均不同。";
    if (a.size !== b.size) {
      setResult(
        changed + "两份文件分别为 " + a.size + " 和 " + b.size + " 字节。",
      );
      return;
    }
    setResult("正在逐字节核对…");
    const chunk = 1024 * 1024;
    try {
      for (let offset = 0; offset < a.size; offset += chunk) {
        const [x, y] = await Promise.all(
          [a, b].map(
            async (f) =>
              new Uint8Array(
                await f.slice(offset, offset + chunk).arrayBuffer(),
              ),
          ),
        );
        if (token !== version.current) return;
        if (
          x.length !== Math.min(chunk, a.size - offset) ||
          x.length !== y.length
        )
          throw Error();
        const at = x.findIndex((v, i) => v !== y[i]);
        if (at !== -1) {
          setResult(changed + "首个差异在第 " + (offset + at + 1) + " 字节。");
          return;
        }
      }
      setResult(
        (sameName ? "同名，" : "名称不同，") +
          "内容逐字节一致。共 " +
          a.size +
          " 字节。仍须核对来源与适用范围。",
      );
    } catch {
      if (token === version.current)
        setResult("文件可能已改变或读取被中断。请重新选择两份文件。");
    }
  }
  return (
    <details
      className="fileWitness"
      onToggle={(e) => {
        if (!e.currentTarget.open) reset();
      }}
    >
      <summary>核对两份文件的内容</summary>
      <p>
        在当前浏览器内逐段比较，不上传、不保存。换了版本时，不能只看文件名沿用旧审核。
      </p>
      <label>
        原文件
        <input
          ref={left}
          aria-label="选择原文件"
          type="file"
          onChange={compare}
        />
      </label>
      <label>
        待核文件
        <input
          ref={right}
          aria-label="选择待核文件"
          type="file"
          onChange={compare}
        />
      </label>
      <p role="status" aria-live="polite">
        {result}
      </p>
      {selected && (
        <button type="button" onClick={reset}>
          清除本次选择
        </button>
      )}
    </details>
  );
}
