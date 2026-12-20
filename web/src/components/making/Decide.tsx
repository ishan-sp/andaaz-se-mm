import { useMemo, useState } from "react";
import { fit, nearest } from "../../lib/making";
import type { Making, Pair } from "../../lib/making";
import { timecode } from "../../lib/story";
import type { Scene } from "../Reel";
import { CARROT, cast, HALDI, INK, percent, spell, strip, useAct } from "./room";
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

/** What she said on the left, what went in on the right, and who found each moment. */
export function Match(room: Room) {
  const { made, w, h } = room;
  const { said, seen } = useMemo(() => matchRows(made), [made]);
  const corrections = useMemo(() => new Map(said.flatMap((fix) => {
    const slip = fix.takes_back && [...said].reverse().find((m) => m !== fix && m.means === fix.takes_back && m.start <= fix.start);
    return slip ? [[slip.id, fix] as const] : [];
  })), [said]);
  const first = [...corrections.keys()][0] ?? made.pairs.find((p) => p.by.includes("close"))?.mention ?? said[0]?.id;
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
          ring: picked === seen[slot.group].id || made.pairs.some((p) => p.mention === picked && p.event === seen[slot.group].id) ? CARROT : undefined };
      },
      under: (ctx, now) => {
        for (const p of [...made.pairs].sort((a, b) => Number(mine(a)) - Number(mine(b)))) {
          const [a, b] = [rowOf.get(p.mention), seenAt.get(p.event)];
          if (a === undefined || b === undefined) continue;
          const shown = Math.min(1, Math.max(0, (now - 0.3 - a * 0.06) / 0.7));
          ctx.lineWidth = mine(p) ? 3 : 2;
          ctx.strokeStyle = mine(p) ? CARROT : INK;
          ctx.globalAlpha = picked && !mine(p) ? 0.18 : 1;
          if (shown > 0) thread(ctx, left + 4, y(a, said.length), right - 4, y(b, seen.length), shown);
          ctx.globalAlpha = 1;
        }
      },
    };
  }, [made, w, h, picked]);
  useAct(room, scene, (n) => pick(seen.find((e) => nearest(made.frames.times, (e.start + e.end) / 2) === n)?.id ?? picked));
  const shown = made.pairs.filter(mine).slice(0, narrow ? 1 : 2);
  const fix = corrections.get(picked ?? "") ?? said.find((m) => m.id === picked && m.takes_back);
  const item = made.items.find((i) => i.mentions.includes(picked ?? "") || i.events.includes(picked ?? ""));
  const alone = !shown.length && item && (item.group === "unseen" ? (said.find((m) => m.id === picked)?.polarity === "not_added"
    ? "She said not to add this, so it needs no moment." : "She says it went in, and no one saw when. It stays in the recipe, because she said so.")
    : "She never mentioned this, so it is asked about unless two looks agree.");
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
          <p key={p.mention + p.event} className="sum won">
            <span>{said.find((m) => m.id === p.mention)?.means} went in {apart(p.apart)}.</span>
            <em>{p.by.map((x) => FOUND[x]).filter(Boolean).join(" ") || "Matched by name and time."}</em>
            <strong className="tabular-nums">{percent(p.sure)} sure</strong></p>
        ))}
        {alone && <p>{alone}</p>}
      </div>
    </>
  );
}

const FOUND: Record<string, string> = {
  reading: "The reader joined her words to this moment.", scan: "The watcher, who knew nothing, saw something land here too.",
  close: "It took a closer look to find.",
};
const apart = (s: number) => Math.abs(s) < 1 ? "as she said it" : `${Math.round(Math.abs(s))} s ${s < 0 ? "before" : "after"} she said it`;

/** The stretch between two foods that were found, looked at again tile by tile for the ones that were not. */
export function Again(room: Room) {
  const { made, w, h } = room;
  const [which, setWhich] = useState(() => Math.max(0, made.closer.findIndex((c) => c.found.length)));
  const c = made.closer[which];
  const wide = w > 720;
  const top = 64;
  const { width, height } = made.frames;
  const view = wide ? { w: w * 0.64, h: h - top - 20 } : { w, h: (h - top) * 0.6 };
  const at = useMemo(() => new Map(c.tiles.map((t) => [t.t, t])), [c]);
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, [c.times]);
    const grid = fit(c.times.length, view.w, view.h, height / width, 6);
    const tall = (grid.w * height) / width;
    return {
      extra, lasts: 1.6,
      place: (n) => {
        const slot = slots.get(n);
        if (!slot) return strip(made, n, w, h + 40, 0);
        const action = at.get(c.times[slot.tile])?.action;
        return { x: (slot.tile % grid.across) * (grid.w + 6) + grid.w / 2, y: top + (Math.floor(slot.tile / grid.across) + 0.5) * (tall + 6), w: grid.w,
          a: action === "tips_in" || action === "held_over" ? 1 : 0.45, z: 3, ring: action === "tips_in" ? CARROT : action === "held_over" ? HALDI : undefined };
      },
    };
  }, [made, w, h, c]);
  useAct(room, scene, (n) => room.play(made.frames.times[n] - 1, made.frames.times[n] + 1.5));
  const held = c.tiles.filter((t) => t.action === "tips_in" || t.action === "held_over");
  return (
    <>
      <div className="on-stage choices" aria-label="Stretches that were looked at again">
        {made.closer.map((x, n) => <button key={x.call} type="button" className="chip" aria-pressed={n === which} onClick={() => setWhich(n)}>
          {x.waiting.join(", ")}</button>)}
      </div>
      <div className="on-stage finding beside" style={wide ? { left: "67%", top } : { top: top + view.h + 12, left: 0 }} key={which}>
        <p className="quiet">{spell(c.times[0])} to {spell(c.times[c.times.length - 1])}</p>
        <p><strong>{c.found.length ? c.found.map((f) => `${f.name ?? "Something without a name"}, at ${timecode(f.start)}`).join(". ") : "Nothing was seen going in."}</strong></p>
        {!c.found.length && <p>So no moment is made up for {c.waiting.join(" and ")}.</p>}
        <ul className="answers">{held.slice(0, 5).map((t) => <li key={t.t}><strong>{spell(t.t)}</strong>
          <span className="quiet">{t.action === "tips_in" ? `${t.falls ?? "Something"} leaves the ${t.held}` : `${t.held} held over the pan`}</span></li>)}</ul>
        <p className="quiet rings"><i className="ring add" />tipped in <i className="ring" />held over the pan</p>
      </div>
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
