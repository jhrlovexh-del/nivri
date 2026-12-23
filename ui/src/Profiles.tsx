import type { Row } from "./types";
import { useEffect, useRef, useState } from "react";
import { ownerRequest, type Review } from "./Owner";
import { ConversationCheck, fingerprintLabel } from "./ConversationCheck";
import {
  ModelSources,
  targetsOf,
  origin,
  matchesModel,
  scopeHint,
} from "./ModelSources";
import "./profiles.css";

const labels: Record<string, string> = {
  name: "名称",
  lens: "起始模板",
  mission: "职责",
  question: "判断问题",
  boundary: "工作边界",
  test: "验收标准",
  skills: "技能引用",
};
const modes: Record<string, string> = {
  off: "未绑定",
  legacy: "沿用逐次确认",
  adapter: "本机领取",
  model: "本机模型",
  orca: "已有助手",
  muse: "Muse 邮件",
  grok: "Grok Bot 草稿",
  grok_chat: "Grok Bot 私聊核对",
  grok_hook: "Grok Bot 例行任务",
};
const affectedLabels: Record<string, string> = {
  ready: "待领取",
  claimed: "已领取",
  submitted: "已提交",
  pass: "待验收",
  unknown: "待核实",
  running: "模型运行中",
  work_running: "项目执行中或已中断",
  work_paused: "项目已暂停",
};
function Affected({
  records,
  pause = false,
}: {
  records?: Row[];
  pause?: boolean;
}) {
  if (!records?.length) return null;
  return (
    <div role="status">
      <strong>{pause ? "暂停后失效的任务" : "换绑后失效的任务"}</strong>
      <ul>
        {records.map((r) => (
          <li key={r.id}>
            #{r.id} · {affectedLabels[r.status]}
          </li>
        ))}
      </ul>
      <p>已发出的请求无法收回。变更后原项目任务不能继续执行。</p>
    </div>
  );
}
const guidance: Record<string, string> = {
  adapter:
    "成员用本机命令领取一次，按原编号提交答复。仅限可信的本机协作，无法核实操作者身份。",
  model:
    "使用「问成员」向工作台已配置的本机端口提问。配置不代表已经连通，确认请求前可检查完整内容。",
  orca: "仅登记 Orca 接收人。连接未核实。单次转交还须在个人区用本机工具核对收件人和正文，另行确认。超时只查原投递，不自动重发。",
  muse: "请先在 Muse 核对专属邮箱和已验证的发件地址。由本人用邮件应用发送、在原邮件核对后登记，不会读取收件箱。",
  grok: "仅填写专属 Bot 编号，不能用显示名或对话 ID。无法获取时选「私聊核对」。应用草稿需空输入框，单行最多 1000 字符。",
  grok_hook:
    "仅适用于已有例行任务。只填本机工具显示的入口指纹，绝不粘贴网址或密钥。只接受已核对原文，发送须另行用命令确认。",
  grok_chat:
    "只核对同一对话，不能证明收件人、上下文隔离或费用。不打开应用，不发送。",
  off: "未完成的执行和旧预览将失效。保留档案与历史，已被读取的内容无法收回。",
};
const example = JSON.stringify(
  {
    version: 1,
    name: "样例核验员",
    lens: 4,
    mission: "核对样本和原始条件。",
    question: "少一个样本，结论会变吗？",
    boundary: "只使用本次所选材料。",
    test: "标明来源，列出能够推翻结论的反例。",
    skills: ["nivri-research"],
  },
  null,
  2,
);

function describe(route: Row) {
  const target = route.target;
  return [
    target?.provider ? "应用" : target?.host ? "外部模型" : modes[route.mode],
    target?.model && target.model + " · " + origin(target),
    target?.recipient &&
      (route.mode === "grok_hook"
        ? "入口指纹 " +
          target.recipient.slice(0, 6) +
          "…" +
          target.recipient.slice(-6)
        : route.mode === "grok_chat"
          ? fingerprintLabel(target.recipient)
          : (route.mode === "orca" ? "Orca · " : "") + target.recipient),
    route.project,
    route.version,
  ]
    .filter(Boolean)
    .join(" · ");
}

