import { useEffect, useMemo, useState } from "react";
import { fit, framesOf, nearest } from "../../lib/making";
import type { Case, Making, Pair, Tool } from "../../lib/making";
import { timecode } from "../../lib/story";
import type { Scene } from "../Reel";
import { CARROT, cast, INK, LINE, percent, spell, strip, useAct } from "./room";
import type { Room } from "./room";

const HEAD = 38;
const FOOT = { wide: 128, phone: 212 };
const ROW = 46;

export const matchRows = (made: Making) => {
  const said = made.mentions.filter((m) => m.kind === "ingredient").sort((a, b) => a.start - b.start);
  const seen = made.events.filter((e) => e.kind === "add").sort((a, b) => a.start - b.start);
  return { said, seen };
};
export const matchHeight = (made: Making, phone: boolean) => {
  const { said, seen } = matchRows(made);
  return HEAD + (phone ? FOOT.phone : FOOT.wide) + Math.max(said.length, seen.length) * ROW;
};

function thread(ctx: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number, shown: number) {
  const reach = (x2 - x1) * 0.45;
  const long = Math.hypot(x2 - x1, y2 - y1) * 1.15;
  ctx.setLineDash([long * shown, long]);
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.bezierCurveTo(x1 + reach, y1, x2 - reach, y2, x2, y2);
  ctx.stroke();
  ctx.setLineDash([]);
}

/** What she said on the left, what went in on the right, and the score of every possible pair. */
export function Match(room: Room) {
  const { made, w, h } = room;
  const { said, seen } = useMemo(() => matchRows(made), [made]);
  const corrections = useMemo(() => new Map(said.flatMap((fix) => {
    const slip = fix.takes_back && [...said].reverse().find((m) => m !== fix && m.means === fix.takes_back && m.start <= fix.start);
    return slip ? [[slip.id, fix] as const] : [];
  })), [said]);
  const first = [...corrections.keys()][0] ?? made.pairs.find((p) => !p.won && p.score > 0)?.mention ?? said[0]?.id;
  const [picked, pick] = useState<string | undefined>(first);
  const narrow = w <= 620;
  const foot = narrow ? FOOT.phone : FOOT.wide;
  const room_ = h - HEAD - foot;
  const y = (k: number, of: number) => HEAD + (room_ / of) * (k + 0.5);
  const left = w * (narrow ? 0.42 : 0.4);
  const right = w * (narrow ? 0.53 : 0.6);
  const size = Math.min(narrow ? 50 : 84, (room_ / Math.max(seen.length, 1) - 6) * (made.frames.width / made.frames.height));
  const mine = (p: Pair) => p.mention === picked || p.event === picked;
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, seen.map((e) => [(e.start + e.end) / 2]));
    const rowOf = new Map(said.map((m, k) => [m.id, k]));
    const seenAt = new Map(seen.map((e, k) => [e.id, k]));
    return {
      extra, lasts: 2.2,
      place: (n) => {
        const slot = slots.get(n);
        if (!slot) return strip(made, n, w, h + 40, 0);
        return { x: right + size / 2, y: y(slot.group, seen.length), w: size, a: 1, z: 2,
          ring: picked === seen[slot.group].id || made.pairs.some((p) => p.mention === picked && p.won && p.event === seen[slot.group].id) ? CARROT : undefined };
      },
      under: (ctx, now) => {
        for (const p of [...made.pairs].sort((a, b) => Number(mine(a)) - Number(mine(b)))) {
          const [a, b] = [rowOf.get(p.mention), seenAt.get(p.event)];
          if (a === undefined || b === undefined || (!p.won && !mine(p))) continue;
          const shown = Math.min(1, Math.max(0, (now - 0.3 - a * 0.06) / 0.7));
          ctx.lineWidth = p.won ? 1.5 + 2 * p.score : 1.5;
          ctx.strokeStyle = mine(p) ? (p.won ? CARROT : "rgb(191 42 26 / 0.35)") : p.won ? INK : LINE;
          ctx.globalAlpha = picked && !mine(p) ? 0.18 : 1;
          if (shown > 0) thread(ctx, left + 4, y(a, said.length), right - 4, y(b, seen.length), shown);
          ctx.globalAlpha = 1;
        }
      },
    };
  }, [made, w, h, picked]);
  useAct(room, scene, (n) => pick(seen.find((e) => nearest(made.frames.times, (e.start + e.end) / 2) === n)?.id ?? picked));
  const shown = made.pairs.filter(mine).sort((a, b) => b.score - a.score).slice(0, narrow ? 1 : 2);
  const fix = corrections.get(picked ?? "") ?? said.find((m) => m.id === picked && m.takes_back);
  const item = made.items.find((i) => i.mentions.includes(picked ?? "") || i.events.includes(picked ?? ""));
  const alone = !shown.length && item && (item.group === "unseen" ? (said.find((m) => m.id === picked)?.polarity === "not_added"
    ? "She said not to add this, so it needs no moment." : "Nothing in the video fits these words. The agent goes looking for it next.")
    : "She never mentioned this. The agent looks again before it counts.");
  return (
    <>
      <p className="on-stage label" style={{ left: 0, top: 4 }}>What she said</p>
      <p className="on-stage label" style={{ left: right, top: 4 }}>What went in</p>
      {said.map((m, k) => (
        <button key={m.id} type="button" className={`on-stage spoken ${corrections.has(m.id) || m.polarity === "not_added" ? "struck" : ""}`} aria-pressed={picked === m.id}
          style={{ left: 0, width: left, top: y(k, said.length) }} onClick={() => pick(m.id)}>
          <span className="tabular-nums">{timecode(m.start)}</span><b>{m.means}</b><em>{m.quote}</em></button>
      ))}
      {seen.map((e, k) => (
        <button key={e.id} type="button" className="on-stage shown" aria-pressed={picked === e.id} style={{ left: right + size + 10, top: y(k, seen.length) }}
          onClick={() => pick(e.id)}><b>{e.name ?? "not sure what"}</b><span className="tabular-nums">{timecode(e.start)}{!narrow && `, ${percent(e.confidence)} sure`}</span></button>
      ))}
      <div className="on-stage verdict" style={{ height: foot - 16 }} key={picked}>
        {fix && <p className="mended"><strong>She put herself right.</strong> {fix.takes_back === fix.means ? "The later amount counts."
          : `She said ${fix.takes_back}, then ${fix.means}. Both now mean ${fix.means}, at the moment it went in.`}</p>}
        {!fix && item?.note && <p className="mended">{item.note}</p>}
        {shown.map((p) => (
          <p key={p.mention + p.event} className={`sum ${p.won ? "won" : ""}`}>
            <span>{said.find((m) => m.id === p.mention)?.means} at {timecode(seen.find((e) => e.id === p.event)?.start ?? 0)}</span>
            <Factor label="same food" value={p.name} />×<Factor label="right time" value={p.time} />×<Factor label="clearly seen" value={p.sure} />
            =<strong className="tabular-nums">{p.score.toFixed(2)}</strong><em>{p.won ? "matched" : p.score < made.accept ? "too low" : "lost"}</em></p>
        ))}
        {alone && <p>{alone}</p>}
      </div>
    </>
  );
}

