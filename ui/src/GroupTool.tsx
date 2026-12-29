import { Download } from "lucide-react";
import type { Row } from "./types";
import "./groupTool.css";

function TrialStudy({
  trials,
  run,
  study,
}: {
  trials: Row;
  run: Row;
  study: Row;
}) {
  const by = (role: number) =>
    run.events.find((r: Row) => r.role === role)?.name ?? "席位 " + role;
  const v = trials.review;
  return (
    <div className="toolTeam" aria-label="反例设计" role="group">
      <strong>
        {trials.inferred
          ? "从开发组归纳 · 成员设计反例"
          : "按目标计算 · 成员设计反例"}
      </strong>
      <small>
        {trials.inferred ? (
          <>
            程序从样例中选出「{study.formula}
            」。两名成员选择要检验的错误和输入形态。输入按
            {study.header.slice(1, -1).join("、")}排列。
          </>
        ) : (
          <>委托已指定{study.formula}。Nivri 生成程序，两人分别检验不同错误。</>
        )}
      </small>
      {trials.revision && (
        <p>
          {trials.reason}，由{by(trials.revision.role)}返工。
        </p>
      )}
      {trials.examples.map((e: Row, i: number) => (
        <div className="toolReading" key={e.receipt}>
          <div>
            <b>
              {by(e.role)} · {e.shape}
            </b>
            <small>
              自检 g{i + 4} · 回件 #{e.receipt}
            </small>
            <small>
              输入{" "}
              {e.input
                .map((row: number[]) =>
                  row.length > 1 ? "(" + row.join(", ") + ")" : row[0],
                )
                .join("、")}
            </small>
          </div>
          <div>
            <strong>应得 {e.value}</strong>
            <small>
              误用「{e.fault}」会得 {e.altered}
            </small>
            {e.witness && (
              <small>
                在 {e.witness.group} 也算错了，参考值 {e.witness.expected}
                ，误算为 {e.witness.wrong}。
              </small>
            )}
          </div>
        </div>
      ))}
      {v && (
        <div className="selectionEvidence">
          <strong>{v.accepted ? "对照复核通过" : "对照复核未通过"}</strong>
          {v.comparison ? (
            <small>
              本机逐组复算了两份程序。复核人看过对照结果，再选择算法并核对自检读数。
            </small>
          ) : (
            trials.inferred && (
              <small>
                依据 {trials.examples[0].witness.group} 的原表参考值{" "}
                {trials.examples[0].witness.expected} 选择实现，再核对主笔自检。
              </small>
            )
          )}
          <small>
            {by(v.role)} · 回件 #{v.receipt} · 程序 {v.proof.slice(0, 12)}
          </small>
          {Object.entries(v.traces as Record<string, string[]>).map(
            ([key, entry]) => (
              <p key={key}>
                {key}　{entry[0]}　自检读数 {entry[1]}
                {v.comparison?.[key] && (
                  <small>
                    开发组 {v.comparison[key].matched}/{v.comparison[key].total}{" "}
                    组相符。
                    {trials.examples[0].witness.group} 算得{" "}
                    {v.comparison[key].development}， 参考值{" "}
                    {trials.examples[0].witness.expected}，相差{" "}
                    {v.comparison[key].delta}。
                    {v.judgments?.[key] && (
                      <b>复核人判断{v.judgments[key]}。</b>
                    )}
                  </small>
                )}
              </p>
            ),
          )}
          <p>
            {v.record && v.record !== "暂缓" ? (
              "复核人原样引用「" + v.record + "」"
            ) : v.record === "暂缓" ? (
              "暂缓选择"
            ) : (
              <>
                选择 {v.choice ?? "缺失"}　回答 {v.value ?? "缺失"}
              </>
            )}
            {"　"}意见「{v.verdict}」
          </p>
          <small>
            {v.comparison && !v.accepted && v.verdict === "通过" && (
              <b>
                {v.disputed?.length
                  ? v.disputed.join("、") +
                    "的逐项判断与开发组证据不一致或不完整。"
                  : v.choice !== v.expected
                    ? "通过意见与开发组证据冲突。"
                    : "算法选对了，但回答与该算法的自检读数不符。"}
              </b>
            )}
            按主笔的测试，符合要求的是{v.expected}，结果为 {v.result}。
            {study.checked ? "之后另查留出组。" : "留出组未开启。"}
          </small>
        </div>
      )}
      <details>
        <summary>两份首答与返工记录</summary>
        {[trials.author, trials.critic, trials.revision]
          .filter(Boolean)
          .map((e: Row) => (
            <p key={e.receipt}>
              {by(e.role)} · 回件 #{e.receipt}　
              {e.reason ?? "检验误用「" + e.fault + "」　" + e.shape}
            </p>
          ))}
        <small>
          程序按成员的选择寻找能区分两种算法的输入。复核人核对两份工具结果，未提示哪份正确。
        </small>
      </details>
    </div>
  );
}

