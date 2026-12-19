import { useEffect, useRef } from "react";
import type { PointerEvent } from "react";
import type { Board } from "../lib/making";

/** Where one picture wants to be: its centre, its width and how solid it is. Higher `z` is drawn later. */
export interface Place { x: number; y: number; w: number; a: number; z?: number; ring?: string; turn?: number }

export interface Scene {
  /** `n` counts the frames of the board, then the extra ones. `now` is seconds since the scene began. */
  place: (n: number, now: number) => Place;
  /** More pictures, as frame numbers, for frames that are needed twice. */
  extra?: number[];
  under?: (ctx: CanvasRenderingContext2D, now: number) => void;
  over?: (ctx: CanvasRenderingContext2D, now: number) => void;
  /** Keeps drawing for this many seconds. Otherwise it stops as soon as everything has landed. */
  lasts?: number;
}

interface Sprite { x: number; y: number; w: number; a: number; turn: number }

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The video's own frames, drawn from one picture. When the scene changes, each one flies to its new place. */
export function Reel({ image, board, width, height, scene, onFrame, onTurn }: {
  image: HTMLImageElement | undefined; board: Board; width: number; height: number; scene: Scene;
  /** A frame was tapped. */
  onFrame?: (frame: number) => void;
  /** Dragged sideways and down, in pixels. */
  onTurn?: (dx: number, dy: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const sprites = useRef<Sprite[]>([]);
  const wanted = useRef<Place[]>([]);
  const began = useRef(0);
  const down = useRef<{ x: number; y: number; moved: boolean }>(undefined);
  const base = board.times.length;
  const last = useRef<Scene>(undefined);

  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx || !width || !height) return;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    canvas.current!.width = Math.round(width * dpr);
    canvas.current!.height = Math.round(height * dpr);
    const total = base + (scene.extra?.length ?? 0);
    const list = sprites.current;
    const fresh = !list.length;
    const jump = still();
    if (last.current !== scene) began.current = performance.now();
    last.current = scene;
    for (let n = 0; n < total; n += 1) {
      const from = n < base ? undefined : list[scene.extra![n - base]]; // a second copy leaves from the first
      if (!list[n]) list[n] = from ? { ...from } : { x: width / 2, y: height * 0.4, w: 8, a: 0, turn: 0 };
      else if (from && list[n].a < 0.02) Object.assign(list[n], from);
    }
    list.length = Math.max(total, base);
    const ratio = board.height / board.width;
    let before = performance.now();
    let handle = 0;

    const draw = (time: number) => {
      const now = (time - began.current) / 1000;
      const step = Math.min(0.05, (time - before) / 1000);
      before = time;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      scene.under?.(ctx, jump ? 99 : now);
      let moving = false;
      const places: Place[] = [];
      for (let n = 0; n < total; n += 1) {
        const to = scene.place(n, jump ? 99 : now);
        const at = list[n];
        places[n] = to;
        // Neighbours leave one after another, so a change reads as a wave and not as a jump.
        const wait = fresh ? 0 : ((n < base ? n / base : (n - base) / Math.max(total - base, 1)) * 0.45);
        const pull = jump ? 1 : now < wait ? 0 : 1 - Math.exp(-step * 6.5);
        at.x += (to.x - at.x) * pull;
        at.y += (to.y - at.y) * pull;
        at.w += (to.w - at.w) * pull;
        at.a += (to.a - at.a) * pull;
        at.turn += ((to.turn ?? 0) - at.turn) * pull;
        if (now < wait || Math.abs(to.x - at.x) + Math.abs(to.y - at.y) + Math.abs(to.w - at.w) > 0.4 || Math.abs(to.a - at.a) > 0.01) moving = true;
      }
      wanted.current = places;
      if (image) {
        const order = places.map((_, n) => n).sort((a, b) => (places[a].z ?? 0) - (places[b].z ?? 0) || a - b);
        for (const n of order) {
          const at = list[n];
          if (at.a < 0.015 || at.w < 2) continue;
          const frame = n < base ? n : scene.extra![n - base];
          const h = at.w * ratio;
          ctx.globalAlpha = Math.min(1, at.a);
          ctx.save();
          ctx.translate(at.x, at.y);
          if (at.turn) ctx.rotate(at.turn);
          if (at.w > 56) {
            ctx.beginPath();
            ctx.roundRect(-at.w / 2, -h / 2, at.w, h, Math.min(9, at.w * 0.06));
            ctx.clip();
          }
          ctx.drawImage(image, (frame % board.across) * board.width, Math.floor(frame / board.across) * board.height,
            board.width, board.height, -at.w / 2, -h / 2, at.w, h);
          ctx.restore();
          const ring = places[n].ring;
          if (ring) {
            ctx.strokeStyle = ring;
            ctx.lineWidth = 3;
            ctx.beginPath();
            ctx.roundRect(at.x - at.w / 2 - 1.5, at.y - h / 2 - 1.5, at.w + 3, h + 3, Math.min(10, at.w * 0.07));
            ctx.stroke();
          }
        }
        ctx.globalAlpha = 1;
      }
      scene.over?.(ctx, jump ? 99 : now);
      if (!jump && (moving || now < (scene.lasts ?? 0))) handle = requestAnimationFrame(draw);
    };
    handle = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(handle);
  }, [scene, image, width, height, board, base]);

  const hit = (event: PointerEvent) => {
    const box = canvas.current!.getBoundingClientRect();
    const x = event.clientX - box.left;
    const y = event.clientY - box.top;
    const ratio = board.height / board.width;
    let best = -1;
    sprites.current.forEach((s, n) => {
      if (s.a > 0.25 && Math.abs(x - s.x) < s.w / 2 && Math.abs(y - s.y) < (s.w * ratio) / 2
        && (best < 0 || (wanted.current[n]?.z ?? 0) >= (wanted.current[best]?.z ?? 0))) best = n;
    });
    return best < 0 ? undefined : best < base ? best : last.current?.extra?.[best - base];
  };

  return (
    <canvas ref={canvas} className={`reel ${onTurn ? "turns" : ""}`} aria-hidden="true"
      onPointerDown={(event) => {
        down.current = { x: event.clientX, y: event.clientY, moved: false };
        if (onTurn) event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        const from = down.current;
        if (!from) {
          if (event.pointerType === "mouse" && !onTurn) event.currentTarget.style.cursor = hit(event) === undefined ? "" : "pointer";
          return;
        }
        const [dx, dy] = [event.clientX - from.x, event.clientY - from.y];
        if (!from.moved && Math.hypot(dx, dy) < 5) return;
        down.current = { x: event.clientX, y: event.clientY, moved: true };
        onTurn?.(dx, dy);
      }}
      onPointerUp={(event) => {
        const from = down.current;
        down.current = undefined;
        if (!from || from.moved) return;
        const frame = hit(event);
        if (frame !== undefined) onFrame?.(frame);
      }}
      onPointerCancel={() => { down.current = undefined; }} />
  );
}
