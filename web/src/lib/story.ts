// Mirrors backend/src/andaaz/engine/story.py: change both together. Times are in seconds.
// Decisions about cooking are made there. This file only moves through the result.

export type Source = "heard" | "seen" | "confirmed" | "unknown";
export type Status = "sure" | "check" | "ask";

export interface Amount { low: number; high: number; unit: string }
export interface Span { id: string; start: number; end: number }
export interface Cut { start: number; end: number; caption: string }
export interface Film { cuts: Cut[]; seconds: number; left_out: number }

export interface IngredientLine {
  key: string;
  name: string;
  preparation: string | null;
  optional: boolean;
  total: { amounts: Amount[]; unknown: number };
  additions: string[];
}

export interface Addition {
  id: string;
  name: string | null;
  start: number;
  end: number;
  moments: Span[];
  pours: number;
  amount: Amount | null;
  source: Source;
  status: Status;
  optional: boolean;
  step_id: string | null;
  why: string;
  note: string | null;
  quotes: string[];
  frames: number[];
  measured_against: string | null;
  typical: Amount | null;
  millilitres: Amount | null;
  search: string;
}

export interface StoryStep {
  id: string;
  title?: string | null;
  shots?: Cut[];
  pieces: { text: string; addition: string | null }[];
  text: string;
  look_for: string | null;
  heat: string | null;
  start: number;
  end: number;
  frame: number | null;
  additions: string[];
  timers: { seconds: number; label: string }[];
}

export interface Chapter {
  kind: "add" | "action" | "done" | "gap";
  start: number;
  end: number;
  label: string;
  addition: string | null;
}

export type QuestionKind = "amount" | "which_amount" | "same_or_more" | "was_it_added" | "which_one" | "what_was_this";

export interface Question {
  id: string;
  kind: QuestionKind;
  addition: string;
  prompt: string;
  effect: string;
  start: number;
  end: number;
  options: { value: string; label: string; start: number | null; end: number | null }[];
  amounts: Amount[];
  suggestion: Amount | null;
  suggestion_label: string | null;
  hers: string | null;
}

export interface Glance {
  minutes: number | null;
  usual_minutes: number[] | null;
  serves: number | null;
  usual_serves: number[] | null;
  covers: "whole" | "stops_early" | "starts_late" | "unclear";
  missing: string | null;
}

export interface Tip { text: string; quote: string; start: number; end: number; step_id: string | null }

/** General knowledge about the dish. Always shown apart from what is hers. */
export interface Help {
  problems: { step: string | null; problem: string; rescue: string }[];
  swaps: { ingredient: string; instead: string; changes: string }[];
  keep: string | null;
}

/** Mirrors Reply in backend/src/andaaz/engine/assistant.py. */
export interface Reply {
  kind: "play" | "change" | "answer" | "unclear";
  text: string;
  source: "recipe" | "kitchen" | "video";
  moments: { label: string; start: number; end: number }[];
  change?: Correction;
}

export interface Story {
  title: string;
  version: number;
  duration: number;
  mode: "full" | "visual_only" | "speech_only" | "recipe_only";
  read_only: string | null;
  her_language: string | null;
  reread: boolean;
  trust: Record<Source | "open", number>;
  glance: Glance;
  ingredients: IngredientLine[];
  additions: Addition[];
  left_out: { id: string; name: string; why: string }[];
  waiting: { name: string; preparation: string | null; frame: number }[];
  tools: string[];
  tips: Tip[];
  help: Help | null;
  steps: StoryStep[];
  chapters: Chapter[];
  questions: Question[];
  films: Partial<Record<"short" | "additions" | "doneness", Film>>;
  lines: { start: number; end: number; text: string }[];
  notes: string[];
  history: { applied: number; can_undo: boolean; can_redo: boolean; entries: { n: number; text: string }[] };
  media: { video: string | null; frames: Record<string, string>; expires_in: number };
}

// --- changes -----------------------------------------------------------------

export interface Answer { questionId: string; choice?: string; low?: number; high?: number; unit?: string }

export interface Correction {
  op: "set_amount" | "confirm" | "reject" | "rename" | "retime" | "merge" | "separate" | "add";
  item_id?: string;
  other_id?: string;
  name?: string;
  low?: number;
  high?: number;
  unit?: string;
  start?: number;
  end?: number;
}

export type Change =
  | { action: "answer"; answer: Answer }
  | { action: "correct"; correction: Correction }
  | { action: "undo" | "redo" }
  | { action: "restore"; revision: number };

