import { useEffect, useRef } from "react";
import corners from "../lib/packet.json";
import type { Picture } from "../lib/pantry";

const frames = 25;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Puts the printed name on the packet's label, which tips and tilts with it. */
function print(element: HTMLElement | null, frame: number, size: number) {
  if (!element) return;
  const [[bx, by], , [rx, ry], [x, y]] = corners[frame];
  element.style.transform = `matrix(${(rx - x) * size / 100}, ${(ry - y) * size / 100}, ${(bx - x) * size / 80}, ${(by - y) * size / 80}, ${x * size}, ${y * size})`;
}

/** One rendered movement: something going in, or something being done. Change `run` to play it again. */
export function Moving({ picture, size, run = 0, still = false }: { picture: Picture; size: number; run?: number | string; still?: boolean }) {
  const strip = useRef<HTMLSpanElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const { src, label: name, loop } = picture;

  useEffect(() => {
    const show = (n: number) => {
      if (strip.current) strip.current.style.backgroundPosition = `${100 * n / (frames - 1)}% 0`;
      print(label.current, n, size);
    };
    if (strip.current) strip.current.style.backgroundImage = `url(${src}.webp)`;
    if (strip.current) strip.current.style.backgroundSize = "100% 100%";
    print(label.current, frames - 1, size);
    if (still || calm()) return;
    let frame = 0;
    let gone = false;
    const sheet = new Image();
    sheet.src = `${src}-pour.webp`;
    sheet.decode().then(() => {
      if (gone || !strip.current) return;
      strip.current.style.backgroundImage = `url(${sheet.src})`;
      strip.current.style.backgroundSize = `${frames * 100}% 100%`;
      const began = performance.now();
      const tick = (now: number) => {
        const n = (now - began) / (loop ? 80 : 72);
        show(loop ? Math.floor(n) % (frames - 1) : Math.min(Math.floor(n), frames - 1));
        if (loop || n < frames) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    }, () => {}); // without it, the still picture stays
    return () => { gone = true; cancelAnimationFrame(frame); };
  }, [src, loop, size, run, still]);

  const longest = Math.max(...(name ?? "").split(/\s+/).map((w) => w.length), 4);
  return (
    <span className="moving" style={{ width: size, height: size }} aria-hidden="true">
      <span ref={strip} className="strip-picture" />
      {name && <span ref={label} className="packet-label" style={{ fontSize: Math.min(24, 158 / longest) }}>{name}</span>}
    </span>
  );
}
