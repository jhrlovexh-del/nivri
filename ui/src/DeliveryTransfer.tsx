import { useId, useLayoutEffect, useRef, useState } from "react";
import { ChevronDown, ChevronUp, Download } from "lucide-react";
import { OwnerRejection, ownerRequest } from "./Owner";
import type { Row } from "./types";

type Props = {
  token: string;
  source: Row;
  offer: { fields: number; percent: boolean };
  projects: Row[];
  busy: boolean;
  running: boolean;
  onRunning: (running: boolean) => void;
  onRecord: (target: Row) => void;
  onDownload: (target: Row) => void;
};

export function DeliveryTransfer({
  token,
  source,
  offer,
  projects,
  busy,
  running,
  onRunning,
  onRecord,
  onDownload,
}: Props) {
  const help = useId();
  const [expanded, expand] = useState(false);
  const [key, select] = useState("");
  const [table, edit] = useState("");
  const [preview, setPreview] = useState<Row>();
  const [receipt, setReceipt] = useState<Row>();
  const [uncertain, setUncertain] = useState(false);
  const [error, warn] = useState("");
  const [checking, setChecking] = useState(false);
  const seq = useRef(0);
  const pending = useRef(false);
  const targets = projects.filter((p) => p.mode !== "core");
  const project = targets.find((p) => p.key === key);

  // A permit belongs to the exact table, project edition and open source.
  function invalidate() {
    ++seq.current;
    pending.current = false;
    setChecking(false);
    setPreview(undefined);
    warn("");
  }
  useLayoutEffect(() => {
    if (!running) invalidate();
  }, [project?.id, busy]);
  useLayoutEffect(
    () => () => {
      ++seq.current;
    },
    [],
  );

  async function submit(confirm = false) {
    if (
      pending.current ||
      busy ||
      running ||
      receipt ||
      uncertain ||
      !project ||
      !table.trim()
    )
      return;
    if (confirm && (!preview?.permit || preview.expected !== project.id))
      return;
    pending.current = true;
    const id = ++seq.current;
    const { slot, number, check } = source;
    const expected = project.id;
    warn("");
    setPreview(undefined);
    if (confirm) onRunning(true);
    else setChecking(true);
    try {
      const result = await ownerRequest(
        { space: "personal", token },
        {
          slot,
          number,
          check,
          key: project.key,
          expected,
          table,
          ...(confirm
            ? { op: "mission_library_run", permit: preview?.permit }
            : { op: "mission_library_preview" }),
        },
      );
      if (id !== seq.current) return;
      if (!confirm) {
        if (!result.permit) throw Error();
        setPreview({ ...result, expected });
        return;
      }
      if (
        result.row.slot !== 0 ||
        result.row.number !== result.run ||
        result.row.ready !== (result.status === "delivered") ||
        !["delivered", "blocked"].includes(result.status)
      )
        throw Error();
      setReceipt({ ...result, project: project.title });
      edit("");
      onRecord(result.row);
    } catch (e) {
      if (id !== seq.current) return;
      if (e instanceof OwnerRejection) warn(e.message);
      else if (confirm) setUncertain(true);
      else warn("未能完成预览，请重新核对原件和项目。");
    } finally {
      if (id === seq.current) {
        pending.current = false;
        setChecking(false);
        if (confirm) onRunning(false);
      }
    }
  }

  return (
    <section className="dlTransfer" aria-label="用新数据复验">
      <button
        className="dlToggle"
        disabled={running}
        aria-expanded={expanded}
        onClick={() => {
          invalidate();
          expand(!expanded);
        }}
      >
        用新数据复验{" "}
        {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
      </button>
      {expanded &&
        (uncertain ? (
          <p role="alert" className="error">
            未收到完整回执，可能已经交付。请先用“重新核对”查看记录，避免重复提交。
          </p>
        ) : receipt ? (
          <div className="dlProof">
            <div role="status">
              <strong
                className={
                  receipt.status === "delivered" ? "dlState" : "dlNotice"
                }
              >
                {receipt.project} · #{receipt.run} ·{" "}
                {receipt.status === "delivered" ? "已交付" : "复验未通过"}
              </strong>
              <p>{receipt.message}</p>
            </div>
            {receipt.status === "delivered" && receipt.row.ready && (
              <button
                className="primary"
                disabled={busy}
                onClick={() => onDownload(receipt.row)}
              >
                <Download />
                下载新交付
              </button>
            )}
          </div>
        ) : !targets.length ? (
          <p>
            请先在个人工作区新建项目。核心练习需要本人推导，不能接收自动计算结果。
          </p>
        ) : (
          <div className="dlTransferForm">
            <p>
              本机只复验计算规则，不调用模型，不复制原答案、代码、成员或权限，也不写入笔记。
            </p>
            <label>
              接收项目
              <select
                value={key}
                disabled={running}
                onChange={(e) => {
                  invalidate();
                  select(e.target.value);
                }}
              >
                <option value="">请选择项目</option>
                {targets.map((p) => (
                  <option key={p.id} value={p.key}>
                    {p.title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              新项目 CSV
              <textarea
                rows={6}
                value={table}
                spellCheck={false}
                autoComplete="off"
                disabled={running}
                aria-describedby={help}
                onChange={(e) => {
                  invalidate();
                  edit(e.target.value);
                }}
              />
            </label>
            <p id={help}>
              请粘贴带表头的新数据。首列为组名，中间 {offer.fields}{" "}
              列填数值，末列填结果{offer.percent ? "，表头以 (%) 结尾" : ""}。
              至少 5 组有参考值，最后 2 组留到确认后复验。另留至少 1
              组待算，末列留空。
            </p>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            {running ? (
              <p role="status">正在复验并核对交付…</p>
            ) : preview && preview.expected === project?.id ? (
              <div className="dlProof">
                <div role="status">
                  <strong>
                    {project?.title} · {preview.formula}
                  </strong>
                  <p>
                    已核对 {preview.tested} 组，排除 {preview.excluded}{" "}
                    种其他解释。留出 {preview.reserved} 组，待算{" "}
                    {preview.pending} 组。
                  </p>
                  <p>{preview.message}</p>
                </div>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => void submit(true)}
                >
                  仅这一次，复验并交付
                </button>
              </div>
            ) : (
              <button
                className="small"
                disabled={busy || checking || !project || !table.trim()}
                onClick={() => void submit()}
              >
                {checking ? "正在预览…" : "预览复验"}
              </button>
            )}
          </div>
        ))}
    </section>
  );
}