function TeamStudy({ team, run, study }: { team: Row; run: Row; study: Row }) {
  const entries: [string, Row | undefined][] = [
    ["主笔首答", team.author],
    ["独立首答", team.critic],
    ["返工", team.revision],
  ];
  const critic = team.challenge;
  const final = team.review;
  const calc = team.calculation;
  const by = (row: Row) =>
    run.events.find((e: Row) => e.id === row.receipt)?.name ??
    "席位 " + row.role;
  return (
    <div className="toolTeam">
      <strong>
        {team.credit ? "算法来源 · " + team.credit : "尚未确定算法"}
        {team.contrasts && (
          <small>两份首答均被推翻。候选算法由程序提出。</small>
        )}
      </strong>
      {entries.map(([title, item]) =>
        item ? (
          <div className="toolReading" key={title}>
            <div>
              {title}
              <small>
                {by(item)} · 回件 #{item.receipt}
              </small>
            </div>
            <div>
              <b>{item.formula}</b>
              {item.errors.length ? (
                <small>
                  {item.errors[0].group} 算得 {item.errors[0].value}，应为{" "}
                  {item.errors[0].expected}
                </small>
              ) : item.rule ? (
                <small>符合开发样例</small>
              ) : null}
            </div>
          </div>
        ) : null,
      )}
      {critic && (
        <div className="toolObjection">
          复查原稿 · {critic.status}
          <small>
            {by(critic)} · 回件 #{critic.receipt}
            {critic.value && critic.value !== critic.group ? (
              <span>
                　{critic.group} 算得 {critic.value}
              </span>
            ) : (
              ""
            )}
          </small>
        </div>
      )}
      {team.contrasts?.map((c: Row, index: number) => (
        <div
          key={c.receipt}
          className="selectionEvidence"
          role="group"
          aria-label={index ? "复核对照" : "主笔对照"}
        >
          <strong>
            {index ? "复核人" : "主笔"}核对 · {c.group} 参考值 {c.expected}
          </strong>
          <small>
            首答 #{c.choice} · 程序对照 #{c.request} → 回件 #{c.receipt}
          </small>
          <p>
            {c.inputs
              .map((row: string[]) => "(" + row.join(", ") + ")")
              .join("　")}
          </p>
          {c.readings.map((item: Row) => (
            <small key={item.formula}>
              {item.formula} 算得 {item.value}
            </small>
          ))}
          <p>
            <span>
              回件 #{c.selection}　<b>{c.selected}</b>{" "}
              <span className="toolVerdict">
                · {c.matched ? "符合参考值" : "未确认"}
              </span>
            </span>
          </p>
        </div>
      ))}
      {calc && (
        <div className="selectionEvidence">
          <strong>
            独立计算器 · {calc.independent ? "首答指定" : "看过源码后选择"}
          </strong>
          <small>
            复核选择 #{calc.selection}　{calc.formula}
          </small>
          {calc.receipt ? (
            <>
              <p>
                试算结果　<b>{calc.value ?? "无定义"}</b>
              </p>
              <small>
                请求 #{calc.request} → 回件 #{calc.receipt} ·{" "}
                {calc.matches ? "与源码一致" : "与程序不符"}
              </small>
            </>
          ) : (
            <small>没有可执行的算法，未派给计算器。</small>
          )}
        </div>
      )}
      {final && (
        <div className="selectionEvidence">
          <strong>{final.accepted ? "末稿试算通过" : "末稿未获放行"}</strong>
          <small>
            {by(final)} · 回件 #{final.receipt} · 程序{" "}
            {final.proof.slice(0, 12)}
          </small>
          <p>
            另算一组　
            {final.input
              .map((values: string[]) => "(" + values.join(", ") + ")")
              .join("　")}
          </p>
          <p>
            回答 {final.value ?? "缺失"}　程序算得 {final.expected}
            <span className="toolVerdict">　意见「{final.verdict}」</span>
          </p>
          <small>
            按 {study.header.slice(1, -1).join("、")} 排列。复核人在{" "}
            {final.choices.length} 个结果和暂缓中选择。
            {calc && "使用了计算器。"}
            {study.checked ? "采纳后另查留出组。" : "留出组未开启。"}
          </small>
        </div>
      )}
      <details>
        <summary>分工与执行顺序</summary>
        <ol>
          {team.graph.map((step: Row, i: number) => (
            <li key={i}>
              {step.job} · {step.role ? "席位 " + step.role : "本机程序"}
              {(i === 3 && !critic) ||
              (i === 5 && !team.revision) ||
              (i >= 6 && !final && !calc) ||
              (i === 8 && !study.checked)
                ? "（未执行）"
                : ""}
            </li>
          ))}
        </ol>
        <small>
          两份首答互不可见。G1
          起按样例有答案组的首次出现顺序编号。新输入核对只验证本次选择。
        </small>
      </details>
    </div>
  );
}

