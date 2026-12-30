import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  FileArchive,
  RefreshCw,
  Search,
  Scale,
} from "lucide-react";
import { OutcomeShelf } from "./OutcomeShelf";
import { ReviewLesson } from "./ReviewLesson";
import { ownerRequest } from "./Owner";
import { DeliveryTransfer } from "./DeliveryTransfer";
import type { Row } from "./types";
import "./deliveryLibrary.css";

const states: Record<string, string> = {
  superseded: "依据或版本已变更",
  blocked: "任务未通过",
  running: "正在执行",
  unfinished: "没有结束凭据",
  unavailable: "原件缺失或核验失败",
};
const filterNames = ["全部", "可下载", "待核对"];
function attention(row: Row) {
  return !row.ready || row.needs_review;
}

function request(token: string, op: string, row?: Row) {
  const payload = row
    ? { op, slot: row.slot, number: row.number, check: row.check }
    : { op };
  return ownerRequest({ space: "personal", token }, payload);
}

async function verifiedFile(data: Row, expected: string) {
  const bytes = Uint8Array.from(atob(data.content), (c) => c.charCodeAt(0));
  const sum = await crypto.subtle.digest("SHA-256", bytes);
  const checked = Array.from(new Uint8Array(sum))
    .map((n) => n.toString(16).padStart(2, "0"))
    .join("");
  if (checked !== data.sha256 || expected !== data.filename)
    throw Error("下载内容未通过核验。");
  return new Blob([bytes], { type: "application/octet-stream" });
}

