export type Source = "heard" | "seen" | "confirmed" | "unknown";
export type CueKind = "vague_quantity" | "gesture" | "doneness" | "spoken_quantity";

export interface Word {
  i: number;
  text: string;
  start: number;
  end: number;
  confidence: number;
  language: string | null;
}

export interface Cue {
  id: string;
  kind: CueKind;
  first_word: number;
  last_word: number;
  ingredient: string | null;
}

export interface StepSpan {
  id: string;
  first_word: number;
  last_word: number;
}

export interface Spotted {
  steps: StepSpan[];
  cues: Cue[];
}

export type Quantity =
  | { source: "unknown"; low: null; high: null; unit: string | null }
  | { source: Exclude<Source, "unknown">; low: number; high: number; unit: string };

export interface Reading {
  cue_id: string;
  quantity: Quantity;
  confidence: number;
  observation: string;
  frame_times: number[];
}

export interface Ingredient {
  name: string;
  quantity: Quantity;
  cue_id: string | null;
}

export interface Step {
  id: string;
  instruction: string;
  look_for: string | null;
  start: number;
  end: number;
  reference_frame: number | null;
  cue_ids: string[];
}

export interface Question {
  id: string;
  cue_id: string;
  prompt: string;
  start: number;
  end: number;
}

export interface Recipe {
  title: string;
  ingredients: Ingredient[];
  steps: Step[];
  questions: Question[];
}
