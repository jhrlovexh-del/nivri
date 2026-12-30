import { modes, type Row } from "./types";
import {
  ComparisonReview,
  comparisonGrade,
  comparisonIdentity,
  comparisonScore,
} from "./ComparisonReview";
import { Dictation, Speak } from "./Voice";
import { Findings } from "./Findings";
import { Research } from "./Research";
import { MeetingTask } from "./MeetingTask";
import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  PanelRight,
  PanelLeft,
  ArrowUp,
  ArrowDown,
  SquarePen,
  HardDrive,
  FolderOpen,
  Files,
  CircleDashed,
  Inbox,
  MessagesSquare,
  Folder,
  ChevronsUpDown,
  MessageSquareText,
  Sun,
  Moon,
  LayoutDashboard,
  FolderKanban,
  UsersRound,
  Orbit,
  Brain,
  Blocks,
  GraduationCap,
  FlaskConical,
  Gauge,
  Settings2,
  Search,
  Plus,
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  ChevronDown,
  Bell,
  X,
  Check,
  Github,
  Trophy,
  Cpu,
  BookOpen,
  RadioTower,
  Atom,
  Radio,
  Terminal,
  Scan,
  CircleDot,
  History,
  FileCheck,
  Pencil,
  RefreshCw,
  LockKeyhole,
  RotateCcw,
  ClipboardCopy,
} from "lucide-react";
import "./style.css";
import { EvidenceTable, Study } from "./Study";
import { ModelPreview, ModelReply, type ReviewMode } from "./Model";
import { QuickCheck } from "./References";
import { Handoff, Prepare } from "./Handoff";
import type { Exercise } from "./Judgment";
import { counterpart } from "./Verification";
import { ClockSheet } from "./ClockSheet";
import { ProjectWork } from "./ProjectWork";
import {
  BudgetHistory,
  BudgetSuggestion,
  OwnerReview,
  ownerRequest,
  type Review,
} from "./Owner";
import "./folds.css";
import { Identity, Profiles } from "./Profiles";
import { targetsOf, origin } from "./ModelSources";

import { Growth, useOptions, useLabels, useNames } from "./Growth";
import { QuantityLab } from "./QuantityLab";
import { EvidenceLab } from "./EvidenceLab";
import { Discovery } from "./Discovery";
import { ClaimReview, SkillCheck } from "./SkillCheck";

const Mission = React.lazy(() =>
  import("./Mission").then(({ Mission }) => ({ default: Mission })),
);

type View = {
  title: string;
  comparison?: Row;
  intro?: string;
  fields?: string[];
  base?: Row;
  body?: React.ReactNode;
  profile?: Row;
  action?: string;
  onSubmit?: (x: Row, isOpen: () => boolean) => Promise<void>;
};
const DeliveryLibrary = React.lazy(() => import("./DeliveryLibrary"));
const pages = [
  ["工作区", LayoutDashboard, "汇总团队进展，处理需要你判断的事。"],
  [
    "智能体",
    UsersRound,
    "专业是观察问题的角度。一个团队可以使用任意数量的成员。",
  ],
  ["项目", FolderKanban, "同一轮次、同一版本、独立复核。每个决定都有记录。"],
  ["圆桌", Orbit, "各自独立判断，再公开证据。争议和重新考虑的条件一起保留。"],
  ["记忆", Brain, "只列出获准共享的记录。过期或相互冲突的内容需要重新核实。"],
  ["技能", Blocks, "从一次有效的方法，到有实际使用证据的可回退工具。"],
  [
    "个人成长",
    GraduationCap,
    "记录你亲自完成的练习。未验证的能力不会自动升级。",
  ],
  ["实验室", FlaskConical, "在相同样本上比较新旧方法，保留风险与退路。"],
  [
    "能力考试",
    Gauge,
    "生成未公开的变式题。程序核对答案，人工记录时间、费用与理解程度。",
  ],
  ["团队设置", Settings2, "路线、探索比例和复盘周期。所有记录保存在当前电脑。"],
  ["收件箱", Bell, "复核和交付后自动归档，保留每一轮的依据。"],
  ["交付记录", Files, "按原件核对。查看和下载不会重启任务，也不会沿用授权。"],
] as const;
const colors = [
  "#be782c",
  "#537cb7",
  "#33877a",
  "#8665b9",
  "#648541",
  "#bf627f",
];
const icons = [Trophy, Github, Cpu, Atom, BookOpen, RadioTower];
const layers = [
  "identity",
  "user",
  "project",
  "knowledge",
  "experience",
  "skill",
];
const layerNames = ["身份", "用户", "项目", "知识", "经验", "技能"];
const stageNames = [
  "临时解法",
  "可重复方法",
  "标准流程",
  "工具测试申报",
  "真实任务申报",
];
const levels = [
  "未接触",
  "理解用途",
  "独立解释",
  "跟做",
  "独立实现与排错",
  "改进与教学",
];
const labels: Row = {
  role: "成员",
  name: "成员名称",
  lens: "起始模板",
  title: "项目名称",
  goal: "目标",
  mode: "协作方式",
  version: "版本标识",
  key: "记录名称",
  proof: "可核对的依据或本地记录位置",
  why: "修订原因",
  authority: "本人确认依据",
  mission: "长期使命",
  question: "要回答的问题",
  test: "验收标准",
  minutes: "预计本人投入（分钟）",
  spent: "实际投入（分钟）",
  used: "是否改变实际行动",
  value: "收益",
  alternative: "低成本替代方案",
  displaced: "会挤掉哪项任务",
  why_now: "为什么现在做",
  stop: "停止条件",
  salvage: "失败后保留什么",
  cost: "费用与资源",
  selfcheck: "自检过程与结果",
  failure_case: "失败情形",
  assumption: "关键假设",
  unknowns: "尚未核实",
  artifact: "产物版本与位置",
  reason: "理由",
  claim: "复核的主张",
  counterexample: "反例",
  result: "复核结果",
  applies: "下次适用条件",
  ability: "交付后的无提示练习编号（L2、L4 或 L5）",
  panel: "参会成员编号（逗号分隔，含发起人）",
  material: "共同材料",
  position: "独立结论",
  evidence: "依据",
  falsifier: "什么情况会推翻判断",
  target: "质疑的成员",
  decision: "本人决定",
  dissent: "保留的分歧",
  reopen: "重新考虑的条件",
  minutes_before: "原方法耗时（分钟）",
  minutes_after: "复用耗时（分钟）",
  adaptation: "适配耗时（分钟）",
  errors_before: "原方法错误数",
  errors_after: "复用后错误数",
  ...useLabels,
  ...useNames,
  scope: "适用范围",
  fact: "内容",
  source: "来源",
  confidence: "可信程度",
  recheck: "复查条件",
  days: "几天后复查",
  layer: "记忆层",
  limitation: "结论边界",
  cause: "根因",
  correction: "修正方法",
  regression: "回归题或测试位置",
  exercise: "题目",
  level: "本人表现",
  help: "辅助情况（完全独立填 none）",
  bottleneck: "卡点或常犯错误",
  method: "有效方法",
  fix: "如何修正",
  improvement: "改进",
  teaching: "教学反馈",
  project: "关联项目（可留空）",
  candidate: "候选方法",
  baseline: "现有方法",
  sample: "固定样本",
  metric: "对照指标",
  risk: "风险",
  rollback: "回退方式",
  cases: "样本数",
  old_ms: "原耗时（毫秒）",
  new_ms: "新耗时（毫秒）",
  old_errors: "原错误数",
  new_errors: "新错误数",
  old_failed_cases: "原错项序号（选填）",
  new_failed_cases: "新错项序号（选填）",
  safe: "风险检查",
  observation: "实际观察",
  next_check: "下次检查条件",
  gap: "能力缺口",
  change: "如何改进",
  values: "核心、相邻、未知占比（逗号分隔）",
  stage: "目标阶段",
  procedure: "操作流程",
  limits: "适用范围",
  tool: "工具位置",
  tests: "通过的测试",
  passed: "工具测试",
  receipts: "两个独立成功案例的 JSON 数组",
  answers: "两个答案，用逗号分隔",
  seconds: "耗时（秒）",
  cost_milli: "费用（自定货币的千分之一）",
  repeats: "重复步骤数",
  fit: "需求理解 0–2 分",
  receipt: "原始答卷位置",
  choice: "决定",
  followup: "跟踪条件",
  lane: "探索方向",
  impact: "对决定的影响",
  check: "核验方式",
  shared: "可见范围",
  intent: "本人意图",
};
const numeric = [
  "minutes_before",
  "minutes_after",
  "adaptation",
  "errors_before",
  "errors_after",
  "role",
  "lens",
  "minutes",
  "spent",
  "level",
  "stage",
  "days",
  "target",
  "cases",
  "old_ms",
  "new_ms",
  "old_errors",
  "new_errors",
  "seconds",
  "cost_milli",
  "repeats",
  "fit",
  "ability",
];
const arrOpts = (a: any[]) => Object.fromEntries(a.map((n, i) => [i, n]));
const status = (x: string) =>
  (
    ({
      pass: "通过",
      unknown: "证据不足",
      fail: "未通过",
      pilot: "建议小试",
      reject: "不建议采用",
      hold: "待补证据",
      active: "有效",
      conflict: "有冲突",
      recheck: "待复查",
      archived: "已停用",
      daily: "每日",
      weekly: "每周",
      monthly: "每月",
      term: "学期",
      core: "核心",
      adjacent: "相邻",
      open: "未知",
      adopt: "已采用",
      decline: "暂缓",
      revert: "已退回",
    }) as Row
  )[x] || x;
