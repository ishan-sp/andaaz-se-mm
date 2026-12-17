import { useId, useState } from "react";
import type { FormEvent } from "react";
import type { AnswerInput } from "../lib/api";
import type { Question } from "../lib/types";
import { timecode } from "./EvidencePlayer";
import type { EvidenceClip } from "./EvidencePlayer";

const quickUnits = ["spoon", "katori", "pinch"];

export function AskDadiCard({ question, version, onSave, onPlay }: {
  question: Question;
  version: number;
  onSave: (answer: AnswerInput) => Promise<void>;
  onPlay?: (clip: EvidenceClip) => void;
}) {
  const label = useId();
  const [low, setLow] = useState("");
  const [high, setHigh] = useState("");
  const [unit, setUnit] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const minimum = Number(low);
    const maximum = high === "" ? minimum : Number(high);
    if (maximum < minimum) {
      setError("The upper amount must be at least the starting amount.");
      return;
    }
    setError("");
    setSaving(true);
    try {
      await onSave({ questionId: question.id, low: minimum, high: maximum, unit: unit.trim(), version });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t save the amount. Try again.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="question" aria-labelledby={label} onSubmit={save}>
      <p id={label} className="question-text">{question.prompt}</p>
      {onPlay ? (
        <button className="clip-button" type="button" onClick={() => onPlay(question)}>
          Play question clip · {timecode(question.start)}–{timecode(question.end)}
        </button>
      ) : <p className="timecode tabular-nums">{timecode(question.start)}–{timecode(question.end)}</p>}
      <fieldset className="answer-fields" disabled={saving}>
        <legend className="sr-only">Confirmed amount</legend>
        <div className="answer-amounts">
          <label className="field">
            <span>Amount</span>
            <input type="number" min="0" step="any" required value={low} onChange={(event) => setLow(event.target.value)} />
          </label>
          <label className="field">
            <span>Up to (optional)</span>
            <input type="number" min="0" step="any" value={high} onChange={(event) => setHigh(event.target.value)} />
          </label>
        </div>
        <div className="quick-units" role="group" aria-label="Quick units">
          {quickUnits.map((option) => (
            <button
              type="button" key={option} className="button secondary"
              aria-pressed={unit === option} onClick={() => setUnit(option)}
            >{option}</button>
          ))}
        </div>
        <label className="field">
          <span>Unit</span>
          <input
            value={unit} required maxLength={40} placeholder="e.g. grams"
            onChange={(event) => setUnit(event.target.value)}
          />
        </label>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button primary" type="submit" disabled={!low || !unit.trim()}>
          {saving ? "Saving…" : "Save amount"}
        </button>
      </fieldset>
    </form>
  );
}
