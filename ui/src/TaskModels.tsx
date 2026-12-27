import { useEffect, useRef, useState } from "react";
import { ownerRequest } from "./Owner";

type Choice = { model_key: string; model: string };
export type TaskSelection = { keys: string[]; options: Choice[] };
type Props = {
  space: string;
  token: string;
  selection: TaskSelection;
  locked: boolean;
  choose: (selection: TaskSelection) => void;
};

export function TaskModels({ space, token, selection, locked, choose }: Props) {
  const { keys: value, options } = selection;
  const [problem, showProblem] = useState("");
  const [reading, setReading] = useState(false);
  const guard = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  async function read() {
    if (guard.current || locked) return;
    guard.current = true;
    setReading(true);
    showProblem("");
    if (value.length) choose({ keys: [], options: [] });
    try {
      const rows: Choice[] = await ownerRequest(
        { space, token },
        { op: "mission_catalog" },
      );
      if (!mounted.current) return;
      const models = rows.filter(
        (row, i) =>
          rows.findIndex(
            (x) => x.model.toLowerCase() === row.model.toLowerCase(),
          ) === i,
      );
      if (models.length < 2)
        throw new Error(
          "至少需要两个不同的 GPT 模型。请核对 Codex 登录、可用目录与停用状态。",
        );
      choose({
        keys: models.slice(0, 2).map((m) => m.model_key),
        options: models,
      });
    } catch (error) {
      showProblem((error as Error).message + " 尚未发送目标。");
    } finally {
      guard.current = false;
      setReading(false);
    }
  }
  return (
    <div className="taskModels">
      <small>
        仅用于本次任务。读取会通过本机 Codex 查询当前 ChatGPT
        登录和可用模型，不发送目标，也不改变成员设置。
      </small>
      <button type="button" disabled={locked || reading} onClick={read}>
        {reading
          ? "正在读取…"
          : options.length
            ? "重新读取目录"
            : "读取 ChatGPT 模型目录"}
      </button>
      {problem && <p role="alert">{problem}</p>}
      {value.length === 2 && options.length > 1 && (
        <>
          {["执行模型", "复核模型"].map((title, i) => (
            <label key={title}>
              {title}
              <select
                aria-label={title}
                value={value[i]}
                disabled={locked || reading}
                onChange={(e) => {
                  const keys = [...value];
                  if (e.target.value === keys[1 - i]) keys[1 - i] = keys[i];
                  keys[i] = e.target.value;
                  choose({ keys, options });
                }}
              >
                {options.map((m) => (
                  <option key={m.model_key} value={m.model_key}>
                    {m.model}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <small>
            选择另一岗位正在使用的模型会交换分工。目录保留 10
            分钟，用量需单独检查。
          </small>
        </>
      )}
    </div>
  );
}