function memberTitle(x: Row) {
  return (
    x.name +
    (x.binding?.target?.model
      ? " · " + x.binding.target.model
      : x.lens
        ? " · " + x.lens_name
        : "")
  );
}
function tone(lens: number) {
  return { "--t": colors[lens - 1] ?? "var(--green)" } as React.CSSProperties;
}
function Avatar({ m, size = 32 }: { m: Row; size?: number }) {
  const Icon = icons[m.lens - 1] || CircleDot;
  return (
    <i
      className="avatar"
      style={{ ...tone(m.lens), width: size, height: size }}
    >
      <Icon size={size * 0.52} strokeWidth={1.8} />
    </i>
  );
}
function FieldBook({ data }: { data: Row }) {
  return (
    <dl>
      {Object.entries(data)
        .filter(([, v]) => v !== null && v !== undefined && v !== "")
        .map(([k, v]) => (
          <div key={k}>
            <dt>
              {labels[k] ||
                (
                  {
                    owner: "主责编号",
                    at: "记录时间",
                    state: "状态",
                    id: "凭证号",
                    until: "复查日期",
                    replaces: "替代记录",
                    lens_name: "专业",
                    meaning: "能力表现",
                    hint: "探索建议",
                    again: "复测时间",
                    review_due: "需复测",
                    revision: "版本",
                    message: "内容",
                    event: "事件",
                    subject: "对象",
                    urgent: "紧急",
                    format: "作答要求",
                  } as Row
                )[k] ||
                k}
            </dt>
            <dd>
              {typeof v === "object"
                ? JSON.stringify(v, null, 2)
                : typeof v === "boolean"
                  ? v
                    ? "是"
                    : "否"
                  : status(String(v))}
            </dd>
          </div>
        ))}
    </dl>
  );
}
function Modal({
  v,
  s,
  session,
  close,
  send,
}: {
  v: View;
  s: Row;
  session: { space: string; token: string };
  close: () => void;
  send: (x: Row) => Promise<void>;
}) {
  const [form, formSet] = useState<Row>({});
  const [wait, busy] = useState(false);
  const [err, error] = useState("");
  const [review, setReview] = useState<Review>();
  const errorNote = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (v.comparison && err)
      errorNote.current?.scrollIntoView({ block: "center" });
  }, [err, v.comparison]);
  const suggestedMinutes = useRef(false);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );
  const positions = ["old_failed_cases", "new_failed_cases"];
  const daily = v.base?.op === "budget";
  const personal =
    daily ||
    v.base?.op === "withdraw_evidence" ||
    v.base?.op === "budget_stop" ||
    (v.base?.op === "remember" && (form.layer ?? v.base.layer) === "user") ||
    (v.base?.op === "retire" && v.base.intent === "confirmed");
  const checking =
    v.base?.op === "outcome"
      ? s.signals.find((x: Row) => x.id === v.base?.entry)
      : undefined;
  const fieldName = (k: string) =>
    checking && k === "proof"
      ? "采用或未采用的记录位置"
      : v.base?.op === "route_review" && k === "role"
        ? "成长统筹"
        : v.base?.op === "exam_failure" && k === "receipt"
          ? "故障依据"
          : v.base?.op === "withdraw_evidence" && k === "why"
            ? "撤回原因"
            : v.base?.evidence_ids && k === "version"
              ? "来源版本"
              : v.base?.op === "revise_evidence" && k === "message"
                ? "新证据全文"
                : daily && k === "source"
                  ? "本人原句"
                  : daily && k === "minutes"
                    ? "每天可用的分钟数"
                    : labels[k] || k;
  if (review)
    return (
      <OwnerReview
        review={review}
        session={session}
        send={send}
        close={close}
        edit={() => setReview(undefined)}
      />
    );
  const change = (k: string, y: any) => {
    if (v.comparison && err) error("");
    const clear = daily && k === "source" && suggestedMinutes.current;
    if (daily && (k === "source" || k === "minutes"))
      suggestedMinutes.current = false;
    formSet({ ...form, [k]: y, ...(clear ? { minutes: "" } : {}) });
  };
  const agents = Object.fromEntries(
    s.members.map((m: Row) => [m.number, m.number + " · " + m.name]),
  );
  const reviewing =
    v.base?.op === "review" &&
    s.projects.find((p: Row) => p.key === v.base?.key);
  const opts: Row = {
    ...useOptions,
    role:
      v.base?.op === "route_review"
        ? Object.fromEntries(
            s.members
              .filter((u: Row) => u.lens === 5)
              .map((u: Row) => [u.number, u.number + " · " + u.name]),
          )
        : reviewing
          ? Object.fromEntries(
              s.members
                .filter(
                  (m: Row) =>
                    m.number !== reviewing.owner &&
                    !reviewing.contributors.includes(m.number),
                )
                .map((m: Row) => [m.number, m.number + " · " + m.name]),
            )
          : agents,
    target: agents,
    lens: {
      0: "自定义",
      ...Object.fromEntries(s.lenses.map((a: string, i: number) => [i + 1, a])),
    },
    mode: modes,
    confidence: { low: "低", medium: "中", high: "高" },
    result: { unknown: "证据不足", fail: "未通过", pass: "通过" },
    layer: Object.fromEntries(layers.map((v, i) => [v, layerNames[i]])),
    used: { false: "未采用", true: "已改变行动" },
    safe: { false: "尚不确定 / 有风险", true: "已检查且通过" },
    passed: { false: "未通过", true: "已通过" },
    level: arrOpts(levels),
    stage: arrOpts(stageNames),
    choice: { decline: "暂缓", adopt: "采用", revert: "退回" },
    lane: { core: "核心", adjacent: "相邻", open: "未知" },
    shared: { false: "仅本成员", true: "共享给团队" },
    intent: {
      confirmed: personal ? "本人提出，下一步核对" : "已确认",
      example: "仅举例（不入库）",
      discuss: "仅讨论（不入库）",
    },
  };
  const shown = [...(v.fields || [])];
  const compareCost =
    v.base?.op === "reuse_cost" &&
    Number(form.errors_after) > 0 &&
    Number(form.errors_after) <= Number(form.errors_before);
  if (compareCost) shown.push("cases", ...positions);
  const optional = (key: string) =>
    key === "project" ||
    positions.includes(key) ||
    (compareCost && key === "cases");
  if (form.layer === "knowledge") shown.push("version", "limitation");
  if (form.layer === "experience")
    shown.push("cause", "correction", "regression");
  if (
    ["user", "identity"].includes(form.layer ?? v.base?.layer) ||
    form.shared === "true"
  )
    shown.push("authority");
  const selectedLevel = Number(form.level ?? v.base?.level);
  if (selectedLevel >= 4) shown.push("counterexample", "fix");
  if (selectedLevel === 5) shown.push("improvement", "teaching");
  if (form.stage !== undefined)
    shown.push(
      ...([
        [],
        ["method"],
        ["procedure", "limits"],
        ["tool", "tests", "rollback", "passed"],
        ["receipts"],
      ][Number(form.stage)] || []),
    );
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (wait) return;
    busy(true);
    error("");
    try {
      const obj: Row = { ...(v.base || {}) };
      for (const k of shown) {
        const val = String(form[k] ?? v.base?.[k] ?? "").trim();
        if (positions.includes(k)) {
          if (!val) continue;
          const items = val.split(/[,，]/).map((item) => item.trim());
          if (
            !items.every(
              (item) =>
                /^[1-9][0-9]*$/.test(item) &&
                Number.isSafeInteger(Number(item)),
            )
          )
            throw Error("请用逗号分隔从 1 开始的错项序号");
          obj[k] = items.map(Number);
          continue;
        }
        if (optional(k) && !val) continue;
        if (!val) throw Error("请填写" + fieldName(k));
        obj[k] = numeric.includes(k)
          ? Number(val)
          : ["values", "panel"].includes(k)
            ? val.split(/[,，]/).map(Number)
            : k === "answers"
              ? val.split(/[,，]/)
              : ["shared", "passed", "safe", "used"].includes(k)
                ? val === "true"
                : k === "receipts"
                  ? JSON.parse(val)
                  : val;
      }
      if (v.comparison) Object.assign(obj, comparisonScore(form));
      if (compareCost) {
        const filled = ["cases", ...positions].filter((k) => k in obj);
        if (filled.length && filled.length !== 3)
          throw Error("请一起填写样本数和两份错项序号，或三项都留空。");
      }
      if (personal) {
        const preview = await ownerRequest(session, {
          op: "owner_preview",
          change: obj,
        });
        if (mounted.current) setReview({ ...preview, change: obj });
        else
          await ownerRequest(session, {
            op: "owner_cancel",
            permit: preview.permit,
          });
      } else if (v.onSubmit) await v.onSubmit(obj, () => mounted.current);
      else await send(obj);
    } catch (ex) {
      error((ex as Error).message);
    } finally {
      busy(false);
    }
  }
  return (
    <div
      className="back"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        className="modal"
        aria-label={v.title}
      >
        <header>
          <h2>{v.title}</h2>
          <button aria-label="关闭" onClick={close}>
            <X size={19} />
          </button>
        </header>
        {v.profile ? (
          <Profiles
            person={v.profile}
            state={s}
            session={session}
            send={send}
            close={close}
          />
        ) : (
          <form onSubmit={submit}>
            <div className="mbody">
              {v.intro && <p>{v.intro}</p>}
              {v.body}
              {compareCost && (
                <p>
                  双方都有错项。可补充同一份核对清单的样本数和两份错项序号，从 1
                  开始，用逗号分隔。三项都留空时仅记录耗时和错误数，无法确认质量改善。保存后不能重复登记。
                </p>
              )}
              {daily && <ClockSheet session={session} />}
              {s.voice_enabled &&
                ["opinion", "challenge", "council"].includes(v.base?.op) && (
                  <Dictation
                    session={session}
                    apply={(text) => {
                      const k = (
                        {
                          council: "material",
                          opinion: "position",
                          challenge: "reason",
                        } as Record<string, string>
                      )[v.base!.op];
                      change(k, [form[k], text].filter(Boolean).join("\n"));
                    }}
                  />
                )}
              {shown.map((k, i) => {
                const val = form[k] ?? v.base?.[k] ?? "";
                const field = (
                  <label key={k}>
                    {fieldName(k)}
                    {opts[k] ? (
                      <select
                        aria-label={fieldName(k)}
                        autoFocus={i === 0 && v.base?.op !== "outcome"}
                        required
                        value={val}
                        onChange={(e) => change(k, e.target.value)}
                      >
                        <option value="">请选择</option>
                        {Object.entries(opts[k]).map(([a, b]) => (
                          <option value={a} key={a}>
                            {String(b)}
                          </option>
                        ))}
                      </select>
                    ) : (daily && k === "source") ||
                      (v.base?.op === "revise_evidence" && k === "message") ||
                      [
                        "goal",
                        "fact",
                        "proof",
                        "mission",
                        "receipts",
                        "position",
                        "material",
                        "evidence",
                      ].includes(k) ? (
                      <textarea
                        aria-label={fieldName(k)}
                        autoFocus={i === 0}
                        required
                        rows={2}
                        maxLength={daily || k === "message" ? 1000 : undefined}
                        placeholder={
                          daily
                            ? "用自己的话说明这个项目每天能投入多少时间"
                            : v.base?.op === "opinion" && k === "evidence"
                              ? "写明依据。如需对照来源，请把不含查询参数和片段的完整网页地址单独写一行。"
                              : undefined
                        }
                        value={val}
                        onChange={(e) => change(k, e.target.value)}
                      />
                    ) : (
                      <input
                        aria-label={fieldName(k)}
                        autoFocus={i === 0}
                        required={!optional(k)}
                        type={numeric.includes(k) ? "number" : "text"}
                        min={daily ? 1 : undefined}
                        max={daily ? (k === "minutes" ? 1440 : 730) : undefined}
                        value={val}
                        onChange={(e) => change(k, e.target.value)}
                      />
                    )}
                  </label>
                );
                return daily && k === "source" ? (
                  <React.Fragment key={k}>
                    {field}
                    <BudgetSuggestion
                      key={val}
                      session={session}
                      target={v.base!}
                      source={val}
                      apply={(minutes) => {
                        suggestedMinutes.current = true;
                        formSet({ ...form, minutes });
                      }}
                    />
                  </React.Fragment>
                ) : (
                  field
                );
              })}
              {v.comparison && (
                <ComparisonReview
                  comparison={v.comparison}
                  form={form}
                  change={change}
                />
              )}
              {checking &&
                form.used === "true" &&
                form.proof?.trim() === checking.source && (
                  <p role="status">
                    依据与原材料出处相同。可以保存，补充实际采用的位置后再计入。
                  </p>
                )}
              {err && (
                <p role="alert" className="error" ref={errorNote}>
                  {err}
                </p>
              )}
            </div>
            {(v.fields || v.action) && (
              <footer>
                <button type="button" onClick={close}>
                  取消
                </button>
                <button className="primary" disabled={wait}>
                  {wait
                    ? "处理中"
                    : personal
                      ? "预览变更"
                      : v.action || "保存记录"}
                </button>
              </footer>
            )}
          </form>
        )}
      </section>
    </div>
  );
}

