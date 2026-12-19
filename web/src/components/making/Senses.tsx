import { useMemo, useRef, useState } from "react";
import { count, fit, framesOf, hitsOf, nearest } from "../../lib/making";
import type { Making, Mention } from "../../lib/making";
import { timecode } from "../../lib/story";
import type { Place, Scene } from "../Reel";
import { CARROT, cast, GONE, HALDI, INK, LINE, percent, spell, strip, useAct } from "./room";
import type { Room } from "./room";

const FRONT = { z: 1000 };

function bars(ctx: CanvasRenderingContext2D, values: number[], x: number, y: number, w: number, h: number, shown: number, color: string) {
  const step = w / values.length;
  ctx.fillStyle = color;
  ctx.beginPath();
  for (let k = 0; k < values.length * shown; k += 1) {
    const tall = Math.max(1.5, values[k] * h);
    ctx.rect(x + k * step, y - tall / 2, Math.max(1, step - 1), tall);
  }
  ctx.fill();
}

function curve(ctx: CanvasRenderingContext2D, values: number[], x: number, y: number, w: number, h: number, shown: number) {
  const step = w / Math.max(values.length - 1, 1);
  const until = Math.max(1, Math.floor(values.length * shown));
  ctx.beginPath();
  ctx.moveTo(x, y);
  for (let k = 0; k < until; k += 1) ctx.lineTo(x + k * step, y - values[k] * h);
  ctx.lineTo(x + (until - 1) * step, y);
  ctx.closePath();
  ctx.fillStyle = "rgb(248 191 41 / 0.45)";
  ctx.fill();
}

/** Pictures on a spiral, sound and change below. Moving along the bottom brings that moment to the front. */
export function Apart(room: Room) {
  const { made, w, h } = room;
  const [at, setAt] = useState<number>();
  const { times, width, height } = made.frames;
  const count_ = times.length;
  const low = h * 0.66;
  const scene = useMemo<Scene>(() => {
    const every = Math.ceil(count_ / 54); // a long film would close up into a wall
    const turns = Math.max(1.6, Math.min(2.6, count_ / 22));
    const radius = w * 0.4;
    const size = Math.min(w * 0.2, 148);
    const front = at === undefined ? -1 : nearest(times, at);
    const toFront = front < 0 ? 0 : (front / count_) * turns * Math.PI * 2;
    return {
      lasts: at === undefined ? 14 : 0,
      place: (n, now) => {
        if (n === front) return { x: w / 2, y: h * 0.31, w: Math.min(w * 0.5, ((h * 0.46) * width) / height), a: 1, ...FRONT };
        const share = n / count_;
        const angle = share * turns * Math.PI * 2 - (front < 0 ? 3.4 * (1 - Math.exp(-now / 5)) : toFront);
        const near = (Math.cos(angle) + 1) / 2;
        return { x: w / 2 + radius * Math.sin(angle) * (0.8 + 0.2 * near), y: h * 0.07 + share * h * 0.4 + near * h * 0.1, w: size * (0.42 + 0.58 * near),
          a: n % every ? 0 : (0.3 + 0.7 * near) * (front < 0 ? 1 : 0.35), z: near };
      },
      under: (ctx, now) => {
        const shown = Math.min(1, now / 1.4);
        bars(ctx, made.sound, 0, low + h * 0.085, w, h * 0.09, shown, INK);
        curve(ctx, made.motion, 0, h * 0.94, w, h * 0.1, shown);
        for (const t of made.peaks) {
          if (t / made.duration > shown) continue;
          ctx.fillStyle = CARROT;
          ctx.beginPath();
          ctx.arc((t / made.duration) * w, h * 0.94 + 9, 4, 0, 7);
          ctx.fill();
        }
        if (at !== undefined) {
          ctx.fillStyle = CARROT;
          ctx.fillRect((at / made.duration) * w - 1, low + 4, 2, h * 0.94 - low);
        }
      },
    };
  }, [made, w, h, at]);
  useAct(room, scene, (n) => room.play(times[n] - 1, times[n] + 2));
  const said = at === undefined ? "" : made.words.filter(([a, b]) => a <= at + 1.4 && b >= at - 1.4).map((x) => x[2]).join(" ");
  return (
    <>
      <p className="on-stage label" style={{ left: 0, top: low - 22 }}>Sound</p>
      <p className="on-stage label" style={{ left: 0, top: h * 0.94 - h * 0.1 - 20 }}>How much the picture changes
        {made.peaks.length > 0 && <><i className="dot" />sudden change</>}</p>
      <p className="on-stage readout" style={{ top: low - 26 }}>{at === undefined ? "Move along the sound" : <><b>{timecode(at)}</b> {said && `“${said}”`}</>}</p>
      <input className="on-stage scrub" type="range" min={0} max={made.duration} step={0.5} value={at ?? 0} aria-label="Move through the video"
        aria-valuetext={timecode(at ?? 0)} style={{ top: low, height: h * 0.94 - low + 10 }}
        onChange={(event) => setAt(Number(event.target.value))}
        onPointerMove={(event) => {
          if (event.pointerType !== "mouse") return;
          const box = event.currentTarget.getBoundingClientRect();
          setAt(Math.round(Math.min(Math.max((event.clientX - box.left) / box.width, 0), 1) * made.duration * 2) / 2);
        }}
        onPointerLeave={() => setAt(undefined)} />
    </>
  );
}

