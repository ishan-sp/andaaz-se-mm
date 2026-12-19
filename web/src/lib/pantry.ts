// Which rendered picture stands for an ingredient or an action. Names come from any family's recipe, so there is always
// an answer: what has no picture of its own comes out of a packet with its name printed on it.
// The pictures are made by web/art/katori.py and web/art/action.py. Keep the keys the same there.

import type { Amount, Story, StoryStep } from "./story";

const names: Record<string, string> = {
  carrot: "carrot gajar radish mooli beetroot",
  sugar: "sugar cheeni chini shakkar mishri",
  salt: "salt namak soda",
  jaggery: "jaggery gud gur",
  khoya: "khoya mawa khoa crumb chhena",
  paneer: "paneer tofu cheese",
  cashew: "cashew kaju peanut moongphali",
  almond: "almond badam walnut akhrot nut dry_fruit",
  pistachio: "pistachio pista",
  raisin: "raisin kishmish date khajur tamarind imli",
  cardamom: "cardamom elaichi",
  clove: "clove laung",
  cinnamon: "cinnamon dalchini bay tejpatta",
  saffron: "saffron kesar",
  seeds: "cumin jeera zeera fennel saunf ajwain carom seed sesame til",
  mustard: "mustard rai sarson kalonji nigella pepper kalimirch",
  rice: "rice chawal poha vermicelli sevai",
  dal: "dal daal lentil moong toor arhar urad masoor",
  chickpea: "chickpea chana chole rajma bean",
  pea: "pea peas matar",
  flour: "flour atta maida cornflour powder",
  besan: "besan gram_flour semolina suji sooji rava",
  turmeric: "turmeric haldi hing asafoetida",
  chilli: "chilli_powder chili_powder red_chilli red_chili lal_mirch paprika",
  masala: "masala garam coriander_powder dhania_powder cumin_powder jeera_powder cardamom_powder spice amchur",
  onion: "onion pyaz pyaaz shallot",
  tomato: "tomato tamatar",
  potato: "potato aloo cauliflower gobi pumpkin",
  "green-chilli": "chilli chili mirch green_chilli green_chili",
  herbs: "coriander dhania mint pudina curry methi fenugreek herb leaf leaves tulsi",
  spinach: "spinach palak saag cabbage lettuce",
  chicken: "chicken murgh breast thigh mutton lamb meat gosht",
  fish: "fish machli machhi rohu salmon",
  prawn: "prawn shrimp jhinga",
  mince: "mince keema qeema",
  egg: "egg anda ande",
  butter: "butter makhan",
  capsicum: "capsicum bell_pepper shimla_mirch shimla",
  mushroom: "mushroom khumb",
  corn: "corn makai bhutta",
  gravy: "gravy puree tomato_puree tomato_paste sauce ketchup",
  ginger: "ginger adrak garlic lahsun lehsun paste",
  coconut: "coconut nariyal",
  milk: "milk doodh dudh coconut_milk",
  ghee: "ghee clarified_butter",
  oil: "oil tel",
  water: "water pani paani stock",
  cream: "cream malai condensed milkmaid",
  curd: "curd yogurt yoghurt dahi buttermilk chaas",
  honey: "honey shahad syrup chashni",
  "rose-water": "rose rose_water gulab kewra",
  "lemon-juice": "lemon nimbu lime vinegar sirka",
};

const index = new Map(Object.entries(names).flatMap(([key, all]) => all.split(" ").map((name) => [name, key] as const)));
const singular = (word: string) => index.has(word) ? word : word.replace(/(ies|es|s)$/, (end) => end === "ies" ? "y" : "");

/** "Grated Gajar" and "carrots" both give "carrot". Pairs win over single words, and the last word over the first. */
export function bowlFor(name: string | null | undefined): string {
  const words = (name ?? "").toLowerCase().split(/[^a-z]+/).filter(Boolean).map(singular);
  for (let n = words.length - 2; n >= 0; n -= 1) {
    const pair = index.get(`${words[n]}_${words[n + 1]}`);
    if (pair) return pair;
  }
  return words.map((w) => index.get(w)).findLast(Boolean) ?? "pieces";
}

/** A picture strip in public/food or public/act, and the words to print on it if it is a packet. */
export interface Picture { src: string; label?: string; loop?: boolean }

const powders: Record<string, string> = {
  sugar: "white", salt: "white", flour: "white", turmeric: "yellow", besan: "yellow", chilli: "red", masala: "brown",
};

/** Spices come off a spoon, larger amounts of powder out of a packet, and everything else into a bowl. */
export function pictureFor(name: string | null | undefined, amount?: Amount | null): Picture {
  const key = bowlFor(name);
  if (key === "pieces") return { src: "/act/packet-any", label: name?.trim() || "?" };
  const colour = powders[key];
  if (!colour) return { src: `/food/${key}` };
  if (!amount || ["tsp", "tbsp", "pinch", "spoon"].includes(amount.unit)) return { src: `/act/spoon-${colour}` };
  return { src: `/act/packet-${colour}`, label: name!.trim() };
}

export const flameFor = (heat: string): Picture =>
  ({ src: `/act/flame-${/high|tez|full/i.test(heat) ? "high" : /low|slow|gentle|dheem/i.test(heat) ? "low" : "medium"}`, loop: true });

/** What her hands are doing while nothing goes in. */
export function actionFor(story: Story, step: StoryStep, t: number): Picture {
  const now = story.chapters.find((c) => c.kind === "action" && c.start <= t && t <= c.end)?.label;
  if (now === "Heat") return flameFor(step.heat ?? "");
  if (now === "Stir") return { src: "/act/stir", loop: true };
  const text = step.text.toLowerCase();
  if (/\b(toss|flip|turn (it|them) over)/.test(text)) return { src: "/act/toss", loop: true };
  if (/\b(cover|lid)\b/.test(text)) return { src: "/act/lid" };
  if (/\b(stir|mix|cook|fry|roast|saut|thicken|simmer|boil|brown)/.test(text)) return { src: "/act/stir", loop: true };
  if (step.heat || /\b(heat|melt|warm)/.test(text)) return flameFor(step.heat ?? "");
  return { src: "/act/stir", loop: true };
}
