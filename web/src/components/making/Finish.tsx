import { useEffect, useMemo, useState } from "react";
import { clock, count, dollars, fit, rows, sentence, spent, took } from "../../lib/making";
import type { Call, Making } from "../../lib/making";
import { timecode } from "../../lib/story";
import type { Scene } from "../Reel";
import { cast, strip, useAct } from "./room";
import type { Room } from "./room";

const later = (change: () => void, ms: number) => {
  const timer = setTimeout(change, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms);
  return () => clearTimeout(timer);
};

/** The clearest moment of a step: something going in, if anything does. */
const midway = (made: Making, step: { start: number; end: number }) => {
  const e = made.events.find((x) => x.kind === "add" && x.start >= step.start - 1 && x.start < step.end);
  return e ? (e.start + e.end) / 2 : (step.start + step.end) / 2;
};

const STEP = 74;
const HEAD = 112;
const headOf = (phone: boolean) => HEAD + (phone ? 66 : 0);
export const writeHeight = (made: Making, phone: boolean) => headOf(phone) + made.steps.length * (STEP + (phone ? 16 : 0)) + 20;

function drafts(made: Making): { steps: { id: string; text: string }[]; problems: string[] }[] {
  const calls = made.calls.filter((c) => c.for === "steps");
  return calls.map((c, n) => {
    let steps: { id: string; text: string }[] = [];
    try { steps = JSON.parse(c.answer ?? "{}").steps ?? []; } catch { /* shortened */ }
    return { steps, problems: calls[n + 1]?.fix ?? [] };
  });
}

/** Sentences with empty slots, the check that sends them back, and the amounts that code fills in. */
export function Write(room: Room) {
  const { made, w, h } = room;
  const tries = useMemo(() => drafts(made), [made]);
  const last = Math.max(tries.length - 1, 0);
  const [draft, setDraft] = useState(0);
  const [filled, setFilled] = useState(false);
  useEffect(() => {
    setFilled(false);
    return later(() => (draft < last ? undefined : setFilled(true)), 1500);
  }, [draft, last]);
  const thumb = w > 620 ? 100 : 0;
  const head = headOf(!thumb);
  const high = Math.min(STEP + 16, (h - head) / Math.max(made.steps.length, 1));
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, made.steps.map((s) => [midway(made, s)]));
    return {
      extra,
      place: (n) => {
        const slot = slots.get(n);
        return slot && thumb ? { x: thumb / 2, y: head + (slot.group + 0.5) * high - 4, w: thumb, a: 1, z: 2 } : strip(made, n, w, h + 40, 0);
      },
    };
  }, [made, w, h]);
  useAct(room, scene, (n) => room.play(made.frames.times[n] - 1, made.frames.times[n] + 2));
  const at = tries[draft];
  const wrong = new Set(at?.problems.map((p) => /step (\w+)/.exec(p)?.[1]));
  const plain = (problem: string) => problem.replace(/^step (\w+): ./, (_, id) => `Step ${made.steps.findIndex((s) => s.id === id) + 1}: ${problem.slice(_.length - 1, _.length)}`)
    .replace(/'(\w+)'/g, (all, id) => made.items.find((i) => i.id === id)?.name ?? all).replace(/[[\]]/g, "");
  return (
    <>
      <div className="on-stage loop" aria-label="Writing and checking">
        {tries.map((t, n) => (
          <button key={n} type="button" className={t.problems.length ? "back" : "passed"} aria-pressed={draft === n} onClick={() => setDraft(n)}>
            <strong>{tries.length === 1 ? "Written once" : n === last ? `Try ${n + 1}` : `Try ${n + 1}`}</strong>
            <span>{t.problems.length ? `sent back, ${count(t.problems.length, "problem")}` : "passed every check"}</span></button>
        ))}
        {!tries.length && <p className="quiet">The drafts for this video were not kept. These are the steps that passed.</p>}
        <button type="button" className="chip" aria-pressed={!filled} onClick={() => setFilled(!filled)}>{filled ? "Show the empty slots" : "Fill the slots"}</button>
      </div>
      <p className="on-stage quiet" style={{ top: 66 }}>{at?.problems.length ? `The check said: ${at.problems.slice(0, 2).map(plain).join(". ")}`
        : filled ? "Amounts come from what was measured. The model never writes a number." : "This is all the model writes: sentences with slots."}</p>
      <ol className="on-stage sentences" style={{ top: head, left: thumb ? thumb + 20 : 0 }}>
        {made.steps.map((s, n) => {
          const text = draft < last ? at?.steps.find((x) => x.id === s.id)?.text ?? s.template : s.template;
          return <li key={s.id} style={{ height: high }} className={wrong.has(s.id) ? "wrong" : ""}><b>{n + 1}</b><p>{sentence(text, s.slots).map((part, k) => part.slot
            ? <span key={k} className={`slot ${filled ? "full" : ""}`} style={{ transitionDelay: `${n * 110 + k * 40}ms` }}>{filled ? part.text : part.slot.split(":")[0] === "time" ? "time" : "amount"}</span>
            : part.text)}</p></li>;
        })}
      </ol>
    </>
  );
}

