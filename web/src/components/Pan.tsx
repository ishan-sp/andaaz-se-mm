import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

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
 * Cooks as the page scrolls past `track`. The first picture shows at once. The others load when the page is quiet,
 * spread out at first, so early scrolling already works.
 */
export function PanScroll({ track }: { track: RefObject<HTMLElement | null> }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const target = canvas.current!;
    const pen = target.getContext("2d")!;
    const phone = small();
    const step = phone ? 2 : 1;
    const pictures = new Map<number, HTMLImageElement>();
    let gone = false;
    let shown = -1;
    let drawn = "";
    let frame = 0;
    let intro = 0; // the ghee drops in by itself, to show that the pan is alive
    const began = performance.now();

    const fit = () => {
      const size = Math.min(Math.round(target.clientWidth * Math.min(devicePixelRatio, 2)), phone ? 560 : 880);
      if (target.width !== size) { target.width = target.height = size; drawn = ""; }
    };
    const nearest = (n: number) => {
      for (let d = 0; d <= last; d += 1) {
        const picture = pictures.get(n - d) ?? pictures.get(n + d);
        if (picture) return picture;
      }
    };
    const tick = () => {
      frame = 0;
      const box = track.current?.getBoundingClientRect();
      if (!box || gone) return;
      const p = Math.min(Math.max(-box.top / (box.height - innerHeight), 0), 1);
      intro = Math.min((performance.now() - began - 500) / 1000, 1);
      const want = Math.max(p * last, intro > 0 ? 15 * intro : 0);
      shown = shown < 0 ? want : shown + (want - shown) * 0.22; // a little weight behind the scroll
      const picture = nearest(Math.round(shown / step) * step);
      if (picture && picture.src !== drawn) {
        drawn = picture.src;
        pen.clearRect(0, 0, target.width, target.height);
        pen.drawImage(picture, 0, 0, target.width, target.height);
      }
      if (Math.abs(want - shown) > 0.05 || intro < 1) frame = requestAnimationFrame(tick);
    };
    const wake = () => { frame ||= requestAnimationFrame(tick); };

    const order: number[] = [];
    for (const gap of [16, 8, 4, 2, 1]) {
      for (let n = 0; n <= last; n += gap) if (n % step === 0 && !order.includes(n)) order.push(n);
    }
    const fetchNext = async () => {
      while (order.length && !gone) {
        const n = order.shift()!;
        const picture = new Image();
        picture.src = file(n, phone);
        await picture.decode().then(() => { pictures.set(n, picture); drawn = ""; wake(); if (n === 0) setReady(true); }, () => {});
      }
    };
    void Promise.all(Array.from({ length: 6 }, fetchNext));

    fit();
    const resize = new ResizeObserver(() => { fit(); wake(); });
    resize.observe(target);
    addEventListener("scroll", wake, { passive: true });
    wake();
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      resize.disconnect();
      removeEventListener("scroll", wake);
    };
  }, [track]);

  return <canvas ref={canvas} className={`pan-canvas ${ready ? "ready" : ""}`} aria-hidden="true" />;
}
