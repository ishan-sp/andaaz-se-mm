import { useDeferredValue, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { Link } from "react-router";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { AddSheet, MomentSheet } from "../components/MomentSheet";
import { OneBox } from "../components/OneBox";
import { Offline, Part, Toast } from "../components/Parts";
import { Player } from "../components/Player";
import type { PlayerControls, Scene } from "../components/Player";
import { StepNotes } from "../components/StepNotes";
import { TrustBadge } from "../components/TrustBadge";
import { isSample } from "../lib/api";
import { amountOf, matches, showTotal, timecode } from "../lib/story";
import type { Addition, Story } from "../lib/story";
import type { StoryControls } from "../lib/useStory";

/** The whole video with everything we found on it. Anything wrong can be put right here. */
export function FullVideo({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const player = useRef<PlayerControls>(null);
  const [open, setOpen] = useState<{ id: string; from: number }>();
  const [adding, setAdding] = useState<{ at: number; name: string }>();
  const [text, setText] = useState("");
  const [scene, setScene] = useState<Scene>({ adding: "" });
  const [lit, setLit] = useState<string[]>();
  const [carried, setCarried] = useState<{ name: string; x: number; y: number; over: boolean }>();
  const dragged = useRef(false);
  const query = useDeferredValue(text.trim());
  const { change, changed, saving } = controls;
  const video = story.media.video;
  const play = video ? (start: number, end: number) => player.current?.playClip(start, end) : undefined;
  const now = () => player.current?.now() ?? 0;
  const show = (addition: Addition, from: HTMLElement) => {
    document.querySelector("video")?.pause();
    setOpen({ id: addition.id, from: from.getBoundingClientRect().top });
  };
  const opened = story.additions.find((a) => a.id === open?.id);
  const found = matches(story, query).additions;
  const toast = <Toast controls={controls} />;
  const byId = new Map(story.additions.map((a) => [a.id, a]));
  const mark = (a: Addition) => `${a.status} ${changed.has(a.id) ? "changed" : ""}`;
  const going = scene.adding.split(" ");
  const point = (additions: string[]) => ({
    onPointerEnter: () => setLit(additions), onPointerLeave: () => setLit(undefined),
    onFocus: () => setLit(additions), onBlur: () => setLit(undefined),
  });
  const counter = story.waiting[0] && story.media.frames[String(story.waiting[0].frame)];

  /** From the counter to the moment it went in. A tap opens the form instead. */
  const carry = (name: string) => ({
    onPointerDown: (event: PointerEvent<HTMLButtonElement>) => {
      dragged.current = false;
      if (event.button || event.pointerType !== "mouse" || !video) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      setCarried({ name, x: event.clientX, y: event.clientY, over: false });
    },
    onPointerMove: (event: PointerEvent) => {
      if (carried?.name !== name) return;
      if (!dragged.current && Math.hypot(event.clientX - carried.x, event.clientY - carried.y) < 6) return;
      dragged.current = true;
      setCarried({ name, x: event.clientX, y: event.clientY, over: player.current?.aim(event.clientX, event.clientY) !== undefined });
    },
    onPointerUp: (event: PointerEvent) => {
      const at = dragged.current ? player.current?.aim(event.clientX, event.clientY) : undefined;
      player.current?.drop();
      setCarried(undefined);
      if (at === undefined) return;
      const start = Math.min(at, story.duration - 1);
      void change({ action: "correct", correction: { op: "add", name, start, end: Math.min(start + 2, story.duration) } });
    },
    onPointerCancel: () => { player.current?.drop(); setCarried(undefined); },
    onClick: () => { if (!dragged.current) setAdding({ at: now(), name }); },
  });

  return (
    <article className="screen recipe-page">
      <header className="recipe-header">
        <div>
          <Link className="text-link" viewTransition to={`/recipes/${id}`}>Back to recipe</Link>
          <h1>Check it against the video</h1>
          <p className="lede">Everything we found in {isSample(id) ? story.title.replace(" (sample data)", "") : story.title}. Tap anything that looks wrong.</p>
        </div>
      </header>
      {story.read_only && <p className="notice">{story.read_only}</p>}
      <Offline />
      {story.notes.map((note) => <p className="notice" key={note}>{note}</p>)}
      <div className="recipe">
        <Part name="video">
          <Player ref={player} story={story} onExpired={controls.refreshLinks} onOpen={show} onScene={setScene} lit={lit}
            onRetime={story.read_only || saving ? undefined : (addition, start) => void change({ action: "correct", correction: {
              op: "retime", item_id: addition.id, start, end: Math.min(start + addition.end - addition.start, story.duration) } })} />
        </Part>
        <div className="recipe-text">
          <Part name="search"><OneBox id={id} story={story} text={text} onText={setText} now={now} saving={saving}
            onPlay={play} onChange={change} /></Part>
          <section className="block" aria-labelledby="ready-title">
            <h2 id="ready-title">What went in</h2>
            <ul className="lines">
              {story.ingredients.map((line) => {
                const all = line.additions.map((a) => byId.get(a)!);
                const one = all.length === 1 ? all[0] : undefined;
                const extra = [line.preparation, line.optional && "optional"].filter(Boolean).join(", ");
                const active = line.additions.some((a) => going.includes(a));
                return (
                  <li key={line.key} data-pours {...point(line.additions)}
                    className={`line ${active ? "active" : ""} ${query && found.size > 0 && !line.additions.some((a) => found.has(a)) ? "dim" : ""}`}>
                    <Bowl name={line.name} size={64} pour={active} />
                    <div>
                      <h3>{line.name}{extra && <span className="quiet">, {extra}</span>}</h3>
                      {one ? <TrustBadge source={one.source} /> : <div className="row">
                        {all.map((a) => (
                          <button key={a.id} type="button" className={`chip ${mark(a)}`} onClick={(event) => show(a, event.currentTarget)}>
                            {a.moments.length > 0 && `${timecode(a.start)} · `}{a.amount ? amountOf(a) : "not known yet"}</button>
                        ))}
                      </div>}
                    </div>
                    {one ? <button type="button" className={`total amount-link ${mark(one)}`}
                      aria-label={`${line.name}: ${one.amount ? amountOf(one) : "not known yet"}. Check or change`}
                      onClick={(event) => show(one, event.currentTarget)}>{one.amount ? amountOf(one) : "Not known yet"}</button>
                      : <span className="total">{showTotal(line.total)}</span>}
                  </li>
                );
              })}
            </ul>
            {story.waiting.length > 0 && (
              <div className="waiting">
                {counter && <img src={counter} alt="Ingredients laid out before cooking" loading="lazy" />}
                <div className="block">
                  <p><strong>On the counter, but we never saw it go in</strong>
                    {!story.read_only && video && <span className="quiet drag-hint"><br />Drag it onto the timeline, to the moment it went in.</span>}</p>
                  <div className="row">{story.waiting.map((w) => story.read_only ? <span key={w.name} className="chip">{w.name}</span>
                    : <button key={w.name} type="button" data-pours className={`chip carry ${carried?.name === w.name && dragged.current ? "carried" : ""}`}
                      aria-label={`Add ${w.name} to the recipe`} {...carry(w.name)}><Bowl name={w.name} size={34} />{w.name}<Icon name="grip" size={15} /></button>)}</div>
                </div>
              </div>
            )}
          </section>

          <section className="block" aria-labelledby="steps-title">
            <h2 id="steps-title">Steps</h2>
            <ol className="steps">
              {story.steps.map((step) => (
                <li key={step.id} className={scene.step === step.id ? "current" : undefined} aria-current={scene.step === step.id ? "step" : undefined}
                  {...point(step.additions)}>
                  <h3>{step.pieces.map((p, n) => {
                    const a = p.addition ? byId.get(p.addition) : undefined;
                    // Not a <button>: those can't wrap like words, which leaves commas alone on a line.
                    return a ? <span key={n} role="button" tabIndex={0} className={`amount-link ${mark(a)}`}
                      onClick={(event) => show(a, event.currentTarget)}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter" && event.key !== " ") return;
                        event.preventDefault();
                        show(a, event.currentTarget);
                      }}>{p.text}</span> : p.text;
                  })}</h3>
                  <StepNotes step={step} />
                  {play ? <button className="clip-button" type="button" onClick={() => play(step.start, step.end)}>
                    <Icon name="play" size={13} /> Watch this step · {timecode(step.start)}–{timecode(step.end)}</button>
                    : <span className="timecode tabular-nums">{timecode(step.start)}–{timecode(step.end)}</span>}
                </li>
              ))}
            </ol>
            {!story.steps.length && <p>No cooking steps yet.</p>}
          </section>

          <section className="changes no-print" aria-label="Changes">
            {!story.read_only && <button type="button" className="button secondary"
              onClick={() => setAdding({ at: now(), name: "" })}><Icon name="plus" /> Add something we missed</button>}
            {story.left_out.length > 0 && (
              <details>
                <summary>Left out ({story.left_out.length})</summary>
                <ul className="block">
                  {story.left_out.map((x) => (
                    <li key={x.id} className="row between">
                      <span><strong>{x.name}</strong> <span className="quiet">{x.why}</span></span>
                      {!story.read_only && <button type="button" className="chip" disabled={saving}
                        onClick={() => void change({ action: "correct", correction: { op: "confirm", item_id: x.id } })}>Put it in</button>}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <History story={story} controls={controls} />
          </section>
        </div>
      </div>
      {carried && dragged.current && (
        <div className={`ghost ${carried.over ? "over" : ""}`} style={{ transform: `translate(${carried.x}px, ${carried.y}px)` }} aria-hidden="true">
          <Bowl name={carried.name} size={84} pour={carried.over} /><span>{carried.name}</span></div>
      )}
      {opened && <MomentSheet key={opened.id} story={story} addition={opened} from={open!.from} notice={toast} saving={saving}
        onChange={change} onExpired={controls.refreshLinks} onClose={() => setOpen(undefined)} />}
      {adding && <AddSheet story={story} at={adding.at} suggested={adding.name} notice={toast} saving={saving} onChange={change}
        onClose={() => setAdding(undefined)} />}
      {!opened && !adding && toast}
    </article>
  );
}

function History({ story, controls }: { story: Story; controls: StoryControls }) {
  const { applied, can_undo, can_redo, entries } = story.history;
  if (!entries.length) return null;
  return (
    <details className="no-print">
      <summary>Your changes ({applied})</summary>
      <div className="block">
        <div className="row">
          <button type="button" className="button secondary" disabled={!can_undo || controls.saving}
            onClick={() => void controls.change({ action: "undo" })}>Undo</button>
          <button type="button" className="button secondary" disabled={!can_redo || controls.saving}
            onClick={() => void controls.change({ action: "redo" })}>Redo</button>
          <button type="button" className="button secondary" disabled={!can_undo || controls.saving}
            onClick={() => void controls.change({ action: "restore", revision: 0 })}>Back to the original</button>
        </div>
        <ol>
          {entries.map((e) => <li key={e.n} className={e.n > applied ? "quiet" : undefined}>{e.n}. {e.text}{e.n > applied && " (undone)"}</li>)}
        </ol>
      </div>
    </details>
  );
}