const WHEN = { now: "said as she does it", upcoming: "said before she does it", earlier: "said after she did it", afterthought: "remembered later" };
const KIND: Record<string, string> = {
  ingredient: "an ingredient", doneness: "her sign that it is ready", duration: "a time", tip: "a tip", heat: "the flame",
  prep: "how it was prepared", tool: "a tool", serves: "how many it feeds",
};

function meaning(m: Mention) {
  if (m.polarity === "not_added") return `${m.means}, and not to add it`;
  return [m.means ?? KIND[m.kind], m.amount, m.polarity === "optional" && "only if you like"].filter(Boolean).join(", ");
}

/** Her words. The ones that matter are lit, and each says what it was read as. */
export function Listen(room: Room) {
  const { made, w, h } = room;
  const [picked, pick] = useState(() => (made.mentions.find((m) => m.takes_back) ?? made.mentions.find((m) => m.amount) ?? made.mentions[0])?.id);
  const m = made.mentions.find((x) => x.id === picked);
  const { times } = made.frames;
  const scene = useMemo<Scene>(() => ({
    place: (n) => {
      const t = times[n];
      const home = strip(made, n, w, 34, 0.35);
      return m && t >= m.start - 0.5 && t <= m.end + 0.5 ? { ...home, w: home.w * 1.5, a: 1, z: 2 } : home;
    },
    under: (ctx, now) => {
      bars(ctx, made.sound, 0, 84, w, 34, Math.min(1, now / 1.4), LINE);
      if (m) {
        ctx.save();
        ctx.beginPath();
        ctx.rect((m.start / made.duration) * w - 2, 60, Math.max(((m.end - m.start) / made.duration) * w, 5) + 4, 48);
        ctx.clip();
        bars(ctx, made.sound, 0, 84, w, 34, 1, CARROT);
        ctx.restore();
      }
    },
  }), [made, w, h, m]);
  useAct(room, scene, (n) => room.play(times[n] - 1, times[n] + 2));
  const lines = useMemo(() => {
    const starts = new Map(made.mentions.map((x) => [x.first, x]));
    const out: { at: number; parts: { text: string; mention?: Mention }[] }[] = [];
    let before = -9;
    for (let k = 0; k < made.words.length; k += 1) {
      const [start, end, text] = made.words[k];
      const mention = starts.get(k);
      if (start - before > 0.9 || !out.length) out.push({ at: start, parts: [] });
      const parts = out[out.length - 1].parts;
      if (mention) {
        const last = Math.min(mention.last, made.words.length - 1);
        parts.push({ mention, text: made.words.slice(k, last + 1).map((x) => x[2]).join(" ") });
        before = made.words[last][1];
        k = Math.max(k, last);
      } else {
        const tail = parts[parts.length - 1];
        if (tail && !tail.mention) tail.text += ` ${text}`;
        else parts.push({ text });
        before = end;
      }
    }
    return out;
  }, [made]);
  return (
    <div className="on-stage said" style={{ top: 122, bottom: 0 }}>
      <ol className="said-lines">
        {lines.map((line, n) => (
          <li key={line.at} style={{ animationDelay: `${Math.min(n * 50, 900)}ms` }}><span className="tabular-nums">{timecode(line.at)}</span>
            <p>{line.parts.map((part, k) => part.mention
              ? <button key={k} type="button" className={`word ${part.mention.kind === "ingredient" ? "food" : ""} ${part.mention.polarity === "not_added" ? "denied" : ""}`} aria-pressed={picked === part.mention.id}
                onClick={() => pick(part.mention!.id)}>{part.text}</button>
              : <span key={k}>{part.text} </span>)}</p></li>
        ))}
      </ol>
      {m && (
        <div className="finding" key={m.id}>
          <blockquote>“{m.quote}”</blockquote>
          <dl>
            <div><dt>Read as</dt><dd>{meaning(m)}</dd></div>
            <div><dt>When</dt><dd>{WHEN[m.tense]}</dd></div>
            {m.takes_back && <div className="mended"><dt>She put herself right</dt><dd>{m.takes_back === m.means
              ? "She gave a different amount before. This one counts."
              : `She said ${m.takes_back} first. Her earlier words now mean ${m.means}.`}</dd></div>}
          </dl>
          <button type="button" className="button secondary" onClick={() => room.play(m.start - 0.3, m.end + 0.5, m.quote)}>Hear her say it</button>
        </div>
      )}
    </div>
  );
}

