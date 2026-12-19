// Which rendered picture stands for an ingredient or an action. Names come from any family's recipe. What has no picture
// comes out of a packet with its name printed on it, and an action we don't recognise shows nothing at all.
// The pictures and the words that find them are made in web/art: see its README.

import found from "./pictures.json";
import type { Addition, Amount, Story, StoryStep } from "./story";

/** A still and a sheet of frames in public/pics, and the words to print on it if it is a packet. */
export interface Picture { src: string; label?: string; loop?: boolean }
interface About { words: string; loop?: boolean }
const groups = found as Record<"produce" | "katori" | "larder" | "kitchen", Record<string, About>>;

function indexOf(...order: (keyof typeof groups)[]) {
  const index = new Map<string, string>();
  for (const group of order) for (const [key, { words }] of Object.entries(groups[group])) {
    if (/^(packet|spoon)-/.test(key)) continue; // chosen by amount, below
    for (const word of words.split(" ")) if (word && !index.has(word)) index.set(word, key);
  }
  return index;
}
const whole = indexOf("produce", "katori", "larder");
const cut = indexOf("katori", "produce", "larder");
const isCut = /\b(chop|dice|slic|grat|minc|crush|shred|peel|cube|cut|julienne|paste|ground|fine)/;

const singular = (word: string, index: Map<string, string>) =>
  [word, word.replace(/ies$/, "y"), word.replace(/s$/, ""), word.replace(/es$/, "")].find((w) => index.has(w)) ?? word;

/** "Grated gajar" gives the bowl of shreds, "2 carrots" the whole ones. Pairs win over single words, the last word over the first. */
export function pictureKey(name: string | null | undefined): string | undefined {
  const text = (name ?? "").toLowerCase();
  const index = isCut.test(text) ? cut : whole;
  const words = text.split(/[^a-z]+/).filter(Boolean).map((w) => singular(w, index));
  for (let n = words.length - 2; n >= 0; n -= 1) {
    const pair = index.get(`${words[n]}_${words[n + 1]}`);
    if (pair) return pair;
  }
  return words.map((w) => index.get(w)).findLast(Boolean);
}

const powders: [RegExp, string][] = [
  [/\b(sugar|cheeni|chini|salt|namak|flour|maida|baking|corn ?flour|yeast|soda)\b/, "white"],
  [/\b(turmeric|haldi|besan|hing|asafoetida|mustard powder|curry powder)\b/, "yellow"],
  [/\b(lal mirch|paprika|(red )?chill?i (powder|flakes)|red chill?i|cayenne|kashmiri)\b/, "red"],
  [/\b(masala|(coriander|dhania|cumin|jeera|pepper|cinnamon|cardamom) powder|amchur|cocoa|coffee)\b/, "brown"],
];
const spoonful = (amount: Amount) => ["tsp", "tbsp", "pinch", "spoon"].includes(amount.unit);

/** Powder comes off a spoon or out of a packet, depending on how much. Everything else has its own way in. */
export function pictureFor(name: string | null | undefined, amount?: Amount | null): Picture {
  const key = pictureKey(name);
  const colour = powders.find(([words]) => words.test((name ?? "").toLowerCase()))?.[1];
  if (colour && amount && spoonful(amount) && `spoon-${colour}` in groups.larder) return { src: `/pics/spoon-${colour}` };
  if (colour && amount && !spoonful(amount)) return { src: `/pics/packet-${colour}`, label: name!.trim() };
  return key ? { src: `/pics/${key}` } : { src: "/pics/packet-any", label: name?.trim() || "?" };
}

/** As she used it, "grated carrot": chopped onion looks different from an onion. */
export function asUsed(story: Story, addition: Addition) {
  const line = story.ingredients.find((l) => l.additions.includes(addition.id));
  return addition.name && [line?.preparation, addition.name].filter(Boolean).join(" ");
}
export const pictureOf = (story: Story, addition: Addition) => pictureFor(asUsed(story, addition), addition.amount);

export const action = (key: string): Picture | undefined => key in groups.kitchen ? { src: `/pics/${key}`, loop: groups.kitchen[key].loop } : undefined;