const Factor = ({ label, value }: { label: string; value: number }) => (
  <span className="factor"><i style={{ width: `${value * 100}%` }} /><span>{label}</span><b className="tabular-nums">{value.toFixed(2)}</b></span>
);

const TOOLS: [string, string, string][] = [
  ["search_frames", "Search the frames", "by meaning, with Titan"], ["look_at_frames", "Look closely", "nine frames at a time"],
  ["read_transcript", "Read her words", "around a moment"], ["list_events", "Check what was found", "by the first look"],
];
const VERDICT = { found: "Found it", not_found: "It didn’t happen", cannot_tell: "Can’t tell" };

function did(tool: Tool): string {
  const { query, from_s, to_s } = tool.input as { query?: string; from_s?: number; to_s?: number };
  if (query) return `“${query}”`;
  return `${spell(Number(from_s ?? 0))} to ${spell(Number(to_s ?? 0))}`;
}

function outcome(c: Case, made: Making): string {
  const f = c.finding;
  if (!f) return "The agent did not answer, so this is left as a question.";
  if (f.verdict === "cannot_tell") return "So the recipe doesn’t guess. It asks instead.";
  if (f.verdict === "not_found") return c.group === "unseen" ? "She said it, so it stays, marked as not seen." : "So it is taken back out, or asked about.";
  const item = made.items.find((i) => i.name === (f.ingredient ?? c.name) && Math.abs(i.start - (f.start ?? c.start)) < 6);
  return `${f.ingredient ?? c.name}, at ${timecode(f.start ?? c.start)}, ${percent(f.confidence)} sure.${item ? " It is in the recipe." : ""}`;
}

