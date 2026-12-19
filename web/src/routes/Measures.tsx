import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { listMeasures, saveMeasure } from "../lib/api";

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
  return (
    <section className="screen narrow">
      <Link className="text-link" to="/recipes">My recipes</Link>
      <h1>Dadi’s measures</h1>
      <p className="lede">Fill her usual spoon or katori with water, then measure how many millilitres it holds.</p>
      {query.isPending ? <p role="status">Loading measures…</p> : query.isError ? (
        <p role="alert">{query.error.message}</p>
      ) : (
        <>
          <dl className="measure-list">
            {Object.entries(query.data.measures).sort(([a], [b]) => a.localeCompare(b)).map(([name, amount]) => (
              <div key={name}><dt>{name}</dt><dd>{amount} mL</dd></div>
            ))}
          </dl>
          <form className="recording-form" onSubmit={(event) => {
            event.preventDefault();
            if (!save.isPending && name.trim()) save.mutate();
          }}>
            <label className="field">
              <span>Measure name</span>
              <input value={name} maxLength={40} placeholder="e.g. katori" required
                onChange={(event) => setName(event.target.value)} />
            </label>
            <label className="field">
              <span>Millilitres</span>
              <input value={millilitres} type="number" min="0.1" max="5000" step="any" required
                onChange={(event) => setMillilitres(event.target.value)} />
            </label>
            <button className="button primary" type="submit" disabled={save.isPending}>Save measure</button>
            {save.isSuccess && <p role="status">Measure saved for future recordings.</p>}
            {save.error && <p role="alert">{save.error.message}</p>}
          </form>
        </>
      )}
    </section>
  );
}