function Evidence({ row }: { row: Row }) {
  const value = row.reading ?? row.value ?? "分母为零";
  const mismatch = row.target !== null && row.target !== row.value;
  return (
    <div className="toolReading">
      <div>
        <strong>{row.name}</strong>
        <small>
          {row.stage === "待算" && row.value !== null ? "新输入" : row.stage} ·
          第 {row.lines.join("、")} 行
        </small>
      </div>
      <div>
        <b>{value}</b>
        {row.target === null ? (
          <small>无参考值</small>
        ) : mismatch ? (
          <small>原表为 {row.target}</small>
        ) : (
          <small>与原表相符</small>
        )}
      </div>
    </div>
  );
}

function CandidateComparison({ result }: { result: Row }) {
  const counts = result.reserved;
  return (
    <div className="selectionEvidence">
      <strong>与原工具 #{result.origin} 对照</strong>
      <div>
        原版用{result.previous}，候选用{result.candidate}。
      </div>
      <p>
        留出组修正 {counts.corrected} 组，保持正确 {counts.retained} 组， 退步{" "}
        {counts.regressed} 组，未解决 {counts.unresolved} 组。
      </p>
      <details>
        <summary>查看新依据 #{result.source} 的逐组结果</summary>
        {result.observations.map((row: Row) => (
          <div key={row.lines.join("-")}>
            {row.stage}第 {row.lines.join("、")} 行　原值{" "}
            {row.original ?? "无定义"}　候选 {row.candidate ?? "无定义"}　参考{" "}
            {row.reference}
          </div>
        ))}
      </details>
      <small>本次核对未启用候选，也未替换原工具。</small>
    </div>
  );
}

