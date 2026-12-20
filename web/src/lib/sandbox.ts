// The sample recipe can be changed without an account. Nothing leaves the browser tab.
// Real recipes are always changed by the server (engine/corrections.py). This only acts out the same results.
import { amountOf, matches, readAmount, stepAt } from "./story";
import type { Addition, Amount, Change, Correction, Reply, Story } from "./story";

/** Each example keeps its own changes. */
const keyOf = (id: string) => `andaaz-${id}`;
type Edit = Extract<Change, { action: "answer" | "correct" }>;
interface Saved { edits: { change: Edit; text: string }[]; applied: number }

const memory = new Map<string, Saved>();
function load(id: string): Saved {
  const kept = memory.get(id) ?? { edits: [], applied: 0 };
  try { return JSON.parse(sessionStorage.getItem(keyOf(id)) ?? "null") ?? kept; } catch { return kept; }
}
function save(id: string, next: Saved) {
  memory.set(id, next);
  try { sessionStorage.setItem(keyOf(id), JSON.stringify(next)); } catch { /* private mode: kept until reload */ }
}

/** What an answer means, in the same words as a correction. */
function asCorrection(story: Story, change: Edit): Correction | undefined {
  if (change.action === "correct") return change.correction;
  const { questionId, choice, low, high, unit } = change.answer;
  const question = story.questions.find((q) => q.id === questionId);
  if (!question) return undefined;
  const item_id = question.addition;
  if (low !== undefined && unit) return { op: "set_amount", item_id, low, high: high ?? low, unit };
  if (question.kind === "what_was_this") return choice === "nothing" ? { op: "reject", item_id } : { op: "rename", item_id, name: choice };
  if (question.kind === "same_or_more" && choice === "part") {
    const first = story.additions.find((a) => a.id !== item_id && a.name === story.additions.find((x) => x.id === item_id)?.name);
    return first ? { op: "merge", item_id: first.id, other_id: item_id } : undefined;
  }
  return { op: choice === "No" ? "reject" : "confirm", item_id };
}

const called = (a: Addition) => `${a.amount ? `${amountOf(a)} ` : ""}${a.name}`;

function putInStep(story: Story, addition: Addition) {
  const step = stepAt(story, addition.start) ?? story.steps[0];
  addition.step_id = step.id;
  if (step.additions.includes(addition.id)) return;
  step.additions.push(addition.id);
  step.pieces.push({ text: " Add ", addition: null }, { text: called(addition), addition: addition.id }, { text: ".", addition: null });
}

function takeOut(story: Story, id: string) {
  story.additions = story.additions.filter((a) => a.id !== id);
  for (const step of story.steps) {
    const at = step.pieces.findIndex((p) => p.addition === id);
    if (at < 0) continue;
    const joins = (n: number) => /^(, then |, | and )$/.test(step.pieces[n]?.text ?? "");
    if (step.pieces[at - 1]?.text === " Add ") step.pieces.splice(at - 1, 3);
    else if (joins(at - 1)) step.pieces.splice(at - 1, 2);
    else if (joins(at + 1)) step.pieces.splice(at, 2);
    else step.pieces.splice(at, 1, { text: "nothing else", addition: null });
    step.additions = step.additions.filter((a) => a !== id);
  }
}