/** Every frame, then only the ones that stayed, closed up into the short film. */
export function Cut(room: Room) {
  const { made, story, w, h } = room;
  const film = story.films.short!;
  const about = (c: { start: number; end: number; caption: string }) => c.caption
    || story.chapters.find((x) => x.kind !== "gap" && x.start < c.end && x.end > c.start)?.label || "";
  const [after, setAfter] = useState(false);
  useEffect(() => later(() => setAfter(true), 2600), []);
  const { times, width, height } = made.frames;
  const ratio = height / width;
  const top = 64;
  const label = 46;
  const groups = useMemo(() => film.cuts.map((c) => {
    const many = Math.min(4, Math.max(1, Math.round(c.end - c.start)));
    return Array.from({ length: many }, (_, k) => c.start + ((c.end - c.start) * (k + 0.5)) / many);
  }), [film]);
  const grid = fit(film.cuts.length, w, h - top - 6, ratio + label / Math.max(w / Math.ceil(Math.sqrt(film.cuts.length) * 1.3), 1), 14);
  const size = Math.min(grid.w, 300);
  const across = Math.max(1, Math.min(film.cuts.length, Math.floor((w + 14) / (size + 14))));
  const left = (w - Math.min(across, film.cuts.length) * (size + 14) + 14) / 2;
  const spot = (k: number) => ({ x: left + (k % across) * (size + 14), y: top + Math.floor(k / across) * (size * ratio + label + 12) });
  const scene = useMemo<Scene>(() => {
    const { extra, slots } = cast(made, groups);
    const all = fit(times.length, w, h - top - 6, ratio, 4);
    const side = (w - all.across * (all.w + 4) + 4) / 2;
    const inFilm = times.map((t) => film.cuts.some((c) => t >= c.start - 0.25 && t <= c.end + 0.25));
    return {
      extra,
      place: (n) => {
        const slot = slots.get(n);
        if (after && slot) {
          const at = spot(slot.group);
          const inner = slot.of > 1 ? size * 0.86 : size;
          return { x: at.x + inner / 2 + (slot.tile * size * 0.14) / Math.max(slot.of - 1, 1), y: at.y + (size * ratio) / 2, w: inner, a: 1, z: 10 - slot.tile };
        }
        if (n >= times.length) { // a copy waits behind the frame it came from
          const from = extra[n - times.length];
          return { x: side + (from % all.across) * (all.w + 4) + all.w / 2, y: top + (Math.floor(from / all.across) + 0.5) * (all.w * ratio + 4), w: all.w, a: 0 };
        }
        const x = side + (n % all.across) * (all.w + 4) + all.w / 2;
        const y = top + (Math.floor(n / all.across) + 0.5) * (all.w * ratio + 4);
        return after ? { x, y: h + 90, w: all.w * 0.7, a: 0, turn: (n % 5 - 2) * 0.12 } : { x, y, w: all.w, a: inFilm[n] ? 1 : 0.2 };
      },
    };
  }, [made, film, after, w, h]);
  useAct(room, scene, (n) => room.play(times[n] - 1, times[n] + 1.5));
  return (
    <>
      <div className="on-stage choices">
        <button type="button" className="chip" aria-pressed={!after} onClick={() => setAfter(false)}>Everything, {timecode(made.duration)}</button>
        <button type="button" className="chip" aria-pressed={after} onClick={() => setAfter(true)}>The short film, {timecode(film.seconds)}</button>
      </div>
      {after && film.cuts.map((c, k) => {
        const at = spot(k);
        return (
          <button key={c.start} type="button" className="on-stage cut" style={{ left: at.x, top: at.y, width: size, height: size * ratio + label, animationDelay: `${500 + k * 40}ms` }}
            onClick={() => room.play(c.start, c.end, about(c))} aria-label={`Play ${timecode(c.start)} to ${timecode(c.end)}`}>
            <span><b className="tabular-nums">{timecode(c.start)}</b> {about(c)}</span></button>
        );
      })}
    </>
  );
}

