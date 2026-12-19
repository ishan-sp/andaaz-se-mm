import { useEffect, useRef } from "react";

const cell = 68;
const reach = 270;
/** What lies behind the window: chilli, leaf, rose, saffron, cream, brinjal. */
const spices = ["196 52 30", "92 138 52", "226 120 140", "236 130 20", "255 248 226", "112 66 110", "255 248 226"];

/** One cell of a carved window: an eight-pointed star that turns and opens when light falls on it. */
function star(pen: CanvasRenderingContext2D, x: number, y: number, size: number, turn: number) {
  pen.beginPath();
  for (let k = 0; k < 16; k += 1) {
    const a = turn + k * Math.PI / 8;
    const r = k % 2 ? size * 0.62 : size;
    pen[k ? "lineTo" : "moveTo"](x + r * Math.cos(a), y + r * Math.sin(a));
  }
  pen.closePath();
}

/**
 * A jaali, the carved lattice of an Indian window, behind the page. The stars near the pointer turn and light up, a tap
 * sends a ring through them, and a slow wave passes now and then, so it is alive on a phone too. It only draws while
 * something is moving.
 */
export function Jaali({ tone }: { tone: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const paint = useRef(() => {});
  useEffect(() => paint.current(), [tone]);
  useEffect(() => {
    const target = canvas.current!;
    const host = target.parentElement!;
    const pen = target.getContext("2d")!;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let [width, height, columns, rows] = [0, 0, 0, 0];
    let light = new Float32Array(0);
    let pointer: { x: number; y: number } | undefined;
    let rings: { x: number; y: number; born: number; strength: number }[] = [];
    let frame = 0;
    let seen = true;

    const draw = () => {
      pen.clearRect(0, 0, width, height);
      pen.lineWidth = 1.2;
      for (let r = 0; r < rows; r += 1) for (let c = 0; c < columns; c += 1) {
        const on = light[r * columns + c];
        const x = c * cell;
        const y = r * cell;
        star(pen, x, y, cell * (0.47 + 0.09 * on), on * Math.PI / 4);
        pen.strokeStyle = `rgb(60 24 0 / ${0.09 + 0.12 * on})`;
        pen.stroke();
        if (on > 0.02) {
          pen.fillStyle = `rgb(${spices[(r * 5 + c * 3 + r * c) % spices.length]} / ${0.8 * on})`;
          pen.fill();
          star(pen, x, y, cell * 0.24 * on, -on * Math.PI / 2);
          pen.fillStyle = `rgb(255 250 235 / ${0.75 * on})`;
          pen.fill();
        }
      }
    };
    const tick = (now: number) => {
      frame = 0;
      rings = rings.filter((ring) => now - ring.born < 2600);
      let moving = rings.length > 0;
      for (let r = 0; r < rows; r += 1) for (let c = 0; c < columns; c += 1) {
        const x = c * cell;
        const y = r * cell;
        let goal = 0;
        if (pointer) goal = Math.max(0, 1 - Math.hypot(x - pointer.x, y - pointer.y) / reach) ** 1.3;
        for (const ring of rings) {
          const age = (now - ring.born) / 2600;
          const off = Math.abs(Math.hypot(x - ring.x, y - ring.y) - age * Math.max(width, height));
          goal = Math.max(goal, Math.max(0, 1 - off / 120) * (1 - age) * ring.strength);
        }
        const n = r * columns + c;
        const step = (goal - light[n]) * (goal > light[n] ? 0.2 : 0.055);
        if (Math.abs(step) > 0.0008) { light[n] += step; moving = true; } else light[n] = goal;
      }
      draw();
      if (moving && seen) frame = requestAnimationFrame(tick);
    };
    const wake = () => { if (!calm && seen) frame ||= requestAnimationFrame(tick); };
    paint.current = draw;

    const size = new ResizeObserver(() => {
      [width, height] = [host.clientWidth, host.clientHeight];
      const sharp = Math.min(devicePixelRatio, 1.5); // thin lines gain nothing from more, and weak laptops lose speed
      target.width = width * sharp;
      target.height = height * sharp;
      pen.setTransform(sharp, 0, 0, sharp, 0, 0);
      columns = Math.ceil(width / cell) + 1;
      rows = Math.ceil(height / cell) + 1;
      light = new Float32Array(columns * rows);
      draw();
    });
    size.observe(host);
    const sight = new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; wake(); });
    sight.observe(host);
    const place = (event: PointerEvent) => {
      const box = host.getBoundingClientRect();
      return { x: event.clientX - box.left, y: event.clientY - box.top };
    };
    const move = (event: PointerEvent) => { if (event.pointerType === "mouse") { pointer = place(event); wake(); } };
    const leave = () => { pointer = undefined; wake(); };
    const tap = (event: PointerEvent) => { rings.push({ ...place(event), born: performance.now(), strength: 0.9 }); wake(); };
    const wave = () => { if (!document.hidden) { rings.push({ x: width * 0.72, y: height * 0.5, born: performance.now(), strength: 0.3 }); wake(); } };
    host.addEventListener("pointermove", move);
    host.addEventListener("pointerleave", leave);
    host.addEventListener("pointerdown", tap);
    const first = setTimeout(wave, 700);
    const waves = setInterval(wave, 9000);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(first);
      clearInterval(waves);
      size.disconnect();
      sight.disconnect();
      host.removeEventListener("pointermove", move);
      host.removeEventListener("pointerleave", leave);
      host.removeEventListener("pointerdown", tap);
    };
  }, []);
  return <canvas ref={canvas} className="jaali-canvas" aria-hidden="true" />;
}