function apply(story: Story, change: Edit): string {
  const correction = asCorrection(story, change);
  if (!correction) return "Answered";
  const { op, item_id } = correction;
  const item = story.additions.find((a) => a.id === item_id);
  const name = item?.name ?? "That ingredient";
  story.questions = story.questions.filter((q) => q.addition !== (op === "merge" ? correction.other_id : item_id)
    || op === "retime" || op === "rename" && q.kind !== "what_was_this");
  if (op === "add") {
    const start = correction.start ?? 0;
    const id = `s${Math.round(start * 10)}-${story.additions.length}`;
    const addition: Addition = {
      id, name: correction.name!.trim().toLowerCase(), start, end: correction.end ?? start + 2, pours: 1, amount: null,
      moments: [{ id: `${id}-0`, start, end: correction.end ?? start + 2 }], source: "unknown", status: "ask", optional: false, step_id: null,
      why: "You added it.", note: null, quotes: [], frames: [], measured_against: null, typical: null, millilitres: null, search: correction.name!.toLowerCase(),
    };
    story.additions.push(addition);
    putInStep(story, addition);
    story.waiting = story.waiting.filter((w) => w.name !== addition.name);
    return `${addition.name} added`;
  }
  if (op === "confirm" && !item) {
    const left = story.left_out.find((x) => x.id === item_id);
    if (!left) return "Confirmed";
    story.left_out = story.left_out.filter((x) => x.id !== item_id);
    apply(story, { action: "correct", correction: { op: "add", name: left.name, start: story.steps.at(-1)?.start ?? 0 } });
    return `${left.name} was added`;
  }
  if (!item) return "Changed";
  if (op === "set_amount") {
    item.amount = { low: correction.low!, high: correction.high ?? correction.low!, unit: correction.unit! };
    item.source = "confirmed";
    item.status = "sure";
    putInStep(story, item);
    for (const step of story.steps) for (const p of step.pieces) if (p.addition === item.id) p.text = called(item);
    return `${name}: ${amountOf(item)}`;
  }
  if (op === "rename") {
    item.name = correction.name!.trim().toLowerCase();
    item.search = item.name;
    putInStep(story, item);
    for (const step of story.steps) for (const p of step.pieces) if (p.addition === item.id) p.text = called(item);
    story.waiting = story.waiting.filter((w) => w.name !== item.name);
    return `${item.name} is what went in`;
  }
  if (op === "retime") {
    item.start = correction.start!;
    item.end = correction.end!;
    item.moments = [{ id: `${item.id}-0`, start: item.start, end: item.end }];
    return `${name}: moved to another moment`;
  }
  if (op === "merge") {
    const other = story.additions.find((a) => a.id === correction.other_id);
    if (!other) return "Changed";
    item.moments = [...item.moments, ...other.moments].sort((a, b) => a.start - b.start);
    takeOut(story, other.id);
    return `${name}: counted once`;
  }
  if (op === "reject") {
    story.left_out.push({ id: item.id, name, why: "You said it was not added." });
    takeOut(story, item.id);
    return `${name} was not added`;
  }
  putInStep(story, item);
  return `${name} was added`;
}

function settle(story: Story): Story {
  story.additions.sort((a, b) => a.start - b.start);
  const inside = story.additions.filter((a) => a.name && a.step_id);
  const old = new Map(story.ingredients.map((i) => [i.name, i]));
  story.ingredients = [...new Set(inside.map((a) => a.name!))].map((name) => {
    const mine = inside.filter((a) => a.name === name);
    const amounts: Amount[] = [];
    for (const { amount } of mine) {
      if (!amount) continue;
      const same = amounts.find((x) => x.unit === amount.unit);
      if (same) { same.low += amount.low; same.high += amount.high; } else amounts.push({ ...amount });
    }
    const optional = mine.every((a) => a.optional);
    return {
      key: optional ? `${name}-optional` : name, name, preparation: old.get(name)?.preparation ?? null, optional,
      total: { amounts, unknown: mine.filter((a) => !a.amount).length }, additions: mine.map((a) => a.id),
    };
  });
  story.chapters = [...story.chapters.filter((c) => c.kind !== "add"), ...story.additions.flatMap((a) => a.moments.map((m) => (
    { kind: "add" as const, start: m.start, end: m.end, label: a.name ?? "Unknown ingredient", addition: a.id })))].sort((a, b) => a.start - b.start);
  for (const step of story.steps) step.text = step.pieces.map((p) => p.text).join("");
  story.trust = { heard: 0, seen: 0, confirmed: 0, unknown: 0, open: story.questions.length };
  for (const a of inside) story.trust[a.source] += 1;
  return story;
}

