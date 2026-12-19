import { useEffect, useRef, useState } from "react";
import { pictureFor } from "../lib/pantry";
import type { Picture } from "../lib/pantry";
import type { Amount } from "../lib/story";
import { Moving } from "./Moving";

/** An ingredient. It goes in when its card is pointed at, or when `pour` turns true. */
export function Bowl({ name, amount, picture, size = 56, pour = false }: {
  /** With how it was prepared, if that is known: "grated carrot". */
  name: string | null; amount?: Amount | null;
  /** Shown instead of the ingredient's own. */
  picture?: Picture; size?: number; pour?: boolean;
}) {
  const root = useRef<HTMLSpanElement>(null);
  const [run, setRun] = useState(0);
  useEffect(() => { if (pour) setRun((n) => n + 1); }, [pour]);
  useEffect(() => {
    const card = root.current?.closest<HTMLElement>("[data-pours]");
    if (!card) return;
    const start = () => setRun((n) => n + 1);
    const enter = (event: PointerEvent) => { if (event.pointerType === "mouse") start(); };
    card.addEventListener("pointerenter", enter);
    card.addEventListener("focusin", start);
    return () => {
      card.removeEventListener("pointerenter", enter);
      card.removeEventListener("focusin", start);
    };
  }, []);
  return <span ref={root} className="bowl"><Moving picture={picture ?? pictureFor(name, amount)} size={size} run={run} still={!run} /></span>;
}
