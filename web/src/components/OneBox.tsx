import { useRef } from "react";
import { useMutation } from "@tanstack/react-query";
import { askRecipe } from "../lib/api";
import { Icon } from "./Icon";
import { matches, timecode } from "../lib/story";
import type { Change, Story } from "../lib/story";

/** Find, ask and fix in one place. Typing searches at once; Enter asks. Nothing changes until the person accepts it. */
export function OneBox({ id, story, text, onText, now, saving, onPlay, onChange }: {
  id: string;
  story: Story;
  text: string;
  onText: (text: string) => void;
  now: () => number;
  saving: boolean;
  onPlay?: (start: number, end: number) => void;
  onChange: (change: Change) => Promise<boolean>;
}) {
  const before = useRef(""); // so "and after that?" makes sense
  const ask = useMutation({
    mutationFn: (question: string) => askRecipe(id, question, now(), before.current),
    onSuccess: (answer, question) => { before.current = `They asked: ${question}\nYou said: ${answer.text}`.slice(0, 700); },
  });
  const reply = ask.data;
  const lines = text.trim().length > 1 ? matches(story, text).lines : [];
  const change = reply?.change;
  return (
    <section className="block no-print" aria-label="Find, ask or fix">
      <form className="one-box" onSubmit={(event) => {
        event.preventDefault();
        if (text.trim() && !ask.isPending) ask.mutate(text.trim());
      }}>
        <label className="field">
          <span>Find, ask or fix anything</span>
          <input type="search" value={text} maxLength={300} autoComplete="off" enterKeyHint="send"
            placeholder="What colour should it be? · Ghee was 3 tbsp" onChange={(event) => onText(event.target.value)} />
        </label>
        <button className="button primary" type="submit" disabled={!text.trim() || ask.isPending}>
          {ask.isPending ? "Looking…" : "Ask"}</button>
      </form>
      {lines.length > 0 && !reply && (
        <div className="row">
          {lines.slice(0, 3).map((l) => (
            <button key={l.start} type="button" className="chip" disabled={!onPlay}
              onClick={() => onPlay?.(l.start, l.end)}><Icon name="play" size={12} /> {timecode(l.start)} “{l.text}”</button>
          ))}
        </div>
      )}
      <div role="status">
        {ask.error && <p className="form-error">{ask.error.message}</p>}
        {reply && (
          <div className="reply block">
            {(reply.kind === "answer" || reply.source === "video") && <p className={`origin ${reply.source}`}>
              {reply.source === "recipe" ? "From her recipe" : reply.source === "video" ? "Seen in her video" : "Kitchen help, not from her"}</p>}
            <p>{change ? <>Save this change? <strong>{reply.text}</strong></> : reply.text}</p>
            <div className="row">
              {change && <button type="button" className="button primary" disabled={saving} onClick={async () => {
                if (await onChange({ action: "correct", correction: change })) {
                  ask.reset();
                  onText("");
                }
              }}>Yes, save it</button>}
              {reply.moments.map((m) => (
                <button key={`${m.label}-${m.start}`} type="button" className="chip" disabled={!onPlay}
                  onClick={() => onPlay?.(m.start, m.end)}><Icon name="play" size={12} /> {m.label} · {timecode(m.start)}</button>
              ))}
              <button type="button" className="button secondary" onClick={() => { ask.reset(); onText(""); }}>
                {change ? "No" : "Clear"}</button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