const STAGES: [string, string][] = [["speech", "Her words"], ["vision", "Watching"], ["resolve", "Reading"], ["measure", "Amounts"], ["compose", "Writing"]];
const SERVICES: [string, string, string[]][] = [
  ["S3", "keeps the video, privately", ["speech", "vision", "resolve", "measure", "compose"]], ["Step Functions", "runs the stages, retries each alone", ["speech", "vision", "resolve", "measure", "compose"]],
  ["Lambda", "ffmpeg and every rule in code", ["speech", "vision", "resolve", "measure", "compose"]], ["Transcribe", "her words, with times", ["speech"]],
  ["Claude Haiku", "on Bedrock: watching every half second", ["vision"]], ["Titan", "on Bedrock: what frames look like", ["vision"]],
  ["Claude Sonnet", "on Bedrock: reading, measuring, writing", ["resolve", "measure", "compose"]], ["DynamoDB", "the recipe and her corrections", ["compose"]],
];
const LANE = 15;
const CHART = 176;
export const runHeight = (made: Making) => CHART + 70 + STAGES.filter(([id]) => made.stages[id]?.cost).reduce((sum, [id]) => sum + laneHeight(made.calls.filter((c) => c.stage === id)), 0);
const laneHeight = (calls: Call[]) => Math.max(50, (Math.max(0, ...rows(calls).values()) + 1) * LANE + 14);

/** Every call on one clock, under the services that ran it. */
export function Run(room: Room) {
  const { made, w, h } = room;
  const [stage, setStage] = useState<string>();
  const { began, total } = useMemo(() => clock(made), [made]);
  const scene = useMemo<Scene>(() => ({ place: (n) => strip(made, n, w, h + 40, 0) }), [made, w, h]);
  useAct(room, scene);
  const left = w > 620 ? 150 : 92;
  const scale = (w - left) / Math.max(total, 1);
  let y = CHART;
  return (
    <>
      <ul className="on-stage services">
        {SERVICES.map(([name, note, used]) => <li key={name} className={!stage || used.includes(stage) ? "on" : ""}><strong>{name}</strong><span>{note}</span></li>)}
      </ul>
      {STAGES.filter(([id]) => made.stages[id]?.cost).map(([id, name]) => {
        const calls = made.calls.filter((c) => c.stage === id);
        const lanes = rows(calls);
        const high = laneHeight(calls);
        const at = y;
        y += high;
        return (
          <div key={id} className={`on-stage lane ${stage === id ? "on" : ""}`} style={{ top: at, height: high }} tabIndex={0} role="group"
            aria-label={`${name}: ${count(calls.length, "model call")}, ${took(made.stages[id].seconds)}, ${dollars(made.stages[id].cost)}`}
            onPointerEnter={() => setStage(id)} onPointerLeave={() => setStage(undefined)} onFocus={() => setStage(id)} onBlur={() => setStage(undefined)}>
            <span style={{ width: left }}><strong>{name}</strong><small className="tabular-nums">{took(made.stages[id].seconds)}, {dollars(made.stages[id].cost)}</small></span>
            <i className="span" style={{ left: left + began[id] * scale, width: Math.max(3, made.stages[id].seconds * scale) }} />
            {calls.map((c, k) => <i key={c.id} className={`call ${c.role} ${c.failed ? "failed" : ""}`} style={{ left: left + (began[id] + c.at) * scale,
              width: Math.max(3, c.seconds * scale - 2), top: 7 + lanes.get(c.id)! * LANE, animationDelay: `${300 + (began[id] + c.at) * 40 + k * 4}ms` }} />)}
          </div>
        );
      })}
      <p className="on-stage key run-key" style={{ top: y + 14 }}><i className="call fast" />Claude Haiku<i className="call vision" />Claude Sonnet
        <span>{took(total)} after preparing, {dollars(spent(made))} in all</span></p>
    </>
  );
}
