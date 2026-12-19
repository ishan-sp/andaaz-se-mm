import { useEffect, useRef, useState } from "react";

// 120 pictures rendered by web/art/halwa.py. Phones get every other one, smaller.
const last = 119;
const small = () => matchMedia("(max-width: 47.99rem)").matches;
const file = (n: number, phone: boolean) => `/pan/${phone ? "s" : "l"}/${String(n).padStart(3, "0")}.webp`;

/** One moment of the cooking, from 0 (empty) to 1 (finished). */
export function PanPicture({ at, className = "" }: { at: number; className?: string }) {
  const n = Math.round(Math.min(Math.max(at, 0), 1) * last / 2) * 2;
  return <img className={`pan-picture ${className}`} src={file(Math.min(n, last - 1), true)} width={560} height={560} alt="" />;
}

/**
 * Cooks the whole dish by itself, rests on the finished pan, then starts again. The first picture shows at once; the
 * others load spread out at first, so it can move early.
 */
export function PanPlay() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const target = canvas.current!;
    const pen = target.getContext("2d")!;
    const phone = small();
    const step = phone ? 2 : 1;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pictures = new Map<number, HTMLImageElement>();
    let gone = false;
    let shown = calm ? last : 0;
    let rested = 0;
    let drawn = "";
    let frame = 0;
    let before = 0;
    target.width = target.height = phone ? 560 : 880;

    const nearest = (n: number) => {
      for (let d = 0; d <= last; d += 1) {
        const picture = pictures.get(n - d) ?? pictures.get(n + d);
        if (picture) return picture;
      }
    };
    const tick = (now: number) => {
      frame = 0;
      if (gone) return;
      const passed = Math.min((now - (before || now)) / 1000, 0.1);
      before = now;
      if (!calm && pictures.size > 12) {
        if (shown < last) shown = Math.min(shown + passed * 13, last);
        else if ((rested += passed) > 4) [shown, rested] = [0, 0];
      }
      const picture = nearest(Math.round(shown / step) * step);
      if (picture && picture.src !== drawn) {
        drawn = picture.src;
        pen.clearRect(0, 0, target.width, target.height);
        pen.drawImage(picture, 0, 0, target.width, target.height);
      }
      if (!calm) frame = requestAnimationFrame(tick);
    };
    const wake = () => { frame ||= requestAnimationFrame(tick); };

    const order: number[] = [];
    if (calm) order.push(last);
    else for (const gap of [16, 8, 4, 2, 1]) {
      for (let n = 0; n <= last; n += gap) if (n % step === 0 && !order.includes(n)) order.push(n);
    }
    const fetchNext = async () => {
      while (order.length && !gone) {
        const n = order.shift()!;
        const picture = new Image();
        picture.src = file(n, phone);
        await picture.decode().then(() => { pictures.set(n, picture); drawn = ""; wake(); if (n === 0 || calm) setReady(true); }, () => {});
      }
    };
    void Promise.all(Array.from({ length: 6 }, fetchNext));
    return () => { gone = true; cancelAnimationFrame(frame); };
  }, []);

  return <canvas ref={canvas} className={`pan-canvas ${ready ? "ready" : ""}`} aria-hidden="true" />;
}
