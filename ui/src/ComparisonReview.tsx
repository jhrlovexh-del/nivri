import type { Row } from "./types";

const maxSevere = 1_000_000_000;

function scoreNumber(value: unknown, label: string, max: number) {
  const digits = typeof value === "string" ? value.trim() : "";
  if (!/^\d+$/.test(digits) || Number(digits) > max)
    throw Error(`${label}请填 0 至 ${max} 的整数。`);
  return Number(digits);
}

export function comparisonScore(form: Row): Row {
  if (form.result === "unknown") return { ungraded: true };
  if (form.result !== "pass" && form.result !== "fail")
    throw Error("请先选择复核结果。");
  if (form.grading === "ungraded") return { ungraded: true };
  if (form.grading !== "scored") throw Error("请选择原件是否有评分。");
  return {
    assessment: {
      quality: scoreNumber(form.quality, "质量分", 100),
      severe: scoreNumber(form.severe, "严重错误数", maxSevere),
    },
  };
}

export function comparisonIdentity(comparison: Row): string {
  const { name, role, seat } = comparison;
  return [
    name || "姓名未记录",
    role == null ? "成员编号未知" : `成员 #${role}`,
    seat == null ? "任职记录未知" : `任职记录 #${seat}`,
  ].join(" · ");
}

export function comparisonGrade(review: Row): string {
  if (!review?.assessment) return "未评分";
  const { quality, severe } = review.assessment;
  if (
    !Number.isInteger(quality) ||
    quality < 0 ||
    quality > 100 ||
    !Number.isInteger(severe) ||
    severe < 0 ||
    severe > maxSevere
  )
    return "评分记录无效";
  return `质量 ${quality} 分 · 严重错误 ${severe} 项`;
}

export function ComparisonReview({
  comparison,
  form,
  change,
}: {
  comparison: Row;
  form: Row;
  change: (key: string, value: string) => void;
}) {
  return (
    <div style={{ overflowWrap: "anywhere" }}>
      <p>质量下限 {comparison.floor} 分，严重错误须为 0 项。请照原件填写。</p>
      {comparison.blocked ? (
        <p role="alert" className="error">
          {comparison.blocked}
        </p>
      ) : form.result === "unknown" ? (
        <p role="status">证据不足，本轮记为未评分。</p>
      ) : form.result === "pass" || form.result === "fail" ? (
        <>
          <label>
            原件评分
            <select
              name="grading"
              aria-label="原件评分"
              value={form.grading ?? ""}
              onChange={(e) => change("grading", e.target.value)}
              required
            >
              <option value="" disabled>
                请选择
              </option>
              <option value="scored">原件有评分</option>
              <option value="ungraded">原件未评分</option>
            </select>
          </label>
          {form.grading === "scored" && (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(2,minmax(0,1fr))",
                gap: 12,
              }}
            >
              <label style={{ gridTemplateColumns: "minmax(0,1fr)" }}>
                质量分
                <input
                  name="quality"
                  inputMode="numeric"
                  placeholder="0 至 100"
                  value={form.quality ?? ""}
                  onChange={(e) => change("quality", e.target.value)}
                  required
                />
              </label>
              <label style={{ gridTemplateColumns: "minmax(0,1fr)" }}>
                严重错误数
                <input
                  name="severe"
                  inputMode="numeric"
                  placeholder="非负整数"
                  value={form.severe ?? ""}
                  onChange={(e) => change("severe", e.target.value)}
                  required
                />
              </label>
            </div>
          )}
          {form.grading === "ungraded" && (
            <p role="status">保留本轮未评分记录，整批净收益仍为未知。</p>
          )}
        </>
      ) : (
        <p role="status">请先选择复核结果。</p>
      )}
    </div>
  );
}