/** Shows a new amount before the server has answered. Everything else waits for the real document. */
export function preview(story: Story, change: Change): Story {
  const reply = change.action === "answer" ? change.answer : change.action === "correct"
    && change.correction.op === "set_amount" ? change.correction : undefined;
  if (!reply || reply.low === undefined || !reply.unit) return story;
  const target = "questionId" in reply
    ? story.questions.find((q) => q.id === reply.questionId)?.addition : (reply as Correction).item_id;
  const amount = { low: reply.low, high: reply.high ?? reply.low, unit: reply.unit };
  return {
    ...story,
    additions: story.additions.map((a) => a.id === target ? { ...a, amount, source: "confirmed", status: "sure" } : a),
  };
}

// --- moving through the video -------------------------------------------------

export function timecode(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export const pours = (story: Story) => story.chapters.filter((c) => c.kind === "add");

/** Half a second of slack, so pressing Previous twice does not get stuck on the same pour. */
export const nextPour = (story: Story, t: number) => pours(story).find((c) => c.start > t + 0.5);
export const previousPour = (story: Story, t: number) => pours(story).filter((c) => c.start < t - 1).at(-1);

export const stepAt = (story: Story, t: number) =>
  story.steps.findLast((s) => s.start <= t && t <= s.end) ?? story.steps.findLast((s) => s.start <= t);

/** Everything that has gone in by now, each name once. */
export function inThePan(story: Story, t: number) {
  const names = story.additions.filter((a) => a.name && a.status !== "ask" && a.start <= t
    || a.name && a.status === "ask" && a.step_id && a.start <= t).map((a) => a.name!);
  return [...new Set(names)];
}

/** What to show over the picture at this moment. */
export function captionsAt(story: Story, t: number) {
  return story.additions.filter((a) => a.name && a.step_id
    && a.moments.some((m) => m.start - 0.5 <= t && t <= m.end + 1.5));
}

export const lineAt = (story: Story, t: number) => story.lines.find((l) => l.start <= t && t <= l.end + 0.4);

export function matches(story: Story, query: string) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const hit = (text: string) => words.every((w) => text.toLowerCase().includes(w));
  return {
    additions: new Set(story.additions.filter((a) => hit(a.search)).map((a) => a.id)),
    lines: words.length ? story.lines.filter((l) => hit(l.text)).slice(0, 8) : [],
  };
}

/** The questions she can answer without the video in front of her, in her language where we have it. */
export function messageToHer(story: Story) {
  const asks = story.questions.filter((q) => q.kind !== "which_one" && q.kind !== "what_was_this").map((q) => q.hers ?? q.prompt);
  return asks.length > 1 ? asks.map((text, n) => `${n + 1}. ${text}`).join("\n") : asks[0] ?? "";
}

/** The parts of the short film that belong to a step. Every step has something to show. */
export function stepCuts(story: Story, step: StoryStep): Cut[] {
  if (step.shots?.length) return step.shots;
  const next = story.steps[story.steps.indexOf(step) + 1];
  const first = story.steps[0] === step;
  const cuts = (story.films.short?.cuts ?? []).filter((c) => {
    const middle = (c.start + c.end) / 2;
    return (first || middle >= step.start - 1) && (!next || middle < next.start - 1);
  });
  return cuts.length ? cuts : [{ start: step.start, end: Math.max(Math.min(step.end, step.start + 15), step.start + 2), caption: "" }];
}

/** How we know an amount, in words anyone understands. */
export function sourceOf(a: Pick<Addition, "source" | "typical">) {
  if (a.source === "heard") return "She said it";
  if (a.source === "seen") return "Estimated from the video";
  if (a.source === "confirmed") return "Confirmed by you";
  return a.typical ? `She didn’t say. Recipes usually use ${showAmount(a.typical)}` : "She didn’t say how much";
}

/** Where the film goes next. `undefined` means it has ended. */
export function filmStep(cuts: Cut[], index: number, t: number): { index: number; jump?: number } | undefined {
  const cut = cuts[index];
  if (!cut) return undefined;
  if (t < cut.end - 0.04) return { index };
  const next = cuts[index + 1];
  return next && { index: index + 1, jump: next.start };
}

// --- amounts --------------------------------------------------------------------

const fractions: [number, string][] = [[0.25, "¼"], [1 / 3, "⅓"], [0.5, "½"], [2 / 3, "⅔"], [0.75, "¾"]];

const plurals: Record<string, string> = {
  cup: "cups", pinch: "pinches", packet: "packets", spoon: "spoons", katori: "katoris", glass: "glasses", handful: "handfuls",
};

const metric = new Set(["g", "kg", "ml", "litre"]);

