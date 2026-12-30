import { useEffect, useRef, useState } from "react";
import { ownerRequest } from "./Owner";
import { LearnedCheck } from "./LearnedCheck";
import type { Row } from "./types";

type Props = {
  space: string;
  token: string;
  project: Row;
  busy: boolean;
  locked: boolean;
  running: boolean;
  refresh: () => void;
};
const names: Record<string, string> = {
  running: "正在独答",
  complete: "已封存",
  incomplete: "部分回件不可用",
  unclosed: "有未结算的请求",
  interrupted: "中断后封存",
  blocked: "记录需核对",
  deadline: "时限已到",
  error: "流程中断",
  stale: "成员或项目已变化",
  stopped: "已停止",
};
const errors: Record<string, string> = {
  timeout: "超时",
  unasked: "未发题",
  unresolved: "已发出，未收到回执",
  wrong_model: "模型不一致",
  invalid_format: "格式不合规",
  invalid_reply: "回件不可用",
  truncated: "回件不完整",
  cancelled: "已停止",
  unavailable: "本机服务不可用",
  stale: "绑定已变更",
};

function Score({ label, item }: { label: string; item: Row }) {
  return (
    <div className="examScore">
      <strong>{label}</strong>
      <span>
        整题 {item.whole} / {item.questions}　正确 {item.hits} / {item.fields}{" "}
        项
      </span>
      <span>
        错 {item.incorrect} · 漏 {item.absent}
      </span>
      {item.cost && (
        <small>
          {item.cost.requests} 次请求 · 有回执 {item.cost.seconds} 秒
        </small>
      )}
    </div>
  );
}

function Findings({ data, members }: { data?: Row; members: Row[] }) {
  if (!data) return null;
  if (data.status === "delivery")
    return (
      <p>
        有 {data.faults}{" "}
        份答复不完整。先核对服务和回件格式，本轮不判断能力差距。
      </p>
    );
  const repeated = data.repeated as string[];
  return (
    <div className="examFindings">
      <strong>{repeated.length ? "连续两轮出现同类错误" : "独答复核"}</strong>
      <p>
        同一对成员连续 {data.rounds.length} 轮，共 {data.questions}{" "}
        题。答复完全相同的题中，整题正确 {data.agree_correct} 道，整题有误{" "}
        {data.agree_wrong} 道。
      </p>
      {data.both_assumed > 0 && (
        <p>
          有 {data.unknown} 道题缺少门槛，两人仍同时给出肯定或否定判断的有{" "}
          {data.both_assumed} 道。
          {repeated.includes("unknown") ? "最近两轮都出现了这种情况。" : ""}
          先保留能算出的数，取得门槛后再判断。
        </p>
      )}
      {data.agree_wrong > 0 && (
        <p>
          这 {data.agree_wrong} 道同答错题换一人主答也会保留。
          {repeated.includes("consensus") ? "两轮都出现了同答错误。" : ""}
          可以先按下方算式逐题复核，无需再调用模型。
        </p>
      )}
      <details>
        <summary>分开看数值和判断</summary>
        {data.members.map((r: Row, i: number) => (
          <p key={i}>
            {members[i].seat.name} · 数值正确 {r.amount}/{data.questions}
            ，判断正确 {r.decision}/{data.questions}，缺少条件仍下结论{" "}
            {r.assumed}/{data.unknown}。
            {r.constant ? "每次都选了「" + r.constant + "」。" : ""}
          </p>
        ))}
        <p>
          核对轮次 {data.rounds.map((n: number) => "#" + n).join("、")}
          。只比较相同绑定和版本的连续完整记录，至多八轮。错误原因仍需另行验证，未改分工。
        </p>
      </details>
    </div>
  );
}