export const flameFor = (heat: string) =>
  action(`flame-${/high|tez|full/i.test(heat) ? "high" : /low|slow|gentle|dheem/i.test(heat) ? "low" : "medium"}`);

/** Stirring, but only with a pan that looks like this one by now. The main thing in it decides. */
const pans: [RegExp, string][] = [
  [/carrot|gajar/, "stir-carrot"], [/spinach|palak|saag/, "stir-green"], [/tomato|tamatar|puree/, "stir-curry"],
  [/\b(rice|chawal|poha)/, "stir-rice"], [/potato|aloo|capsicum|shimla|cauliflower|gobi|cabbage|beans/, "stir-dry"], [/milk|doodh|cream|kheer/, "stir-white"],
];
function stirring(story: Story, t: number) {
  const pan = story.additions.filter((a) => a.start <= t).map((a) => (a.name ?? "").toLowerCase()).join(" ");
  const like = pans.find(([words]) => words.test(pan))?.[1];
  return like ? action(like) : undefined;
}

// One word counts only where an instruction begins: "Grate the carrot", not "Add grated carrot". Longer ones count anywhere.
const phrases = Object.entries(groups.kitchen).flatMap(([key, { words }]) => words.split("|").filter(Boolean)
  .map((phrase) => [new RegExp(phrase.includes(" ") || phrase.startsWith("whistle") ? `\\b${phrase}` : `(?:^|[.,;:]\\s*|\\b(?:and|then|to|lightly|gently) )${phrase}\\b`), key] as const));

/** What her hands are doing while nothing goes in. Nothing, if we have no picture that is true. */
export function actionFor(story: Story, step: StoryStep, t: number): Picture | undefined {
  const now = story.chapters.find((c) => c.kind === "action" && c.start <= t && t <= c.end)?.label;
  if (now === "Heat") return flameFor(step.heat ?? "");
  if (now === "Stir") return stirring(story, t) ?? (step.heat ? flameFor(step.heat) : undefined);
  const text = step.text.toLowerCase().replaceAll("-", " ");
  const first = phrases.flatMap(([phrase, key]) => { const at = text.search(phrase); return at < 0 ? [] : [{ at, key }]; })
    .sort((a, b) => a.at - b.at)[0];
  if (first) return action(first.key);
  if (/\b(stir|mix|cook|fry|roast|saut|thicken|brown|combine)/.test(text)) return stirring(story, t) ?? (step.heat ? flameFor(step.heat) : undefined);
  return step.heat || /\b(heat|melt|warm)/.test(text) ? flameFor(step.heat ?? "") : undefined;
}

const tones: [string, RegExp][] = [
  ["#f58f45", /carrot|gajar|orange|pumpkin|kaddu|sweet potato/], ["#9cc56a", /palak|spinach|saag|pea|matar|coriander|mint|okra|bhindi|capsicum|avocado|methi|broccoli/],
  ["#f07f63", /tomato|tamatar|makhani|lababdar|kadhai|tikka|curry|masala|rajma|pizza|pasta|strawberry/], ["#e792ac", /beet|rose|pomegranate|berry/],
  ["#c9a9d8", /brinjal|baingan|onion|pyaz|grape/], ["#d3a574", /chocolate|coffee|chai|tea|bread|toast|cake|chicken|mutton|roti|paratha|mushroom/],
  ["#cfe4ee", /milk|doodh|kheer|curd|dahi|raita|rice|chawal|coconut|paneer|fish|idli/], ["#f8bf29", /dal|haldi|turmeric|egg|anda|mango|aam|corn|besan|halwa|lemon|banana|potato|aloo/],
];
/** A page takes its colour from the dish: from its name if that says, otherwise from what is in it. */
export function toneFor(story: Pick<Story, "title" | "ingredients">) {
  const of = (text: string) => tones.find(([, words]) => new RegExp(`\\b(?:${words.source})`).test(text.toLowerCase()))?.[0];
  return of(story.title) ?? of(story.ingredients.map((l) => l.name).filter((n) => !/milk|oil|ghee|onion/i.test(n)).join(" ")) ?? "#f8bf29";
}
