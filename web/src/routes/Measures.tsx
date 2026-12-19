import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { Icon } from "../components/Icon";
import { listMeasures, saveMeasure } from "../lib/api";

const USUAL: [string, number][] = [["katori", 150], ["glass", 250], ["spoon", 10], ["ladle", 60]];
const CUP = 240;

/** A vessel drawn at its true size next to the others: twice as tall holds eight times as much. */
function Vessel({ name, holds, most }: { name: string; holds: number; most: number }) {
  const size = Math.max(0.2, Math.cbrt(Math.min(holds, most) / most)) * 128;
  const spoon = /spoon|chammach|chamach|ladle|karchhi|kadchi/.test(name);
  const tall = /glass|gilas|cup|mug|jar|lota/.test(name);
  return (
    <svg className="vessel" viewBox="0 0 150 140" aria-hidden="true">
      <g transform={`translate(75 132) scale(${size / 100})`}>
        {spoon ? <>
          <path d="M18 -16C40 -30 58 -52 72 -78" fill="none" stroke="var(--edge)" strokeWidth="6" strokeLinecap="round" />
          <path d="M-46 -24C-46 -6 -28 0 -10 0S26 -6 26 -24Z" fill="var(--haldi)" /><ellipse cx="-10" cy="-24" rx="36" ry="9" fill="var(--brass-soft)" stroke="var(--brass)" strokeWidth="2.5" />
        </> : tall ? <>
          <path d="M-34 -84L-26 -5C-25 -1 -14 0 0 0S25 -1 26 -5L34 -84Z" fill="var(--haldi)" /><ellipse cx="0" cy="-84" rx="34" ry="9" fill="var(--brass-soft)" stroke="var(--brass)" strokeWidth="2.5" />
        </> : <>
          <path d="M-54 -52C-52 -18 -34 0 0 0S52 -18 54 -52Z" fill="var(--haldi)" /><ellipse cx="0" cy="-52" rx="54" ry="13" fill="var(--brass-soft)" stroke="var(--brass)" strokeWidth="2.5" />
        </>}
      </g>
    </svg>
  );
}

const compared = (ml: number) => {
  const cups = ml / CUP;
  if (cups >= 0.2) return `${Number(cups.toFixed(cups < 1 ? 2 : 1))} of a standard cup`.replace(/^1 of a/, "1");
  return `${Number((ml / 15).toFixed(1))} tbsp`;
};

export function Measures() {
  const cache = useQueryClient();
  const query = useQuery({ queryKey: ["measures"], queryFn: listMeasures });
  const [name, setName] = useState("");
  const [millilitres, setMillilitres] = useState("");
  const save = useMutation({
    mutationFn: () => saveMeasure(name.trim().toLowerCase(), Number(millilitres)),
    onSuccess: (result) => {
      cache.setQueryData<{ measures: Record<string, number> }>(["measures"], (previous) => ({
        measures: { ...previous?.measures, [result.name]: result.millilitres },
      }));
      void cache.invalidateQueries({ queryKey: ["story"] }); // amounts in her measures change too
      setName("");
      setMillilitres("");
    },
  });
  const saved = Object.entries(query.data?.measures ?? {}).sort(([a], [b]) => a.localeCompare(b));
  const typed = Number(millilitres);
  const most = Math.max(CUP, typed || 0, ...saved.map(([, ml]) => ml));
  const change = (word: string, ml: number | "") => {
    save.reset();
    setName(word);
    setMillilitres(String(ml));
    document.getElementById("measure-ml")?.focus();
  };
  return (
    <section className="screen measures">
      <header>
        <Link className="round plain" viewTransition to="/recipes" aria-label="Back to my recipes"><Icon name="back" /></Link>
        <div><h1>Dadi’s measures</h1>
          <p className="lede">Her katori isn’t a standard cup. Tell us what it holds, and every recipe uses her sizes.</p></div>
      </header>
      {query.isPending ? <p role="status">Loading measures…</p> : query.isError ? (
        <div className="notice warn" role="alert"><p>{query.error.message}</p>
          <button type="button" className="button secondary" onClick={() => void query.refetch()}>Try again</button></div>
      ) : (
        <div className="measure-table">
          <ul className="vessels" aria-label="Her measures">
            {saved.map(([word, ml]) => (
              <li key={word}><button type="button" onClick={() => change(word, ml)} aria-label={`Change ${word}, ${ml} ml`}>
                <Vessel name={word} holds={ml} most={most} /><strong>{word}</strong><span className="tabular-nums">{ml} ml</span><small>{compared(ml)}</small></button></li>
            ))}
            <li className="standard"><div><Vessel name="cup" holds={CUP} most={most} /><strong>Standard cup</strong><span>{CUP} ml</span><small>to compare</small></div></li>
          </ul>
          <form onSubmit={(event) => {
            event.preventDefault();
            if (!save.isPending && name.trim()) save.mutate();
          }}>
            <h2>{saved.some(([word]) => word === name.trim().toLowerCase()) ? "Change a measure" : "Add a measure"}</h2>
            <p className="quiet">Fill it with water, then pour the water into a measuring cup.</p>
            <div className="row" role="group" aria-label="Common measures">
              {USUAL.filter(([word]) => !saved.some(([known]) => known === word)).map(([word]) => (
                <button key={word} type="button" className="chip" aria-pressed={name === word} onClick={() => change(word, "")}>{word}</button>
              ))}
            </div>
            <div className="measure-fields">
              <label className="field">
                <span>Measure name</span>
                <input value={name} maxLength={40} placeholder="katori" required onChange={(event) => { save.reset(); setName(event.target.value); }} />
              </label>
              <label className="field">
                <span>Millilitres</span>
                <input id="measure-ml" value={millilitres} type="number" inputMode="decimal" min="0.1" max="5000" step="any" placeholder="150" required
                  onChange={(event) => setMillilitres(event.target.value)} />
              </label>
            </div>
            <div className="measure-preview" aria-hidden="true">
              <Vessel name={name.toLowerCase() || "katori"} holds={typed || USUAL.find(([word]) => word === name)?.[1] || 150} most={most} />
              <p>{typed > 0 ? <>About <strong>{compared(typed)}</strong></> : "It grows as you type."}</p>
            </div>
            <button className="button primary large" type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : "Save measure"}</button>
            <p role="status" className="quiet">{save.isSuccess && `Saved. Her ${save.data.name} now counts as ${save.data.millilitres} ml.`}</p>
            {save.error && <p role="alert" className="form-error">{save.error.message}</p>}
          </form>
        </div>
      )}
    </section>
  );
}
