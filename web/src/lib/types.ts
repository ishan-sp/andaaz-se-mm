// Mirrors backend/src/andaaz/contracts.py: change both together.
// Only the types the web app receives are here. Times are in seconds.

export type Source = "heard" | "seen" | "confirmed" | "unknown";

export type Quantity =
  | { source: "unknown"; low?: null; high?: null; unit?: string | null }
  | { source: Exclude<Source, "unknown">; low: number; high: number; unit: string };

export interface Ingredient {
  name: string;
  quantity: Quantity;
  cue_id?: string | null;
  typical?: string | null; // a usual amount for this dish, not from this video
}

export interface Step {
  id: string;
  instruction: string;
  look_for?: string | null;
  start: number;
  end: number;
  reference_frame?: number | null;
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
