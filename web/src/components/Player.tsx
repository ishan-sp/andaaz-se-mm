import { useEffect, useImperativeHandle, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent, Ref } from "react";
import { amountOf, captionsAt, filmStep, inThePan, lineAt, nextPour, pours, previousPour, stepAt, timecode } from "../lib/story";
import type { Addition, Cut, Story } from "../lib/story";
import { Bowl } from "./Bowl";
import { Filmstrip } from "./Filmstrip";
import { Icon } from "./Icon";

export interface PlayerControls {
  seek: (t: number) => void;
  playClip: (start: number, end: number) => void;
  playFilm: (cuts: Cut[]) => void;
  now: () => number;
  /** The moment under a point on the screen, if it is over the timeline. Shows it there while something is dragged. */
  aim: (x: number, y: number) => number | undefined;
  drop: () => void;
}

type Mode = { kind: "free" } | { kind: "clip"; end: number } | { kind: "film"; cuts: Cut[]; index: number };
const free: Mode = { kind: "free" };

/** What the recipe beside the video should light up. */
export interface Scene { step?: string; adding: string }

export function Player({ ref, story, onExpired, onOpen, onScene, onRetime, lit, mini = false, from = 0, scale = 1 }: {
  ref?: Ref<PlayerControls>;
  story: Story;
  onExpired?: () => Promise<void>;
  onOpen?: (addition: Addition, from: HTMLElement) => void;
  onScene?: (scene: Scene) => void;
  /** Moves an addition to another moment. Left out when the recipe cannot be changed. */
  onRetime?: (addition: Addition, start: number) => void;
  lit?: string[];
  mini?: boolean;
  /** The picture to show before it plays. */
  from?: number;
  scale?: number;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const mode = useRef<Mode>(free);
  const wanted = useRef<{ at: number; play: boolean }>(undefined);
  const jumping = useRef(false);
  const retried = useRef(0);
  const [label, setLabel] = useState("");
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const [muted, setMuted] = useState(false);
  const strip = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [over, setOver] = useState<number>();
  const [aimed, setAimed] = useState<number>();
  const [moving, setMoving] = useState<{ id: string; x: number; t?: number }>();
  const moved = useRef(false);
  const source = story.media.video;

  function setMode(next: Mode) {
    mode.current = next;
    setLabel(next.kind === "clip" ? "Playing this moment"
      : next.kind === "film" ? `Short film ${next.index + 1}/${next.cuts.length} · ${next.cuts[next.index].caption}` : "");
  }

  function go(at: number, play: boolean) {
    const element = video.current;
    const target = Math.min(Math.max(at, 0), story.duration);
    setT(target);
    if (!element) return;
    setError("");
    if (element.readyState < 1) {
      wanted.current = { at: target, play };
      if (play) element.load();
      return;
    }
    jumping.current = true;
    element.currentTime = target;
    if (play) {
      void element.play().catch((cause: unknown) => {
        if (!(cause instanceof DOMException && cause.name === "AbortError")) setError("Press play to start the video.");
      });
    }
  }

  const controls: PlayerControls = {
    now: () => video.current?.currentTime ?? t,
    seek(at) { setMode(free); go(at, false); },
    playClip(start, end) {
      // A pour can last a moment. Give it room to be seen.
      const from = Math.max(0, start - 0.5);
      setMode({ kind: "clip", end: Math.min(story.duration, Math.max(end + 0.5, from + 2)) });
      go(from, true);
    },
    aim(x, y) {
      const box = strip.current?.getBoundingClientRect();
      const inside = box && x >= box.left && x <= box.right && y >= box.top - 12 && y <= box.bottom + 70;
      const time = inside ? story.duration * (x - box.left) / box.width : undefined;
      setAimed(time);
      if (time !== undefined) controls.seek(time);
      return time;
    },
    drop: () => setAimed(undefined),
    playFilm(cuts) {
      if (!cuts.length) return;
      setMode({ kind: "film", cuts, index: 0 });
      go(cuts[0].start, true);
    },
  };
  useImperativeHandle(ref, () => controls);

  // Checked on every frame while playing, because timeupdate is too slow for a clean cut.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      const element = video.current;
      const state = mode.current;
      if (element && !element.seeking) {
        setT(element.currentTime);
        if (state.kind === "clip" && element.currentTime >= state.end) {
          element.pause();
          setMode(free);
        } else if (state.kind === "film") {
          const step = filmStep(state.cuts, state.index, element.currentTime);
          if (!step) {
            element.pause();
            setMode(free);
            setLabel("The end. That is the whole recipe.");
          } else if (step.jump !== undefined) {
            setMode({ ...state, index: step.index });
            jumping.current = true;
            element.currentTime = step.jump;
          }
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  async function failed() {
    const at = video.current?.currentTime || t;
    if (onExpired && Date.now() - retried.current > 30_000) { // links last 15 minutes
      retried.current = Date.now();
      wanted.current = { at, play: playing };
      try {
        await onExpired();
        video.current?.load(); // in case the new link is the same as the old one
        return;
      } catch { /* shown below */ }
    }
    setError("The recording couldn’t be loaded. The recipe still works without it.");
  }

  function keys(event: KeyboardEvent) {
    const element = video.current;
    if (!element || event.target instanceof HTMLInputElement && event.key.startsWith("Arrow")) return;
    const onButton = event.target instanceof HTMLButtonElement;
    const actions: Record<string, () => void> = {
      " ": () => element.paused ? void element.play() : element.pause(),
      k: () => element.paused ? void element.play() : element.pause(),
      j: () => controls.seek(controls.now() - 5),
      l: () => controls.seek(controls.now() + 5),
      n: () => { const c = nextPour(story, controls.now()); if (c) controls.seek(c.start); },
      p: () => { const c = previousPour(story, controls.now()); if (c) controls.seek(c.start); },
    };
    const action = event.ctrlKey || event.metaKey || onButton && event.key === " " ? undefined : actions[event.key];
    if (action) {
      event.preventDefault();
      action();
    }
  }

  const toggle = () => {
    const element = video.current;
    if (element?.paused) go(element.ended || t >= story.duration - 0.1 ? 0 : element.currentTime, true);
    else element?.pause();
  };

  useEffect(() => {
    const element = strip.current;
    if (!element) return;
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    watch.observe(element);
    return () => watch.disconnect();
  }, []);

  const step = stepAt(story, t);
  const showing = captionsAt(story, t);
  const adding = t > 0 ? showing.map((a) => a.id).join(" ") : "";
  const currentStep = t > 0 ? step?.id : undefined;
  const tell = useRef(onScene);
  tell.current = onScene;
  useEffect(() => tell.current?.({ step: currentStep, adding }), [currentStep, adding]);
  const previous = previousPour(story, t);
  const next = nextPour(story, t);
  const at = (time: number) => `${100 * time / story.duration}%`;
  const stepNumber = step ? story.steps.indexOf(step) + 1 : 0;

  const gapAt = story.chapters.find((c) => c.kind === "gap" && c.start <= t && t <= c.end);
  const pan = inThePan(story, t);
  const preview = aimed ?? over;

  // Markers that would touch go on the next row down.
  const rows: number[] = [];
  const markers = pours(story).map((c, n) => {
    const addition = story.additions.find((a) => a.id === c.addition)!;
    const start = moving?.id === addition.id && moving.t !== undefined ? moving.t : c.start;
    const x = Math.min(start / story.duration * width, width - 40);
    let row = rows.findIndex((end) => x >= end);
    if (row < 0) row = rows.push(0) - 1;
    rows[row] = x + 42;
    return { c, n, addition, x, row };
  });
  const single = (a: Addition) => a.moments.length === 1;

  return (
    <section className={mini ? "block" : "watch"} aria-label="Recording" onKeyDown={keys}>
      <div className="stage" ref={stage}>
        {source ? (
          <video ref={video} src={source} playsInline preload="metadata" controls={mini} aria-label="Original cooking video"
            onClick={mini ? undefined : toggle}
            onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setMode(free)}
            onVolumeChange={(event) => setMuted(event.currentTarget.muted)}
            onTimeUpdate={(event) => { // while a link is replaced the browser reports 0: keep the real place
              if (event.currentTarget.readyState >= 1) setT(event.currentTarget.currentTime);
            }}
            onSeeking={() => {
              if (!jumping.current) setMode(free); // the viewer took over
              jumping.current = false;
            }}
            onLoadedMetadata={() => {
              const target = wanted.current ?? (from ? { at: from, play: false } : undefined);
              wanted.current = undefined;
              if (target) go(target.at, target.play);
            }}
            onError={() => void failed()} />
        ) : <p className="stage-note">{story.read_only ?? "No source video is available for this recipe."}</p>}
        <div className="overlay">
          {showing.map((a) => (
            <span key={a.id} className="going-in"><Bowl name={a.name} size={44} pour />
              {a.amount ? `${amountOf(a, scale)} ${a.name}` : `${a.name}: amount not known`}</span>
          ))}
        </div>
        {!mini && source && !playing && t < 0.1 && (
          <button type="button" className="big-play" onClick={toggle} aria-label="Play the video"><Icon name="play" size={28} /></button>
        )}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <p className="her-words">{label || gapAt?.label || (lineAt(story, t) ? `“${lineAt(story, t)!.text}”` : "")}</p>
      {!mini && (
        <>
          <div className="timeline">
            <div className={`strip ${aimed !== undefined ? "aimed" : ""}`} ref={strip}
              onPointerMove={(event: PointerEvent) => {
                const box = event.currentTarget.getBoundingClientRect();
                setOver(Math.min(Math.max((event.clientX - box.left) / box.width, 0), 1) * story.duration);
              }} onPointerLeave={() => setOver(undefined)}>
              <Filmstrip src={source} duration={story.duration} />
              <span className="ahead" style={{ left: at(t) }} />
              {story.chapters.map((c, n) => c.kind === "done" || c.kind === "gap" ? (
                <span key={n} className={c.kind} style={{ left: at(c.start), width: at(Math.max(c.end - c.start, story.duration / 200)) }} />
              ) : null)}
              {story.additions.filter((a) => lit?.includes(a.id)).flatMap((a) => a.moments.map((m) => (
                <span key={m.id} className="lit" style={{ left: at(m.start), width: at(Math.max(m.end - m.start, story.duration / 60)) }} />
              )))}
              <span className="now" style={{ left: at(t) }} />
              <input className="scrub" type="range" min={0} max={story.duration} step={0.1} value={t} aria-label="Move through the video"
                aria-valuetext={`${timecode(t)}${step ? `, step ${stepNumber}` : ""}`}
                onChange={(event) => controls.seek(Number(event.target.value))} />
              {preview !== undefined && (
                <span className="bubble" style={{ left: `clamp(4.5rem, ${100 * preview / story.duration}%, 100% - 4.5rem)` }}>
                  <strong className="tabular-nums">{timecode(preview)}</strong>{" "}
                  {aimed !== undefined ? "It went in here" : lineAt(story, preview)?.text ?? (stepAt(story, preview) ? `Step ${story.steps.indexOf(stepAt(story, preview)!) + 1}` : "")}
                </span>
              )}
            </div>
            <div className="said" aria-hidden="true">
              {story.lines.map((l) => <span key={l.start} style={{ left: at(l.start), width: at(Math.max(l.end - l.start, story.duration / 200)) }} />)}
            </div>
            <div className="markers" style={{ height: `${Math.max(rows.length, 1) * 46}px` }}>
              {markers.map(({ c, n, addition, x, row }) => (
                <button key={`${c.addition}-${n}`} type="button" data-pours
                  className={`marker ${addition.status} ${moving?.id === addition.id && moving.t !== undefined ? "moving" : ""} ${lit?.includes(addition.id) ? "on" : ""}`}
                  title={`${c.label} · ${timecode(c.start)}${onRetime && single(addition) ? " · drag to move" : ""}`}
                  aria-label={`${c.label} goes in at ${timecode(c.start)}`}
                  style={{ transform: `translate(${x}px, ${row * 46}px)` }}
                  onPointerDown={(event) => {
                    moved.current = false;
                    if (!onRetime || !single(addition) || event.button) return;
                    event.currentTarget.setPointerCapture(event.pointerId);
                    setMoving({ id: addition.id, x: event.clientX });
                  }}
                  onPointerMove={(event) => {
                    if (moving?.id !== addition.id || moving.t === undefined && Math.abs(event.clientX - moving.x) < 5) return;
                    const box = strip.current!.getBoundingClientRect();
                    const time = Math.min(Math.max((event.clientX - box.left) / box.width, 0), 0.99) * story.duration;
                    moved.current = true;
                    setMoving({ ...moving, t: time });
                    controls.seek(time);
                  }}
                  onPointerUp={() => {
                    if (moving?.t !== undefined) onRetime?.(addition, moving.t);
                    setMoving(undefined);
                  }}
                  onPointerCancel={() => setMoving(undefined)}
                  onClick={(event) => {
                    if (moved.current) return; // that was a drag
                    if (source) controls.playClip(c.start, c.end);
                    else onOpen?.(addition, event.currentTarget);
                  }}>
                  <Bowl name={addition.name} size={40} />
                </button>
              ))}
            </div>
          </div>
          <div className="transport">
            <button type="button" className="round" disabled={!source} onClick={toggle} aria-label={playing ? "Pause" : "Play"}>
              <Icon name={playing ? "pause" : "play"} /></button>
            <button type="button" className="chip" disabled={!previous} aria-label={`Back to ${previous?.label ?? "the start"}`} onClick={() => controls.seek(previous!.start)}>
              <Icon name="back" size={14} /> <span>{previous?.label ?? "Start"}</span></button>
            <span className="tabular-nums quiet">{timecode(t)} / {timecode(story.duration)}{step && <span> · Step {stepNumber}</span>}</span>
            <button type="button" className="chip" disabled={!next} aria-label={`On to ${next?.label ?? "the end"}`} onClick={() => controls.seek(next!.start)}>
              <span>{next?.label ?? "End"}</span> <Icon name="next" size={14} /></button>
            <button type="button" className="round plain" disabled={!source} aria-label={muted ? "Turn sound on" : "Turn sound off"}
              onClick={() => { if (video.current) video.current.muted = !muted; }}><Icon name={muted ? "mute" : "sound"} /></button>
            <button type="button" className="round plain" disabled={!source} aria-label="Full screen"
              onClick={() => void (document.fullscreenElement ? document.exitFullscreen() : stage.current?.requestFullscreen?.())}><Icon name="expand" /></button>
          </div>
          <div className="pan-now">
            <span className="quiet">In the pan</span>
            {pan.length ? <ul>{pan.map((name) => <li key={name}><Bowl name={name} size={38} pour={playing && showing.some((a) => a.name === name)} /><span>{name}</span></li>)}</ul>
              : <span className="quiet">nothing yet</span>}
          </div>
        </>
      )}
    </section>
  );
}