/** The contact sheets the model was shown, with what it answered about each. */
export function Watch(room: Room) {
  const { made, w, h } = room;
  const kinds = useMemo(() => {
    const of = (name: string) => made.calls.filter((c) => c.for === name && c.times?.length);
    return { sweep: of("sweep"), closeup: of("closeup") };
  }, [made]);
  const [kind, setKind] = useState<"sweep" | "closeup">("sweep");
  const [open, setOpen] = useState<number>();
  const sheets = useMemo(() => kinds[kind].length ? kinds[kind].map((c) => c.times!)
    : Array.from({ length: Math.ceil(made.frames.times.length / 9) }, (_, k) => made.frames.times.slice(k * 9, k * 9 + 9)), [kinds, kind, made]);
  const hits = useMemo(() => kinds[kind].map((c) => hitsOf(c)), [kinds, kind]);
  const { width, height } = made.frames;
  const ratio = height / width;
  const top = 64;
  const wide = w > 700;
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, sheets);
    const grid = fit(sheets.length, w, h - top - 36, ratio, 16);
    const big = wide ? Math.min(w * 0.6, (h - top - 10) / ratio) : w;
    const middle = (h - top - 30 - grid.down * grid.w * ratio - (grid.down - 1) * 16) / 2;
    const side = (w - grid.across * grid.w - (grid.across - 1) * 16) / 2;
    return {
      extra,
      place: (n) => {
        const slot = slots.get(n);
        if (!slot) return { ...GONE, x: w / 2, y: h * 0.6 };
        const { group, tile } = slot;
        const hit = hits[group]?.find((x) => tile + 1 >= x.first_tile && tile + 1 <= x.last_tile);
        const ring = hit ? (hit.kind === "add" ? CARROT : HALDI) : undefined;
        if (open === group) {
          const cell = big / 3;
          return { x: cell * (tile % 3) + cell / 2, y: top + cell * ratio * (Math.floor(tile / 3) + 0.5), w: cell - 8, a: 1, z: 5, ring };
        }
        const cell = grid.w / 3;
        return { x: side + (group % grid.across) * (grid.w + 16) + cell * (tile % 3) + cell / 2,
          y: top + middle + Math.floor(group / grid.across) * (grid.w * ratio + 16) + cell * ratio * (Math.floor(tile / 3) + 0.5),
          w: cell - (cell > 40 ? 3 : 1.5), a: open === undefined ? 1 : 0.07, ring: open === undefined ? ring : undefined };
      },
    };
  }, [made, sheets, hits, open, w, h]);
  const { slots } = useMemo(() => cast(made, sheets), [made, sheets]);
  useAct(room, scene, (n) => {
    if (open === undefined) setOpen(slots.get(n)?.group);
    else room.play(made.frames.times[n] - 1, made.frames.times[n] + 1.5);
  });
  const call = open === undefined ? undefined : kinds[kind][open];
  return (
    <>
      <div className="on-stage choices">
        {open !== undefined ? <button type="button" className="chip" onClick={() => setOpen(undefined)}>All sheets</button> : <>
          <button type="button" className="chip" aria-pressed={kind === "sweep"} onClick={() => setKind("sweep")}>First look, {count(sheets.length && kinds.sweep.length || sheets.length, "sheet")}</button>
          {kinds.closeup.length > 0 && <button type="button" className="chip" aria-pressed={kind === "closeup"} onClick={() => setKind("closeup")}>Closer look, {count(kinds.closeup.length, "sheet")}</button>}
        </>}
        {open !== undefined && <span className="row">
          <button type="button" className="chip" disabled={open === 0} onClick={() => setOpen(open - 1)}>Before</button>
          <button type="button" className="chip" disabled={open === sheets.length - 1} onClick={() => setOpen(open + 1)}>After</button></span>}
      </div>
      {open === undefined && made.recorded && <p className="on-stage key"><i className="ring add" />something went in<i className="ring" />something else happened</p>}
      {open !== undefined && (
        <div className="on-stage finding beside" style={wide ? { left: "63%", top } : { top: top + w * ratio + 14, left: 0 }} key={open}>
          <p className="quiet">{spell(sheets[open][0])} to {spell(sheets[open][sheets[open].length - 1])}</p>
          {!call ? <p>The answers for this video were not kept.</p> : hits[open].length ? <ul className="answers">{hits[open].map((x, k) => (
            <li key={k}><strong>{x.kind === "add" ? `${x.ingredient ?? "Something"} goes in` : x.kind === "state_change" ? x.look || "It changes" : x.kind === "heat" ? "The flame changes" : x.kind === "stir" ? "Stirring" : "Moved to another vessel"}</strong>
              <span className="quiet">Tile{x.first_tile === x.last_tile ? ` ${x.first_tile}` : `s ${x.first_tile} to ${x.last_tile}`}{x.look && x.kind === "add" && `, ${x.look}`}. {percent(x.confidence)} sure.</span></li>
          ))}</ul> : <p>Nothing happens here. An empty answer is a good answer.</p>}
        </div>
      )}
    </>
  );
}