export default function DeliveryLibrary({
  token,
  projects,
  members,
  openProject,
  onRecord,
}: {
  token: string;
  projects: Row[];
  members: Row[];
  openProject: (key: string) => void;
  onRecord: () => void;
}) {
  const [rows, setRows] = useState<Row[]>();
  const [filter, select] = useState(0);
  const [query, search] = useState("");
  const [open, show] = useState<string>();
  const [details, setDetails] = useState<Row>();
  const [error, warn] = useState("");
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [comparing, compare] = useState(false);
  const seq = useRef(0);
  function clear() {
    ++seq.current;
    show(undefined);
    setDetails(undefined);
    setBusy(false);
    warn("");
  }
  async function refresh() {
    clear();
    setRows(undefined);
    const id = seq.current;
    try {
      const result = await request(token, "delivery_list");
      if (id === seq.current) setRows(result.rows);
    } catch {
      if (id === seq.current) {
        setRows([]);
        warn("无法读取交付记录，请刷新页面后重试。");
      }
    }
  }
  useEffect(() => {
    void refresh();
    return () => {
      seq.current++;
    };
  }, [token]);

  async function view(row: Row, download = false) {
    const closing = open === row.check && !download;
    if (!download) clear();
    if (closing) return;
    if (!download) show(row.check);
    const id = ++seq.current;
    setBusy(true);
    warn("");
    try {
      const result = await request(
        token,
        download ? "delivery_download" : "delivery_open",
        row,
      );
      if (id !== seq.current) return;
      if (download) {
        const file = await verifiedFile(result, row.filename);
        if (id !== seq.current) return;
        const url = URL.createObjectURL(file);
        const a = document.createElement("a");
        a.href = url;
        a.download = row.filename;
        a.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 30000);
      } else {
        if (result.row.check !== row.check) throw Error("记录已变化");
        setDetails(result);
      }
    } catch {
      if (id === seq.current) {
        show(undefined);
        setDetails(undefined);
        setRows((rows) =>
          rows?.map((x) =>
            x.check === row.check
              ? { ...x, ready: false, state: "unavailable", outcome: undefined }
              : x,
          ),
        );
        warn("原件已变化或暂时无法核验。请重新核对后再打开。");
      }
    } finally {
      if (id === seq.current) setBusy(false);
    }
  }

  if (comparing)
    return (
      <OutcomeShelf
        token={token}
        members={members}
        projects={projects}
        openProject={openProject}
        refreshProjects={onRecord}
        back={() => {
          compare(false);
          void refresh();
        }}
      />
    );

  const selected = rows?.filter((row) => {
    if ((filter === 1 && !row.ready) || (filter === 2 && !attention(row)))
      return false;
    return [
      row.title,
      row.kind,
      row.route,
      row.outcome,
      row.state === "blocked" ? row.diagnosis : "",
      "#" + row.number,
    ]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase());
  });
  return (
    <section aria-label="本机交付记录" className="deliveryLibrary">
      <div className="dlTools">
        <div className="dlQuery">
          <Search size={16} />
          <input
            type="search"
            aria-label="查找交付"
            placeholder="查找标题、类型或任务编号"
            disabled={!rows || running}
            value={query}
            onChange={(e) => {
              clear();
              search(e.target.value);
            }}
          />
        </div>
        <button
          className="small"
          disabled={busy || running}
          onClick={() => {
            clear();
            compare(true);
          }}
        >
          <Scale size={15} /> 配对核对
        </button>
        <button
          className="small"
          disabled={!rows || running}
          onClick={() => void refresh()}
        >
          <RefreshCw size={15} />
          重新核对
        </button>
      </div>
      <div className="dlTabs" role="group" aria-label="筛选交付">
        {filterNames.map((name, i) => (
          <button
            key={i}
            disabled={!rows || running}
            aria-pressed={filter === i}
            onClick={() => {
              clear();
              select(i);
            }}
          >
            {name}
          </button>
        ))}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {!rows ? (
        <p role="status">正在从本机原件核对交付…</p>
      ) : !selected?.length && !error ? (
        <p className="dlEmpty">
          {rows.length
            ? "没有符合条件的记录。"
            : "暂无记录。在项目中交给团队一个目标后，可在这里查看交付和未完成的任务。"}
        </p>
      ) : null}
      <ul className="dlResults">
        {selected?.map((row) => {
          const expanded = !!open && open === row.check;
          const Icon = row.filename?.endsWith(".zip") ? FileArchive : FileText;
          return (
            <li key={row.slot + "-" + row.number}>
              <div className="dlSummary">
                <div className="dlStamp" aria-hidden="true">
                  <Icon size={20} />
                </div>
                <div className="dlDescription">
                  <div className="dlSource">
                    {row.slot ? "已登记原件" : "当前工作区"}
                    {row.number ? " · #" + row.number : ""}
                    {row.kind && " · " + row.kind}
                  </div>
                  <h2>{row.title}</h2>
                  <div className={attention(row) ? "dlNotice" : "dlState"}>
                    {row.ready ? row.outcome : states[row.state]}
                    {row.state === "blocked" &&
                      row.diagnosis &&
                      " · " + row.diagnosis}
                  </div>
                  {row.route && (
                    <div className="dlMeasure">
                      {row.route}
                      {row.calls > 0 &&
                        " · 请求 " +
                          row.calls +
                          " 次 · 回件 " +
                          row.replies +
                          " 份 · 返工 " +
                          row.reworks +
                          " 轮"}
                      {row.seconds != null && " · " + row.seconds + " 秒"}
                      {row.calls > row.replies && (
                        <strong> · 有请求尚未收到回件</strong>
                      )}
                    </div>
                  )}
                </div>
                {row.ready && (
                  <button
                    className="small dlOpen"
                    aria-expanded={expanded}
                    disabled={running}
                    onClick={() => void view(row)}
                  >
                    {expanded ? "收起" : "查看成果"}
                    {expanded ? <ChevronUp /> : <ChevronDown />}
                  </button>
                )}
              </div>
              {expanded && (
                <section className="dlReading" aria-label="交付原件">
                  {details ? (
                    <>
                      <div className="dlActions">
                        <span>已按原件重新核对</span>
                        <button
                          className="primary"
                          disabled={busy || running}
                          onClick={() => void view(row, true)}
                        >
                          <Download />
                          {busy
                            ? "核对中…"
                            : (details.offer ? "下载原件 " : "下载 ") +
                              row.filename.split(".").pop().toUpperCase()}
                        </button>
                      </div>
                      {details.remedy && (
                        <ReviewLesson data={details.remedy} archive />
                      )}
                      {row.slot > 0 && details.offer && (
                        <DeliveryTransfer
                          token={token}
                          source={row}
                          offer={details.offer}
                          projects={projects}
                          busy={busy}
                          running={running}
                          onRunning={setRunning}
                          onDownload={(target) => void view(target, true)}
                          onRecord={(target) => {
                            setRows((rows) => [target, ...(rows ?? [])]);
                            onRecord();
                          }}
                        />
                      )}
                      <pre tabIndex={0}>{details.text}</pre>
                    </>
                  ) : (
                    <p role="status">正在核对这次交付…</p>
                  )}
                </section>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