function WorkHistory({
  number,
  session,
}: {
  number: number;
  session: { space: string; token: string };
}) {
  const [data, show] = useState<Row>(),
    [error, warn] = useState("");
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open) {
          warn("");
          ownerRequest(session, { op: "work_history", number })
            .then(show)
            .catch((e) => warn(e.message));
        }
      }}
    >
      <summary>项目经验与换模记录</summary>
      {error && <p role="alert">{error}</p>}
      {data?.method && (
        <p>
          可选方法 #{data.method.id} ·{" "}
          {data.method.dependency
            ? "优先验证 " + data.method.dependency
            : "只答编号，减少无法读取的建议"}
          。仍需用新任务核验。
        </p>
      )}
      {data?.records.length === 0 && <p>尚无已结束的研发记录。</p>}
      {data?.records.map((r: Row) => (
        <p key={r.job}>
          <b>{r.project}</b> · {r.role === "lead" ? "主责" : "质疑"} · {r.model}
          （{r.port}）
          <br />
          档案 #{r.profile}
          {r.prior && " · 参考 #" + r.prior}
          {r.pick != null && " · 建议第 " + (r.pick + 1) + " 项"} ·{" "}
          {r.accepted
            ? "主责建议与通过项一致"
            : r.passed
              ? "程序抽样通过，未归为主责成果"
              : "无通过项"}
        </p>
      ))}
    </details>
  );
}

export function Identity({
  session,
  person: x,
  state: s,
  edit,
}: {
  session?: { space: string; token: string };
  person: Row;
  state: Row;
  edit: () => void;
}) {
  const b = x.binding;
  const current = (r: Row) => r.binding_id === b.id;
  const received = s.handoffs.filter((j: Row) => current(j) && j.reply).at(-1);
  const run = s.runs
    .filter((j: Row) => current(j) && !j.temporary && j.receipt)
    .at(-1);
  const configured =
    b.mode === "model" && targetsOf(s).some((m) => matchesModel(m, b.target));
  return (
    <section className="profileSummary">
      <small>
        成员 #{x.number} · 档案 #{x.id}
        {b.id > 0 && " · 绑定记录 #" + b.id}
      </small>
      <strong>{describe(b)}</strong>
      {s.work_enabled && session && (
        <WorkHistory number={x.number} session={session} />
      )}
      {x.source_format && (
        <p>
          导入副本 ·{" "}
          {x.source_format === "orca_home" ? "Orca" : "name / instructions"} ·
          本机执行方式单独指定
        </p>
      )}
      {b.outdated && <p>档案或项目已变化，请重新绑定。</p>}
      {x.boundary && <p>{x.boundary}</p>}
      {!!x.skills?.length && <p>仅引用 · {x.skills.join("、")}</p>}
      {b.mode === "model" && (
        <p>
          {b.target?.provider === "freebuff" && configured
            ? "仅提供终端交接，未自动核实登录或结果。"
            : !configured
              ? "模型已暂停或配置已变化，请在模型中心核对。"
              : run?.status === "succeeded"
                ? "已收到模型答复 · 回执 #" + run.receipt
                : run
                  ? "上次未完成 · 回执 #" + run.receipt
                  : "已配置，尚无成功回执。"}
        </p>
      )}
      {b.mode === "orca" && (
        <p>
          {received?.matched
            ? "已核对原会话来信 · #" + received.reply.id
            : "接收人已登记，连接未核实。"}
        </p>
      )}
      {(b.mode === "grok" ||
        b.mode === "muse" ||
        b.mode === "grok_chat" ||
        b.mode === "grok_hook") && (
        <p>
          {received
            ? "已人工登记结果。平台身份与执行情况未自动核实。"
            : "已登记接收人，外部连接未核实。"}
        </p>
      )}
      {b.mode === "adapter" && (
        <p>
          {received
            ? "本机已收件 · #" + received.reply.id + "，来源由本机协作者申报。"
            : "等待本机领取，未联系外部助手。"}
        </p>
      )}
      {b.mode !== "legacy" && (
        <p>
          {x.latest_grade
            ? "本版有登记成绩 · #" +
              x.latest_grade.id +
              "，未独立验证实际作答者。"
            : "本版未考核，换绑后需重新出题。"}
        </p>
      )}
      <button className="small" onClick={edit} type="button">
        选择执行方式
      </button>
    </section>
  );
}