/** The agent at work on one question: the tools it chose, in order, and what each gave back. */
export function Again(room: Room) {
  const { made, w, h } = room;
  const [which, setWhich] = useState(() => Math.max(0, made.cases.findIndex((c) => c.tools.length > 1)));
  const [step, setStep] = useState(0);
  const c = made.cases[which];
  const tools = c.tools;
  const done = step >= tools.length;
  useEffect(() => { // plays once, then waits to be explored
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { setStep(tools.length); return; }
    setStep(0);
    const timers = tools.map((_, n) => setTimeout(() => setStep((now) => (now === n ? n + 1 : now)), 2100 * (n + 1)));
    return () => timers.forEach(clearTimeout);
  }, [which]);
  const current = tools[Math.min(step, tools.length - 1)];
  const wide = w > 720;
  const top = 70;
  const nodes = wide ? { x: w * 0.34, w: w * 0.22, h: 72, gap: Math.min(34, (h - top - 170 - 288) / 3) } : { x: 0, w: w / 2 - 5, h: 54, gap: 8 };
  const nodeAt = (k: number) => wide
    ? { x: nodes.x, y: top + k * (nodes.h + nodes.gap) }
    : { x: (k % 2) * (nodes.w + 10), y: top + 96 + Math.floor(k / 2) * (nodes.h + nodes.gap) };
  const view = wide ? { x: w * 0.62, y: top, w: w * 0.38, h: h - top - 150 } : { x: 0, y: top + 226, w, h: h - top - 226 - 148 };
  const used = new Map<string, number[]>();
  tools.forEach((t, n) => used.set(t.name, [...(used.get(t.name) ?? []), n + 1]));
  const scene = useMemo<Scene>(() => {
    const times = current ? framesOf(current) : [];
    const { extra, slots } = cast(made, [times]);
    const { width, height } = made.frames;
    const grid = fit(Math.max(times.length, 1), view.w, view.h, height / width, 6);
    return {
      extra, lasts: 1.6,
      place: (n) => {
        const slot = slots.get(n);
        if (!slot) return strip(made, n, w, h - 12, 0.45);
        return { x: view.x + (slot.tile % grid.across) * (grid.w + 6) + grid.w / 2,
          y: view.y + (Math.floor(slot.tile / grid.across) + 0.5) * ((grid.w * height) / width + 6), w: grid.w, a: 1, z: 3 };
      },
      under: (ctx, now) => {
        if (!wide) return;
        TOOLS.forEach(([name], k) => {
          const at = nodeAt(k);
          const visits = used.get(name) ?? [];
          const active = !done && current?.name === name;
          const reached = visits.some((n) => n <= step + 1);
          ctx.lineWidth = reached ? 2.5 : 1.5;
          ctx.strokeStyle = active ? CARROT : reached ? INK : LINE;
          thread(ctx, w * 0.26, top + 58, at.x - 6, at.y + nodes.h / 2, active ? Math.min(1, now / 0.6) : 1);
          if (active) {
            ctx.lineWidth = 2.5;
            thread(ctx, at.x + nodes.w + 6, at.y + nodes.h / 2, view.x - 8, view.y + Math.min(view.h / 2, 120), Math.max(0, Math.min(1, (now - 0.5) / 0.6)));
          }
        });
      },
    };
  }, [made, w, h, which, step]);
  useAct(room, scene, (n) => room.play(made.frames.times[n] - 1, made.frames.times[n] + 1.5));
  return (
    <>
      <div className="on-stage choices" aria-label="Questions the agent was given">
        {made.cases.map((x, n) => <button key={x.call} type="button" className="chip" aria-pressed={n === which} onClick={() => setWhich(n)}>
          {x.name ?? "Unknown"}, {timecode(x.start)}</button>)}
      </div>
      <div className="on-stage asked" style={{ top, width: wide ? w * 0.26 : w }}><p className="quiet">The agent was asked</p><p><strong>{c.question}</strong></p></div>
      {TOOLS.map(([name, title, note], k) => {
        const at = nodeAt(k);
        const visits = used.get(name);
        return (
          <div key={name} className={`on-stage tool ${visits ? "used" : ""} ${!done && current?.name === name ? "active" : ""}`}
            style={{ left: at.x, top: at.y, width: nodes.w, height: nodes.h }}>
            <span><strong>{title}</strong><span>{visits ? `step ${visits.join(" and ")}` : wide ? note : "not needed"}</span></span>
            <span className="sr-only">{visits ? "used" : "not used"}</span>
          </div>
        );
      })}
      {wide && current && <div className="on-stage came-back" key={step} style={{ left: 0, top: top + 150, width: w * 0.26 }}>
        <p className="quiet">{done ? "The answer" : `Step ${step + 1} gave back`}</p>
        <p>{done ? <><strong>{VERDICT[c.finding?.verdict ?? "cannot_tell"]}.</strong> {outcome(c, made)}</> : framesOf(current).length
          ? `${framesOf(current).length} ${current.name === "search_frames" ? "moments that fit" : "frames"}, ${framesOf(current).slice(0, 3).map(timecode).join(", ")}${framesOf(current).length > 3 ? "…" : ""}` : `“${current.result || "Nothing."}”`}</p></div>}
      {current && !framesOf(current).length && <blockquote className="on-stage heard" style={{ left: view.x, top: view.y, width: view.w }}>“{current.result || "Nothing came back."}”</blockquote>}
      <ol className="on-stage path" style={{ bottom: 34 }}>
        {tools.map((t, n) => (
          <li key={n}><button type="button" aria-pressed={!done && step === n} className={n < step ? "past" : ""} onClick={() => setStep(n)}>
            <i>{n + 1}</i><span><strong>{TOOLS.find(([name]) => name === t.name)?.[1] ?? t.name}</strong>{did(t)}</span></button></li>
        ))}
        <li><button type="button" aria-pressed={done} className="end" onClick={() => setStep(tools.length)}>
          <span><strong>{done || step ? VERDICT[c.finding?.verdict ?? "cannot_tell"] : "Answer"}</strong>{outcome(c, made)}</span></button></li>
      </ol>
    </>
  );
}

