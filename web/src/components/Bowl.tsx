import { useCallback, useEffect, useRef, useState } from "react";
import { bowlFor } from "../lib/pantry";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * The ingredient, in a small brass bowl. It fills when its card is pointed at, or when `pour` turns true.
 * The moving picture is only fetched the first time it is needed.
 */
export function Bowl({ name, size = 56, pour = false }: { name: string | null; size?: number; pour?: boolean }) {
  const key = bowlFor(name);
  const root = useRef<HTMLSpanElement>(null);
  const [run, setRun] = useState(0);
  const start = useCallback(() => {
    if (calm()) return;
    const sheet = new Image();
    sheet.src = `/food/${key}-pour.webp`;
    sheet.decode().then(() => setRun((n) => n + 1), () => {}); // without it, the still picture stays
  }, [key]);

  useEffect(() => { if (pour) start(); }, [pour, start]);
  useEffect(() => {
    const card = root.current?.closest<HTMLElement>("[data-pours]");
    if (!card) return;
    const enter = (event: PointerEvent) => { if (event.pointerType === "mouse") start(); };
    card.addEventListener("pointerenter", enter);
    card.addEventListener("focusin", start);
    return () => {
      card.removeEventListener("pointerenter", enter);
      card.removeEventListener("focusin", start);
    };
  }, [start]);

  return (
    <span ref={root} className="bowl" style={{ width: size, height: size }} aria-hidden="true">
      <img draggable={false} src={`/food/${key}.webp`} width={size} height={size} alt="" loading="lazy" className={run ? "hidden-still" : undefined} />
      {run > 0 && <span key={run} className="bowl-pour" style={{ backgroundImage: `url(/food/${key}-pour.webp)` }}
        onAnimationEnd={() => setRun(0)} />}
    </span>
  );
}
