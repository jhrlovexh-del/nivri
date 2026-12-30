/** A local API record. Fields depend on its event type. */
export type Row = Record<string, any>;

export const modes: Record<string, string> = {
  core: "本人练习",
  collab: "共同完成",
  routine: "自动处理",
};