/** One amount at a time: the frames it was judged from, what it was judged against, and the rule that let it in. */
export function Measure(room: Room) {
  const { made, w, h } = room;
  const [which, setWhich] = useState(() => Math.max(0, made.amounts.findIndex((a) => a.kept)));
  const a = made.amounts[which];
  const times = useMemo(() => [...new Set(a.times.map((t) => nearest(made.frames.times, t)))].slice(0, 6).map((n) => made.frames.times[n]), [a, made]);
  const top = 64;
  const space = h - top - 170;
  const { width, height } = made.frames;
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, [times]);
    const grid = fit(times.length, w, space, height / width, 10);
    const size = Math.min(grid.w, 420);
    const side = (w - grid.across * size - (grid.across - 1) * 10) / 2;
    const above = top + Math.max(0, (space - grid.down * ((size * height) / width + 10)) / 2);
    return {
      extra,
      place: (n) => {
        const slot = slots.get(n);
        return slot ? { x: side + (slot.tile % grid.across) * (size + 10) + size / 2,
          y: above + (Math.floor(slot.tile / grid.across) + 0.5) * ((size * height) / width + 10), w: size, a: 1, z: 3 }
          : strip(made, n, w, h - 12, 0.45);
      },
    };
  }, [made, w, h, which]);
  useAct(room, scene, (n) => room.play(made.frames.times[n] - 1, made.frames.times[n] + 2));
  return (
    <>
      <div className="on-stage choices">
        {made.amounts.map((x, n) => <button key={x.item} type="button" className="chip" aria-pressed={n === which} onClick={() => setWhich(n)}>{x.name}</button>)}
      </div>
      <dl className="on-stage judged" style={{ bottom: 44 }} key={which}>
        <div><dt>Judged against</dt><dd>{a.against ?? "nothing of known size"}</dd></div>
        <div><dt>The model’s answer</dt><dd>{a.said ?? "can’t say"}{a.confidence !== null && <span> {percent(a.confidence)} sure</span>}</dd></div>
        <div className={a.kept ? "yes" : "no"}><dt>{a.kept ? "In the recipe" : "Not used"}</dt><dd>{a.kept ?? <span className="why">{a.refused ?? "Something better was known."}</span>}</dd></div>
      </dl>
    </>
  );
}
