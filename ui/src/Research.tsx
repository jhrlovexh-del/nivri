import { useState } from "react";
import type { Row } from "./types";

export function Research({
  p,
  send,
  token,
  meeting = "",
}: {
  p: Row;
  send: (d: Row) => Promise<void>;
  token: string;
  meeting?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [diff, setDiff] = useState("");

  const base = { key: p.key, expected: p.id };
  async function inspect() {
    setError("");
    setBusy(true);
    try {
      const res = await fetch("/api/personal", {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-nivri": token },
        body: JSON.stringify({ op: "forge_diff", ...base }),
      });
      const data = await res.json();
      if (!res.ok) throw Error(data.error);
      setDiff(data.result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {(p.stage <= 4 || p.research) && (
        <details className="researchAction">
          <summary>
            {p.research ? "研发成果 · " + p.research.package : "自主研发"}
          </summary>
          {p.research_pending && !meeting && (
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError("");
                try {
                  await send({
                    op: "forge_promote",
                    ...base,
                    run: p.research_pending,
                  });
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              离线重验历史补丁并提交复核
            </button>
          )}
          {p.research ? (
            <>
              <p>本机编译检查，未运行上游程序。{p.proof}</p>
              <button type="button" disabled={busy} onClick={inspect}>
                核验并查看差异
              </button>
              {diff && <pre tabIndex={0}>{diff}</pre>}
            </>
          ) : (
            <form
              className="profileForm"
              onSubmit={async (e) => {
                e.preventDefault();
                if (busy) return;
                const data = new FormData(e.currentTarget);
                setBusy(true);
                setError("");
                try {
                  await send({
                    op: "forge_launch",
                    ...base,
                    meeting,
                    package: String(data.get("name")).trim(),
                    release: String(data.get("version")).trim(),
                    library: data.has("library"),
                  });
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                公开 PyPI 包名
                <input
                  name="name"
                  required
                  maxLength={80}
                  placeholder="请勿填写内部项目名"
                />
              </label>
              <label>
                发布版本
                <input name="version" placeholder="默认最新" maxLength={40} />
              </label>
              <label>
                <input type="checkbox" name="library" />{" "}
                与同一主责的项目复用工具
              </label>
              <p>
                只向 PyPI
                请求上述公开包。在本机隔离检查，符合条件的补丁将推进至独立复核。不会调用模型或发布代码。
              </p>
              <button className="primary" disabled={busy}>
                {busy ? "正在检查，请留在此页…" : "读取公开包并研发"}
              </button>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </details>
      )}
      {!meeting && (
        <details className="researchAction">
          <summary>{p.watching ? "追踪中 · 管理" : "追踪公开版本"}</summary>
          {p.watching ? (
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await send({ op: "watch_stop", ...base });
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              停止巡查
            </button>
          ) : (
            <form
              className="profileForm"
              onSubmit={async (e) => {
                e.preventDefault();
                if (busy) return;
                const data = new FormData(e.currentTarget);
                setBusy(true);
                setError("");
                try {
                  await send({
                    op: "watch_start",
                    ...base,
                    repo: data.get("repo"),
                    package: data.get("package"),
                    current: data.get("current"),
                    hours: Number(data.get("hours")),
                  });
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                公开 GitHub 仓库
                <input required name="repo" placeholder="组织/仓库" />
              </label>
              <label>
                公开包名
                <input required name="package" placeholder="PyPI" />
              </label>
              <label>
                当前版本
                <input required name="current" placeholder="1.0.0" />
              </label>
              <label>
                间隔（小时）
                <input
                  name="hours"
                  type="number"
                  required
                  min={1}
                  max={168}
                  defaultValue={24}
                />
              </label>
              <p>
                只读 GitHub 和 PyPI
                的公开索引，保留匹配提醒。关闭页面后仍巡查，项目推进或服务退出时停止。重启需重新授权。
              </p>
              <button disabled={busy}>授权持续巡查</button>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </details>
      )}
    </>
  );
}
