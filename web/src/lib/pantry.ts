// Which rendered bowl stands for an ingredient. Names come from any family's recipe, so there is always an answer.
// The pictures are made by web/art/katori.py. Keep the keys the same there.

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
  herbs: "coriander dhania mint pudina curry methi fenugreek spinach palak herb leaf leaves tulsi",
  ginger: "ginger adrak garlic lahsun lehsun paste",
  coconut: "coconut nariyal",
  milk: "milk doodh dudh coconut_milk",
  ghee: "ghee butter makhan clarified_butter",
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
