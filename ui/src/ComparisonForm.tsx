import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { ArrowLeft } from "lucide-react";
import {
  ownerRequest,
  OwnerReview,
  type Review,
  type ReviewPresentation,
} from "./Owner";
import type { Row } from "./types";
import "./comparisonForm.css";

export type EditProps = {
  token: string;
  close: (id?: number, check?: string) => void;
};

export function field(data: FormData, key: string) {
  const value = String(data.get(key) ?? "").trim();
  if (!value) throw Error("请填写完整的依据或时段，未知项不能填零。");
  return value;
}
export function integer(text: string, negative = false) {
  if (
    !(negative ? /^-?\d+$/ : /^\d+$/).test(text) ||
    !Number.isSafeInteger(Number(text))
  )
    throw Error("请用整数填写金额、编号和秒数。只有抵扣可以为负。");
  return Number(text);
}

export function ComparisonForm({
  token,
  close,
  build,
  present,
  onSaved,
  children,
}: EditProps & {
  build: (fields: FormData) => Row;
  present: (review: Review) => ReviewPresentation;
  onSaved?: (saved: Row) => void;
  children: ReactNode;
}) {
  const live = useRef(true);
  const top = useRef<HTMLButtonElement>(null);
  const [error, warn] = useState("");
  const [review, show] = useState<Review>();
  const [busy, wait] = useState(false);
  const session = { space: "personal", token };
  useEffect(() => {
    live.current = true;
    top.current?.focus();
    return () => {
      live.current = false;
    };
  }, []);
  async function check(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || review) return;
    warn("");
    try {
      const change = build(new FormData(e.currentTarget));
      wait(true);
      const draft = await ownerRequest(session, {
        op: "owner_preview",
        change,
      });
      if (!live.current) {
        await ownerRequest(session, {
          op: "owner_cancel",
          permit: draft.permit,
        }).catch(() => {});
        return;
      }
      show({ ...draft, change });
    } catch (err) {
      if (live.current) warn((err as Error).message);
    } finally {
      if (live.current) wait(false);
    }
  }
  return (
    <>
      <section
        className="deliveryLibrary ocShelf ocEdit"
        aria-label="核对登记内容"
      >
        <button
          type="button"
          className="small"
          ref={top}
          disabled={busy}
          onClick={() => close()}
        >
          <ArrowLeft size={15} /> 返回配对核对
        </button>
        <form autoComplete="off" onSubmit={check}>
          <fieldset disabled={busy || !!review}>{children}</fieldset>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <div className="ocButtons">
            <button type="button" disabled={busy} onClick={() => close()}>
              取消
            </button>
            <button
              className="primary"
              disabled={busy || !!review}
              type="submit"
            >
              {busy ? "核对中…" : "预览并核对"}
            </button>
          </div>
        </form>
      </section>
      {review && (
        <OwnerReview
          session={session}
          review={review}
          close={() => close()}
          edit={() => show(undefined)}
          presentation={present(review)}
          send={async (cmd) => {
            const saved = await ownerRequest(session, cmd);
            if (!live.current) return;
            if (onSaved) onSaved(saved);
            else close(saved.id, saved.check);
          }}
        />
      )}
    </>
  );
}
