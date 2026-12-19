import { useEffect, useRef, useState } from "react";

export const fingerprintLabel = (value: string) =>
  "私聊指纹 " + value.slice(0, 6) + "…" + value.slice(-6);

export function ConversationCheck({
  value,
  change,
  expected,
}: {
  value: string;
  change: (v: string) => void;
  expected?: string;
}) {
  const [error, warn] = useState("");
  const ticket = useRef(0);
  useEffect(
    () => () => {
      ticket.current++;
    },
    [],
  );

  async function compare(raw: string) {
    const current = ++ticket.current;
    change("");
    warn("");
    if (
      raw.length !== 36 ||
      !/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(raw)
    ) {
      warn("请只粘贴「复制对话 ID」取得的完整编号，不能用名称、链接或密钥。");
      return;
    }
    try {
      const bytes = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(raw),
      );
      if (current !== ticket.current) return;
      const hash = Array.from(new Uint8Array(bytes), (b) =>
        b.toString(16).padStart(2, "0"),
      ).join("");
      if (expected && expected !== hash) {
        warn("与绑定的私聊不同。请核对左侧选中的 Bot。");
        return;
      }
      change(hash);
    } catch {
      if (current === ticket.current)
        warn("本机无法计算摘要，请在本机工作台重试。");
    }
  }
  return (
    <div className="conversationCheck">
      <label>
        {expected ? "再次核对当前私聊" : "核对现有私聊"}
        <input
          aria-label={expected ? "再次粘贴对话 ID" : "粘贴对话 ID"}
          autoComplete="off"
          spellCheck={false}
          value=""
          placeholder="在这里粘贴对话 ID"
          onChange={(e) => {
            void compare(e.target.value);
          }}
          onPaste={(e) => {
            e.preventDefault();
            void compare(e.clipboardData.getData("text/plain"));
          }}
          onDrop={(e) => e.preventDefault()}
        />
      </label>
      <small>
        在 Grok Bot 左侧右键点目标，选「复制对话
        ID」。浏览器只提交摘要，不读取聊天。
      </small>
      <small role="status">
        {error ||
          (value && (expected ? "与已登记私聊一致" : fingerprintLabel(value)))}
      </small>
    </div>
  );
}
