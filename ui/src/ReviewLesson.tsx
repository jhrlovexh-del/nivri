import type { Row } from "./types";
import "./reviewLesson.css";

export function ReviewLesson({
  data,
  archive = false,
}: {
  data: Row;
  archive?: boolean;
}) {
  return (
    <details className="reviewLesson">
      <summary>两次漏审后，Nivri 选择「{data.title}」</summary>
      <p>
        回看三份末稿。给过提示的两份交叉答复都没通过原表核对，撤去提示后两人又共同选错。以下结果只来自这三份记录。
      </p>
      <div className="reviewMethods">
        {data.methods.map((item: Row) => (
          <div key={item.label}>
            <strong>{item.label}</strong>
            <span>
              识别 {item.count}/2 次漏审　误报 {item.false}/1
            </span>
          </div>
        ))}
      </div>
      {data.lines.map((line: string, i: number) => (
        <p key={i}>{line}</p>
      ))}
      <small>
        {archive
          ? "这里只核对已登记的原件，不会据此改变当前项目。"
          : "本地可用方法，能否帮助复核需要在另一份新材料中验证。"}
        下载保留当时的交付原文。
      </small>
    </details>
  );
}