function Outcome({ result, diagnosis }: { result: Row; diagnosis?: Row }) {
  const { cost, items, members } = result;
  return (
    <>
      <p>
        每题分别核对数值和判断。两项都对才算整题通过。超时或未答都保留在分母里。
      </p>
      {members.map((member: Row, i: number) => (
        <Score
          key={member.seat.role}
          label={(i ? "第二位独答" : "主答") + " · " + member.seat.name}
          item={member}
        />
      ))}
      <Score item={result.consensus} label="只采纳两人一致的整答" />
      <p>
        两人有 {result.disagreements}{" "}
        道题意见不同。如果只接受一致答复，与主答相比，少采纳{" "}
        {result.change.absent} 项，少收下 {-result.change.incorrect}{" "}
        项错误，也少保留 {-result.change.hits} 项正确答案。没有更改分工。
      </p>
      <Findings data={diagnosis} members={members} />
      <details>
        <summary>查看模型版本和成本</summary>
        {members.map((member: Row) => (
          <p key={member.seat.role}>
            {member.seat.name} · {member.seat.model} · 绑定 #
            {member.seat.binding} · 版本{" "}
            {String(member.seat.revision).slice(0, 16)}
          </p>
        ))}
        <p>
          本机请求 {cost.requests} / {cost.planned} 次。未获得有效答复{" "}
          {cost.failures} 次。总用时{" "}
          {cost.wall == null ? "未知" : cost.wall + " 秒"}，已确认用量{" "}
          {cost.known_tokens} 词元
          {cost.missing_usage
            ? "，另有 " + cost.missing_usage + " 次用量未知"
            : ""}
          。无平台请求，本机电费未计。
        </p>
        <p>
          直接按结构数据计算，工具核对 {result.tool.hits} / 12
          项。它已知字段含义。此处只比较固定题型，不能推断实际任务提速。
        </p>
      </details>
      <details className="examItems">
        <summary>核对题面和原始回件</summary>
        {items.map((item: Row) => (
          <div className="examItem" key={item.number}>
            <strong>
              {item.number} · {item.subject}{" "}
              {item.disagreement ? " · 有分歧" : ""}
            </strong>
            <p>{item.question}</p>
            <p>数值备选　{item.choices.join("、")}</p>
            {item.replies.map((reply: Row, i: number) => (
              <div key={i}>
                <span>
                  {members[i].seat.name} ·{" "}
                  {reply.error
                    ? (errors[reply.error] ?? "未核实")
                    : reply.answer.amount + " · " + reply.answer.decision}
                </span>
                {reply.text && (
                  <details>
                    <summary>查看原件</summary>
                    <pre>{reply.text}</pre>
                  </details>
                )}
              </div>
            ))}
            <p>
              两种算法核对　{item.truth.amount} · {item.truth.decision}
            </p>
            {diagnosis?.steps && (
              <p className="examStep">
                推导过程　{diagnosis.steps[item.number - 1]}
              </p>
            )}
          </div>
        ))}
      </details>
    </>
  );
}