type ThreadProps = {
  refresh: (check?: Row) => Promise<Row | undefined>;
  token: string;
  p: Row;
  s: Row;
  m: (i: number) => Row;
  space: string;
  send: (o: Row) => Promise<void>;
  openProject: (p: Row, candidate?: Row) => void;
  openBudget: (p: Row) => void;
  revise: (p: Row, evidence: Row) => void;
  modal: (v: View) => void;
  openMember: (x: Row) => void;
  openTask: (x: Row) => void;
  fold: boolean;
  setFold: (b: boolean) => void;
  say: (s: string) => void;
};
function projectReview(p: Row, reviews: Row[]) {
  if (p.review) return p.review;
  if (p.comparison_review?.role && p.review_id)
    return reviews.find(
      (r) => r.id === p.review_id && r.key === p.key && r.version === p.version,
    );
}
function reviewName(frozen: Row, role: number) {
  return frozen.role === role
    ? comparisonIdentity(frozen)
    : "成员 #" + role + " · 与登记不符";
}
function Thread({
  refresh,
  token,
  p,
  s,
  m,
  space,
  send,
  openProject,
  openBudget,
  revise,
  modal,
  openMember,
  openTask,
  fold,
  setFold,
  say,
}: ThreadProps) {
  const ms: Row[] = s.members;
  const receipt = projectReview(p, s.reviews);
  const id = "nivri:" + s.instance + ":" + space + ":" + p.key;
  const [draft, write] = useState(() => sessionStorage.getItem(id) || "");
  const [kind, setKind] = useState("note");
  const [assigning, setAssigning] = useState(false);
  const lessons: Row[] = s.lessons.filter((h: Row) => h.project_id === p.id);
  const [asking, ask] = useState(false);
  const [reviewing, setReviewing] = useState<{
    row: Row;
    mode: ReviewMode;
    exercise?: Exercise;
  }>();
  const previous = reviewing?.row;
  const [follow, followRun] = useState(false);
  const [role, choose] = useState(p.owner);
  const [panel, show] = useState(0);
  const [busy, save] = useState(false);
  const stream = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const notes = s.notes.filter((x: Row) => x.key === p.key);
  const studies = new Map<number, Row>(
    (s.studies ?? [])
      .filter((x: Row) => x.key === p.key)
      .map((x: Row) => [x.note, x]),
  );
  const previousTables = new Set(
    Array.from(studies.values())
      .map((x) => x.parent_note)
      .filter(Boolean),
  );
  const decisions: Row[] = s.attention.filter(
    (item: Row) => item.project_id === p.id,
  );
  const activeJob =
    decisions[0] ??
    [...s.handoffs]
      .reverse()
      .find(
        (job: Row) =>
          job.project_id === p.id &&
          ["ready", "claimed"].includes(job.status) &&
          s.pending.some((item: Row) => item.id === job.ticket),
      );
  const runs: Row[] = s.runs.filter((x: Row) => x.key === p.key);
  const recent = [...runs].reverse().find((r) => r.status === "succeeded");
  const compared = new Set(
    runs
      .filter((r) => r.compare && r.status === "succeeded")
      .map((r) => r.revisit),
  );
  const queried = new Set(
    runs
      .filter((r) => r.inquiry && r.status === "succeeded")
      .map((r) => r.anchor),
  );
  const generating = s.runs.some((x: Row) => x.status === "running");
  const transcript: Row[] = [...notes, ...runs].sort((a, b) => a.id - b.id);
  const history = s.timeline.filter((x: Row) => x.key === p.key);
  const [mark, focusNote] = useState<number>();
  useEffect(() => {
    const box = stream.current;
    if (follow && box) {
      box.scrollTop = box.scrollHeight;
      if (!generating) followRun(false);
    }
  }, [follow, generating, runs.length]);
  function trace(mark: number, reverse = false) {
    focusNote(mark);
    if (!reverse) {
      setFold(false);
      show(1);
    } else if (innerWidth <= 1040) {
      setFold(true);
    }
    requestAnimationFrame(() => {
      document
        .getElementById((reverse ? "note-" : "ref-") + mark)
        ?.scrollIntoView({
          block: "center",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "auto"
            : "smooth",
        });
    });
  }
  const evidence = notes.filter((x: Row) =>
    ["evidence", "question", "proposal", "decision"].includes(x.note_type),
  );
  function recordClaim(source: Row, old?: Row) {
    const role = old?.role ?? source.role;
    modal({
      title: old ? "复核结论" : "记录项目结论",
      intro:
        "仅在本项目中供 " +
        m(role).name +
        " 使用。保存不会发送给模型。举例和未核实的猜测请留在草稿里。",
      body: (
        <div className="budgetInfo">
          {p.title} · {p.version} · 证据 [{source.id}]<p>{source.message}</p>
          {old && (
            <p>
              将替换 M{old.id} · {old.key}。请按新材料重写结论。
            </p>
          )}
        </div>
      ),
      base: {
        op: "remember",
        layer: "knowledge",
        role,
        scope: old?.scope ?? "项目 " + p.key,
        project: p.key,
        project_version: p.version,
        evidence_ids: [source.id],
        shared: false,
        intent: "confirmed",
        ...(old ? { replaces: old.id, key: old.key } : {}),
      },
      fields: [
        ...(old ? ["why"] : ["key"]),
        "fact",
        "source",
        "version",
        "limitation",
        "confidence",
        "recheck",
        "days",
      ],
      action: old ? "确认替换" : "确认记录",
    });
  }
  const inspecting = useRef(0);
  useEffect(
    () => () => {
      inspecting.current += 1;
    },
    [space, p.id],
  );
  async function inspectClaim(link: Row) {
    const request = ++inspecting.current;
    try {
      const claim = await ownerRequest(
        { space, token },
        {
          op: "owner_claim",
          key: p.key,
          expected: p.id,
          role: link.role,
          entry: link.id,
        },
      );
      if (
        request !== inspecting.current ||
        !document.getElementById("ref-" + claim.evidence_ids[0])
      )
        return;
      const candidates = evidence.filter(
        (n: Row) =>
          n.note_type === "evidence" &&
          !n.withdrawn &&
          !n.superseded_by &&
          !n.release_ended &&
          n.version === p.version,
      );
      modal({
        title: "结论 M" + claim.id,
        body: (
          <section className="budgetInfo">
            <strong>
              {claim.key} · {status(claim.state)}
            </strong>
            <p>
              {p.title} · {claim.project_version} · {m(claim.role).name}
            </p>
            <p>{claim.fact}</p>
            <p>
              来源 · {claim.source} · {claim.version}
            </p>
            <p>
              依据 ·{" "}
              {claim.evidence_ids.map((i: number) => "[" + i + "]").join(" ")}
              {claim.invalid_sources?.length
                ? "（已失效 " +
                  claim.invalid_sources
                    .map((i: number) => "[" + i + "]")
                    .join(" ") +
                  "）"
                : ""}
            </p>
            {claim.conflict_with && claim.state !== "archived" && (
              <p>
                这条结论曾与 M{claim.conflict_with}{" "}
                冲突。即使另一条已失效，也需重新核实。旧派工不会恢复。
              </p>
            )}
            <p>结论边界 · {claim.limitation}</p>
            <p>
              复查 · {claim.until.slice(0, 10)} · {claim.recheck}
            </p>
            {claim.state === "archived" ? (
              <p>停用原因 · {claim.inactive}</p>
            ) : claim.evidence_ids.length !== 1 ? (
              <p>多份证据请使用本地命令逐一核对后替换。</p>
            ) : (
              <>
                <strong>选择证据重新核实</strong>
                {candidates.length ? (
                  candidates.map((n: Row) => (
                    <div className="claimSource" key={n.id}>
                      <p>
                        [{n.id}] {n.message}
                      </p>
                      <button
                        type="button"
                        onClick={() => recordClaim(n, claim)}
                      >
                        根据 [{n.id}] 复核
                      </button>
                    </div>
                  ))
                ) : (
                  <p>请先补录有效证据。</p>
                )}
              </>
            )}
          </section>
        ),
      });
    } catch (e) {
      say((e as Error).message);
    }
  }
  const tasks = s.pending.filter((x: Row) => x.subject === p.key);
  function edit(val: string) {
    write(val);
    sessionStorage.setItem(id, val);
  }
  useEffect(() => {
    const box = stream.current;
    if (box) {
      box.scrollTop = Number(sessionStorage.getItem(id + ":y") ?? 0);
    }
  }, [id]);
  useEffect(() => {
    const el = input.current;
    if (el) {
      el.style.height = "30px";
      el.style.height = Math.min(172, el.scrollHeight) + "px";
    }
  }, [draft]);
  async function record() {
    if (busy || !draft.trim()) return;
    save(true);
    try {
      await send({
        op: "note",
        key: p.key,
        role,
        expected: p.id,
        message: draft.trim(),
        kind,
      });
      edit("");
      requestAnimationFrame(() => {
        if (stream.current)
          stream.current.scrollTop = stream.current.scrollHeight;
      });
    } catch (e) {
      say((e as Error).message);
    } finally {
      save(false);
    }
  }
  const label = {
    note: "笔记",
    request: "待办",
    evidence: "证据",
    question: "质疑",
    proposal: "建议",
    decision: "决定",
  } as Row;
  const copy = async (t: string) => {
    try {
      await navigator.clipboard.writeText(t);
      say("已复制");
    } catch {
      say("请手动选择文本复制");
    }
  };
  const mode = space === "demo";
  const unique = [
    ...new Set<number>([
      p.owner,
      ...notes.map((n: Row) => n.role),
      ...tasks.map((n: Row) => n.role),
    ]),
  ];
  return (
    <div className="desk">
      <div className="room">
        <div
          className="thread"
          ref={stream}
          onScroll={(e) =>
            sessionStorage.setItem(id + ":y", String(e.currentTarget.scrollTop))
          }
        >
          <div className="paper">
            <header className="projectHead">
              <div className="projectMeta">
                <span>
                  {mode ? "演示记录" : "项目记录"} · {p.version}
                </span>
                <button title="查看项目阶段" onClick={() => openProject(p)}>
                  <span className="stageDot" />
                  {s.stages[p.stage]} <ChevronDown size={13} />
                </button>
              </div>
              <h1>{p.title}</h1>
              <Findings rows={p.findings} send={send} />
              {space === "personal" && (
                <Research key={p.id} p={p} token={token} send={send} />
              )}
              {activeJob && (
                <button
                  className="resumeTask"
                  onClick={() =>
                    document
                      .getElementById("note-" + activeJob.note)
                      ?.scrollIntoView({ block: "start" })
                  }
                >
                  <ArrowDown size={14} />
                  <span>
                    {activeJob.label ?? "查看派工进度"} ·{" "}
                    {notes.find((n: Row) => n.id === activeJob.note)?.message}
                  </span>
                  {decisions.length > 1 && (
                    <small>另有 {decisions.length - 1} 项</small>
                  )}
                </button>
              )}
            </header>

            {space === "personal" && !s.release_view && (
              <React.Suspense fallback={null}>
                <Mission
                  key={p.id}
                  refreshOwner={refresh}
                  space={space}
                  token={token}
                  project={p}
                  members={ms}
                  models={targetsOf(s)}
                />
              </React.Suspense>
            )}
            {s.work_enabled &&
              (!s.release_view || p.key.startsWith("upstream.")) && (
                <ProjectWork
                  key={p.id}
                  space={space}
                  token={token}
                  s={s}
                  p={p}
                  review={openProject}
                />
              )}
            {!transcript.length && (
              <div className="startnote">
                <FolderOpen size={27} />
                <p>{p.goal}</p>
                <button onClick={() => openProject(p)}>
                  查看下一步 <ArrowRight size={15} />
                </button>
              </div>
            )}
            {transcript.map((n: Row, i: number) =>
              n.request_hash ? (
                <ModelReply
                  key={n.id}
                  row={n}
                  peer={counterpart(n, runs)}
                  siblings={
                    n.inquiry === "judgment"
                      ? runs.filter(
                          (r) =>
                            r.inquiry === "judgment" &&
                            r.id !== n.id &&
                            r.revisit === n.revisit,
                        )
                      : []
                  }
                  pre={
                    n.inquiry === "diagnose"
                      ? runs.find((r) => r.receipt === n.pre_receipt)
                      : undefined
                  }
                  probes={
                    n.protocol
                      ? runs.filter(
                          (r) => r.inquiry === "diagnose" && r.revisit === n.id,
                        )
                      : []
                  }
                  refs={evidence}
                  trace={trace}
                  prior={runs.find((r) => r.id === n.revisit)}
                  anchor={runs.find((r) => r.id === n.anchor)}
                  queried={queried.has(n.id)}
                  compared={compared.has(n.id)}
                  revisit={
                    n.version === p.version &&
                    !n.temporary &&
                    !n.critique &&
                    m(n.role)?.id === n.member_id &&
                    !generating
                      ? (mode) => {
                          const row =
                            (mode === "diagnose" || mode === "judgment") &&
                            n.inquiry === mode
                              ? runs.find((r) => r.id === n.revisit)
                              : n;
                          if (row)
                            setReviewing({ row, mode, exercise: n.exercise });
                        }
                      : undefined
                  }
                  changed={
                    p.id !== n.project_id || m(n.role)?.id !== n.member_id
                  }
                  copy={copy}
                  cancel={async () => {
                    try {
                      await send({ op: "model_cancel", run: n.id });
                    } catch (e) {
                      say((e as Error).message);
                    }
                  }}
                  reuse={() => {
                    if (draft.trim()) {
                      say("请先保存或清空当前草稿");
                      return;
                    }
                    const propose =
                      !n.echoed_question &&
                      n.status === "succeeded" &&
                      !n.outdated &&
                      !n.revisit &&
                      n.text.length <= 1000;
                    edit(propose ? n.text : n.message);
                    setKind(propose ? "proposal" : "note");
                    choose(n.role);
                    input.current?.focus();
                  }}
                />
              ) : n.note_type === "note" ? (
                <div className="bubble" key={n.id}>
                  {n.message}
                </div>
              ) : (
                <section
                  id={"note-" + n.id}
                  key={n.id}
                  className={
                    "entry " + n.note_type + (n.id === mark ? " chosen" : "")
                  }
                >
                  <header>
                    {n.owner_source ? (
                      <>
                        <strong>本人提供</strong>
                        <span>{n.owner_source}</span>
                      </>
                    ) : (
                      <>
                        <button onClick={() => openMember(m(n.role))}>
                          <Avatar m={m(n.role)} size={26} />
                          {m(n.role).name}
                        </button>
                        <span>{m(n.role).lens_name}</span>
                      </>
                    )}
                    {n.note_type === "request" ? (
                      <small>{label[n.note_type]}</small>
                    ) : (
                      <button
                        className="ticket"
                        title="追溯这条记录"
                        aria-expanded={mark === n.id && !fold && panel === 1}
                        onClick={() => trace(n.id)}
                      >
                        {label[n.note_type]}{" "}
                        <b>
                          {String(evidence.indexOf(n) + 1).padStart(2, "0")}
                        </b>
                        <ArrowUpRight size={13} />
                      </button>
                    )}
                    <button
                      className="copy"
                      title="复制内容"
                      onClick={() => copy(n.message)}
                    >
                      <ClipboardCopy size={14} />
                    </button>
                  </header>
                  <div className="entrybody">
                    {n.release_ended && (
                      <div className="revisionMeta">
                        上一轮的证据 · 项目版本已变更，仅供追溯
                      </div>
                    )}
                    {n.superseded_by && (
                      <button
                        className="superseded"
                        onClick={() => trace(n.latest)}
                      >
                        历史证据 · 查看最新材料 [{n.latest}]{" "}
                        <ArrowUpRight size={13} />
                      </button>
                    )}
                    {n.withdrawn && (
                      <div className="revisionMeta">
                        已撤回 · {n.withdrawal_reason}
                      </div>
                    )}
                    {studies.has(n.id) ? (
                      <Study
                        key={studies.get(n.id)!.id}
                        study={studies.get(n.id)!}
                        localParent={notes.some(
                          (row: Row) =>
                            row.id === studies.get(n.id)!.parent_note,
                        )}
                        note={n}
                        project={p}
                        space={space}
                        token={token}
                        send={send}
                        prepare={(role, text) => {
                          if (sessionStorage.getItem(id))
                            throw Error("请先保存或清空当前草稿");
                          setKind("request");
                          choose(role);
                          edit(text);
                          input.current?.focus();
                        }}
                      />
                    ) : previousTables.has(n.id) ? (
                      <EvidenceTable note={n} />
                    ) : (
                      <p
                        className={
                          n.superseded_by || n.withdrawn || n.release_ended
                            ? "oldMaterial"
                            : undefined
                        }
                      >
                        {n.message}
                      </p>
                    )}
                    {n.note_type === "request" && (
                      <Handoff
                        space={space}
                        token={token}
                        project={p}
                        note={n}
                        people={ms}
                        lessons={lessons}
                        jobs={s.handoffs.filter((j: Row) => j.note === n.id)}
                        pending={tasks.some(
                          (t: Row) =>
                            t.role === n.role && t.revision === String(n.id),
                        )}
                        send={send}
                        refresh={refresh}
                        reuse={(text) => {
                          if (sessionStorage.getItem(id))
                            throw Error("请先保存或清空当前草稿");
                          setKind("note");
                          choose(n.role);
                          edit(text);
                          input.current?.focus();
                        }}
                      />
                    )}
                    {n.replaces && (
                      <div className="revisionMeta">
                        <button onClick={() => trace(n.replaces)}>
                          替代 [{n.replaces}]
                        </button>
                        <span>来源 · {n.source}</span>
                        <span>原因 · {n.why}</span>
                      </div>
                    )}
                    {mode &&
                      !n.superseded_by &&
                      !n.withdrawn &&
                      !n.release_ended &&
                      p.key === "field" &&
                      i === 1 &&
                      n.message.startsWith("固定同一设备") && (
                        <div className="compare">
                          <div className="chartlabel">
                            <span>正确识别率</span>
                            <small>合成试验 · 各 100 次</small>
                            <strong>下降 23 个百分点</strong>
                          </div>
                          <div>
                            <span>训练房间</span>
                            <div>
                              <i style={{ width: "94%" }} />
                            </div>
                            <b>94%</b>
                          </div>
                          <div>
                            <span>新房间</span>
                            <div>
                              <i style={{ width: "71%" }} />
                            </div>
                            <b>71%</b>
                          </div>
                        </div>
                      )}
                  </div>
                </section>
              ),
            )}
            {receipt && (
              <div className="entry">
                <h3>独立复核 · {status(receipt.result)}</h3>
                {p.comparison_review?.role && (
                  <p>
                    {reviewName(p.comparison_review, receipt.role)}
                    <br />
                    {comparisonGrade(receipt)} · 复核 #{receipt.id}
                  </p>
                )}
                <p>{receipt.proof}</p>
              </div>
            )}
            {p.stage === 5 && !p.review && (
              <button className="reviewLine" onClick={() => openProject(p)}>
                <FileCheck size={16} />
                项目阶段 · 等待独立复核 <ChevronRight size={14} />
              </button>
            )}
          </div>
        </div>
        <div className="writeZone">
          <div className="composer">
            <textarea
              aria-label="项目记录"
              ref={input}
              value={draft}
              maxLength={1000}
              onPaste={(event) => {
                if (kind !== "evidence") return;
                const box = event.currentTarget;
                const size =
                  box.value.length -
                  (box.selectionEnd - box.selectionStart) +
                  event.clipboardData.getData("text").replace(/\r\n/g, "\n")
                    .length;
                if (size > 1000) {
                  event.preventDefault();
                  say("表格或文字超过 1000 字，已保留原稿。请缩小范围再粘贴。");
                }
              }}
              placeholder={
                kind === "request"
                  ? "添加到成员的本地待办…"
                  : kind === "note" && targetsOf(s).length > 0
                    ? "写下问题或笔记…"
                    : kind === "evidence"
                      ? "记录来源和观察，或粘贴带表头的数值表（首次 22 行起）…"
                      : "记录想法、证据或下一步…"
              }
              onChange={(e) => edit(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  (e.ctrlKey || e.metaKey) &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  record();
                }
              }}
            />
            <div className="controls">
              <label>
                <Plus size={18} />
                {label[kind]}
                <ChevronDown size={12} />
                <select
                  aria-label="类型"
                  value={kind}
                  onChange={(e) => setKind(e.target.value)}
                >
                  {Object.keys(label).map((k) => (
                    <option key={k} value={k}>
                      {label[k]}
                    </option>
                  ))}
                </select>
              </label>
              {kind !== "note" && (
                <label>
                  <Avatar m={m(role)} size={18} />
                  {m(role).name}
                  <ChevronDown size={12} />
                  <select
                    aria-label="关联成员"
                    value={role}
                    onChange={(e) => choose(Number(e.target.value))}
                  >
                    {ms.map((x) => (
                      <option key={x.id} value={x.number}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {fold && recent ? (
                <button
                  className="jumpLatest"
                  aria-label="定位最近答复"
                  title="定位最近答复"
                  onClick={() =>
                    document
                      .getElementById("reply-" + recent.id)
                      ?.scrollIntoView({ block: "center" })
                  }
                >
                  <ArrowDown size={15} />
                  <span>最近答复</span>
                </button>
              ) : (
                <span className="hint">Ctrl + Enter</span>
              )}
              {(kind === "note" || kind === "request") && (
                <button
                  className="giveTask"
                  aria-label="安排任务"
                  disabled={busy}
                  onClick={() => setAssigning(true)}
                  title="选择成员并预览本次任务"
                >
                  <UsersRound size={15} />
                  <span>安排任务</span>
                </button>
              )}
              {kind === "note" && (
                <button
                  className="askLocal"
                  disabled={busy || generating}
                  title={
                    s.external_models?.length || s.app_models?.length
                      ? "预览后交给所选模型"
                      : "预览后交给本机模型"
                  }
                  onClick={() => {
                    if (!draft.trim() && targetsOf(s).length > 0) {
                      say("先写下想问的问题");
                      input.current?.focus();
                      return;
                    }
                    ask(true);
                  }}
                >
                  <img src="/compact.svg" alt="" />
                  {generating ? "生成中" : "问成员"}
                </button>
              )}
              <button
                className="record"
                onClick={record}
                disabled={busy || !draft.trim()}
                aria-label="保存到项目"
                title="保存到项目"
              >
                <ArrowUp size={17} />
              </button>
            </div>
          </div>
          <div className="localnote">
            <HardDrive size={12} />
            {kind === "note" && targetsOf(s).length > 0
              ? "笔记仅存本地 · 提问前可预览"
              : "仅存本地，不发送给模型"}{" "}
            {draft.length > 0 && " · 已暂存草稿"}
          </div>
        </div>
      </div>
      {assigning && (
        <Prepare
          space={space}
          token={token}
          project={p}
          people={ms}
          lessons={lessons}
          note={{ role, message: draft }}
          send={send}
          close={() => setAssigning(false)}
          compose={{
            edit,
            created: () => {
              edit("");
              setKind("note");
              followRun(true);
            },
          }}
        />
      )}
      {(asking || previous) && (
        <ModelPreview
          space={space}
          token={token}
          project={p}
          draft={previous?.message ?? draft}
          previous={previous}
          mode={reviewing?.mode}
          savedExercise={reviewing?.exercise}
          anchor={runs.find((r) => r.id === previous?.anchor)}
          users={ms}
          practices={s.practice}
          model={s.local_model}
          models={targetsOf(s)}
          answers={runs}
          sources={evidence
            .map((e: Row, i: number) => ({ ...e, index: i + 1 }))
            .filter(
              (n: Row) =>
                n.note_type === "evidence" &&
                n.version === p.version &&
                !n.superseded_by &&
                !n.withdrawn &&
                !n.release_ended &&
                (!previous ||
                  reviewing?.mode !== "repeat" ||
                  previous.current_evidence.includes(n.id)),
            )}
          close={() => {
            ask(false);
            setReviewing(undefined);
          }}
          run={async (cmd) => {
            await send(cmd);
            if (!previous) edit("");
            followRun(true);
          }}
        />
      )}
      {!fold && (
        <>
          <button
            aria-label="关闭检查栏"
            className="insveil"
            onClick={() => setFold(true)}
          />
          <div className="inspector">
            <div className="switch">
              {["概览", "线索", "历史"].map((x, i) => (
                <button
                  key={i}
                  className={i === panel ? "on" : ""}
                  onClick={() => show(i)}
                >
                  {x}
                  {i === 1 && evidence.length > 0 && <em>{evidence.length}</em>}
                </button>
              ))}
              <button onClick={() => setFold(true)} title="收起">
                <X size={15} />
              </button>
            </div>
            {panel === 0 ? (
              <>
                <div className="info">
                  <label>项目目标</label>
                  <p>{p.goal}</p>
                  <div className="infoRow">
                    负责人
                    <button onClick={() => openMember(m(p.owner))}>
                      <Avatar size={22} m={m(p.owner)} />
                      {m(p.owner).name}
                    </button>
                  </div>
                  <div className="infoRow">
                    版本<b>{p.version}</b>
                  </div>
                  {recent && (
                    <div className="infoRow">
                      最近答复
                      <button
                        aria-label="定位最近答复"
                        onClick={() => {
                          if (innerWidth <= 1040) setFold(true);
                          document
                            .getElementById("reply-" + recent.id)
                            ?.scrollIntoView({ block: "center" });
                        }}
                      >
                        {recent.outdated ? "依据已更新" : "查看原文"}{" "}
                        <ChevronRight size={14} />
                      </button>
                    </div>
                  )}
                  <div className="infoRow">
                    每日可用时间
                    <button
                      aria-label="设置每日可用时间"
                      onClick={() => openBudget(p)}
                    >
                      查看与设置 <ChevronRight size={14} />
                    </button>
                  </div>
                  <QuickCheck key={p.id} space={space} token={token} />
                </div>
                <div className="info">
                  <label>
                    进度 <span>{p.stage + 1} / 8</span>
                  </label>
                  <button className="stages" onClick={() => openProject(p)}>
                    {s.stages.map((z: string, i: number) => (
                      <span
                        key={i}
                        className={
                          i < p.stage ? "complete" : i === p.stage ? "now" : ""
                        }
                      >
                        <i>
                          {i < p.stage ? (
                            <Check size={11} />
                          ) : i === p.stage ? (
                            <CircleDot size={15} />
                          ) : null}
                        </i>
                        {z}
                      </span>
                    ))}
                  </button>
                  <button className="phase" onClick={() => openProject(p)}>
                    {p.stage === 5 ? "查看验收依据" : "管理项目进度"}
                    <ArrowRight size={14} />
                  </button>
                </div>
                {!!tasks.length && (
                  <div className="info">
                    <label>关联待办</label>
                    {tasks.map((t: Row) => (
                      <button
                        className="taskRow"
                        key={t.id}
                        onClick={() => openTask(t)}
                      >
                        <CircleDashed size={14} />
                        {t.message}
                      </button>
                    ))}
                  </div>
                )}
                <div className="info">
                  <label>参与成员</label>
                  <div className="faces">
                    {unique.map((r) => (
                      <button
                        key={r}
                        onClick={() => openMember(m(r))}
                        title={m(r).name}
                      >
                        <Avatar m={m(r)} />
                      </button>
                    ))}
                  </div>
                </div>
              </>
            ) : panel === 1 ? (
              <>
                {evidence.map((x: Row, i: number) => (
                  <div
                    className={
                      "info evi " +
                      x.note_type +
                      (mark === x.id ? " chosen" : "")
                    }
                    id={"ref-" + x.id}
                    key={x.id}
                  >
                    <label>
                      {label[x.note_type]} {String(i + 1).padStart(2, "0")} ·{" "}
                      {x.owner_source
                        ? "本人提供 · " + x.owner_source
                        : m(x.role).name}{" "}
                      · {x.version}
                    </label>
                    {x.note_type === "evidence" && (
                      <span className="sourceKey">
                        记录 [{x.id}]{" "}
                        {x.withdrawn
                          ? "· 已撤回"
                          : x.superseded_by
                            ? "· 已被替代"
                            : x.release_ended
                              ? "· 旧版证据"
                              : ""}
                      </span>
                    )}
                    <p>{x.message}</p>
                    {x.withdrawn && (
                      <div className="revisionMeta">
                        撤回原因 · {x.withdrawal_reason}
                      </div>
                    )}
                    {x.claims?.map((c: Row) => (
                      <button
                        key={c.id}
                        className="claimLink"
                        onClick={() => inspectClaim(c)}
                      >
                        结论 M{c.id} · {m(c.role).name} · {status(c.state)}
                      </button>
                    ))}
                    {x.replaces && (
                      <div className="revisionMeta">
                        来源 · {x.source}
                        <br />
                        原因 · {x.why}
                        <button onClick={() => trace(x.replaces)}>
                          查看原证据 [{x.replaces}]
                        </button>
                      </div>
                    )}
                    {x.superseded_by && (
                      <button
                        className="superseded"
                        onClick={() => trace(x.superseded_by)}
                      >
                        查看下一版 [{x.superseded_by}]
                      </button>
                    )}
                    <button onClick={() => trace(x.id, true)}>
                      回到原文 <ArrowUpRight size={13} />
                    </button>
                    {x.note_type === "evidence" &&
                      !x.superseded_by &&
                      !x.withdrawn &&
                      !x.release_ended &&
                      x.version === p.version && (
                        <>
                          <button
                            className="reviseButton"
                            onClick={() => revise(p, x)}
                          >
                            <Pencil size={13} /> 更正证据
                          </button>
                          <div className="claimActions">
                            <button onClick={() => recordClaim(x)}>
                              记录结论
                            </button>
                            <button
                              onClick={() =>
                                modal({
                                  title: "撤回证据",
                                  intro:
                                    "先预览会受到影响的结论，再决定是否撤回。",
                                  body: (
                                    <div className="budgetInfo">
                                      证据 [{x.id}] · {p.title}
                                      <p>{x.message}</p>
                                    </div>
                                  ),
                                  fields: ["why"],
                                  base: {
                                    op: "withdraw_evidence",
                                    key: p.key,
                                    expected: p.id,
                                    note: x.id,
                                  },
                                })
                              }
                            >
                              撤回证据
                            </button>
                          </div>
                        </>
                      )}
                  </div>
                ))}
                <div className="info">
                  <label>验收依据</label>
                  <p>{p.selfcheck || p.proof || "待记录"}</p>
                  <p>{p.artifact}</p>
                  <button
                    className="phase"
                    onClick={() => {
                      setKind("evidence");
                      input.current?.focus();
                      if (innerWidth <= 1040) setFold(true);
                    }}
                  >
                    添加证据
                    <Plus size={14} />
                  </button>
                </div>
              </>
            ) : (
              history.reverse().map((x: Row) => (
                <div className="info" key={x.id}>
                  <label>
                    {x.at.slice(0, 10)} · {x.version}
                  </label>
                  <h3>{s.stages[x.stage]}</h3>
                  <p>{x.proof || x.goal}</p>
                  {x.reason && <p>{x.reason}</p>}
                </div>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
function sourceContext(item: Row, signals: Row[]) {
  const related = signals.filter(
    (other) => other.key === item.key && other.source === item.source,
  );
  const latest = related.reduce(
    (id, other) => Math.max(id, other.notes?.at(-1)?.id ?? other.id),
    item.id,
  );
  const others = related.filter((other) => other.id !== item.id);
  return { latest, others };
}

function ExplorationEvidence({
  item,
  outcomes,
}: {
  item: Row;
  outcomes?: Row[];
}) {
  const previous = outcomes?.filter((r) => r.entry === item.id).at(-1);
  return (
    <>
      <p>
        {item.source} · {item.version}
      </p>
      {previous && (
        <p>
          上次核对 · {previous.used ? "已采用" : "未采用"} · {previous.minutes}{" "}
          分钟 · {previous.proof}
        </p>
      )}
      {[item, ...(item.notes ?? [])].map((row: Row) => (
        <section key={row.id}>
          <strong>
            成员 {row.role} · {row.check}
          </strong>
          <p>{row.observation}</p>
          <p>影响 · {row.impact}</p>
        </section>
      ))}
    </>
  );
}

function App() {
  const [space, workspace] = useState(() =>
    (new URLSearchParams(location.search).get("space") ??
      localStorage.getItem("nivri-space")) === "personal"
      ? "personal"
      : "demo",
  );
  const [data, update] = useState<Row>();
  const [page, nav] = useState(0);
  const [archived, showArchive] = useState(false);
  const [v, setView] = useState<View>();
  const viewId = useRef(0);
  const modal = (next?: View) => {
    viewId.current++;
    setView(next);
  };
  const [toast, say] = useState("");
  const [err, fail] = useState("");
  const [mobile, toggle] = useState(false);
  const seq = useRef(0);
  const [q, search] = useState("");
  const close = () => modal(undefined);
  const go = (i: number) => {
    if (innerWidth <= 880) toggle(false);
    if (i === 10) showArchive(false);
    nav(i);
    document.querySelector("article")?.scrollTo(0, 0);
    toggle(false);
    search("");
    close();
    window.scrollTo(0, 0);
  };
  const load = async (obj?: Row) => {
    const id = ++seq.current;
    const resp = await fetch(
      "/api/" + space,
      obj
        ? {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "x-nivri": data?.token,
            },
            body: JSON.stringify(obj),
          }
        : {},
    );
    if (resp.status === 403) throw Error("连接已更新，请刷新页面");
    const json = await resp.json();
    if (!resp.ok) throw Error(json.error || "请检查输入");
    if (id === seq.current) {
      update(json);
      fail("");
    }
    return json.result;
  };
  const refresh = () =>
    load().catch((e) => {
      say(e.message);
      fail(e.message);
    });
  useEffect(() => {
    refresh();
  }, [space]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        close();
        toggle(false);
        search("");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    const t = window.setTimeout(() => say(""), 3200);
    return () => clearTimeout(t);
  }, [toast]);
  const [fold, setFold] = useState(
    () => innerWidth <= 1040 || localStorage.getItem("folded") !== "0",
  );
  useEffect(() => {
    const medium = matchMedia("(max-width:1040px)");
    const sync = () =>
      setFold(medium.matches || localStorage.getItem("folded") !== "0");
    medium.addEventListener("change", sync);
    return () => medium.removeEventListener("change", sync);
  }, []);
  function toggleDetails(closed: boolean) {
    setFold(closed);
    if (innerWidth > 1040) localStorage.setItem("folded", closed ? "1" : "0");
  }
  const [mini, miniSet] = useState(false);
  const [dark, theme] = useState(localStorage.getItem("theme") === "ink");
  const [tabs, tabSet] = useState<string[] | null>(null);
  const [key, active] = useState("");
  const last = useRef<string[]>([]);
  const query = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function keydown(e: KeyboardEvent) {
      if (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        miniSet(false);
        if (innerWidth < 881) toggle(true);
        requestAnimationFrame(() => query.current?.focus());
      }
    }
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, []);
  useEffect(() => {
    if (
      data?.space !== space ||
      !data.state.runs.some((v: Row) => v.status === "running")
    )
      return;
    let stop = false;
    let timer = window.setTimeout(poll, 800);
    async function poll() {
      try {
        await load();
      } catch {
        if (!stop) {
          say("正在重新读取本机执行状态");
          timer = window.setTimeout(poll, 2000);
        }
      }
    }
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [space, data]);
  if (!data || data.space !== space)
    return (
      <div className="splash">
        {err || "Nivri · 正在打开本地工作区"}
        {err && <button onClick={refresh}>重试</button>}
      </div>
    );
  const s = data.state,
    ms: Row[] = s.members,
    ps: Row[] = s.projects,
    decisions = new Map<number, Row>(
      s.attention.map((item: Row, rank: number) => [
        item.ticket,
        { ...item, rank },
      ]),
    ),
    tasks: Row[] = [...s.pending].sort(
      (a, b) =>
        Number(b.urgent) - Number(a.urgent) ||
        (decisions.get(a.id)?.rank ?? decisions.size) -
          (decisions.get(b.id)?.rank ?? decisions.size),
    );
  const m = (n: number) => ms.find((x) => x.number === n)!;
  const openBudget = async (p: Row) => {
    const target = { key: p.key, expected: p.id };
    const requestId = ++viewId.current;
    try {
      const snapshot = await ownerRequest(
        { space, token: data.token },
        { op: "budget_view", ...target },
      );
      if (requestId !== viewId.current) return;
      const current = snapshot.current;
      const base = { ...target, previous: current?.id || 0 };
      const intro =
        p.title +
        " · 仅限负责人 " +
        m(p.owner).name +
        " 在本项目中参考。不会更改日程。提问时可手动选择这条记忆。";
      const stop = () =>
        modal({
          title: "停用每日可用时间",
          base: { ...base, op: "budget_stop" },
          fields: ["why"],
          intro,
        });
      modal({
        title: "每日可用时间",
        intro,
        base: {
          op: "budget",
          ...base,
          days: 7,
          minutes: current?.state === "active" ? current.minutes : undefined,
        },
        fields: ["source", "minutes", "days"],
        body: <BudgetHistory snapshot={snapshot} project={p} stop={stop} />,
      });
    } catch (e) {
      say((e as Error).message);
    }
  };
  const send = async (o: Row) => {
    const result = await load(o);
    close();
    if (o.op === "forge_launch" || o.op === "forge_promote") {
      openTab(o.key);
      say(
        result?.round
          ? "补丁已提交独立复核"
          : result?.status === "quiet"
            ? "未发现可处理告警，项目阶段未变"
            : "未取得可交付差异，已保留检查记录",
      );
      return;
    }
    if (o.op === "project") openTab(o.key);
    if (o.op === "owner_confirm" && result?.project && o.change?.use_model)
      openTab(result.project);
    if (result?.study_notice) say(result.study_notice);
    else if (o.op === "exam" && o.holdout) say("已封存。开题前不会显示题目。");
    else if (o.op === "exam" || o.op === "exam_open")
      modal({
        title: "独立考题",
        intro: "仅将题目转给被测者。可在能力考试页补交答案。",
        body: <FieldBook data={result} />,
      });
    else if (o.op === "grade")
      modal({
        title: "本次评分",
        body: (
          <FieldBook
            data={Object.fromEntries(
              s.labels.map((x: string, i: number) => [x, result.values[i]]),
            )}
          />
        ),
        intro: result.worse.length
          ? "需复查 · " + result.worse.join("、")
          : "未检测到可比退化，单次成绩仅供参考",
      });
    else if (
      o.op.startsWith("lesson_") ||
      o.op.startsWith("handoff_") ||
      (o.op === "owner_confirm" && o.change?.op?.startsWith("handoff"))
    )
      say("");
    else
      say(
        o.op === "model_run"
          ? result?.duplicate
            ? "这次请求已提交"
            : o.external_ack
              ? "已提交给外部服务"
              : "已提交给本机模型"
          : o.op === "model_cancel"
            ? "已停止接收"
            : result?.stored === "explore_note"
              ? "已补充到原探索，仍按一份材料核对"
              : result?.duplicate
                ? "重复事件，未新增"
                : "已保存至" + (space === "demo" ? "演示" : "个人") + "工作区",
      );
  };
  const form = (
    title: string,
    op: string,
    fields: string[],
    base: Row = {},
    intro?: string,
  ) => modal({ title, fields, base: { op, ...base }, intro });
  const newMember = () => modal({ title: "添加智能体", profile: {} });
  const fromModel = (chosen: string) =>
    modal({ title: "添加智能体", profile: { chosen } });
  const retireMemory = (row: Row) =>
    form("保留历史并停用", "retire", ["why"], {
      role: row.role,
      key: row.key,
      replaces: row.id,
      ...(row.layer === "user" ? { intent: "confirmed" } : {}),
    });
  const ownerMemories = () =>
    modal({
      title: "管理个人记忆",
      fields: ["role"],
      action: "查看记录",
      intro:
        "按成员查看个人记忆，包括未共享的内容。每日可用时间在对应项目的概览中管理。",
      onSubmit: async ({ role }, isOpen) => {
        const rows: Row[] = await ownerRequest(
          { space, token: data.token },
          { op: "owner_list", role },
        );
        if (!isOpen()) return;
        modal({
          title: m(role).name + " · 个人记忆",
          body: rows.length ? (
            rows.reverse().map((row) => (
              <section className="budgetInfo" key={row.id}>
                <strong>
                  #{row.id} · {row.key} · {status(row.state)}
                </strong>
                <p>
                  {row.scope} · {row.shared ? "共享给团队" : "仅本成员"}
                </p>
                <p>{row.fact}</p>
                <p>来源 · {row.source}</p>
                {row.state === "archived" ? (
                  <p>停用原因 · {row.inactive}</p>
                ) : (
                  <div className="actions">
                    <button
                      type="button"
                      onClick={() =>
                        form(
                          "更正个人记忆",
                          "remember",
                          [
                            "fact",
                            "source",
                            "confidence",
                            "recheck",
                            "days",
                            "shared",
                            "why",
                          ],
                          {
                            role,
                            key: row.key,
                            replaces: row.id,
                            layer: "user",
                            intent: "confirmed",
                            scope: row.scope,
                            confidence: row.confidence,
                            fact: row.fact,
                            recheck: row.recheck,
                            shared: row.shared,
                            days: 30,
                          },
                          row.key + " · " + row.scope,
                        )
                      }
                    >
                      更正
                    </button>
                    <button type="button" onClick={() => retireMemory(row)}>
                      停用
                    </button>
                  </div>
                )}
              </section>
            ))
          ) : (
            <p>此成员暂无个人记忆。</p>
          ),
        });
      },
    });
  const newProject = () =>
    ms.length
      ? form(
          "新建项目",
          "project",
          ["title", "key", "role", "version", "goal", "mode"],
          { version: "v1", mode: "collab" },
          "记录名称作为唯一项目编号。先从你要验证的结果开始。",
        )
      : newMember();
  const newTask = () =>
    form("新建待办", "signal", ["role", "key", "revision", "message"], {
      revision: "v1",
    });
  const openMember = (x: Row) =>
    modal({
      title: memberTitle(x),
      intro: x.mission,
      body: (
        <>
          <Identity
            session={{ space, token: data.token }}
            person={x}
            state={s}
            edit={() => modal({ title: "选择执行方式", profile: x })}
          />
          {x.binding.mode === "model" && x.binding.project && (
            <button
              className="small"
              onClick={() => {
                close();
                openTab(x.binding.project);
              }}
            >
              进入对话或项目
            </button>
          )}
          <FieldBook
            data={{
              question: x.question,
              test: x.test,
              hint: status(x.explore) + " · " + x.hint,
              需复盘:
                x.due.map((t: Row) => status(t.period)).join("、") || "暂无",
              可疑旧记录: x.gaps.unverified,
              复核未通过: x.gaps.rework,
              最近缺口: x.gaps.latest_gap || "未记录",
            }}
          />
          <div className="actions">
            <button
              onClick={() =>
                form(
                  "修订身份",
                  "member",
                  [
                    "name",
                    "lens",
                    "mission",
                    "question",
                    "test",
                    "why",
                    "authority",
                  ],
                  {
                    role: x.number,
                    expected: x.id,
                    name: x.name,
                    lens: x.lens,
                    mission: x.mission,
                    question: x.question,
                    test: x.test,
                  },
                )
              }
            >
              <Pencil /> 修订身份
            </button>
            <button
              onClick={() =>
                form(
                  "记录探索",
                  "explore",
                  [
                    "key",
                    "lane",
                    "source",
                    "version",
                    "observation",
                    "impact",
                    "check",
                  ],
                  { role: x.number, lane: x.explore },
                )
              }
            >
              记录探索
            </button>
            <button
              onClick={() =>
                form(
                  "记录本周复盘",
                  "reflect",
                  [
                    "observation",
                    "evidence",
                    "gap",
                    "change",
                    "test",
                    "next_check",
                  ],
                  { role: x.number, period: "weekly" },
                )
              }
            >
              复盘
            </button>
          </div>
        </>
      ),
    });
  const exercises = new Map<string, Row>(
    s.practice.map((item: Row) => [String(item.id), item]),
  );
  const taskMessage = (x: Row) => {
    const item = exercises.get(x.revision);
    if (
      x.origin !== "practice" ||
      !item ||
      item.role !== x.role ||
      x.subject !== "practice." + item.key ||
      x.message !== "本人练习待复测，换一个输入验证"
    )
      return x.message;
    const scope = item.project
      ? item.project + " · " + (item.project_version || "版本未记录")
      : "通用练习";
    const message = x.prior_release
      ? "往期练习，保留原提醒。本轮请另记练习。"
      : x.message;
    return scope + " · " + item.key + " #" + item.id + " · " + message;
  };
  const noticeName = (x: Row) => {
    if (x.origin === "review_request" || x.origin === "review_result") {
      const p = ps.find((p) => p.key === x.subject);
      const frozen = p?.comparison_review;
      if (frozen?.role) {
        if (x.origin === "review_request") return reviewName(frozen, x.role);
        if (x.role === p?.owner && frozen.owner_name) return frozen.owner_name;
      }
    }
    return m(x.role).name;
  };
  const openTask = (x: Row) => {
    const linked =
      x.origin !== "external" &&
      x.origin !== "reflection" &&
      x.origin !== "practice" &&
      ps.find((p) => p.key === x.subject);
    if (x.closed_at) {
      const frozen =
        linked && linked.comparison_review?.role && linked.comparison_review;
      const original = frozen && x.origin === "review_result";
      const reviewer = s.reviews.find((r: Row) =>
        original
          ? r.id === Number(x.revision) && r.round === x.round
          : r.id === x.closed_by,
      );
      modal({
        title: x.reason,
        intro: taskMessage(x),
        body: (
          <>
            <FieldBook
              data={{
                原负责人: frozen?.owner_name ?? noticeName(x),
                原版本: x.version,
                复核人: reviewer
                  ? frozen
                    ? reviewName(frozen, reviewer.role)
                    : m(reviewer.role).name
                  : undefined,
                结果: reviewer ? status(reviewer.result) : undefined,
                原件评分:
                  frozen && reviewer ? comparisonGrade(reviewer) : undefined,
                复核原件:
                  original && reviewer
                    ? "#" + reviewer.id + " · " + reviewer.proof
                    : undefined,
                归档时间: new Date(x.closed_at).toLocaleString("zh-CN"),
                关联凭证: "#" + x.closed_by,
                proof: x.proof,
              }}
            />
            {linked && (
              <button className="small" onClick={() => openProject(linked)}>
                查看项目现状 <ChevronRight />
              </button>
            )}
          </>
        ),
      });
      return;
    }
    if (
      linked &&
      (x.origin === "review_request" || x.origin === "review_result")
    ) {
      openProject(linked);
      return;
    }
    if (x.origin === "reflection") {
      const period = x.subject.split(".")[1];
      form(
        m(x.role).name + " · 到期复盘",
        "reflect",
        period === "daily"
          ? ["observation", "evidence", "next_check"]
          : ["observation", "evidence", "gap", "change", "test", "next_check"],
        { role: x.role, period },
        x.message,
      );
      return;
    }
    if (x.origin === "external") {
      modal({
        title: "协作记录",
        intro: m(x.role).name,
        body: <p>{x.message} 下一次同步会更新此处的状态。</p>,
      });
      return;
    }
    const p = ps.find((y) => x.subject === y.key);
    const decision = decisions.get(x.id);
    modal({
      title: taskMessage(x),
      intro: m(x.role).name + " · " + x.subject + " · " + x.revision,
      body: (
        <>
          {p && decision && (
            <button
              type="button"
              className="small"
              onClick={() => {
                openTab(p.key);
                requestAnimationFrame(() =>
                  document
                    .getElementById("note-" + decision.note)
                    ?.scrollIntoView({ block: "start" }),
                );
              }}
            >
              前往原派工 · {decision.label} <ChevronRight />
            </button>
          )}
          {p && (
            <button className="small" onClick={() => openProject(p)}>
              查看项目进度 <ChevronRight />
            </button>
          )}
          <p>核实实际结果后再结项。此操作只更新本地待办。</p>
        </>
      ),
      fields: ["proof"],
      base: { op: "resolve", ticket: x.id, role: x.role },
      action: "确认处理",
    });
  };
  function openProject(p: Row, candidate?: Row) {
    const next = p.stage + 1;
    const frozen = p.comparison_review;
    const receipt = projectReview(p, s.reviews);
    const blocked =
      frozen && p.stage === 5
        ? space !== "personal" || s.release_view
          ? "配对复核与签收仅限个人工作区。"
          : frozen.blocked
        : "";
    const extra =
      next === 1
        ? [
            "value",
            "alternative",
            "displaced",
            "why_now",
            "stop",
            "salvage",
            "cost",
            "minutes",
            "test",
          ]
        : next === 5
          ? ["artifact", "assumption", "unknowns", "selfcheck", "failure_case"]
          : next === 7
            ? ["ability"]
            : [];
    const base = {
      role: p.owner,
      key: p.key,
      version: p.version,
      expected: p.id,
    };
    if (candidate) {
      form(
        "提交候选复核",
        "advance",
        ["proof", "assumption", "unknowns", "selfcheck", "failure_case"],
        { ...base, stage: 5, work_event: candidate.id },
        "候选 #" +
          candidate.id +
          " · " +
          candidate.files.wheel[0] +
          " · 随包测试" +
          candidate.suite +
          "。将核对源码差异、候选包和回退包。参与该组工作的成员不能签署独立复核。",
      );
      return;
    }
    modal({
      title: p.title,
      intro: p.goal,
      body: (
        <>
          <div className="pills">
            {s.stages.map((u: string, i: number) => (
              <span className={i <= p.stage ? "past" : ""} key={i}>
                {u}
              </span>
            ))}
          </div>
          {p.achievement === "unverified" && (
            <p role="status">
              历史项目保留原来的阶段。这份练习不能证明独立掌握，请另做无提示复测。
            </p>
          )}
          {p.stage === 6 && (
            <p>
              已交付。L3
              跟做保留在练习记录中，独立解释、排错或教学需要无提示的本人凭据。
            </p>
          )}
          <FieldBook
            data={{
              key: p.key,
              owner: m(p.owner).name,
              version: p.version,
              proof: p.proof,
              artifact: p.artifact,
              参与候选: p.work?.participants?.length
                ? p.work.participants.map((id: number) => m(id).name).join("、")
                : null,
              候选摘要: p.work?.files?.wheel?.[1],
              selfcheck: p.selfcheck,
              failure_case: p.failure_case,
              assumption: p.assumption,
              unknowns: p.unknowns,
              指定复核人: frozen?.role ? comparisonIdentity(frozen) : null,
              复核结果: receipt
                ? status(receipt.result) + " · " + receipt.proof
                : null,
              复核原件:
                frozen?.role && receipt
                  ? "#" + receipt.id + " · " + reviewName(frozen, receipt.role)
                  : null,
              原件评分:
                frozen?.role && receipt ? comparisonGrade(receipt) : null,
            }}
          />
          <div className="actions">
            {p.stage === 6 && (
              <button
                onClick={() =>
                  form(
                    "沉淀团队方法",
                    "advance",
                    ["proof", "method", "applies", "stop"],
                    { ...base, stage: 7, track: "team" },
                    "只记录通过复核的团队经验，不计入个人练习或成员评级。",
                  )
                }
              >
                沉淀团队方法
              </button>
            )}
            {blocked ? (
              <p className="reviewHint" role="alert">
                {blocked}
              </p>
            ) : (
              p.stage === 5 &&
              (!frozen &&
              !s.members.some(
                (x: Row) =>
                  x.number !== p.owner && !p.contributors.includes(x.number),
              ) ? (
                <p className="reviewHint">请先添加一位未参与该项目的复核人。</p>
              ) : (
                <button
                  onClick={() => {
                    const fields = [
                      "claim",
                      "counterexample",
                      "proof",
                      "result",
                    ];
                    modal({
                      title: "登记独立复核",
                      intro: frozen
                        ? "指定复核人 · " +
                          comparisonIdentity(frozen) +
                          "。按原件记录，不派工、不代评。"
                        : "按真实复核人的答卷填写。作者和参与实现的成员不得签署。",
                      comparison: frozen,
                      fields: frozen ? fields : ["role", ...fields],
                      base: {
                        ...base,
                        op: "review",
                        role: frozen?.role ?? "",
                        ...(frozen ? { expected_review: frozen.previous } : {}),
                      },
                    });
                  }}
                >
                  独立复核
                </button>
              ))
            )}
            {p.stage === 5 && !blocked && p.review?.result !== "pass" && (
              <p className="reviewHint">
                本轮还没有通过复核。可登记独立复核，或退回修改。
              </p>
            )}
            {p.stage < 7 &&
              !blocked &&
              (p.stage !== 5 || p.review?.result === "pass") && (
                <button
                  className="primary"
                  onClick={() =>
                    form(
                      "推进至" + s.stages[next],
                      "advance",
                      ["version", "proof", ...extra],
                      {
                        ...base,
                        stage: next,
                        ...(frozen && next === 6
                          ? { expected_review: frozen.previous }
                          : {}),
                      },
                      frozen && next === 6
                        ? "签收将关联复核 #" +
                            frozen.previous +
                            " · " +
                            comparisonGrade(receipt)
                        : undefined,
                    )
                  }
                >
                  进入{s.stages[next]} <ArrowRight />
                </button>
              )}
            {p.stage >= 4 && (
              <button
                onClick={() =>
                  form("退回实现", "advance", ["version", "reason", "proof"], {
                    ...base,
                    stage: 4,
                  })
                }
              >
                <RotateCcw />
                重新实现
              </button>
            )}
          </div>
        </>
      ),
    });
  }
  const taskRows = (rows: Row[]) =>
    rows.map((x) => {
      const archived = Boolean(x.closed_at);
      const label = archived
        ? x.reason
        : x.origin === "review_request"
          ? "待复核"
          : x.origin === "review_result"
            ? x.urgent
              ? "需修改"
              : "看结果"
            : x.origin === "reflection"
              ? "复盘"
              : x.origin === "external"
                ? "协作"
                : x.urgent
                  ? "优先处理"
                  : "待决定";
      return (
        <button className="todo" key={x.id} onClick={() => openTask(x)}>
          <div>
            <span
              className={
                "tag " +
                (archived
                  ? "filed"
                  : x.urgent
                    ? "urgent"
                    : x.round
                      ? "purple"
                      : "blue")
              }
            >
              {decisions.get(x.id)?.label || label}
            </span>
            <span>
              {noticeName(x)}
              {x.version ? " · " + x.version : ""}
            </span>
            {archived && (
              <time dateTime={x.closed_at}>
                {new Date(x.closed_at).toLocaleDateString("zh-CN")}
              </time>
            )}
          </div>
          <strong>
            {archived && x.origin === "review_request"
              ? (ps.find((p) => p.key === x.subject)?.title ?? x.message) +
                " · 复核申请"
              : taskMessage(x)}
          </strong>
          <ChevronRight size={17} />
        </button>
      );
    });
  const projects = (rows: Row[]) =>
    rows.map((p, i) => {
      const Icon = [Radio, Terminal, Trophy, Scan][i % 4];
      return (
        <button key={p.id} className="project" onClick={() => openTab(p.key)}>
          <i style={tone([4, 3, 1, 6][i % 4])}>
            <Icon size={19} />
          </i>
          <b>{p.title}</b>
          <span className="owner">
            <Avatar m={m(p.owner)} size={24} />
            {m(p.owner).name}
          </span>
          <span className="progress">
            {s.stages.map((_: string, j: number) => (
              <i key={j} className={j <= p.stage ? "past" : ""} />
            ))}
          </span>
          <span className="st">{s.stages[p.stage]}</span>
          <ChevronRight size={17} />
        </button>
      );
    });
  const empty = (a: string) => <div className="empty">{a}</div>;
  const activeP = ps.find((x) => x.key === key) || ps[0];
  const opened = (tabs || []).filter((t) => ps.some((y) => t === y.key));
  const tabList = tabs !== null ? opened : ps.slice(0, 2).map((y) => y.key);
  function openTab(k: string) {
    active(k);
    tabSet(Array.from(new Set([...tabList, k])));
    go(0);
  }
  function closeTab(k: string) {
    last.current.push(k);
    const left = tabList.filter((t) => t !== k);
    if (!left.length) {
      go(2);
      tabSet([]);
      active("");
      return;
    }
    tabSet(left);
    if (activeP?.key === k) active(left[left.length - 1]);
  }
  const button = (title: string, fn: () => void) => (
    <button className="primary" onClick={fn}>
      <Plus />
      {title}
    </button>
  );
  const slot = [
    ["新建项目", newProject],
    ["添加成员", newMember],
    ["新建项目", newProject],
    [
      "发起圆桌",
      () =>
        form(
          "发起独立讨论",
          "council",
          ["role", "key", "question", "panel", "material"],
          {},
          ms.map((x) => x.number + " " + x.name).join("　"),
        ),
    ],
    [
      "添加记忆",
      () =>
        form(
          "记录有依据的事实",
          "remember",
          [
            "role",
            "key",
            "layer",
            "intent",
            "fact",
            "source",
            "scope",
            "confidence",
            "recheck",
            "days",
            "shared",
          ],
          { days: 30 },
          "讨论和举例不直接入库。只记录获授权的摘要。",
        ),
    ],
    [
      "登记技能",
      () =>
        form(
          "登记技能",
          "skill",
          ["role", "key", "version", "stage", "proof"],
          { version: "v1" },
          "这里登记申报，实跑核验另列。新版本从 S0 开始。内置字段检查器的工具名为 nivri.output.inspect_reply。",
        ),
    ],
    [
      "记录练习",
      () =>
        form(
          "本人的练习",
          "practice",
          [
            "role",
            "key",
            "exercise",
            "level",
            "help",
            "proof",
            "bottleneck",
            "method",
            "days",
            "project",
          ],
          { actor: "human", days: 7 },
          "L3 跟做只计练习。独立解释、排错或教学时，请在辅助情况填 none，并留下本人凭据。",
        ),
    ],
    [
      "新建对照",
      () =>
        form(
          "评估新工具",
          "experiment",
          [
            "role",
            "key",
            "candidate",
            "baseline",
            "source",
            "sample",
            "metric",
            "cases",
            "old_ms",
            "new_ms",
            "old_errors",
            "new_errors",
            "old_failed_cases",
            "new_failed_cases",
            "risk",
            "rollback",
            "safe",
          ],
          {},
          "同一批样本按固定顺序从 1 编号。请用逗号分隔各方法答错的序号。双方都有错误时，缺一份清单就不能建议小试。",
        ),
    ],
    [
      "生成考题",
      () =>
        form(
          "生成本地变式题",
          "exam",
          ["role", "version"],
          {},
          "版本请填模型与配置版本。只把题目交给被测者。",
        ),
    ],
    [
      "修改目标",
      () =>
        form("修改团队目标", "goal", ["goal", "authority"], { goal: s.goal }),
    ],
    ["添加待办", newTask],
  ] as [string, () => void][];
  const cards = (
    rows: Row[],
    render: (x: Row) => React.ReactNode,
    msg = "还没有记录。使用右上方的按钮开始。",
  ) =>
    rows.length ? (
      <div className="cards">
        {[...rows].reverse().map((x, i) => (
          <section className="panel card" key={i}>
            {render(x)}
          </section>
        ))}
      </div>
    ) : (
      empty(msg)
    );
  const read = (title: string, row: Row) => (
    <button
      className="small"
      onClick={() => modal({ title, body: <FieldBook data={row} /> })}
    >
      查看依据 <ChevronRight />
    </button>
  );
  const meetings = () =>
    cards(s.meetings, (x) => {
      const y = x.meeting,
        base = { key: y.key },
        ready = y.panel.length === x.submitted.length;
      return (
        <>
          <h2>{y.question}</h2>
          <p>{y.material}</p>
          <p>
            <LockKeyhole size={13} /> {x.opinions ? "已揭示" : "独立提交"}{" "}
            {x.submitted.length} / {y.panel.length}
          </p>
          <p>
            {y.panel
              .map(
                (n: number) =>
                  m(n).name + (x.submitted.includes(n) ? " ✓" : ""),
              )
              .join(" · ")}
          </p>
          {!ready && (
            <button
              className="small"
              onClick={() =>
                form(
                  "登记原始独立意见",
                  "opinion",
                  ["role", "position", "evidence", "falsifier", "unknowns"],
                  base,
                )
              }
            >
              提交独立意见
            </button>
          )}
          {ready && !x.opinions && (
            <button
              className="small"
              onClick={() =>
                modal({
                  title: "主持人确认",
                  intro: "所有成员均已提交，确认公开本轮意见？",
                  base: { op: "reveal", chair: true, ...base },
                  action: "揭示意见",
                })
              }
            >
              揭示意见
            </button>
          )}
          {x.opinions && (
            <>
              <div>
                <Findings rows={x.findings} send={send} />
                {x.opinions.map((o: Row) => (
                  <p key={o.id}>
                    {m(o.role).name} · {o.position} {read("审阅依据", o)}
                    <Speak
                      text={o.position}
                      role={o.role}
                      name={m(o.role).name}
                    />
                  </p>
                ))}
              </div>
              <section className="budgetInfo pressure">
                <strong>决定前先看反证</strong>
                {x.pressure.shared_links?.map(
                  (locations: Row[], index: number) => (
                    <p key={"page-" + index}>
                      {locations
                        .map(({ role, line }) => `成员 ${role} 第 ${line} 行`)
                        .join("、")}
                      列出相同网址。请打开各自的「审阅依据」核对引文。共同引用无法说明判断相同或彼此独立。
                    </p>
                  ),
                )}
                {x.pressure.source_matches?.map((match: Row) => (
                  <p key={"match-" + match.roles.join()}>
                    成员 {match.roles.join("、")} 的判断相同，整句也见于
                    {match.source === "question" ? "问题" : "材料"}第{" "}
                    {match.line} 行。
                    {match.count > 1 && "共出现 " + match.count + " 次。"}
                    {match.material && (
                      <>
                        材料第 {match.material.line} 行也有这句话。
                        {match.material.count > 1 &&
                          "材料中共出现 " + match.material.count + " 次。"}
                      </>
                    )}
                    按要求摘录可以相同。请核对各自的依据和适用条件。
                  </p>
                ))}
                {x.pressure.differences?.map((pair: Row) => (
                  <div key={"difference-" + pair.roles.join()}>
                    <p>依据写法不同，请对照原文中的符号、空格和大小写。</p>
                    <p>
                      成员 {pair.roles[0]}　<code>{pair.left}</code>
                    </p>
                    <p>
                      成员 {pair.roles[1]}　<code>{pair.right}</code>
                    </p>
                  </div>
                ))}
                {x.pressure.same_evidence.map((ids: number[]) => (
                  <p key={ids.join()}>
                    可能同源 · 成员 {ids.join("、")}{" "}
                    的依据文本相近，不要重复计票。
                  </p>
                ))}
                {x.pressure.same_backend.map((ids: number[]) => (
                  <p key={ids.join()}>
                    成员 {ids.join("、")}{" "}
                    在提交时绑定相同模型配置，实际运行来源仍需核实。
                  </p>
                ))}
                {x.pressure.counterexamples.map((r: Row) => (
                  <p key={r.role}>
                    {m(r.role).name} 提出的推翻条件 · {r.test}。仍未知 ·{" "}
                    {r.unknown}
                  </p>
                ))}
                <p>{x.pressure.alternative}</p>
              </section>
              {x.challenges.map((c: Row) => (
                <p key={c.id}>
                  {m(c.role).name} → {m(c.target).name} · {c.reason} /{" "}
                  {c.evidence}
                </p>
              ))}
              {x.decision ? (
                <>
                  <FieldBook
                    data={{
                      decision: x.decision.decision,
                      dissent: x.decision.dissent,
                      reopen: x.decision.reopen,
                    }}
                  />
                  <MeetingTask
                    meeting={x}
                    members={ms}
                    projects={ps}
                    session={{ space, token: data.token }}
                    send={send}
                  />
                </>
              ) : (
                <div className="actions">
                  <button
                    onClick={() =>
                      form(
                        "交叉质疑",
                        "challenge",
                        ["role", "target", "reason", "evidence"],
                        base,
                      )
                    }
                  >
                    质疑
                  </button>
                  <button
                    onClick={() =>
                      form(
                        "主持人决定",
                        "decide",
                        ["decision", "dissent", "reopen"],
                        { chair: true, ...base },
                      )
                    }
                  >
                    记录决定
                  </button>
                </div>
              )}
            </>
          )}
        </>
      );
    });
  const tests = () => (
    <>
      <section className="panel examReserve">
        <h3>本机保留题</h3>
        <p>
          提前固定题目和判分规则，开题后不再隐藏。变式共享题型，不能据此证明跨题迁移。手工登记的回执尚未经独立验证。
        </p>
        <button
          className="small"
          onClick={() =>
            form(
              "封存一道新题",
              "exam",
              ["role", "version"],
              { holdout: true },
              "只生成本地题目。模型或配置变化后需重新出题。",
            )
          }
        >
          封存新题
        </button>
        {s.reserved.map((x: Row) => (
          <p key={x.key}>
            {m(x.role).name} · {x.version} · #{x.key.slice(-6)}{" "}
            <button
              className="small"
              onClick={() =>
                modal({
                  title: "打开保留题",
                  intro:
                    "打开后，试题会留在待批改列表中。确认已准备好独立作答。",
                  base: { op: "exam_open", role: x.role, key: x.key },
                  action: "确认开题",
                })
              }
            >
              开题
            </button>
          </p>
        ))}
      </section>
      {s.exam_counts.length > 0 && (
        <details className="panel examCounts">
          <summary>查看出题、故障与用时</summary>
          <p>
            普通题和封存题共用本库出题历史。换数字仍属同一题族，不能证明跨题族能力。
          </p>
          {s.exam_counts.map((r: Row, i: number) => (
            <p key={i}>
              {m(r.role).name} · {r.version} ·{" "}
              {r.pool === "practice" ? "常规题" : "保留题"}
              {r.binding_id ? " · 绑定 #" + r.binding_id : ""}
              <br />
              出题 {r.issued} · 封存 {r.reserved} · 待交 {r.pending} · 已评分{" "}
              {r.graded} · 执行失败 {r.failed} · 已失效 {r.stale}
              <br />
              {r.repeated > 0 && (
                <>
                  历史重复题面 {r.repeated} 份，不能作为未见题。
                  <br />
                </>
              )}
              登记用时 {r.seconds} 秒 · 费用 {r.cost_milli} 千分单位
            </p>
          ))}
        </details>
      )}
      {cards(
        s.exams || [],
        (x) => (
          <>
            <h3>
              {m(x.role).name} · {x.version}
            </h3>
            <p>{x.question}</p>
            <button
              className="small"
              onClick={() =>
                form(
                  "登记真实作答",
                  "grade",
                  [
                    "answers",
                    "seconds",
                    "cost_milli",
                    "repeats",
                    "fit",
                    "receipt",
                  ],
                  { key: x.key, role: x.role },
                  x.question,
                )
              }
            >
              登记答案
            </button>
            <button
              className="small"
              onClick={() =>
                form(
                  "登记执行失败",
                  "exam_failure",
                  ["receipt", "seconds", "cost_milli"],
                  { key: x.key, role: x.role },
                  "保留故障和成本，结束本次尝试，不给推理能力打分。",
                )
              }
            >
              登记执行失败
            </button>
          </>
        ),
        "没有待批改的题目。",
      )}
      {cards(
        s.grades,
        (x) => (
          <>
            <h2>
              {m(x.role).name} · {x.version}
            </h2>
            {x.binding_id != null && (
              <p>
                档案 #{x.member_id} · 绑定 #{x.binding_id} ·{" "}
                {x.id === m(x.role).latest_grade?.id ? "本版登记" : "历史成绩"}
              </p>
            )}
            <p>
              {x.worse.length
                ? "退化警告　" + x.worse.join("、")
                : "无可比退化提示"}
            </p>
            <FieldBook
              data={Object.fromEntries(
                s.labels.map((l: string, i: number) => [l, x.values[i]]),
              )}
            />
            {read("评分记录", x)}
          </>
        ),
        "暂无成绩。程序测试不会计入成绩。",
      )}
    </>
  );
  const hasLibrary = space === "personal" && !s.release_view;
  const render = () => {
    switch (page) {
      case 11:
        return hasLibrary ? (
          <React.Suspense fallback={<p role="status">正在打开交付记录…</p>}>
            <DeliveryLibrary
              key={data.token}
              token={data.token}
              projects={ps}
              members={ms}
              openProject={openTab}
              onRecord={refresh}
            />
          </React.Suspense>
        ) : null;
      case 0:
        return null;
      case 1:
        return cards([...ms].reverse(), (x) => (
          <>
            <h2>
              <Avatar m={x} />
              {x.name}
            </h2>
            <p className="mint">{x.lens_name}</p>
            <p>{x.mission}</p>
            <button className="small" onClick={() => openMember(x)}>
              查看身份与探索 <ChevronRight />
            </button>
          </>
        ));
      case 2:
        return (
          <section className="panel stack">
            {ps.length ? projects(ps) : empty("还没有项目")}
          </section>
        );
      case 3:
        return meetings();
      case 4:
        return (
          <>
            {ms.length > 0 && (
              <button className="small ownerOpen" onClick={ownerMemories}>
                <LockKeyhole size={14} />
                管理个人记忆
              </button>
            )}
            {cards(
              s.memories,
              (x) => (
                <>
                  <h3>
                    {x.key} <em>{status(x.state)}</em>
                  </h3>
                  <p>
                    {m(x.role).name} · {layerNames[layers.indexOf(x.layer)]} ·{" "}
                    {x.source}
                  </p>
                  <p>{x.fact}</p>
                  <div className="actions">
                    {read(x.key, x)}
                    <button onClick={() => retireMemory(x)}>停用</button>
                  </div>
                </>
              ),
              "暂无共享记忆。未共享的记录不会列在这里。",
            )}
          </>
        );
      case 5:
        return (
          <>
            {s.skill_candidates.map((c: Row) => (
              <section className="panel examReserve" key={c.sources[0]}>
                <strong>{m(c.role).name} · 可整理成字段检查流程</strong>
                <p>
                  项目 #{c.project_id} 的任务 #{c.sources.join("、#")}{" "}
                  使用同一字段约定并已验收。可以先整理检查步骤和例外条件。尚未创建技能。
                </p>
              </section>
            ))}
            {cards(
              s.skills.filter((x: Row) => x.current),
              (x) => (
                <>
                  <h2>{x.key}</h2>
                  <p>
                    {m(x.role).name} · {x.version}
                  </p>
                  <SkillCheck
                    skill={x}
                    state={s}
                    act={(cmd) => send(cmd).catch((e) => say(e.message))}
                  />
                  <p>{x.proof}</p>
                  <div className="actions">
                    {read("记录详情", x)}
                    {s.skills.some(
                      (old: Row) =>
                        !old.current &&
                        old.role === x.role &&
                        old.key === x.key,
                    ) && (
                      <button
                        onClick={() =>
                          modal({
                            title: "申报历史",
                            body: s.skills
                              .filter(
                                (old: Row) =>
                                  !old.current &&
                                  old.role === x.role &&
                                  old.key === x.key,
                              )
                              .reverse()
                              .map((old: Row) => (
                                <section className="budgetInfo" key={old.id}>
                                  <strong>
                                    历史申报 S{old.reported_stage} ·{" "}
                                    {old.version}
                                  </strong>
                                  <p>{old.proof}</p>
                                  <ClaimReview skill={old} />
                                  {read("历史详情", old)}
                                </section>
                              )),
                          })
                        }
                      >
                        申报历史
                      </button>
                    )}
                    {x.current && x.stage > 0 && (
                      <button
                        onClick={() =>
                          form("回退到验证前", "skill", ["reason", "proof"], {
                            role: x.role,
                            key: x.key,
                            version: x.version,
                            stage: 0,
                          })
                        }
                      >
                        回退到 S0
                      </button>
                    )}
                  </div>
                </>
              ),
            )}
          </>
        );
      case 6:
        return (
          <>
            <Growth s={s} m={m} form={form} read={read} />
            {cards(s.practice, (x) => (
              <>
                <h2>
                  {x.key} <em>L{x.level}</em>
                </h2>
                <p>
                  #{x.id} · {levels[x.level]} · {x.again.slice(0, 10)} 复测
                </p>
                <p>卡点　{x.bottleneck}</p>
                <p>方法　{x.method}</p>
                {read("练习记录", x)}
              </>
            ))}
          </>
        );
      case 7:
        return (
          <>
            <Discovery key={space} data={s.discovery} run={load} />
            <EvidenceLab lab={s.proof_lab} people={ms} run={load} />
            <QuantityLab
              key={space + "-quantity"}
              lab={s.quantity_lab}
              run={load}
            />
            {s.cross_checks.map((r: Row) => (
              <section key={r.trial} className="panel examReserve">
                <h3>跨成员复用 · {r.project}</h3>
                <p>
                  {m(r.from_role).name} 的提示 #{r.source} → {m(r.to_role).name}{" "}
                  · 原任务 #{r.control} · 试用 #{r.trial} · 复核 #{r.review}
                </p>
                <p>用同一输入复核。不同成员的专业视角不等于独立任务迁移。</p>
                {r.disputed ? (
                  <>
                    <p>
                      多次试验共用了这份计时依据。请核对各次投入，暂不计算节省时间。
                    </p>
                    {read("查看待复查记录", r.cost)}
                  </>
                ) : r.cost ? (
                  <>
                    <p>
                      原方法 {r.cost.minutes_before} 分钟，复用{" "}
                      {r.cost.minutes_after} 分钟，适配 {r.cost.adaptation}{" "}
                      分钟。
                      {r.net_minutes < 0
                        ? "合计多用 " + -r.net_minutes + " 分钟。"
                        : r.net_minutes > 0
                          ? "合计节省 " + r.net_minutes + " 分钟。"
                          : "总耗时持平。"}
                      错误 {r.cost.errors_before} → {r.cost.errors_after}。
                      {r.missing_positions
                        ? "缺少逐项记录，无法排除新增错误。"
                        : r.improvement
                          ? "按所填记录，耗时降低且无新增错项。"
                          : "未同时满足节时与质量条件。"}
                      {r.cost.added_failures?.length > 0 && (
                        <>复用后新增错项 {r.cost.added_failures.join("、")}。</>
                      )}
                    </p>
                    {read("查看投入记录", r.cost)}
                  </>
                ) : (
                  <button
                    className="small"
                    onClick={() =>
                      form(
                        "核对复用成本",
                        "reuse_cost",
                        [
                          "minutes_before",
                          "minutes_after",
                          "adaptation",
                          "errors_before",
                          "errors_after",
                          "proof",
                          "limits",
                        ],
                        {
                          key: r.project,
                          role: r.to_role,
                          trial: r.trial,
                          control: r.control,
                        },
                        "两次计时都应包含检索、等待、返工和独立复核。复用时的适配耗时单列，避免重复相加。请提供本次独立的计时依据，写明不适用的反例。",
                      )
                    }
                  >
                    核对复用成本
                  </button>
                )}
              </section>
            ))}
            {cards(s.experiments, (x) => (
              <>
                <h2>
                  {x.key} <em>{status(x.decision)}</em>
                </h2>
                <p>
                  {x.baseline} → {x.candidate}
                </p>
                <p>
                  {x.old_ms} ms → {x.new_ms} ms　·　错误 {x.old_errors} →{" "}
                  {x.new_errors}
                </p>
                {x.old_errors || x.new_errors ? (
                  <p>
                    原错项{" "}
                    {x.old_failed_cases?.join("、") ||
                      (x.old_errors ? "未列出" : "无")}{" "}
                    → 新错项{" "}
                    {x.new_failed_cases?.join("、") ||
                      (x.new_errors ? "未列出" : "无")}
                  </p>
                ) : null}
                {x.added_failures?.length > 0 && (
                  <p>新增错项 {x.added_failures.join("、")}</p>
                )}
                {x.missing_positions && (
                  <p>
                    {x.recorded_decision === "pilot" && "原记录建议小试。"}
                    无法逐项核对，请用同批样本补齐错项后重新登记。
                  </p>
                )}
                {s.adoptions
                  .filter((a: Row) => a.experiment === x.id)
                  .map((a: Row) => (
                    <p key={a.id}>
                      {status(a.choice)} · {a.followup}
                    </p>
                  ))}
                <div className="actions">
                  {read(x.key, x)}
                  <button
                    onClick={() =>
                      form(
                        "评估后决定",
                        "adoption",
                        ["choice", "authority", "evidence", "followup"],
                        { key: x.key, role: x.role, experiment: x.id },
                        "只记录决定，不安装新工具。",
                      )
                    }
                  >
                    跟踪决定
                  </button>
                </div>
              </>
            ))}
          </>
        );
      case 8:
        return tests();
      case 9:
        return (
          <>
            <div className="cards">
              <section className="panel card">
                {s.coverage_gaps.map((g: Row) => (
                  <div className="budgetInfo" key={g.projects.join()}>
                    <strong>独立复核人选不足</strong>
                    <p>涉及 {g.projects.join("、")}。暂不自动安排。</p>
                    {g.alternatives.map((t: string) => (
                      <p key={t}>{t}</p>
                    ))}
                  </div>
                ))}
                <h2>长期目标</h2>
                <p>{s.goal || "暂无目标"}</p>
                <h3>探索比例</h3>
                <p>核心 / 相邻 / 未知　{s.weights.join(" · ")}</p>
                <p>
                  已采用 / 已核对{"　"}
                  {s.balance.counts
                    .map((c: Row) => c.used + "/" + c.total)
                    .join(" · ")}
                </p>
                {s.balance.source_only.length > 0 && (
                  <p>
                    有 {s.balance.source_only.length}{" "}
                    项只登记了原材料出处，暂不建议调整比例。
                  </p>
                )}
                {s.balance.recheck.length > 0 && (
                  <p>
                    有 {s.balance.recheck.length}{" "}
                    项结果尚未核对最新补充，暂不建议调整比例。
                  </p>
                )}
                {s.balance.held.length > 0 && (
                  <p>
                    有 {s.balance.held.length}{" "}
                    条依据重复、已过期或无法识别。暂不调整，请在下方核对原始记录。
                  </p>
                )}
                {s.balance.sensitivity.length > 0 && (
                  <p>建议依赖单条结果。暂时保留现有比例，等待独立的新任务。</p>
                )}
                {s.balance.checked > 0 && (
                  <p>
                    逐条去掉一份结果，已重算 {s.balance.checked}{" "}
                    次。原件和实际分配未改动。
                  </p>
                )}
                {s.balance.changed && (
                  <p>
                    按每小时采用数，建议调整至{" "}
                    {s.balance.suggestion.join(" · ")}。确认后生效。
                  </p>
                )}
                <button
                  className="small"
                  onClick={() =>
                    form(
                      "修改探索比例",
                      "weights",
                      ["values", "evidence"],
                      { values: s.balance.suggestion.join(",") },
                      "每 20 天一轮，以 5 为单位，合计 100。三类各有至少 3 条结果才给建议，取最近一次调整后 180 天内的记录。",
                    )
                  }
                >
                  调整比例
                </button>
              </section>
              <section className="panel card">
                <h2>模型中心</h2>
                <p>同一模型可供多个成员使用。更换模型会保留成员的项目记录。</p>
                {space === "personal" && (
                  <button
                    className="small"
                    onClick={() =>
                      modal({
                        title: "接入已有应用",
                        profile: { directory: true },
                      })
                    }
                  >
                    接入已有应用
                  </button>
                )}
                {[
                  ...(s.app_models ?? []),
                  ...(s.paused_apps ?? []).map((m: Row) => ({
                    ...m,
                    paused: true,
                  })),
                ].map((m: Row) => (
                  <div className="connectedModel" key={m.model_key}>
                    <strong>{m.model}</strong>
                    <small>{origin(m)}</small>
                    <div>
                      {!m.paused && (
                        <button
                          className="small"
                          onClick={() => fromModel(m.model_key)}
                        >
                          用它创建成员
                        </button>
                      )}
                      <button
                        className="small"
                        onClick={() =>
                          modal({
                            title: m.paused ? "恢复模型" : "暂停模型",
                            profile: { center: true, toggle: m },
                          })
                        }
                      >
                        {m.paused ? "已暂停 · 恢复" : "暂停"}
                      </button>
                    </div>
                  </div>
                ))}

                {[
                  ...s.local_models,
                  ...s.paused_models.map((m: Row) => ({ ...m, paused: true })),
                ].map((m: Row) => (
                  <p key={m.model_key}>
                    {m.model} · 127.0.0.1:{m.port} · {m.tokens} token ·{" "}
                    {m.timeout} 秒{" "}
                    {!m.paused && (
                      <button
                        className="small"
                        onClick={() => fromModel(m.model_key)}
                      >
                        用它创建成员
                      </button>
                    )}
                    {m.registered || m.paused ? (
                      <button
                        className="small"
                        onClick={() =>
                          modal({
                            title: m.paused ? "恢复模型" : "暂停模型",
                            profile: { center: true, toggle: m },
                          })
                        }
                      >
                        {m.paused ? "已暂停 · 恢复" : "暂停"}
                      </button>
                    ) : (
                      " · 启动配置"
                    )}
                  </p>
                ))}
                <button
                  className="small"
                  onClick={() =>
                    modal({ title: "登记本机模型", profile: { center: true } })
                  }
                >
                  登记本机模型
                </button>
                {s.external_models?.map((m: Row) => (
                  <p key={m.model_key}>
                    外部 · {m.model} · https://{m.host}
                    {m.path} · 仅单次公开问题，未探测
                  </p>
                ))}
                <h3>复盘时间</h3>
                <p>
                  1 / 7 / 30 / 180 天。工作台打开时检查，持续巡检需接入定时器。
                </p>
                <button
                  className="small"
                  onClick={() =>
                    send({ op: "tick" }).catch((e) => say(e.message))
                  }
                >
                  检查到期记录
                </button>
                {s.inspection && (
                  <p>
                    最近留档 {new Date(s.inspection.at).toLocaleString()} ·{" "}
                    {s.inspection.silent
                      ? "静默"
                      : "新增提醒 " + s.inspection.created + " 条"}{" "}
                    · 此前无巡检记录 {s.inspection.missed_days} 天。按 UTC
                    日期去重。
                  </p>
                )}
              </section>
            </div>
            <h2 className="sub">探索发现</h2>
            {cards(
              s.signals,
              (x) => (
                <>
                  <h3>{x.key}</h3>
                  <p>{x.observation}</p>
                  <p>
                    {x.source} · {x.version}
                  </p>
                  {s.balance.source_only.includes(x.id) && (
                    <p>
                      已保留原记录和用时。请指出哪份成果实际用了这条材料，例如报告章节或变更记录。
                    </p>
                  )}
                  {s.balance.recheck.includes(x.id) && (
                    <p>
                      保留上次结果，暂不计入分配。请对照补充观察，确认原结论的适用范围。
                    </p>
                  )}
                  {x.notes?.length > 0 && (
                    <details>
                      <summary>同一材料的补充观察（{x.notes.length}）</summary>
                      <ExplorationEvidence item={x} />
                    </details>
                  )}
                  {s.balance.held.includes(x.id) && (
                    <p>
                      本条暂不计入。复用同一成果请只保留一份有效依据，不能靠改写编号增加成绩。
                    </p>
                  )}
                  {s.balance.sensitivity.includes(x.id) && (
                    <p>少了本条，建议会变化。请复查实际使用及所用时间。</p>
                  )}
                  {read(x.key, x)}
                  {s.balance.excluded.includes(x.id) && (
                    <p>本次核对留档，未参与分配。重新核对后可恢复。</p>
                  )}
                  {s.balance.held.includes(x.id) && (
                    <button
                      className="small"
                      onClick={() =>
                        form(
                          "仅保留这份记录",
                          "outcome_exclude",
                          ["reason"],
                          {
                            role: x.role,
                            key: x.key,
                            entry: x.id,
                            result_id: s.balance.current[x.id],
                          },
                          "保留记录和原件，排除本次核对对比例的影响。重新核对可恢复。",
                        )
                      }
                    >
                      排除本次计分
                    </button>
                  )}
                  <button
                    className="small"
                    onClick={() => {
                      const { latest, others } = sourceContext(x, s.signals);
                      modal({
                        title: "核对探索结果",
                        fields: ["used", "spent", "proof"],
                        base: {
                          op: "outcome",
                          role: x.role,
                          key: x.key,
                          entry: x.id,
                          previous:
                            s.outcomes
                              .filter((r: Row) => r.entry === x.id)
                              .at(-1)?.id ?? 0,
                          reviewed_note: x.notes?.at(-1)?.id,
                          source_revision: latest,
                        },
                        intro:
                          "同一材料可以多次使用。请定位本次行动的记录，同一凭据只计一次。",
                        body: (
                          <>
                            <ExplorationEvidence
                              item={x}
                              outcomes={s.outcomes}
                            />
                            {others.length > 0 && (
                              <details>
                                <summary>
                                  查看同一来源的其他版本（{others.length}）
                                </summary>
                                <p>
                                  只记录 {x.version}{" "}
                                  的使用结果。其他版本供对照，不能直接替换。
                                </p>
                                {others.map((other) => (
                                  <ExplorationEvidence
                                    key={other.id}
                                    item={other}
                                  />
                                ))}
                              </details>
                            )}
                          </>
                        ),
                      });
                    }}
                  >
                    {s.balance.recheck.includes(x.id)
                      ? "复核补充观察"
                      : s.balance.source_only.includes(x.id)
                        ? "补充采用依据"
                        : s.outcomes.some((y: Row) => y.entry === x.id)
                          ? "更新结果"
                          : "核对结果"}
                  </button>
                </>
              ),
              "还没有探索记录。可从智能体详情登记。",
            )}
          </>
        );
      case 10:
        return (
          <>
            <div className="mailViews" role="group" aria-label="收件箱视图">
              <button
                aria-pressed={!archived}
                onClick={() => showArchive(false)}
              >
                待处理 <em>{tasks.length}</em>
              </button>
              <button aria-pressed={archived} onClick={() => showArchive(true)}>
                已归档 <em>{s.archive.length}</em>
              </button>
            </div>
            <section
              className="panel stack"
              aria-label={archived ? "已归档记录" : "待处理记录"}
            >
              {archived
                ? s.archive.length
                  ? taskRows(s.archive)
                  : empty("还没有归档记录")
                : tasks.length
                  ? taskRows(tasks)
                  : empty("全部处理完毕")}
            </section>
          </>
        );
    }
  };
  const another = () => {
    const next = space === "demo" ? "personal" : "demo";
    tabSet(null);
    last.current = [];
    active("");
    workspace(next);
    localStorage.setItem("nivri-space", next);
    history.replaceState(null, "", location.pathname);
    go(0);
  };
  const results = [
    ...ms.map((x) => ({
      t: memberTitle(x),
      f: () => openMember(x),
    })),
    ...ps.map((x) => ({ t: x.title, f: () => openTab(x.key) })),
    ...tasks.map((x) => ({ t: x.message, f: () => openTask(x) })),
    ...pages
      .slice(0, hasLibrary ? pages.length : 11)
      .map(([x], i) => ({ t: x, f: () => go(i) })),
  ].filter((x) => x.t.toLowerCase().includes(q.toLowerCase()));
  return (
    <div
      className={
        "app " +
        (mobile ? "expanded " : "") +
        (mini ? "mini " : "") +
        (dark ? "ink" : "linen")
      }
    >
      {mobile && <div className="veil" onClick={() => toggle(false)} />}
      <aside>
        <div className="wordmark">
          <button className="brand" onClick={() => go(0)}>
            <img
              className="symbol"
              src={dark ? "/compact.svg#night" : "/compact.svg"}
              alt=""
            />
            <img className="letters" src="/lettering.svg" alt="Nivri" />
          </button>
          <button
            className="icon"
            onClick={() => (innerWidth < 881 ? toggle(false) : miniSet(true))}
            title="收起侧栏"
          >
            <PanelLeft size={17} />
          </button>
        </div>
        <div className="search">
          <Search size={15} />
          <input
            placeholder="搜索工作区"
            aria-label="搜索"
            ref={query}
            value={q}
            onChange={(e) => search(e.target.value)}
          />
          <kbd>Ctrl K</kbd>
          {q && (
            <div>
              {results.map((x, i) => (
                <button
                  key={i}
                  onClick={() => {
                    search("");
                    toggle(false);
                    x.f();
                  }}
                >
                  {x.t}
                </button>
              ))}
              {!results.length && "无匹配内容"}
            </div>
          )}
        </div>
        <div className="rail">
          <button onClick={newProject}>
            <SquarePen />
            新建项目
          </button>
          <button className={page === 10 ? "pick" : ""} onClick={() => go(10)}>
            <Inbox />
            收件箱<em>{tasks.length}</em>
          </button>
          {hasLibrary && (
            <button
              className={page === 11 ? "pick" : ""}
              onClick={() => go(11)}
            >
              <Files />
              交付记录
            </button>
          )}
          <button className={page === 3 ? "pick" : ""} onClick={() => go(3)}>
            <MessagesSquare />
            圆桌讨论
          </button>
          <div className="groupName">
            <button onClick={() => go(2)}>
              项目
              <ChevronRight />
            </button>
          </div>
          {ps.map((p) => (
            <button
              key={p.key}
              className={page === 0 && activeP?.key === p.key ? "pick" : ""}
              onClick={() => openTab(p.key)}
              title={p.title}
            >
              <Folder size={16} />
              <span>{p.title}</span>
            </button>
          ))}
          {ps.length === 0 && <div className="muted">暂无项目</div>}
          <div className="groupName">
            <button onClick={() => go(1)}>
              智能体
              <ChevronRight />
            </button>
            <button onClick={newMember} aria-label="添加成员">
              <Plus />
            </button>
          </div>
          <div className="people">
            {" "}
            {ms.map((x) => (
              <button
                className="member"
                aria-label={memberTitle(x)}
                title={memberTitle(x)}
                onClick={() => {
                  toggle(false);
                  openMember(x);
                }}
                key={x.id}
              >
                <Avatar m={x} size={23} />
                <span>{x.name}</span>
              </button>
            ))}
          </div>
          <div className="groupName">工具</div>
          {[4, 5, 6, 7, 8].map((i) => {
            const [name, Icon] = pages[i];
            return (
              <button
                key={i}
                className={page === i ? "pick" : ""}
                onClick={() => go(i)}
              >
                <Icon />
                {name}
              </button>
            );
          })}
        </div>
        <div className="bottom">
          <button
            title={`Nivri ${s.version} · 切换演示与个人工作区`}
            className="switcher"
            onClick={another}
          >
            <i>{space === "demo" ? "D" : "P"}</i>
            <span>
              {space === "demo"
                ? "演示工作区"
                : s.preview
                  ? "试用副本"
                  : "个人工作区"}
            </span>
            <ChevronsUpDown size={14} />
          </button>
          <button onClick={() => go(9)} title="团队设置" className="icon">
            <Settings2 size={17} />
          </button>
        </div>
      </aside>
      <main>
        <div className="tabbar">
          <button
            className="hamb icon"
            onClick={() => (innerWidth < 881 ? toggle(true) : miniSet(false))}
            aria-label="展开侧栏"
          >
            <PanelLeft size={18} />
          </button>
          <div className="tablist">
            {tabList.map((t) => {
              const x = ps.find((p) => p.key === t);
              return (
                <div
                  key={t}
                  className={
                    "tab " + (page === 0 && activeP?.key === t ? "sel" : "")
                  }
                >
                  <button onClick={() => openTab(t)}>
                    <MessageSquareText />
                    <span>{x?.title}</span>
                  </button>
                  <button
                    aria-label={"关闭 " + x?.title}
                    onClick={() => closeTab(t)}
                  >
                    <X />
                  </button>
                </div>
              );
            })}
            {page !== 0 && (
              <div className="tab sel">
                <span className="tabtitle">{pages[page][0]}</span>
                <button aria-label="返回工作区" onClick={() => go(0)}>
                  <X />
                </button>
              </div>
            )}
            <button className="icon" title="新建项目" onClick={newProject}>
              <Plus size={16} />
            </button>
          </div>
          <div className="tools">
            {last.current.length > 0 && (
              <button
                className="icon"
                title="恢复最近关闭的标签"
                onClick={() => {
                  const t = last.current.pop();
                  if (t) openTab(t);
                }}
              >
                <History size={16} />
              </button>
            )}
            <button className="icon" title="刷新" onClick={refresh}>
              <RefreshCw size={15} />
            </button>
            <button
              className="icon"
              title="切换明暗主题"
              onClick={() => {
                theme(!dark);
                localStorage.setItem("theme", dark ? "linen" : "ink");
              }}
            >
              {dark ? <Sun size={17} /> : <Moon size={16} />}
            </button>
            {page === 0 && activeP && (
              <button
                className="icon detailsToggle"
                onClick={() => toggleDetails(!fold)}
                aria-label="切换详情"
                aria-expanded={!fold}
                title="项目详情"
              >
                <PanelRight size={17} />
                <span>项目详情</span>
              </button>
            )}{" "}
          </div>
        </div>
        {page === 0 && activeP ? (
          <Thread
            refresh={load}
            token={data.token}
            key={s.instance + space + activeP.key}
            p={activeP}
            space={space}
            say={say}
            openProject={openProject}
            openBudget={openBudget}
            modal={modal}
            revise={(project, entry) =>
              modal({
                title: "更正证据",
                intro:
                  "更正后原文和旧回答仍可追溯。引用原证据的回答会标为历史，重新提问需要另行确认。",
                body: (
                  <div className="budgetInfo">
                    原证据 [{entry.id}] · {project.title} · {project.version}
                    <p>{entry.message}</p>
                  </div>
                ),
                fields: ["message", "source", "why"],
                base: {
                  op: "revise_evidence",
                  key: project.key,
                  expected: project.id,
                  role: entry.role,
                  replaces: entry.id,
                },
                action: "确认更正",
              })
            }
            openMember={openMember}
            openTask={openTask}
            m={m}
            send={send}
            fold={fold}
            setFold={toggleDetails}

            s={s}
          />
        ) : (
          <article>
            {page === 0 ? (
              <div className="blank">
                <img
                  className="symbol"
                  src={dark ? "/nivri.svg#night" : "/nivri.svg"}
                  alt="Nivri"
                />
                <h1>从哪件事开始？</h1>
                <p>
                  {ms.length
                    ? "先给项目定一个能验证的目标。"
                    : "添加一位成员，开始专属工作区。"}
                </p>
                {ms.length
                  ? button("新建项目", newProject)
                  : button("添加第一个智能体", newMember)}
                <button className="small" onClick={another}>
                  {space === "personal" ? "看看演示项目" : "打开个人工作区"}
                </button>
              </div>
            ) : (
              <>
                <div className="title">
                  <div>
                    <h1>{pages[page][0]}</h1>
                    <p>{pages[page][2]}</p>
                  </div>
                  {page !== 11 &&
                    button(
                      slot[page][0],
                      !ms.length && ![1, 9].includes(page)
                        ? newMember
                        : slot[page][1],
                    )}
                </div>
                {err && <p className="error">{err}</p>}
                {render()}
              </>
            )}
          </article>
        )}
      </main>
      {v && (
        <Modal
          key={v.title}
          v={v}
          s={s}
          session={{ space, token: data.token }}
          close={close}
          send={send}
        />
      )}
      {toast && !v && (
        <div role="status" className="toast">
          <Check size={16} />
          {toast}
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
