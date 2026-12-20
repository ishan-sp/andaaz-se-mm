// Mirrors backend/src/andaaz/engine/making.py: change both together. Times are in seconds.
// Everything on the "How it was made" screen is read from here. Nothing is worked out again, only arranged.

export interface Tool { name: string; input: Record<string, unknown>; result: string }
export interface Call {
  id: string; stage: string; for: string; role: string; at: number; seconds: number; cost: number;
  tokens: [number, number]; tools: Tool[]; answer: string | null; failed?: string; times?: number[]; fix?: string[];
}
export interface Mention {
  id: string; kind: string; first: number; last: number; start: number; end: number; quote: string; means: string | null;
  tense: "now" | "upcoming" | "earlier" | "afterthought"; polarity: "added" | "not_added" | "optional";
  takes_back: string | null; amount: string | null;
}
export interface SeenEvent { id: string; kind: string; start: number; end: number; name: string | null; look: string; confidence: number; looks: string[] }
/** A food she named, with the moment it went in. `apart` is negative when it went in before the words. */
export interface Pair { mention: string; event: string; apart: number; by: string[]; sure: number }
export interface MadeItem {
  id: string; name: string | null; group: "matched" | "silent" | "unseen"; mentions: string[]; events: string[]; start: number;
  note: string | null; used: boolean; amount: string | null; source: string;
}
export interface Tile { t: number; held: string; action: "tips_in" | "held_over" | "stirs" | "none"; falls?: string | null }
/** A second look at a short stretch, for foods nobody had placed. */
export interface Closer { call: string; waiting: string[]; times: number[]; tiles: Tile[]; found: { name: string | null; start: number; end: number }[] }
export interface Estimate {
  call: string; item: string; name: string; times: number[]; tools: Tool[]; said: string | null; against: string | null;
  confidence: number | null; refused: string | null; kept: string | null;
}
export interface Point { t: number; at: number[]; near: number[][] }
export interface Board { times: number[]; across: number; width: number; height: number }
export interface MadeStep { id: string; template: string; start: number; end: number; slots: Record<string, string> }
export interface Making {
  version: number; duration: number; recorded: boolean; example?: boolean; image: string; frames: Board;
  sound: number[]; hiss: number[]; motion: number[]; lasting: number[]; peaks: number[];
  words: [number, number, string][]; word_count: number; mentions: Mention[]; events: SeenEvent[]; map: Point[];
  pairs: Pair[]; items: MadeItem[]; closer: Closer[]; amounts: Estimate[]; steps: MadeStep[];
  calls: Call[]; stages: Record<string, { seconds: number; cost: number }>; notes: string[];
}

/** The index of the frame closest to a time. The times are sorted. */
export function nearest(times: number[], t: number): number {
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (times[middle] < t) low = middle + 1;
    else high = middle;
  }
  return low > 0 && t - times[low - 1] <= times[low] - t ? low - 1 : low;
}

/** The largest grid of `count` boxes, each `ratio` times as tall as wide, that fits. */
export function fit(count: number, width: number, height: number, ratio: number, gap: number) {
  let best = { across: 1, w: 0 };
  for (let across = 1; across <= count; across += 1) {
    const down = Math.ceil(count / across);
    const w = Math.min((width - gap * (across - 1)) / across, (height - gap * (down - 1)) / down / ratio);
    if (w > best.w) best = { across, w };
  }
  return { ...best, down: Math.ceil(count / best.across) };
}

/** What the run came to, in one sentence. Every number is counted from the recipe, none is claimed. */
export function outcome(made: Making) {
  const used = made.items.filter((i) => i.used);
  const of = (source: string) => used.filter((i) => i.source === source).length;
  const sentBack = made.calls.filter((c) => c.for === "steps" && c.fix?.length).length;
  const refused = made.amounts.filter((a) => a.refused).length;
  const lost = made.calls.filter((c) => c.failed).length;
  return [
    `Of ${used.length} things that went in, ${of("heard")} amounts are her words, ${of("seen")} were judged from the video and ${of("unknown")} are left for her to answer.`,
    [refused && `${refused} ${refused === 1 ? "estimate was" : "estimates were"} refused`, sentBack && `${sentBack} ${sentBack === 1 ? "draft was" : "drafts were"} sent back`,
      lost && `${lost} ${lost === 1 ? "request" : "requests"} failed and the rest went on`].filter(Boolean).join(", "),
  ].filter(Boolean).join(" ").replace(/([^.])$/, "$1.");
}

export interface Hit { first: number; last: number; what: string; source: string; into: string; sure: number }

export function hitsOf(call: Call | undefined): Hit[] {
  try {
    return JSON.parse(call?.answer ?? "{}").landed ?? [];
  } catch {
    return []; // a long answer is shortened, so it may not parse
  }
}

/** A call's frames as the sheets it was shown: nine to a sheet, each starting on the last frame of the one before. */
export const sheetsOf = (times: number[]): number[][] =>
  Array.from({ length: Math.max(1, Math.ceil((times.length - 1) / 8)) }, (_, k) => times.slice(k * 8, k * 8 + 9));

/** When each stage began. Speech and video are read at the same time, and the rest follow. */
export function clock(made: Making): { began: Record<string, number>; total: number } {
  const took = (stage: string) => made.stages[stage]?.seconds ?? 0;
  const together = Math.max(took("speech"), took("vision"));
  const measure = together + took("resolve");
  const compose = measure + took("measure");
  return { began: { speech: 0, vision: 0, resolve: together, measure, compose }, total: compose + took("compose") };
}

/** Calls in as few rows as possible, so none cover each other. */
export function rows(calls: Call[]): Map<string, number> {
  const free: number[] = [];
  const out = new Map<string, number>();
  for (const call of [...calls].sort((a, b) => a.at - b.at)) {
    let row = free.findIndex((until) => until <= call.at + 0.05);
    if (row < 0) row = free.length;
    free[row] = call.at + call.seconds;
    out.set(call.id, row);
  }
  return out;
}

export const spent = (made: Making) => Object.values(made.stages).reduce((sum, s) => sum + s.cost, 0);
export const dollars = (cost: number) => (cost >= 0.995 ? `$${cost.toFixed(2)}` : `${(cost * 100).toFixed(cost < 0.01 ? 2 : 1)}¢`);
export const took = (s: number) => (s < 10 ? `${s.toFixed(1)} s` : `${Math.round(s)} s`);
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

/** A step's sentence, split where the checked amounts were filled in. */
export function sentence(template: string, slots: Record<string, string>): { text: string; slot?: string }[] {
  return template.split(/(\{(?:item|time):[^}]+\})/).filter(Boolean).map((part) => {
    const slot = part.slice(1, -1);
    return part.startsWith("{") && slots[slot] !== undefined ? { text: slots[slot], slot } : { text: part };
  });
}
