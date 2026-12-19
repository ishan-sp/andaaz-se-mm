import { useEffect, useRef } from "react";
import corners from "../lib/packet.json";
import type { Picture } from "../lib/pantry";

const frames = 36;
const across = 6;
const perSecond = 18;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// A sheet is one picture holding all 36 frames, made in advance, so a weak laptop only has to copy a square out of it.
// The last few stay decoded: going back a step should not fetch or decode again.
const sheets = new Map<string, Promise<HTMLImageElement>>();
function sheet(src: string) {
  const known = sheets.get(src);
  if (known) return known;
  const picture = new Image();
  picture.src = `${src}-sheet.webp`;
  const ready = picture.decode().then(() => picture);
  ready.catch(() => sheets.delete(src));
  sheets.set(src, ready);
  if (sheets.size > 8) sheets.delete(sheets.keys().next().value!);
  return ready;
}
/** Fetches what a coming step needs, so it moves the moment it is wanted. */
export const prepare = (picture: Picture) => { if (!calm()) void sheet(picture.src).catch(() => {}); };

/** Puts the printed name on the packet's label, which tips and tilts with it. */
function print(element: HTMLElement | null, frame: number, size: number) {
  if (!element) return;
  const [[bx, by], , [rx, ry], [x, y]] = corners[Math.min(frame, corners.length - 1)];
  element.style.transform = `matrix(${(rx - x) * size / 100}, ${(ry - y) * size / 100}, ${(bx - x) * size / 80}, ${(by - y) * size / 80}, ${x * size}, ${y * size})`;
}

/** One rendered movement: something going in, or something being done. Change `run` to play it again. */
export function Moving({ picture, size, run = 0, still = false }: { picture: Picture; size: number; run?: number | string; still?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const { src, label: name, loop } = picture;

  useEffect(() => {
    print(label.current, frames - 1, size);
    const target = canvas.current!;
    target.hidden = true;
    image.current!.style.visibility = "";
    if (still || calm()) return;
    let frame = 0;
    let gone = false;
    sheet(src).then((all) => {
      if (gone) return;
      const side = all.naturalWidth / across;
      const sharp = Math.min(side, Math.round(size * Math.min(devicePixelRatio, 2)));
      target.width = target.height = sharp;
      const pen = target.getContext("2d")!;
      let shown = -1;
      const began = performance.now();
      const tick = (now: number) => {
        const n = Math.floor((now - began) / 1000 * perSecond);
        const at = loop ? n % (frames - 1) : Math.min(n, frames - 1);
        if (at !== shown) {
          shown = at;
          pen.clearRect(0, 0, sharp, sharp);
          pen.drawImage(all, at % across * side, Math.floor(at / across) * side, side, side, 0, 0, sharp, sharp);
          print(label.current, at, size);
          target.hidden = false;
          if (image.current) image.current.style.visibility = "hidden";
        }
        if (loop || n < frames) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    }, () => {}); // without it, the still picture stays
    return () => { gone = true; cancelAnimationFrame(frame); };
  }, [src, loop, size, run, still]);

  const longest = Math.max(...(name ?? "").split(/\s+/).map((w) => w.length), 4);
  return (
    <span className="moving" style={{ width: size, height: size }} aria-hidden="true">
      <img ref={image} src={`${src}.webp`} alt="" width={size} height={size} draggable={false} loading="lazy" />
      <canvas ref={canvas} hidden />
      {name && <span ref={label} className="packet-label" style={{ fontSize: Math.min(24, 158 / longest) }}>{name}</span>}
    </span>
  );
}