/** Each frame where its meaning puts it. Frames that look alike are neighbours, whenever they were filmed. */
export function Remember(room: Room) {
  const { made, w, h } = room;
  const turn = useRef({ yaw: 0.5, pitch: -0.25, free: true, then: 0 });
  const [picked, pick] = useState<number>();
  const [query, setQuery] = useState<number>();
  const searches = useMemo(() => made.cases.flatMap((c) => c.tools).filter((t) => t.name === "search_frames"), [made]);
  const { times } = made.frames;
  const points = useMemo(() => new Map(made.map.map((p) => [nearest(times, p.t), p])), [made]);
  const found = query === undefined ? [] : framesOf(searches[query]).map((t) => nearest(times, t));
  const scene = useMemo<Scene>(() => {
    const origin = picked === undefined ? undefined : points.get(picked);
    const friends = origin ? origin.near.map(([t]) => nearest(times, t)) : found;
    const lit = new Set(origin ? [picked!, ...friends] : friends);
    const size = Math.min(Math.max(w / 12, 46), 86);
    const spot = (n: number): Place => {
      const p = points.get(n);
      if (!p) return { ...GONE, x: w / 2, y: h / 2 };
      const { yaw, pitch } = turn.current;
      const [x, y, z] = p.at;
      const x1 = x * Math.cos(yaw) + z * Math.sin(yaw);
      const z1 = z * Math.cos(yaw) - x * Math.sin(yaw);
      const y1 = y * Math.cos(pitch) - z1 * Math.sin(pitch);
      const z2 = z1 * Math.cos(pitch) + y * Math.sin(pitch);
      const near = 2.6 / (2.6 - z2);
      const isLit = lit.has(n);
      return { x: w / 2 + x1 * w * 0.33 * near, y: h * 0.52 + y1 * h * 0.32 * near, w: size * near * (isLit ? 1.45 : 0.85),
        a: lit.size ? (isLit ? 1 : 0.13) : Math.min(1, 0.35 + 0.45 * near), z: z2 + (isLit ? 10 : 0) };
    };
    return {
      lasts: Infinity,
      place: spot,
      under: (ctx, now) => {
        const t = turn.current;
        if (t.free && now < 60 && now > t.then) t.yaw += Math.min(now - t.then, 0.05) * 0.14;
        t.then = now;
        const ends = origin ? friends.map((n) => [picked!, n]) : [];
        ctx.lineWidth = 2;
        ctx.strokeStyle = CARROT;
        for (const [a, b] of ends) {
          const [from, to] = [spot(a), spot(b)];
          ctx.beginPath();
          ctx.moveTo(from.x, from.y);
          ctx.lineTo(to.x, to.y);
          ctx.stroke();
        }
      },
    };
  }, [made, w, h, picked, query]);
  useAct(room, scene, (n) => { setQuery(undefined); pick(n === picked ? undefined : n); }, (dx, dy) => {
    const t = turn.current;
    t.free = false;
    t.yaw += dx * 0.007;
    t.pitch = Math.min(1.2, Math.max(-1.2, t.pitch + dy * 0.006));
  });
  const origin = picked === undefined ? undefined : points.get(picked);
  return (
    <>
      <div className="on-stage choices">
        {searches.slice(0, 4).map((s, k) => (
          <button key={k} type="button" className="chip" aria-pressed={query === k} onClick={() => { pick(undefined); setQuery(query === k ? undefined : k); }}>
            “{String(s.input.query)}”</button>
        ))}
      </div>
      <p className="on-stage key">{origin ? <><b>{timecode(origin.t)}</b> looks most like {origin.near.map(([t, s]) => `${timecode(t)} (${s.toFixed(2)})`).join(", ")}
        <button type="button" className="text-link" onClick={() => room.play(origin.t - 1, origin.t + 2)}>Play it</button></>
        : query !== undefined ? <>The agent searched for this. The frames that fit best came back.</> : "Drag to turn it. Tap a frame to see what looks like it."}</p>
    </>
  );
}

export const recorded = (made: Making, name: string) => made.calls.some((c) => c.for === name);
