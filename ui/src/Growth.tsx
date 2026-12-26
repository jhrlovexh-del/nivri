import type { Row } from "./types";
const localTime = (date: string) =>
  new Date(date).toLocaleString("zh-CN", { hour12: false });
const lanes: Row = {
  course: "课程",
  research: "科研",
  engineering: "工程与开源",
  competition: "竞赛",
};
export const uses: Row = {
  used: "已复用",
  possible: "可能复用",
  unsuitable: "不适合复用",
};
export const useOptions = Object.fromEntries(
  Object.keys(lanes).map((k) => [k, uses]),
);
export const useLabels = Object.fromEntries(
  Object.keys(lanes).map((k) => [k + "_basis", lanes[k] + "的依据或限制"]),
);
export const useNames = lanes;

export function Growth({
  s,
  m,
  form,
  read,
}: {
  s: Row;
  m: (id: number) => Row;
  form: (
    title: string,
    op: string,
    fields: string[],
    base: Row,
    intro: string,
  ) => void;
  read: (title: string, row: Row) => React.ReactNode;
}) {
  const mentors = s.members.filter((u: Row) => u.lens === 5);
  const projects = s.projects.filter((p: Row) => p.artifact);
  const byId = new Map<number, Row>(s.practice.map((x: Row) => [x.id, x]));
  const retest = (latest: Row) => (
    <button
      className="small"
      onClick={() =>
        form(
          "记录延迟变式",
          "practice",
          [
            "exercise",
            "level",
            "help",
            "proof",
            "bottleneck",
            "method",
            "days",
          ],
          {
            role: latest.role,
            key: latest.key,
            actor: "human",
            days: 7,
            level: latest.level,
            project: latest.project,
            retest_of: latest.id,
          },
          "自愿记录同等级、无提示的新变式。请据实填写辅助情况，未用提示填 none。跟做和提前练习可另作普通记录。",
        )
      }
    >
      记录延迟变式
    </button>
  );
  return (
    <>
      {s.project_studies?.length > 0 && (
        <>
          <h2 className="sub">交付后的独立练习</h2>
          <p>
            题目由本机生成并核对。是否独立完成由本人申报。可在原项目的过往目标中查看或暂停练习。
          </p>
          {s.project_studies.map((record: Row) => {
            const project = s.projects.find(
              (p: Row) => p.id === record.project_id,
            );
            return (
              <section className="panel examReserve" key={record.run}>
                <strong>
                  #{record.run} ·{" "}
                  {record.kind === "bpsk" ? "通信实验" : "表格分析"} ·{" "}
                  {project?.title ?? project?.key}
                </strong>
                {!record.records.length && <p>还没有交卷，个人表现未知。</p>}
                {record.records.map((r: Row) => (
                  <p key={r.ticket}>
                    {new Date(r.at).toLocaleDateString("zh-CN")} ·{" "}
                    {r.stage ? "第 " + r.stage + " 天复测" : "首次练习"} ·
                    {r.skipped
                      ? " 放弃"
                      : (r.assisted ? " 有帮助" : " 自报独答") +
                        " · " +
                        (r.correct ? "正确" : "有误")}
                    {r.attempted_rule &&
                      (r.implementation
                        ? " · 规则与反例通过，推导待复核"
                        : " · 规则或反例有误")}
                    {r.reused_explanation && " · 与旧推导重复"}
                  </p>
                ))}
                <p>
                  {record.phase === "paused"
                    ? "已暂停提醒"
                    : record.phase === "open"
                      ? "有一道题还未交卷"
                      : record.phase === "due"
                        ? "已到下次独答日期"
                        : record.phase === "complete"
                          ? "已完成两次延迟复测。"
                          : record.next
                            ? "下次开放于 " +
                              new Date(record.next).toLocaleString("zh-CN")
                            : ""}
                  {record.independent < 2
                    ? " 尚无通过延迟独答的记录。"
                    : " 已有此题型的延迟独答记录。"}{" "}
                  不自动调整学习等级。
                </p>
              </section>
            );
          })}
        </>
      )}
      {s.older_retests.length > 0 && (
        <>
          <h2 className="sub">已到期的早期练习</h2>
          {s.older_retests.map((id: number) => {
            const item = byId.get(id)!;
            return (
              <section className="panel examReserve" key={id}>
                <strong>
                  {item.key} · L{item.level} · #{id}
                </strong>
                <p>
                  {m(item.role).name} ·{" "}
                  {item.project
                    ? item.project + " · " + item.project_version
                    : "通用练习"}
                </p>
                <p>
                  登记于 {localTime(item.at)}，约定复测时间为{" "}
                  {localTime(item.again)}。可自愿换题复测。
                </p>
                {retest(item)}
              </section>
            );
          })}
        </>
      )}
      <h2 className="sub">
        {s.project_studies?.length
          ? "手动记录的独立练习 · 近 180 天"
          : "近 180 天的独立练习"}
      </h2>
      {!s.learning_review.length && <p>还没有可对照的本人记录。</p>}
      {s.learning_review.map((r: Row) => {
        const latest = byId.get(r.next_id)!;
        const previous = byId.get(byId.get(r.first)?.retest_of);
        return (
          <section className="panel examReserve" key={r.first}>
            <strong>
              {r.key} · L{latest.level} · {localTime(r.at)}
            </strong>
            <p>
              当时目标 · {r.then || "未记录"}
              {r.project ? " · " + r.project : ""}
            </p>
            <p>
              {previous ? "接续记录 #" + previous.id + " 的复测" : "首次记录"} #
              {r.first} ·{" "}
              {r.retest
                ? "相隔 " + r.days + " 天的复测 #" + r.retest
                : previous
                  ? "此后尚无新复测"
                  : "尚无延迟变式记录"}
              。仅供本人核对，未判定能力提升。
            </p>
            <p>
              卡点 · {r.bottleneck} · 方法 · {r.method}
            </p>
            {r.recheck_fields.length > 0 && (
              <p className="counter">
                {r.recheck_fields
                  .map((k: string) => (k === "exercise" ? "题目" : "作答依据"))
                  .join("和")}
                可能只有软连字符或与早期记录仅有排版差异。请核对原件，暂不判断是否独立。
              </p>
            )}
            {!r.eligible ? (
              <p>原题或依据缺少可核对的内容，请另记练习。</p>
            ) : !r.current ? (
              <p>项目版本已改变，请另记练习。</p>
            ) : r.continued ? (
              <p>已有后续记录，请从最近一次练习继续。</p>
            ) : r.due ? (
              retest(latest)
            ) : (
              <p>可自愿复测 · {localTime(r.again)} 起</p>
            )}
          </section>
        );
      })}
      <h2 className="sub">一个成果的不同用途</h2>
      {!projects.length && <p>项目有具体产物后可逐项复盘，不预填用途。</p>}
      {projects.map((p: Row) => {
        const history = s.route_reviews.filter((r: Row) => r.key === p.key);
        const last = history.at(-1);
        return (
          <section className="panel examReserve" key={p.id}>
            <strong>
              {p.title} · {p.version}
            </strong>
            <p>成果 · {p.artifact}</p>
            {last && !last.historical && (
              <>
                <p>
                  成长统筹 · {m(last.role).name} ·{" "}
                  {last.due ? "已到复查时间" : localTime(last.again) + " 复查"}
                </p>
                {Object.entries(lanes).map(([k, name]) => (
                  <p key={k}>
                    {name} ·{" "}
                    {last.shared_bases?.includes(k)
                      ? "依据重复，待复查"
                      : uses[last[k]]}{" "}
                    · {last[k + "_basis"]}
                  </p>
                ))}
                <p>
                  挤占 · {last.displaced}。下次核对 · {last.next_check}
                </p>
              </>
            )}
            {mentors.length ? (
              <button
                className="small"
                onClick={() =>
                  form(
                    "核对成果用途",
                    "route_review",
                    [
                      "role",
                      ...Object.keys(lanes).flatMap((k) => [k, k + "_basis"]),
                      "displaced",
                      "next_check",
                    ],
                    {
                      role: mentors[0].number,
                      key: p.key,
                      expected: p.id,
                      previous: last?.id ?? 0,
                    },
                    "课业优先。请分别核对理论或作业、实验数据、可复现实现与竞赛条件。每项已复用的用途都要写出单独的依据，可标注同一成果的不同位置。记录只保存在本机，不发送给成员或改变长期目标。",
                  )
                }
              >
                核对成果用途
              </button>
            ) : (
              <p>尚无成长规划主责。未更改分工。</p>
            )}
            {history.length > 0 && (
              <details>
                <summary>查看历史依据</summary>
                {history.map((h: Row) => (
                  <p key={h.id}>
                    {localTime(h.at)} · {h.version} {read("依据 #" + h.id, h)}
                  </p>
                ))}
              </details>
            )}
          </section>
        );
      })}
      <h2 className="sub">
        {s.project_studies?.length ? "手动记录的全部练习" : "全部练习"}
      </h2>
    </>
  );
}
