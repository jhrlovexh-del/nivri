export const jobLabels: Record<string, string> = {
  ready: "待领取",
  claimed: "已领取，待答复",
  format_error: "回信格式未通过",
  expired: "已超时",
  cancelled: "已撤回",
  failed: "执行失败",
  stale: "依据已变化，原授权失效",
  disputed: "来源待核对",
  closed: "已结束",
  submitted: "已答复，待独立复核",
  fail: "复核未通过",
  pass: "复核通过，待本人验收",
  unknown: "复核证据不足",
  accepted: "本人已验收",
};

export const phaseLabels: Record<string, string> = {
  ready: "待生成草稿",
  draft: "仅有草稿 · 待本人确认",
  ack: "已登记受理 · 待运行凭据",
  running: "已登记运行 · 待取回",
  done: "已人工取回",
  failed: "人工登记失败",
};
export const runLabels: Record<string, string> = {
  running: "生成中",
  succeeded: "待核实",
  incomplete: "达到输出上限",
  failed: "执行失败",
  cancelled: "已取消",
  stale: "版本已变更",
  interrupted: "执行中断",
};