export function GroupTool({
  run,
  save,
}: {
  run: Row;
  save: (archive: boolean) => void;
}) {
  const r = run.group_result;
  const a = run.artifact;
  const live = run.status === "running";
  const current = run.events.at(-1)?.stage;
  const pending =
    r?.observations?.filter((row: Row) => row.target === null) ?? [];
  const errors =
    r?.observations?.filter(
      (row: Row) =>
        row.value === null || (row.target !== null && row.value !== row.target),
    ) ?? [];
  return (
    <section className="selectionResult groupTool" aria-label="分组工具">
      <div className="missionMeta" role="status">
        <strong>
          {live
            ? (current ??
              (run.limit === 4 ? "正在核对两份测试" : "正在安排独立提案"))
            : a
              ? run.reuse
                ? "已用原程序计算"
                : r?.comparison
                  ? "候选工具已通过本表核对"
                  : r?.transfer
                    ? "借入方法已通过本项目核验"
                    : "工具已通过留出核对"
              : run.status === "superseded"
                ? run.code === "group_runtime"
                  ? "历史工具依赖不完整"
                  : "分组原件已更新"
                : r?.question
                  ? "还需要一组样例"
                  : "尚未交付工具"}
        </strong>
        <span>
          {run.limit
            ? (run.subscription
                ? "ChatGPT 团队 · 已调用 "
                : "本机团队 · 已调用 ") +
              run.calls +
              " / " +
              run.limit +
              " 次"
            : run.reuse
              ? "本机复用 · 未调用模型"
              : "本机生成 · 未调用模型"}
        </span>
      </div>
      <p>
        #{run.id}　{run.goal}
      </p>
      {!r ? (
        <p>
          {live
            ? run.limit === 4
              ? "两位成员独立设计测试，重复时返工一次。对照实际计算结果，复核通过才开启留出。"
              : "独立首答、交叉核查、按需返工。末稿另算一组新输入，通过后再开启留出组。"
            : run.reason}
        </p>
      ) : (
        <>
          {a && (
            <div className="selectionEvidence">
              <small>
                按{r.header[0]}计算{r.header.at(-1)}
              </small>
              <div>
                <strong>{r.formula}</strong>
              </div>
              {run.reuse ? (
                <>
                  <small>
                    来自任务 #{run.reuse.origin} · 程序 {r.proof.slice(0, 12)} ·
                    沿用 {run.reuse.tests} 组自检
                    {run.reuse.member_tests ? "，含成员设计的两组测试" : ""}
                  </small>
                  <p>{r.message}</p>
                </>
              ) : r.transfer ? (
                <small>
                  借入计算规则，按本表重新生成程序。{r.transfer.tested}{" "}
                  组用于筛选，另有 {r.transfer.reserved} 组通过独立核对。
                  仅适用于本项目当前口径，不转借给其他项目。
                </small>
              ) : (
                <small>
                  用 {r.development} 组开发，通过 {r.reserved}{" "}
                  组留出核对。仅验证了本表，尚未验证跨项目适用性。
                </small>
              )}
            </div>
          )}
          {!a && <p>{r.message}</p>}
          {r.comparison && <CandidateComparison result={r.comparison} />}
          {r.team && <TeamStudy team={r.team} run={run} study={r} />}
          {r.trials && <TrialStudy trials={r.trials} run={run} study={r} />}
          {errors.map((row: Row) => (
            <Evidence key={row.name} row={row} />
          ))}
          {a &&
            pending.map((row: Row) => <Evidence key={row.name} row={row} />)}
          {r.question && (
            <div className="selectionEvidence">
              <strong>哪种算法适合你的数据？</strong>
              <p>
                用下面的数值试算一组。若这种输入有实际意义，请在原表最后两个有答案组之前补入这一组，并附上正确结果。
              </p>
              <pre>
                {r.header.join(",")}
                {"\n"}
                {r.question.rows
                  .map((row: string[]) => ["补充组", ...row, ""].join(","))
                  .join("\n")}
              </pre>
              {r.question.options.map((t: Row) => (
                <p key={t.label}>
                  {t.label}　<strong>{t.value}</strong>
                </p>
              ))}
              <small>这只是能区分两种算法的例子，其他可能性仍需排查。</small>
            </div>
          )}
          {a && (
            <div className="missionActions">
              <button onClick={() => save(true)}>
                <Download size={14} /> 下载工具包
              </button>
              <button onClick={() => save(false)}>下载核对报告</button>
            </div>
          )}
          {r.history.length > 0 && (
            <details>
              <summary>依据哪些反例修改算法</summary>
              <p>
                允许的运算可组成 {r.count}{" "}
                种规则。先比较简单规则，参考值全程不作为输入列。
              </p>
              {r.history.map((step: Row, i: number) => (
                <div className="selectionEvidence" key={i}>
                  <strong>{step.formula}</strong>
                  <div>
                    {step.counter
                      ? step.counter.group +
                        "组算得 " +
                        (step.counter.predicted ?? "无定义") +
                        "，原表为 " +
                        step.counter.reference +
                        "。已排除。"
                      : r.state === "ambiguous"
                        ? "仍有多种算法同样符合。"
                        : "已固定程序，按源码中的计算式另行复算。"}
                  </div>
                </div>
              ))}
            </details>
          )}
          {r.observations && (
            <details>
              <summary>逐组核对原始行</summary>
              {r.observations.map((row: Row) => (
                <Evidence key={row.name} row={row} />
              ))}
            </details>
          )}
          {a && (
            <details>
              <summary>查看 Python 源码与用法</summary>
              <p>
                解压后在命令提示符运行 <code>python -I tool.py --check</code>{" "}
                进行自检。再用 <code>python -I tool.py &lt; example.csv</code>{" "}
                比较示例结果。工具包包含这次的分组名称和结果，源码只保留表头和合成自检样例。
              </p>
              <pre>{a.source}</pre>
            </details>
          )}
        </>
      )}
    </section>
  );
}
