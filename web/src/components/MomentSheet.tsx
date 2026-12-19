import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Icon } from "./Icon";
import { amountOf, showAmount, timecode } from "../lib/story";
import type { Addition, Change, Story } from "../lib/story";
import { AmountForm } from "./AmountForm";
import { Player } from "./Player";
import type { PlayerControls } from "./Player";
import { TrustBadge } from "./TrustBadge";

/** Opens over the recipe, from whatever was tapped, and goes back to it. */
export function Sheet({ title, from, notice, onClose, children }: {
  title: string;
  /** A page message cannot be reached while a dialog is open, so it is shown in here. */
  notice?: ReactNode;
  from?: number;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current!;
    const page = document.documentElement.style;
    element.showModal();
    page.overflow = "hidden";
    return () => { page.overflow = ""; };
  }, []);
  const close = () => dialog.current?.close();
  return (
    <dialog ref={dialog} className="sheet" aria-labelledby="sheet-title" onClose={onClose}
      style={from === undefined ? undefined : { "--from": `${from}px` } as React.CSSProperties}
      onClick={(event) => { if (event.target === dialog.current) close(); }}>
      <div className="sheet-body">
        <div className="sheet-head">
          <h2 id="sheet-title">{title}</h2>
          <button type="button" className="button secondary" onClick={close}>Close</button>
        </div>
        {children}
      </div>
      {notice}
    </dialog>
  );
}

export function MomentSheet({ story, addition, from, notice, saving, onChange, onExpired, onClose }: {
  story: Story;
  addition: Addition;
  from?: number;
  notice?: ReactNode;
  saving: boolean;
  onChange: (change: Change) => Promise<boolean>;
  onExpired: () => Promise<void>;
  onClose: () => void;
}) {
  const player = useRef<PlayerControls>(null);
  const [name, setName] = useState(addition.name ?? "");
  const item_id = addition.id;
  const [wrong, setWrong] = useState<"name" | "time">();
  const twin = story.additions.find((a) => a.id !== item_id && a.name && a.name === addition.name);
  const correct = (correction: Omit<Extract<Change, { action: "correct" }>["correction"], "item_id">) =>
    onChange({ action: "correct", correction: { item_id, ...correction } });

  return (
    <Sheet title={addition.name ?? "Unknown ingredient"} from={from} notice={notice} onClose={onClose}>
      <div className="row">
        <strong>{addition.amount ? amountOf(addition) : "Amount not known yet"}</strong>
        {addition.millilitres && <span className="quiet">about {showAmount(addition.millilitres)} in her measure</span>}
        <TrustBadge source={addition.source} />
        {addition.optional && <span className="chip">Optional</span>}
      </div>
      {!story.read_only && <AmountForm start={addition.amount} saving={saving}
        onSave={(a) => correct({ op: "set_amount", ...a })} />}
      {story.media.video && <Player ref={player} story={story} onExpired={onExpired} from={addition.start + 0.6 * (addition.end - addition.start)} mini />}
      <div className="row">
        {story.media.video && addition.moments.map((m, n) => (
          <button key={m.id} type="button" className="chip" onClick={() => player.current?.playClip(m.start, m.end)}>
            <Icon name="play" size={12} /> {addition.moments.length > 1 ? `Part ${n + 1}` : "Watch it go in"} · {timecode(m.start)}–{timecode(m.end)}</button>
        ))}
        {addition.moments.length === 1 && addition.pours > 1 && <span className="quiet">Added in {addition.pours} parts</span>}
      </div>
      <section className="block" aria-label="Why we believe this">
        <p>{addition.why}</p>
        {addition.note && !addition.why.includes(addition.note) && <p>{addition.note}</p>}
        {addition.quotes.map((q, n) => <blockquote key={n}>{q}</blockquote>)}
        {addition.frames.length > 0 && (
          <div className="frames">
            {addition.frames.map((t) => story.media.frames[String(t)] && (
              <button key={t} type="button" aria-label={`Go to ${timecode(t)}`} onClick={() => player.current?.seek(t)}>
                <img src={story.media.frames[String(t)]} alt={`The kitchen at ${timecode(t)}`} loading="lazy" /></button>
            ))}
          </div>
        )}
        {addition.typical && <p className="quiet">Recipes like this usually use {showAmount(addition.typical)}. That is not from this video.</p>}
      </section>
      {story.read_only ? <p className="quiet">{story.read_only}</p> : (
        <section className="block" aria-label="Change this">
          {twin && (
            <button type="button" className="button secondary" disabled={saving} onClick={async () => {
              if (await onChange({ action: "correct", correction: { op: "merge", item_id: twin.id, other_id: item_id } })) onClose();
            }}>Same {addition.name} as at {timecode(twin.start)}? Count it once</button>
          )}
          <details>
            <summary>Something’s wrong</summary>
            <div className="block">
              <div className="row" role="group" aria-label="What is wrong?">
                <button type="button" className="chip" aria-pressed={wrong === "name"} onClick={() => setWrong("name")}>Different ingredient</button>
                {story.media.video && <button type="button" className="chip" aria-pressed={wrong === "time"}
                  onClick={() => setWrong("time")}>Different time</button>}
                <button type="button" className="chip" disabled={saving}
                  onClick={async () => { if (await correct({ op: "reject" })) onClose(); }}>Didn’t happen</button>
              </div>
              {wrong === "name" && (
                <form className="row" onSubmit={(event) => {
                  event.preventDefault();
                  if (name.trim() && !saving) void correct({ op: "rename", name: name.trim() });
                }}>
                  <label className="field"><span>What was it?</span>
                    <input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} /></label>
                  <button className="button primary" type="submit" disabled={saving || !name.trim() || name.trim() === addition.name}>Save name</button>
                </form>
              )}
              {wrong === "time" && (
                <>
                  <p className="quiet">Move the video above to where it goes in, then press the button.</p>
                  <button type="button" className="button primary" disabled={saving} onClick={() => {
                    const start = Math.min(player.current!.now(), story.duration);
                    void correct({ op: "retime", start, end: Math.min(start + 2, story.duration) });
                  }}>Use the moment on screen</button>
                </>
              )}
            </div>
          </details>
        </section>
      )}
    </Sheet>
  );
}

export function AddSheet({ story, at, suggested, notice, saving, onChange, onClose }: {
  story: Story;
  at: number;
  suggested: string;
  notice?: ReactNode;
  saving: boolean;
  onChange: (change: Change) => Promise<boolean>;
  onClose: () => void;
}) {
  const [name, setName] = useState(suggested);
  return (
    <Sheet title="Add something we missed" notice={notice} onClose={onClose}>
      <form className="block" onSubmit={async (event) => {
        event.preventDefault();
        if (!name.trim() || saving) return;
        const start = Math.min(at, story.duration);
        const ok = await onChange({ action: "correct", correction: {
          op: "add", name: name.trim(), start, end: Math.min(start + 2, story.duration) } });
        if (ok) onClose();
      }}>
        <label className="field"><span>Ingredient</span>
          <input value={name} maxLength={80} autoComplete="off" onChange={(event) => setName(event.target.value)} /></label>
        <p className="quiet">It goes in at {timecode(at)}, where the video is now. You can set the amount next.</p>
        <button className="button primary" type="submit" disabled={!name.trim() || saving}>
          {name.trim() ? `Add ${name.trim()} at ${timecode(at)}` : "Add ingredient"}</button>
      </form>
    </Sheet>
  );
}
