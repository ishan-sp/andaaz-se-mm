import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";
import { showAmount, timecode } from "../lib/story";
import type { Amount, Answer, Question, Story } from "../lib/story";
import { AmountForm } from "./AmountForm";

/** One question at a time, the most useful first. Skipping is always fine. */
export function AskDadi({ story, saving, onAnswer, onPlay, onFilm }: {
  story: Story;
  saving: boolean;
  onAnswer: (answer: Answer) => Promise<boolean>;
  onPlay?: (start: number, end: number) => void;
  onFilm?: () => void;
}) {
  const [skipped, setSkipped] = useState<string[]>([]);
  const [settled, setSettled] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const open = story.questions;
  const question = open.find((q) => !skipped.includes(q.id)) ?? open[0];
  const started = useRef(false);

  useEffect(() => { // follow the next question, but do not steal focus when the page opens
    if (started.current) heading.current?.focus({ preventScroll: true });
  }, [question?.id]);

  if (!question) {
    if (!settled) return null;
    return (
      <section className="ask-card" aria-labelledby="ask-title">
        <h2 id="ask-title" ref={heading} tabIndex={-1}>Everything is settled</h2>
        <p>You answered {settled} {settled === 1 ? "question" : "questions"}. The recipe, shopping list and film use your answers.</p>
        {onFilm && <button type="button" className="button primary" onClick={onFilm}>Watch the short film</button>}
      </section>
    );
  }

  async function answer(reply: Omit<Answer, "questionId">) {
    started.current = true;
    const ok = await onAnswer({ questionId: question.id, ...reply });
    if (ok) setSettled((n) => n + 1);
    return ok;
  }

  const total = settled + open.length;
  return (
    <section className="ask-card" aria-labelledby="ask-title">
      <div className="row between">
        <h2 id="ask-title">Ask Dadi</h2>
        <span className="quiet tabular-nums">{settled + 1} of {total}</span>
      </div>
      <progress max={total} value={settled} aria-label="Questions settled" />
      <h3 ref={heading} tabIndex={-1}>{question.prompt}</h3>
      <div className="row">
        {onPlay ? (
          <button type="button" className="chip" onClick={() => onPlay(question.start, question.end)}>
            <Icon name="play" size={12} /> Watch this moment · {timecode(question.start)}</button>
        ) : <span className="quiet">At {timecode(question.start)}</span>}
      </div>
      {story.read_only ? <p className="quiet">{story.read_only}</p> : (
        <Choices key={question.id} question={question} saving={saving} onAnswer={answer} onPlay={onPlay} />
      )}
      <div className="row between">
        <p className="quiet">{question.effect}</p>
        {open.length > 1 && (
          <button type="button" className="button secondary" disabled={saving} onClick={() => {
            started.current = true;
            setSkipped((ids) => ids.length + 1 >= open.length ? [question.id] : [...ids.filter((x) => x !== question.id), question.id]);
          }}>Skip for now</button>
        )}
      </div>
    </section>
  );
}

function Choices({ question, saving, onAnswer, onPlay }: {
  question: Question;
  saving: boolean;
  onAnswer: (reply: Omit<Answer, "questionId">) => Promise<boolean>;
  onPlay?: (start: number, end: number) => void;
}) {
  const [name, setName] = useState("");
  const save = ({ low, high, unit }: Amount) => onAnswer({ low, high, unit });

  if (question.kind === "what_was_this") {
    return (
      <form className="row" onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !saving) void onAnswer({ choice: name.trim() });
      }}>
        <label className="field"><span>Ingredient</span>
          <input value={name} maxLength={80} autoComplete="off" onChange={(event) => setName(event.target.value)} /></label>
        <button className="button primary" type="submit" disabled={!name.trim() || saving}>
          {name.trim() ? `It was ${name.trim()}` : "Save name"}</button>
        {question.options.map((o) => ( // stood ready on the counter, and never seen going in
          <button key={o.value} className="button secondary" type="button" disabled={saving}
            onClick={() => void onAnswer({ choice: o.value })}>It was {o.label}</button>
        ))}
        <button className="button secondary" type="button" disabled={saving} onClick={() => void onAnswer({ choice: "nothing" })}>
          Nothing went in</button>
      </form>
    );
  }
  if (question.kind === "which_one") {
    return (
      <div className="block">
        {question.options.map((o) => (
          <div className="row" key={o.value}>
            {onPlay && <button type="button" className="chip" onClick={() => onPlay(o.start!, o.end!)}><Icon name="play" size={12} /> {o.label} · {timecode(o.start!)}</button>}
            <button type="button" className="button secondary" disabled={saving} onClick={() => void onAnswer({ choice: o.value })}>
              It was {o.label.toLowerCase()}</button>
          </div>
        ))}
      </div>
    );
  }
  if (question.options.length) {
    return (
      <div className="row">
        {question.options.map((o) => (
          <button key={o.value} type="button" className="button secondary" disabled={saving}
            onClick={() => void onAnswer({ choice: o.value })}>{o.label}</button>
        ))}
      </div>
    );
  }
  return (
    <div className="block">
      {question.amounts.length > 0 && (
        <div className="row">
          {question.amounts.map((a) => (
            <button key={showAmount(a)} type="button" className="button secondary" disabled={saving}
              onClick={() => void save(a)}>{showAmount(a)}</button>
          ))}
        </div>
      )}
      {question.suggestion && (
        <div className="row">
          <span className="quiet">{question.suggestion_label}</span>
          <button type="button" className="button secondary" disabled={saving}
            onClick={() => void save(question.suggestion!)}>{showAmount(question.suggestion)}</button>
        </div>
      )}
      <AmountForm saving={saving} onSave={save} />
    </div>
  );
}
