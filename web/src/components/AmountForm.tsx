import { useId, useState } from "react";
import { readAmount, showAmount } from "../lib/story";
import type { Amount } from "../lib/story";

const units = ["tsp", "tbsp", "cup", "g", "kg", "ml", "litre", "pinch", "handful", "pieces", "spoon", "katori", "glass"];
const own = "Her own measure…";

/** One way to type an amount, used everywhere. Accepts what people write, and says exactly what will be saved. */
export function AmountForm({ start, saving, onSave }: {
  start?: Amount | null;
  saving: boolean;
  onSave: (amount: Amount) => Promise<boolean>;
}) {
  const id = useId();
  const [text, setText] = useState(start ? start.low === start.high ? `${start.low}` : `${start.low}-${start.high}` : "");
  const known = !start || units.includes(start.unit);
  const [unit, setUnit] = useState(start ? known ? start.unit : own : "tbsp");
  const [other, setOther] = useState(start && !known ? start.unit : "");
  const [left, setLeft] = useState(false);
  const amount = readAmount(text);
  const name = (unit === own ? other : unit).trim();
  const wrong = left && text.trim() !== "" && !amount;

  return (
    <form className="amount-form" onSubmit={(event) => {
      event.preventDefault();
      if (amount && name && !saving) void onSave({ ...amount, unit: name });
    }}>
      <label className="field">
        <span>Amount</span>
        <input value={text} maxLength={30} inputMode="text" autoComplete="off" placeholder="2, 1/2, aadha or 2-3"
          aria-invalid={wrong} aria-describedby={wrong ? `${id}-error` : undefined}
          onChange={(event) => { setText(event.target.value); if (wrong) setLeft(false); }} onBlur={() => setLeft(true)} />
      </label>
      <label className="field">
        <span>Unit</span>
        <select value={unit} onChange={(event) => setUnit(event.target.value)}>
          {[...units, own].map((u) => <option key={u}>{u}</option>)}
        </select>
      </label>
      {unit === own && (
        <label className="field wide">
          <span>What does she use?</span>
          <input value={other} maxLength={40} placeholder="e.g. steel katori" onChange={(event) => setOther(event.target.value)} />
        </label>
      )}
      {wrong && <p id={`${id}-error`} className="form-error" role="alert">Use a number, such as 2, 1/2 or 2-3.</p>}
      <button className="button primary" type="submit" disabled={!amount || !name || saving}>
        {saving ? "Saving…" : amount && name ? `Save ${showAmount({ ...amount, unit: name })}` : "Save amount"}
      </button>
    </form>
  );
}