type Props = {
  person: Row;
  state: Row;
  session: { space: string; token: string };
  close: () => void;
  send: (d: Row) => Promise<void>;
};
export function Profiles({ person: x, state: s, session, close, send }: Props) {
  const [tab, setTab] = useState(x.id ? "binding" : "create");
  const [form, change] = useState<Row>(
    x.center ? { model: "", port: 8080, tokens: 256, timeout: 75 } : {},
  );
  const targets = targetsOf(s);
  const [directory, list] = useState<Row[]>([]);
  const [modelKey, pickModel] = useState<string>(
    x.chosen ??
      (x.id
        ? (targets.find((m) => matchesModel(m, x.binding?.target))?.model_key ??
          targets[0]?.model_key)
        : "") ??
      "",
  );
  const [reading, readingNow] = useState(false);
  const [format, setFormat] = useState("v1");
  const [soul, setSoul] = useState("");
  const externalFields = format !== "v1";
  const [template, write] = useState("");
  const [portable, setPortable] = useState("");
  const [skills, include] = useState(false);
  const [mode, select] = useState("adapter");
  const [project, choose] = useState(x.id ? "" : "chat");
  const [recipient, address] = useState("");
  const external = ["orca", "muse", "grok", "grok_chat", "grok_hook"].includes(
    mode,
  );
  const [preview, show] = useState<Review>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const permit = useRef("");
  const mounted = useRef(true);
  const cancel = () => {
    const id = permit.current;
    permit.current = "";
    if (id)
      void ownerRequest(session, { op: "owner_cancel", permit: id }).catch(
        () => {},
      );
  };
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      cancel();
    };
  }, []);
  const v = preview?.view;
  const candidate = v?.candidate;
  const undo = tab === "undo";
  const binding = tab === "binding";
  const importing = tab === "import";
  const projectRow = s.projects.find((p: Row) => String(p.id) === project);
  const directoryUI = (
    <ModelSources
      state={s}
      session={session}
      value={modelKey}
      select={pickModel}
      options={directory}
      update={list}
      optional={!binding && !x.directory}
      adding={!!x.directory}
      reading={readingNow}
    />
  );
  const scope =
    project === "chat"
      ? { new_chat: true }
      : { key: projectRow?.key, project_id: projectRow?.id };
  const scopeUI = (
    <label>
      适用项目
      <select required value={project} onChange={(e) => choose(e.target.value)}>
        {binding && <option value="">选择一个项目版本</option>}
        {s.projects.map((p: Row) => (
          <option key={p.id} value={p.id}>
            {p.title} · {p.version} · {p.key}
          </option>
        ))}
        {(!binding || mode === "model") && (
          <option value="chat">创建专属对话</option>
        )}
      </select>
    </label>
  );
  const title = x.directory
    ? "添加"
    : x.toggle
      ? x.toggle.paused
        ? "恢复"
        : "暂停"
      : x.center
        ? "登记"
        : undo
          ? "撤销建档"
          : binding
            ? mode === "off"
              ? "解绑"
              : "绑定"
            : "档案";
  const scroll = useRef<HTMLFormElement>(null);
  function reset(next: string) {
    cancel();
    setTab(next);
    show(undefined);
    warn("");
    scroll.current?.closest(".modal")?.scrollTo(0, 0);
  }
  async function prepareTemplate() {
    if (busy) return;
    lock(true);
    warn("");
    try {
      const data = await ownerRequest(session, {
        op: "owner_template",
        role: x.number,
      });
      if (mounted.current) setPortable(JSON.stringify(data, null, 2));
    } catch (err) {
      if (mounted.current) warn((err as Error).message);
    } finally {
      if (mounted.current) lock(false);
    }
  }
  function request() {
    if (x.toggle)
      return {
        op: "model_pause",
        model_key: x.toggle.model_key,
        paused: !x.toggle.paused,
      };
    if (x.directory) return { op: "model_import", model_key: modelKey };
    if (x.center) return { op: "model_add", ...form };
    if (undo) return { op: "profile_undo", role: x.number, expected: x.id };
    if (binding)
      return {
        op: "binding",
        role: x.number,
        expected: x.id,
        mode,
        ...(mode === "off" ? {} : scope),
        ...(mode === "model" ? { model_key: modelKey } : {}),
        ...(external ? { recipient } : {}),
      };
    const use = modelKey
      ? { use_model: { model_key: modelKey, ...scope } }
      : {};
    if (importing && externalFields)
      return {
        op: "agent_copy",
        template,
        ...(format === "orca" ? { soul } : {}),
        ...use,
      };
    if (importing)
      return { op: "profile_import", template, include_skills: skills, ...use };
    return {
      op: "profile_create",
      ...use,
      ...Object.fromEntries(
        Object.entries(form).filter(([, value]) => value !== ""),
      ),
    };
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || reading) return;
    lock(true);
    warn("");
    try {
      if (preview) {
        permit.current = "";
        await send({
          op: "owner_confirm",
          permit: preview.permit,
          change: preview.change,
        });
      } else {
        const change = request();
        const p = await ownerRequest(session, { op: "owner_preview", change });
        permit.current = p.permit;
        if (!mounted.current) {
          cancel();
          return;
        }
        show({ ...p, change });
      }
    } catch (err) {
      cancel();
      show(undefined);
      warn((err as Error).message);
    } finally {
      lock(false);
      scroll.current?.closest(".modal")?.scrollTo(0, 0);
    }
  }
  return (
    <form ref={scroll} className="profileForm" onSubmit={submit}>
      <div className="mbody">
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {x.toggle ? (
          <div className="profileSummary">
            <strong>
              {x.toggle.model} · {origin(x.toggle)}
            </strong>
            <p>
              {x.toggle.paused
                ? "恢复后仍需逐次预览，不会重发历史请求。"
                : "暂停后所有绑定此配置的成员均不能发起新请求。进行中的回答仍可接收，需要时在项目中停止。"}
            </p>
            <Affected records={v?.affected} pause />
            <p>保留项目、成员绑定和回执。此操作仅影响当前工作区。</p>
          </div>
        ) : x.directory ? (
          v ? (
            <div className="profileSummary">
              <strong>
                {v.target.model} · {origin(v.target)}
              </strong>
              <p>仅保存连接。添加后可用于新建成员，或给已有成员换模型。</p>
              <p>{scopeHint(v.target)}</p>
            </div>
          ) : (
            directoryUI
          )
        ) : x.center ? (
          v ? (
            <div className="profileSummary">
              <strong>{v.target.model}</strong>
              <p>
                127.0.0.1:{v.target.port} · 最多 {v.target.tokens} token ·{" "}
                {v.target.timeout} 秒
              </p>
              <p>
                仅保存到当前工作区，不会启动服务、测试连接或更改已有绑定。请确认服务可信且不会转发数据或收费。
              </p>
            </div>
          ) : (
            <>
              <p>
                请先启动兼容 Chat Completions 的本机服务。仅支持
                127.0.0.1，无需填写密钥。
              </p>
              <label>
                模型标识
                <input
                  required
                  maxLength={96}
                  value={form.model}
                  onChange={(e) => change({ ...form, model: e.target.value })}
                />
              </label>
              {(
                [
                  ["port", "本机端口", 1024, 65535],
                  ["tokens", "输出上限（token）", 32, 1024],
                  ["timeout", "超时（秒）", 3, 180],
                ] as const
              ).map(([key, label, min, max]) => (
                <label key={key}>
                  {label}
                  <input
                    type="number"
                    required
                    min={min}
                    max={max}
                    value={form[key]}
                    onChange={(e) =>
                      change({
                        ...form,
                        [key]:
                          e.target.value === "" ? "" : Number(e.target.value),
                      })
                    }
                  />
                </label>
              ))}
            </>
          )
        ) : v ? (
          <>
            <div className="profileSummary">
              {candidate ? (
                <>
                  <small>
                    {v.target
                      ? "智能体 · " + (v.new_chat ? "创建专属对话" : v.title)
                      : "本机副本 · 未绑定"}
                  </small>
                  <strong>
                    {candidate.name}
                    {candidate.lens ? " · " + s.lenses[candidate.lens - 1] : ""}
                  </strong>
                  {v.target && (
                    <>
                      <strong>
                        {v.target.model} · {origin(v.target)}
                      </strong>
                      <small>
                        {v.register ? "同时添加到模型中心。" : ""}
                        {scopeHint(v.target)}
                      </small>
                    </>
                  )}
                  {candidate.source_format && (
                    <p>
                      name → 名称，
                      {candidate.source_format === "orca_home"
                        ? "SOUL.md"
                        : "instructions"}{" "}
                      →
                      职责。其他字段使用本地默认值。原平台的账号、记忆与权限不会转入。
                    </p>
                  )}
                  {v.conflict && (
                    <p role="alert" className="error">
                      与成员 #{v.conflict} 重名。
                      {v.differences.length
                        ? "不同字段为" +
                          v.differences
                            .map((k: string) => labels[k])
                            .join("、") +
                          "。"
                        : "内容相同。"}
                      请返回改名，不会覆盖原档案。
                    </p>
                  )}
                  {["mission", "question", "boundary", "test"].map((k) => (
                    <div key={k}>
                      <small>{labels[k]}</small>
                      <div>{candidate[k]}</div>
                    </div>
                  ))}
                  {!!v.references.length && (
                    <div>
                      <small>
                        {candidate.skills.length
                          ? "保留名称，未安装"
                          : "已排除技能引用"}
                      </small>
                      <div>{v.references.join("、")}</div>
                    </div>
                  )}
                </>
              ) : (
                <>
                  <strong>
                    {v.name} · 档案 #{v.member_id}
                  </strong>
                  <small>当前 · {describe(v.before)}</small>
                  {undo ? (
                    <p>从成员列表撤销这份未使用的档案，保留历史编号。</p>
                  ) : (
                    <>
                      <strong>变更为{describe(v)}</strong>
                      {v.title && (
                        <p>
                          仅限「{v.title}
                          」当前项目版本。每次任务须单独预览，默认不共享记忆。
                        </p>
                      )}
                      {v.mode === "model" && !v.target.provider && (
                        <p>
                          最多 {v.target.tokens} 个输出 token，
                          {v.target.timeout} 秒超时。
                        </p>
                      )}
                      <p>{scopeHint(v.target) || guidance[v.mode]}</p>
                      {v.before.mode === "legacy" && (
                        <p>
                          首次绑定后，这个成员的命令行接口仅保留逐次派工，不能再直接调取历史。解绑后仍保持此限制。
                        </p>
                      )}
                      <Affected records={v.affected} />
                      {v.mode !== "off" && (
                        <p>原绑定与未完成任务会失效。先前成绩仅保留为历史。</p>
                      )}
                    </>
                  )}
                </>
              )}
            </div>
            <p>
              {candidate
                ? v.target
                  ? "保存档案和模型选择，不发送问题。"
                  : "仅保存上述档案。不会启动模型、安装技能、转移记忆或授权执行。"
                : "此操作不发消息，不改变外部账号或权限。"}
              请在 5 分钟内确认。
            </p>
          </>
        ) : x.id ? (
          <>
            <p>
              {x.name} · 当前{describe(x.binding)}
            </p>
            {undo ? (
              <p>仅能撤销未使用的档案。将保留历史，不再复用该编号。</p>
            ) : (
              <>
                <div className="routeChoices">
                  {["adapter", "model", "orca"].map((k) => (
                    <button
                      type="button"
                      key={k}
                      aria-pressed={k === "orca" ? external : mode === k}
                      disabled={busy}
                      onClick={() => {
                        if (k !== mode) address("");
                        select(k);
                        warn("");
                      }}
                    >
                      {k === "model" &&
                      (s.app_models?.length || s.external_models?.length)
                        ? "模型中心"
                        : modes[k]}
                    </button>
                  ))}
                </div>
                {mode !== "off" && scopeUI}
                {!s.projects.length && mode !== "off" && mode !== "model" && (
                  <p>请先创建项目。档案可继续保留。</p>
                )}
                {external && (
                  <>
                    <label>
                      助手渠道
                      <select
                        value={mode}
                        onChange={(e) => {
                          select(e.target.value);
                          address("");
                          warn("");
                        }}
                      >
                        <option value="orca">Orca</option>
                        {session.space === "personal" && (
                          <>
                            <option value="muse">Muse 邮件 · 人工</option>
                            <option value="grok_hook">
                              Grok Bot 例行任务 · 另行确认
                            </option>
                            <option value="grok_chat">
                              Grok Bot 私聊核对 · 本机
                            </option>
                            <option value="grok">Grok Bot 草稿 · 人工</option>
                          </>
                        )}
                      </select>
                    </label>
                    {mode === "grok_chat" ? (
                      <ConversationCheck value={recipient} change={address} />
                    ) : (
                      <label>
                        {mode === "muse"
                          ? "Muse 专属邮箱"
                          : mode === "grok"
                            ? "Grok Bot 编号"
                            : mode === "grok_hook"
                              ? "例行任务入口指纹"
                              : "Orca 接收人编号"}
                        <input
                          required
                          autoComplete="off"
                          value={recipient}
                          spellCheck={false}
                          onPaste={(e) => {
                            const raw = e.clipboardData.getData("text/plain");
                            if (
                              /[\r\n]/.test(raw) ||
                              raw.length > 100 ||
                              raw.includes("://")
                            ) {
                              e.preventDefault();
                              address("");
                              warn(
                                "不能粘贴链接、换行或超长编号。请核对完整接收人。",
                              );
                            }
                          }}
                          onChange={(e) => {
                            address(e.target.value);
                            warn("");
                          }}
                        />
                      </label>
                    )}
                  </>
                )}
                {mode === "model" ? directoryUI : <p>{guidance[mode]}</p>}
                {x.binding.mode !== "off" &&
                  x.binding.mode !== "legacy" &&
                  mode !== "off" && (
                    <button
                      className="small"
                      type="button"
                      onClick={() => {
                        select("off");
                        warn("");
                      }}
                    >
                      解除绑定
                    </button>
                  )}
                {portable ? (
                  <section className="portableCopy">
                    <label>
                      通用模板 JSON
                      <textarea
                        rows={5}
                        readOnly
                        value={portable}
                        spellCheck={false}
                      />
                    </label>
                    <p>只含公开默认内容。你的职责、记忆与连接留在本机。</p>
                    <a
                      download="nivri-template.json"
                      href={
                        "data:application/json;charset=utf-8," +
                        encodeURIComponent(portable)
                      }
                    >
                      保存通用模板
                    </a>
                    <button
                      type="button"
                      className="small"
                      onClick={() => setPortable("")}
                    >
                      收起模板
                    </button>
                  </section>
                ) : (
                  <button
                    type="button"
                    className="small"
                    disabled={busy}
                    onClick={prepareTemplate}
                  >
                    预览通用模板
                  </button>
                )}
                {x.origin && x.binding.mode === "off" && (
                  <button
                    type="button"
                    className="small"
                    onClick={() => reset("undo")}
                  >
                    撤销未使用的档案
                  </button>
                )}
              </>
            )}
          </>
        ) : (
          <>
            <div className="routeChoices">
              <button
                type="button"
                disabled={busy}
                aria-pressed={!importing}
                onClick={() => reset("create")}
              >
                自行创建
              </button>
              <button
                type="button"
                disabled={busy}
                aria-pressed={importing}
                onClick={() => reset("import")}
              >
                导入模板
              </button>
            </div>
            {importing ? (
              <>
                <label>
                  来源格式
                  <select
                    value={format}
                    onChange={(e) => {
                      setFormat(e.target.value);
                      write("");
                      setSoul("");
                    }}
                  >
                    <option value="v1">Nivri 通用档案 v1</option>
                    <option value="orca">Orca · bot.json 与 SOUL.md</option>
                    <option value="agent">
                      外部 Agent · name 和 instructions
                    </option>
                  </select>
                </label>
                {format === "orca" ? (
                  <label>
                    SOUL.md 中允许迁移的职责
                    <textarea
                      required
                      rows={4}
                      value={soul}
                      onChange={(e) => setSoul(e.target.value)}
                    />
                    <small>
                      仅粘贴获准使用的文字。下方只需 bot.json 中的
                      id、name、agent，不读取记忆或关联项目。
                    </small>
                  </label>
                ) : externalFields ? (
                  <>
                    <p>
                      仅粘贴公开名称和单行职责，两项均为字符串。不会连接原平台。
                    </p>
                  </>
                ) : (
                  <>
                    <p>
                      请仅粘贴可公开的 v1
                      通用档案。不要填写密钥、路径或私人记录。
                    </p>
                    <button
                      type="button"
                      className="small"
                      onClick={() => write(example)}
                      disabled={!!template}
                    >
                      填入示例
                    </button>
                  </>
                )}
                <label>
                  模板 JSON
                  <textarea
                    rows={9}
                    value={template}
                    onChange={(e) => write(e.target.value)}
                    required
                    maxLength={6000}
                    spellCheck={false}
                  />
                </label>
                {!externalFields && (
                  <label className="skillChoice">
                    <input
                      type="checkbox"
                      checked={skills}
                      onChange={(e) => include(e.target.checked)}
                    />
                    保留内置技能名称，不安装工具
                  </label>
                )}
              </>
            ) : (
              <>
                <label>
                  名称
                  <input
                    required
                    maxLength={36}
                    value={form.name ?? ""}
                    onChange={(e) => change({ ...form, name: e.target.value })}
                  />
                </label>
                <label>
                  职责（可选）
                  <textarea
                    placeholder="例如，读论文时帮我找出实验假设，写代码时帮我检查边界条件。"
                    maxLength={1000}
                    rows={2}
                    value={form.mission ?? ""}
                    onChange={(e) =>
                      change({ ...form, mission: e.target.value })
                    }
                  />
                </label>
                <details>
                  <summary>模板与工作约定（可选）</summary>
                  <label>
                    起始模板
                    <select
                      value={form.lens ?? 0}
                      onChange={(e) =>
                        change({ ...form, lens: Number(e.target.value) })
                      }
                    >
                      <option value="0">自定义</option>
                      {s.lenses.map((l: string, i: number) => (
                        <option key={l} value={i + 1}>
                          {l}
                        </option>
                      ))}
                    </select>
                  </label>
                  {["question", "boundary", "test"].map((k) => (
                    <label key={k}>
                      {labels[k]}
                      <textarea
                        placeholder="留空使用默认内容，预览时可核对"
                        maxLength={500}
                        rows={2}
                        value={form[k] ?? ""}
                        onChange={(e) =>
                          change({ ...form, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                </details>
              </>
            )}
            {directoryUI}
            {modelKey && scopeUI}
            {!modelKey && !importing && (
              <small>可以只填名称，之后随时接入或更换模型。</small>
            )}
          </>
        )}
      </div>
      <footer>
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            cancel();
            close();
          }}
        >
          取消
        </button>
        {(preview || undo) && (
          <button
            type="button"
            disabled={busy}
            onClick={() => reset(!preview && undo ? "binding" : tab)}
          >
            返回修改
          </button>
        )}
        <button
          type="submit"
          className="primary"
          disabled={
            busy ||
            reading ||
            (x.directory && !modelKey) ||
            !!v?.conflict ||
            (binding && external && (!recipient || recipient.length > 100)) ||
            (binding &&
              mode === "grok_hook" &&
              !/^[a-f0-9]{64}$/.test(recipient)) ||
            (binding && mode === "model" && !modelKey)
          }
        >
          {busy
            ? "核对中"
            : preview
              ? candidate
                ? "确认创建"
                : "确认" + title
              : "预览" + title}
        </button>
      </footer>
    </form>
  );
}
