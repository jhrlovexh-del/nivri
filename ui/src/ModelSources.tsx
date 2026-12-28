import { useRef, useState } from "react";
import {
  Check,
  ChevronRight,
  HardDrive,
  LoaderCircle,
  Orbit,
  Terminal,
  Waypoints,
  Workflow,
} from "lucide-react";
import type { Row } from "./types";
import { ownerRequest } from "./Owner";

export const targetsOf = (s: Row): Row[] => [
  ...(s.app_models ?? []),
  ...s.local_models,
  ...(s.external_models ?? []),
];

export function matchesModel(m: Row, target?: Row) {
  return [
    "model",
    "provider",
    "account",
    "port",
    "tokens",
    "timeout",
    "host",
    "path",
    "auth",
  ].every((k) => m[k] === target?.[k]);
}
export const outside = (m?: Row) => !!(m?.host || m?.provider);

const names: Record<string, string> = {
  codex: "ChatGPT · Codex",
  claude: "Claude Code",
  antigravity: "Gemini · Antigravity",
  cursor: "Cursor",
  grok: "Grok Build",
  freebuff: "Freebuff",
};
export function origin(m: Row) {
  if (!m.provider) return m.host ?? "127.0.0.1:" + m.port;
  const label = names[m.provider] || m.provider;
  return m.provider === "grok"
    ? label +
        " · " +
        m.account +
        (m.account === "cursor.com" ? "（可能与 Cursor 共用登录）" : "")
    : m.provider === "freebuff"
      ? "交互终端 · 手动回填"
      : label;
}
export function describeModel(m: Row) {
  if (m.provider === "claude") return "Claude Code · 当前会话（手动交接）";
  return (
    m.model +
    " · " +
    origin(m) +
    (outside(m) ? "" : " · " + m.tokens + " token · " + m.timeout + " 秒")
  );
}
export function scopeHint(m?: Row) {
  if (m?.provider === "codex")
    return "可按次使用 ChatGPT 订阅，也可为团队设定本次上限。发送前核对账号和额度。";
  if (m?.provider === "freebuff")
    return "在 Freebuff 终端粘贴任务，把结果带回本项目。";
  if (m?.provider === "claude")
    return "请在 Claude Code 自行选模型。此处只登记手动交接，不自动发送任务。";
  if (m?.provider) return "未核实免费额度，仅支持预览和手动回填。";
  if (m?.host) return "外部接口仅接受逐次确认的公开问题。";
  return "";
}