export function BlindExam({
  space,
  token,
  project,
  busy,
  locked,
  running,
  refresh,
}: Props) {
  const [expanded, open] = useState(running);
  const [info, show] = useState<Row>();
  const [preview, confirm] = useState<Row>();
  const [warn, alert] = useState("");
  const [selected, select] = useState(0);
  const [pending, wait] = useState(false);
  const [tick, again] = useState(0);
  const generation = useRef(0);
  const request = (op: string, extra: Row = {}) =>
    ownerRequest(
      { space, token },
      { op, key: project.key, expected: project.id, ...extra },
    );
  const result = info?.current;
  const active = result?.status === "running";
  useEffect(() => {
    if (!expanded && !running) return;
    const id = ++generation.current;
    let timer: number | undefined;
    const read = async () => {
      try {
        const reply = await request(
          "mission_bench_status",
          selected ? { run: selected } : {},
        );
        if (generation.current !== id) return;
        show(reply);
        if (reply.current?.status === "running" || reply.busy)
          timer = window.setTimeout(read, 800);
      } catch (err) {
        if (id === generation.current) alert((err as Error).message);
      }
    };
    void read();
    return () => {
      generation.current++;
      window.clearTimeout(timer);
    };
  }, [space, token, project.id, expanded, selected, tick, running]);
  async function action(type: string) {
    if (pending) return;
    wait(true);
    alert("");
    try {
      if (type === "preview") {
        confirm(await request("mission_bench_preview"));
        return;
      }
      if (type === "start" && preview)
        await request("mission_bench_start", {
          proof: preview.proof,
          limit: preview.calls,
        });
      if (type === "stop") await request("mission_stop", { run: result.id });
      if (type === "build")
        await request("mission_check_build", { run: info?.check.run });
      if (type === "allow" || type === "pause")
        await request("mission_check_" + type);
      if (type === "close")
        await request("mission_bench_close", { run: result.id });
      confirm(undefined);
      select(0);
      show(undefined);
      again((n) => n + 1);
      refresh();
    } catch (e) {
      alert((e as Error).message + " 未自动重发。");
      confirm(undefined);
      again((n) => n + 1);
      refresh();
    } finally {
      wait(false);
    }
  }
  return (
    <details
      className="blindExam"
      open={expanded || running}
      onToggle={(e) => open(e.currentTarget.open)}
    >
      <summary>{running ? "本机成员正在独答" : "本机成员独答与对照"}</summary>
      <div className="examBody">
        {warn && <p role="alert">{warn}</p>}
        {info?.check && !active && !running && (
          <LearnedCheck
            check={info.check}
            act={(type) => void action(type)}
            locked={pending || busy || locked}
          />
        )}
        {info?.history?.length > 0 && (
          <label>
            过往轮次
            <select
              aria-label="过往轮次"
              disabled={pending || running}
              value={selected}
              onChange={(e) => {
                confirm(undefined);
                show(undefined);
                select(Number(e.target.value));
              }}
            >
              <option value={0}>最近一次</option>
              {info?.history.slice(1).map((r: Row) => (
                <option key={r.run} value={r.run}>
                  #{r.run}　{new Date(r.at).toLocaleDateString("zh-CN")}
                </option>
              ))}
            </select>
          </label>
        )}
        {result && (
          <>
            <p role="status">
              #{result.id}　{names[result.status] ?? "未知"} {result.reason}
            </p>
            {active && (
              <>
                <p>
                  已请求 {result.requests} / {result.limit} 次，收到{" "}
                  {result.returned} 份回执。封存后一起看答案。
                </p>
                <button disabled={pending} onClick={() => void action("stop")}>
                  停止本轮独答
                </button>
              </>
            )}
            {result.status === "unclosed" && (
              <>
                <p>
                  待核回执 {result.requests - result.returned}{" "}
                  份。已发出的请求计入成本，不会重发。
                </p>
                <button
                  disabled={pending || busy}
                  onClick={() => void action("close")}
                >
                  按中断封存
                </button>
              </>
            )}
            {result.items && (
              <Outcome result={result} diagnosis={info?.diagnosis} />
            )}
          </>
        )}
        {!active && !running && result?.status !== "unclosed" && (
          <>
            {!preview ? (
              <button
                disabled={pending || busy || locked}
                onClick={() => void action("preview")}
              >
                核对本机成员和预算
              </button>
            ) : (
              <div className="practiceFeedback">
                <strong>新一轮会用六道新题</strong>
                <p>
                  两人各答一次，按题交替先后。只用合成数据，不发送项目、聊天或用户练习，不调用订阅。模型单独作答，不会相互看见回复。
                </p>
                {preview.seats.map((s: Row) => (
                  <p key={s.role}>
                    {s.name} · {s.model} · 本机端口 {s.port}
                  </p>
                ))}
                <p>
                  最多 {preview.calls} 次本机请求，每次最多 {preview.max_tokens}{" "}
                  个输出词元，限时 {preview.seconds / 60} 分钟。可随时停止。
                </p>
                <div className="sourceByline">
                  <button
                    className="missionLaunch"
                    disabled={pending || busy || locked}
                    onClick={() => void action("start")}
                  >
                    开始本机独答 · 12 次上限
                  </button>
                  <button disabled={pending} onClick={() => confirm(undefined)}>
                    取消
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </details>
  );
}
