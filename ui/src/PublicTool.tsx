import type { Row } from "./types";

export function PublicSheet({
  value,
  edit,
  locked,
}: {
  value: string;
  edit: (v: string) => void;
  locked: boolean;
}) {
  return (
    <div className="publicSheet">
      <label>
        公开样例 CSV
        <textarea
          aria-label="公开样例 CSV"
          rows={6}
          disabled={locked}
          maxLength={6000}
          value={value}
          onChange={(e) => edit(e.target.value)}
          placeholder={"分组,读数,结果\n甲,4,11\n甲,7,\n乙,5,13\n乙,8,"}
          spellCheck={false}
        />
      </label>
      <small>
        首列分组，中间放 1 至 4 列数字，末列每组填一次参考值。至少 5
        组有答案，最后 2 组留作验收。整组不填参考值就留待计算。
      </small>
      <p>
        只粘贴允许公开的样例。两位 GPT
        成员分别设计测试，按需返工一次，再独立复核。程序在本机生成和验收，最多 4
        次请求。
      </p>
    </div>
  );
}

export function PublicPreview({ scope }: { scope: Row }) {
  return (
    <section className="publicPreview" aria-label="允许外发的数字">
      <strong>本次允许外发的数字</strong>
      <p>
        开发组的数字、衍生计算和新生成的自检数据可交给
        ChatGPT。请先核对这些数字都可以公开。
      </p>
      <div tabIndex={0} role="group" aria-label="开发组明细">
        {scope.development.map((group: Row) => (
          <p key={group.group}>
            <b>{group.group}</b>　
            {group.rows
              .map((row: string[]) =>
                row.length === 1 ? row[0] : "（" + row.join("，") + "）",
              )
              .join("、")}
            {"　"}
            　参考值 {group.target}
          </p>
        ))}
      </div>
      <small>
        仅留在本机的内容包括原目标、组名、列名、{scope.reserved} 组留出、
        {scope.pending} 组待算、项目记录和记忆。
      </small>
    </section>
  );
}