function pretty(value: number, unit: string) {
  const whole = Math.floor(value + 0.02);
  const part = fractions.find(([size]) => Math.abs(value - whole - size) < 0.02);
  if (part && whole < 10 && !metric.has(unit)) return `${whole || ""}${part[1]}`;
  return String(value >= 10 ? Math.round(value * 10) / 10 : Math.round(value * 100) / 100);
}

export function showAmount({ low, high, unit }: Amount, scale = 1) {
  const a = pretty(low * scale, unit);
  const b = pretty(high * scale, unit);
  return `${a === b ? a : `${a}–${b}`} ${high * scale > 1 ? plurals[unit] ?? unit : unit === "pieces" ? "piece" : unit}`;
}

/** An estimate always says "about". */
export function amountOf(addition: Addition, scale = 1) {
  return addition.amount ? `${addition.source === "seen" ? "about " : ""}${showAmount(addition.amount, scale)}` : "";
}

const counted = new Set(["peanut", "cashew", "almond", "raisin", "pistachio", "walnut", "pea", "lentil", "clove", "chickpea"]);

/** 4 green chillies, 10 curry leaves. Mirrors several() in backend/src/andaaz/engine/audit.py. */
function several(name: string) {
  for (const [one, many] of [["leaf", "leaves"], ["chilli", "chillies"], ["tomato", "tomatoes"], ["potato", "potatoes"]]) {
    if (name.endsWith(one)) return name.slice(0, -one.length) + many;
  }
  return name.endsWith("s") ? name : `${name}s`;
}

/** An addition the way a recipe says it: "2 tbsp ghee", "4 green chillies". */
export function called(addition: Addition, scale = 1) {
  const name = addition.name ?? "something";
  const { amount } = addition;
  if (!amount) return name;
  const pieces = amount.unit === "pieces";
  const many = pieces ? amount.high * scale > 1 : counted.has(name.split(" ").at(-1)!);
  return `${amountOf(addition, scale).replace(/ pieces?$/, "")} ${many ? several(name) : name}`;
}

/** A step's instruction for this many servings. */
export function instruction(story: Story, step: StoryStep, scale = 1) {
  if (scale === 1) return step.text;
  return step.pieces.map((p) => {
    const a = p.addition && story.additions.find((x) => x.id === p.addition);
    return a && a.amount ? called(a, scale) : p.text;
  }).join("");
}

export function showTotal({ amounts, unknown }: IngredientLine["total"], scale = 1) {
  const known = amounts.map((a) => showAmount(a, scale)).join(" + ");
  if (!unknown) return known;
  return known ? `${known} + ${unknown} not known` : "Amount not known";
}

const spoken: Record<string, number> = {
  aadha: 0.5, adha: 0.5, half: 0.5, paav: 0.25, quarter: 0.25, paun: 0.75, dedh: 1.5, dhai: 2.5,
  ek: 1, one: 1, do: 2, two: 2, teen: 3, three: 3, char: 4, chaar: 4, four: 4, paanch: 5, five: 5,
};

function readNumber(text: string): number | undefined {
  const word = text.trim().toLowerCase();
  if (word in spoken) return spoken[word];
  for (const [size, sign] of fractions) {
    if (word.endsWith(sign)) {
      const whole = word.slice(0, -1).trim();
      return /^\d*$/.test(whole) ? Number(whole || 0) + size : undefined;
    }
  }
  const mixed = /^(?:(\d+)\s+)?(\d+)\/(\d+)$/.exec(word);
  if (mixed) return Number(mixed[3]) ? Number(mixed[1] ?? 0) + Number(mixed[2]) / Number(mixed[3]) : undefined;
  return /^(\d+(\.\d*)?|\.\d+)$/.test(word) ? Number(word) : undefined;
}

/** Reads "2", "1/2", "1 1/2", "½", "aadha", "2-3" and "2 to 3". */
export function readAmount(text: string): { low: number; high: number } | undefined {
  const parts = text.replace(",", ".").split(/\s*(?:-|–|\bto\b|\bse\b)\s*/i);
  if (parts.length > 2) return undefined;
  const [low, high = low] = parts.map(readNumber);
  return low !== undefined && high !== undefined && low > 0 && high >= low && high <= 100_000 ? { low, high } : undefined;
}

export function shoppingList(story: Story, scale = 1) {
  return [story.title, ...story.ingredients.map((i) =>
    `- ${i.name}${i.optional ? " (optional)" : ""}: ${showTotal(i.total, scale)}`),
  ...(story.waiting.length ? [`Also laid out, amount not known: ${story.waiting.map((w) => w.name).join(", ")}`] : [])].join("\n");
}