export function Quota({
  session,
  provider,
  modelKey,
}: {
  session: { space: string; token: string };
  provider: string;
  modelKey?: string;
}) {
  const [receipt, setReceipt] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  if (
    !["codex", "grok", "antigravity", "cursor", "claude"].includes(provider) ||
    session.space !== "personal"
  )
    return null;
  async function check() {
    setPending(true);
    setError("");
    setReceipt(null);
    try {
      const result = await ownerRequest(session, {
        op: "subscription_status",
        provider,
        ...(modelKey ? { model_key: modelKey } : {}),
      });
      setReceipt(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="modelCaption">
      <button
        type="button"
        className="small"
        disabled={pending}
        onClick={check}
      >
        {pending
          ? "正在读取…"
          : provider === "claude"
            ? "核对 Claude 登录方案"
            : "查看订阅用量"}
      </button>{" "}
      {error && <span role="alert">{error}</span>}
      {receipt && (
        <div className="subscriptionFacts" role="status">
          {receipt.login && <strong>{receipt.login}</strong>}
          {receipt.mode && (
            <span>
              {receipt.mode === "scoped" ? "发送前须单独确认" : "仅手动交接"}
            </span>
          )}
          {receipt.quota && <span>{receipt.quota}</span>}
          <span>
            {typeof receipt.count === "number"
              ? receipt.count + " 个模型。"
              : ""}
            {receipt.note}
          </span>
        </div>
      )}
    </div>
  );
}

type Props = {
  state: Row;
  session: { space: string; token: string };
  value: string;
  select: (v: string) => void;
  options: Row[];
  update: (v: Row[]) => void;
  optional?: boolean;
  adding?: boolean;
  reading: (v: boolean) => void;
};

export function ModelSources({
  state: s,
  session,
  value,
  select,
  options,
  update,
  optional,
  adding,
  reading,
}: Props) {
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [port, setPort] = useState("11434");
  const [showPort, setShowPort] = useState(false);
  const [source, setSource] = useState("");
  const guard = useRef(false);
  const catalog = targetsOf(s);
  const active = new Set(catalog.map((x) => x.model_key));
  const paused = new Set(
    [...s.paused_models, ...(s.paused_apps ?? [])].map((x) => x.model_key),
  );
  const listed = options.filter(
    (x) => !paused.has(x.model_key) && (!adding || !active.has(x.model_key)),
  );
  const seen = new Set(listed.map((x) => x.model_key));
  const remaining = adding ? [] : catalog.filter((x) => !seen.has(x.model_key));
  const chosen = [...listed, ...remaining].find((x) => x.model_key === value);
  const personal = session.space === "personal";
  async function scan(provider: string) {
    if (guard.current) return;
    guard.current = true;
    reading(true);
    setPending(provider);
    setError("");
    setSource("");
    try {
      const rows: Row[] = await ownerRequest(session, {
        op: "model_discover",
        provider,
        ...(provider === "local" ? { port: Number(port) } : {}),
      });
      const usable = rows.filter(
        (x) =>
          !paused.has(x.model_key) && (!adding || !active.has(x.model_key)),
      );
      update(rows);
      select("");
      setSource(provider);
      if (!usable.length)
        setError("目录中的模型都已添加或暂停，可在模型中心查看。");
    } catch (e) {
      update([]);
      select("");
      setError((e as Error).message);
    } finally {
      guard.current = false;
      reading(false);
      setPending("");
    }
  }
  return (
    <div className="sources">
      {personal && (
        <>
          <div className="sourceIntro">
            <strong>{adding ? "选择模型来源" : "使用已有订阅"}</strong>
            <small>
              点选后由官方客户端核对登录或读取目录，可能联网，不发送问题。
            </small>
          </div>
          <div className="sourceGrid">
            {Object.entries(s.providers ?? {}).map(([key, record]) => {
              const item = record as Row;
              const Icon =
                (
                  {
                    codex: Waypoints,
                    claude: Terminal,
                    antigravity: Orbit,
                    grok: Workflow,
                    freebuff: Terminal,
                  } as Record<string, typeof Terminal>
                )[key] ?? HardDrive;
              const detail =
                key === "freebuff"
                  ? "交互终端"
                  : key === "claude"
                    ? "仅核对个人方案"
                    : key === "cursor" || key === "grok"
                      ? "可能共用登录"
                      : key === "codex"
                        ? "登录待核对"
                        : "用量待核对";
              return (
                <button
                  type="button"
                  key={key}
                  disabled={!!pending}
                  aria-pressed={source === key}
                  onClick={() => void scan(key)}
                >
                  <Icon size={18} />
                  <span>
                    <b>{names[key] ?? item.label}</b>
                    <small>
                      {pending === key
                        ? "读取中…"
                        : !item.installed
                          ? "未检测到 · 重新检查"
                          : "已安装 · " + detail}
                    </small>
                  </span>
                  {pending === key ? (
                    <LoaderCircle size={14} />
                  ) : source === key ? (
                    <Check size={14} />
                  ) : (
                    <ChevronRight size={14} />
                  )}
                </button>
              );
            })}
          </div>
          <button
            type="button"
            className="small"
            aria-expanded={showPort}
            onClick={() => setShowPort(!showPort)}
          >
            <HardDrive size={14} /> 本机模型服务
          </button>
          {showPort && (
            <div className="localRead">
              <label>
                本机服务端口
                <input
                  type="number"
                  min={1024}
                  max={65535}
                  value={port}
                  onChange={(e) => setPort(e.target.value)}
                />
              </label>
              <button
                type="button"
                className="small"
                disabled={!!pending || !port}
                onClick={() => void scan("local")}
              >
                读取模型
              </button>
            </div>
          )}
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {(listed.length > 0 || remaining.length > 0) && (
        <label>
          {adding ? "添加到模型中心" : "项目使用的模型"}
          <select
            value={value}
            onChange={(e) => select(e.target.value)}
            disabled={!!pending}
            required={!optional}
          >
            {optional && <option value="">稍后选择</option>}
            {!optional && !value && <option value="">选择模型</option>}
            {listed.length > 0 && (
              <optgroup label={"本次读取 · " + listed.length + " 项"}>
                {listed.map((m) => (
                  <option key={m.model_key} value={m.model_key}>
                    {describeModel(m)}
                  </option>
                ))}
              </optgroup>
            )}
            {remaining.map((m) => (
              <option key={m.model_key} value={m.model_key}>
                {describeModel(m)}
              </option>
            ))}
          </select>
        </label>
      )}
      {source && (!chosen || chosen.provider === source) && (
        <Quota
          key={source + ":" + (chosen?.model_key ?? "")}
          session={session}
          provider={source}
          modelKey={chosen?.model_key}
        />
      )}
      {chosen && scopeHint(chosen) && <small>{scopeHint(chosen)}</small>}
      {!personal && !catalog.length && !optional && (
        <p>先到团队设置登记本机服务。</p>
      )}
    </div>
  );
}