export function replay(base: Story, { edits, applied }: Saved): Story {
  const story = structuredClone(base);
  story.read_only = null;
  for (const { change } of edits.slice(0, applied)) apply(story, change);
  if (applied) settle(story);
  story.version = applied;
  story.history = { applied, can_undo: applied > 0, can_redo: applied < edits.length, entries: edits.map((e, n) => ({ n: n + 1, text: e.text })) };
  return story;
}

export const sandboxStory = (base: Story, id = "sample") => replay(base, load(id));

export function sandboxChange(base: Story, change: Change, id = "sample"): Story {
  const saved = load(id);
  switch (change.action) {
    case "undo": save(id, { ...saved, applied: Math.max(0, saved.applied - 1) }); break;
    case "redo": save(id, { ...saved, applied: Math.min(saved.edits.length, saved.applied + 1) }); break;
    case "restore": save(id, { ...saved, applied: change.revision }); break;
    default: {
      const text = apply(replay(base, saved), change);
      save(id, { edits: [...saved.edits.slice(0, saved.applied), { change, text }], applied: saved.applied + 1 });
    }
  }
  return sandboxStory(base, id);
}

/** The free half of engine/assistant.py: amounts, missing ingredients and "when". The rest needs a model. */
export function sandboxAsk(story: Story, text: string, at: number): Reply {
  const unclear = (said: string): Reply => ({ kind: "unclear", text: said, source: "recipe", moments: [] });
  const low = text.toLowerCase();
  const words = low.split(/[^\p{L}\p{M}]+/u).filter((w) => w.length > 2);
  const items = story.additions.filter((a) => a.name && words.some((w) => a.search.split(" ").includes(w) || a.name === w));
  const moments = items.flatMap((a) => a.moments.map((m) => ({ label: called(a), start: m.start, end: m.end })));
  const said = /(?:was|were|is|tha|thi|=)\s+(?:about\s+)?([\d./½¼¾⅓⅔-]+|aadha|half|ek|one|do|two|teen|three|chaar|four)\s+([a-z]+)/.exec(low);
  if (said && items.length) {
    if (items.length > 1) return { kind: "unclear", text: `The ${items[0].name} goes in more than once. Tap the amount that is wrong.`, source: "recipe", moments };
    const amount = readAmount(said[1]);
    if (amount) {
      const unit = said[2].replace(/s$/, "").replace(/^(tablespoon|chammach)$/, "tbsp").replace(/^teaspoon$/, "tsp");
      return { kind: "change", text: `${items[0].name}: ${amountOf({ ...items[0], source: "confirmed", amount: { ...amount, unit } })}`, source: "recipe", moments, change: { op: "set_amount", item_id: items[0].id, ...amount, unit } };
    }
  }
  const missing = /(?:also|too|forgot|missed|bhi)\b.*?\b(?:put|added|add|some|used)?\s*(?:some\s+)?([a-z]{3,})\s*(?:here|too|now|in)?[.!]?$/.exec(low);
  if (missing && !items.length && !text.includes("?")) {
    const start = Math.min(Math.max(at, 0), story.duration - 2);
    return { kind: "change", text: `${missing[1]} added`, source: "recipe", moments: [], change: { op: "add", name: missing[1], start, end: start + 2 } };
  }
  const other = /\b(?:instead|use|swap|replace|without|don.t have)\b/.test(low);
  const swap = other && story.help?.swaps.find((s) => low.includes(s.ingredient) || s.instead.toLowerCase().split(" ").some((w) => w.length > 3 && low.includes(w)));
  if (swap) return { kind: "answer", text: `Instead of ${swap.ingredient}, use ${swap.instead}. ${swap.changes}`, source: "kitchen", moments: [] };
  if (items.length) {
    const name = items[0].name!;
    return { kind: "play", text: moments.length > 1 ? `The ${name} goes in ${moments.length} times.` : `The ${name} goes in here.`, source: "recipe", moments };
  }
  const line = matches(story, text).lines[0];
  if (line) return { kind: "play", text: "She says it here.", source: "recipe", moments: [{ label: line.text, start: line.start, end: line.end }] };
  return unclear("In the sample I can find ingredients, change amounts and add what is missing. Open questions work on your own recordings.");
}
