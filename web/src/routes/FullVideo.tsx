import { useDeferredValue, useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { Link } from "react-router";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { AddSheet, MomentSheet } from "../components/MomentSheet";
import { OneBox } from "../components/OneBox";
import { Offline, Part, Toast } from "../components/Parts";
import { Player } from "../components/Player";
import type { PlayerControls, Scene } from "../components/Player";
import { isSample } from "../lib/api";
import { asUsed } from "../lib/pantry";
import { amountOf, matches, sourceOf, timecode } from "../lib/story";
import type { Addition, Story } from "../lib/story";
import type { StoryControls } from "../lib/useStory";

/** The whole recording, and everything that went in, in order. Anything wrong can be put right here. */
export function FullVideo({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const player = useRef<PlayerControls>(null);
  const list = useRef<HTMLOListElement>(null);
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
  const opened = story.additions.find((a) => a.id === open?.id);
  const found = matches(story, query).additions;
  const toast = <Toast controls={controls} />;
  const inOrder = [...story.additions].sort((a, b) => a.start - b.start);
  const going = scene.adding.split(" ");

  useEffect(() => { // the list follows the video, without moving the page
    const box = list.current;
    const row = box?.querySelector<HTMLElement>(".active");
    if (box && row && box.scrollHeight > box.clientHeight) box.scrollTo({ top: row.offsetTop - box.clientHeight / 3, behavior: "smooth" });
  }, [scene.adding]);

  const show = (addition: Addition, from: HTMLElement) => {
    document.querySelector("video")?.pause();
    setOpen({ id: addition.id, from: from.getBoundingClientRect().top });
  };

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
    <article className="screen recipe-page whole">
      <header className="whole-head">
        <Link className="round plain" viewTransition to={`/recipes/${id}`} aria-label="Back to recipe"><Icon name="back" /></Link>
        <h1>{isSample(id) ? story.title.replace(" (sample data)", "") : story.title}, uncut</h1>
      </header>
      {story.read_only && <p className="notice">{story.read_only}</p>}
      <Offline />
      <div className="recipe">
        <Part name="video">
          <Player ref={player} story={story} onExpired={controls.refreshLinks} onOpen={show} onScene={setScene} lit={lit}
            onRetime={story.read_only || saving ? undefined : (addition, start) => void change({ action: "correct", correction: {
              op: "retime", item_id: addition.id, start, end: Math.min(start + addition.end - addition.start, story.duration) } })} />
        </Part>
        <div className="recipe-text">
          <Part name="search"><OneBox id={id} story={story} text={text} onText={setText} now={now} saving={saving}
            onPlay={play} onChange={change} /></Part>
          <ol className="moments" ref={list} aria-label="What went in, in order">
            {inOrder.map((a) => (
              <li key={a.id} data-pours onPointerEnter={() => setLit([a.id])} onPointerLeave={() => setLit(undefined)}
                className={`moment ${going.includes(a.id) ? "active" : ""} ${changed.has(a.id) ? "changed" : ""} ${query && found.size > 0 && !found.has(a.id) ? "dim" : ""}`}>
                <button type="button" className="moment-play" disabled={!play || !a.moments.length} aria-label={`Play ${a.name ?? "this moment"} at ${timecode(a.start)}`}
                  onClick={() => play?.(a.start, a.end)}>
                  <Bowl name={asUsed(story, a)} amount={a.amount} size={66} pour={going.includes(a.id)} />
                  <span className="tabular-nums">{a.moments.length ? timecode(a.start) : "–"}</span>
                </button>
                <button type="button" className="moment-edit" aria-label={`${a.amount ? amountOf(a) : "Amount missing:"} ${a.name ?? "something we couldn’t name"}`}
                  onClick={(event) => show(a, event.currentTarget)}>
                  <span><strong>{a.name ?? "What was this?"}</strong>
                    <span className="quiet">{sourceOf(a)}</span></span>
                  <span className={`moment-amount ${a.amount ? "" : "unknown"}`}>{a.amount ? amountOf(a) : "Add amount"}</span>
                </button>
              </li>
            ))}
          </ol>
          {!story.read_only && <div className="counter-row">
            {story.waiting.map((w) => (
              <button key={w.name} type="button" data-pours className={`chip carry ${carried?.name === w.name && dragged.current ? "carried" : ""}`}
                title="On her counter, but we never saw it go in. Drag it onto the video’s timeline."
                aria-label={`Add ${w.name} to the recipe`} {...carry(w.name)}><Bowl name={w.name} size={38} />Did {w.name} go in?</button>
            ))}
            <button type="button" className="chip" onClick={() => setAdding({ at: now(), name: "" })}><Icon name="plus" size={15} /> Add something we missed</button>
          </div>}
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
        </div>
      </div>
      {carried && dragged.current && (
        <div className={`ghost ${carried.over ? "over" : ""}`} style={{ transform: `translate(${carried.x}px, ${carried.y}px)` }} aria-hidden="true">
          <Bowl name={carried.name} size={96} pour={carried.over} /><span>{carried.name}</span></div>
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
