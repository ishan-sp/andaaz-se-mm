import { useEffect, useImperativeHandle, useRef, useState } from "react";
import type { KeyboardEvent, Ref } from "react";
import { captionsAt, filmStep, inThePan, lineAt, nextPour, pours, previousPour, showAmount, stepAt, timecode } from "../lib/story";
import type { Addition, Cut, Story } from "../lib/story";

export interface PlayerControls {
  seek: (t: number) => void;
  playClip: (start: number, end: number) => void;
  playFilm: (cuts: Cut[]) => void;
  now: () => number;
}

type Mode = { kind: "free" } | { kind: "clip"; end: number } | { kind: "film"; cuts: Cut[]; index: number };
const free: Mode = { kind: "free" };

export function Player({ ref, story, onExpired, onOpen, mini = false, scale = 1 }: {
  ref?: Ref<PlayerControls>;
  story: Story;
  onExpired?: () => Promise<void>;
  onOpen?: (addition: Addition, from: HTMLElement) => void;
  mini?: boolean;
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

  const step = stepAt(story, t);
  const previous = previousPour(story, t);
  const next = nextPour(story, t);
  const at = (time: number) => `${100 * time / story.duration}%`;
  const stepNumber = step ? story.steps.indexOf(step) + 1 : 0;

  return (
    <section className={mini ? "block" : "watch"} aria-label="Recording" onKeyDown={keys}>
      <div className="stage">
        {source ? (
          <video ref={video} src={source} playsInline preload="metadata" controls aria-label="Original cooking video"
            onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setMode(free)}
            onTimeUpdate={(event) => { // while a link is replaced the browser reports 0: keep the real place
              if (event.currentTarget.readyState >= 1) setT(event.currentTarget.currentTime);
            }}
            onSeeking={() => {
              if (!jumping.current) setMode(free); // the viewer took over
              jumping.current = false;
            }}
            onLoadedMetadata={() => {
              const target = wanted.current;
              wanted.current = undefined;
              if (target) go(target.at, target.play);
            }}
            onError={() => void failed()} />
        ) : <p className="stage-note">{story.read_only ?? "No source video is available for this recipe."}</p>}
        <div className="overlay">
          {captionsAt(story, t).map((a) => (
            <span key={a.id}>{a.amount ? `${showAmount(a.amount, scale)} ${a.name}` : `${a.name}: amount not known`}</span>
          ))}
        </div>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <p className="her-words">{label || lineAt(story, t)?.text}</p>
      {!mini && (
        <>
          <div className="track">
            <span className="bar" />
            {story.chapters.map((c, n) => c.kind === "done" || c.kind === "gap" ? (
              <span key={n} className={c.kind} title={c.label}
                style={{ left: at(c.start), width: at(Math.max(c.end - c.start, story.duration / 200)) }} />
            ) : null)}
            {pours(story).map((c, n) => {
              const addition = story.additions.find((a) => a.id === c.addition)!;
              return (
                <button key={`${c.addition}-${n}`} type="button" className={`pour ${addition.status}`}
                  title={`${c.label} · ${timecode(c.start)}`} aria-label={`${c.label} goes in at ${timecode(c.start)}`}
                  style={{ left: at(c.start), width: at(c.end - c.start) }}
                  onClick={(event) => source ? controls.playClip(c.start, c.end) : onOpen?.(addition, event.currentTarget)} />
              );
            })}
            <span className="now" style={{ left: at(t) }} />
          </div>
          <input className="scrub" type="range" min={0} max={story.duration} step={0.1} value={t} aria-label="Move through the video"
            aria-valuetext={`${timecode(t)}${step ? `, step ${stepNumber}` : ""}`}
            onChange={(event) => controls.seek(Number(event.target.value))} />
          <div className="row between">
            <button type="button" className="chip" disabled={!previous} onClick={() => controls.seek(previous!.start)}>
              ← {previous?.label ?? "Start"}</button>
            <span className="tabular-nums quiet">{timecode(t)} / {timecode(story.duration)}{step && ` · Step ${stepNumber}`}</span>
            <button type="button" className="chip" disabled={!next} onClick={() => controls.seek(next!.start)}>
              {next?.label ?? "End"} →</button>
          </div>
          <p className="quiet">In the pan: {inThePan(story, t).join(", ") || "nothing yet"}</p>
        </>
      )}
    </section>
  );
}
