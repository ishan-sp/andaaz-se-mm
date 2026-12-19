import { useEffect, useRef, useState } from "react";
import { Icon } from "../components/Icon";
import { Link, useSearchParams } from "react-router";
import { Bowl } from "../components/Bowl";
import { PanPicture } from "../components/Pan";
import { PhotoCoach } from "../components/CookTools";
import { Player } from "../components/Player";
import { StepNotes } from "../components/StepNotes";
import type { PlayerControls } from "../components/Player";
import { fixtureEnabled, isSample, localApi } from "../lib/api";
import { amountOf, timecode } from "../lib/story";
import type { Story } from "../lib/story";

interface Timer { id: number; label: string; ends: number }

/** Keeps the phone awake while cooking. Browsers without it simply sleep as usual. */
function useAwake() {
  useEffect(() => {
    let lock: WakeLockSentinel | undefined;
    let gone = false;
    const ask = () => {
      if (document.visibilityState !== "visible" || !("wakeLock" in navigator)) return;
      navigator.wakeLock.request("screen").then((l) => { if (gone) void l.release(); else lock = l; }, () => {});
    };
    ask();
    document.addEventListener("visibilitychange", ask);
    return () => {
      gone = true;
      document.removeEventListener("visibilitychange", ask);
      void lock?.release();
    };
  }, []);
}

/** Running timers outlive a reload, because a kitchen phone gets bumped. */
function useTimers(id: string) {
  const key = `andaaz-timers-${id}`;
  const [timers, setTimers] = useState<Timer[]>(() => {
    try {
      return (JSON.parse(sessionStorage.getItem(key) ?? "[]") as Timer[]).filter((t) => t.ends > Date.now() - 600_000);
    } catch {
      return [];
    }
  });
  useEffect(() => {
    try { sessionStorage.setItem(key, JSON.stringify(timers)); } catch { /* private mode: they still run */ }
  }, [key, timers]);
  return [timers, setTimers] as const;
}

/** One step at a time. The step and size live in the address, so a reload or Back does not lose the place. */
export function Cook({ id, story, onExpired }: { id: string; story: Story; onExpired: () => Promise<void> }) {
  const [params, setParams] = useSearchParams();
  const [timers, setTimers] = useTimers(id);
  const player = useRef<PlayerControls>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  useAwake();

  const count = story.steps.length;
  const asked = Number(params.get("step")) || 1;
  const index = Math.min(Math.max(Math.round(asked), 1), count + 1) - 1;
  const scale = [0.5, 1, 2, 3, 4].find((x) => x === Number(params.get("size"))) ?? 1;
  const step = story.steps[index];
  const recipePath = `/recipes/${id}`;

  useEffect(() => {
    if (moved.current) heading.current?.focus();
  }, [index]);

  function put(next: { step?: number; size?: number }) {
    moved.current = next.step !== undefined;
    setParams((old) => {
      const all = new URLSearchParams(old);
      for (const [key, value] of Object.entries(next)) all.set(key, String(value));
      return all;
    }, { replace: true });
  }
  const start = (label: string, seconds: number) =>
    setTimers((all) => [...all, { id: Date.now(), label, ends: Date.now() + seconds * 1000 }]);

  if (!count) {
    return (
      <section className="screen narrow">
        <h1>Cook along</h1>
        <p className="notice">This recipe doesn’t have any cooking steps yet.</p>
        <Link className="text-link" to={recipePath}>Back to recipe</Link>
      </section>
    );
  }

  return (
    <section className="screen narrow cook" aria-label={`Cook ${story.title}`}>
      <div className="row between">
        <Link className="text-link" to={recipePath}>Back to recipe</Link>
        <div className="row" role="group" aria-label="How much to make">
          {[0.5, 1, 2, 3, 4].map((x) => (
            <button key={x} type="button" className="chip" aria-pressed={scale === x} onClick={() => put({ size: x })}>{x === 0.5 ? "½" : x}×</button>
          ))}
        </div>
      </div>
      <div className="cook-progress" aria-hidden="true">{story.steps.map((s, n) => <span key={s.id} className={n < index ? "past" : n === index ? "on" : ""} />)}</div>
      {timers.map((t) => <RunningTimer key={t.id} timer={t} onStop={() => setTimers((all) => all.filter((x) => x.id !== t.id))} />)}
      {step ? (
        <>
          {step.additions.length > 0 && <ul className="cook-bowls" key={step.id}>
            {step.additions.map((a) => story.additions.find((x) => x.id === a)).map((a) => a && (
              <li key={a.id} data-pours><Bowl name={a.name} size={132} pour />
                <strong>{a.amount ? amountOf(a, scale) : "Not known yet"}</strong><span>{a.name}</span></li>))}
          </ul>}
          <p className="step-counter tabular-nums">Step {index + 1} of {count}</p>
          <h1 ref={heading} tabIndex={-1} className="cook-text">{step.pieces.map((p) => {
            const a = p.addition && story.additions.find((x) => x.id === p.addition);
            return a && a.amount && scale !== 1 ? `${amountOf(a, scale)} ${a.name}` : p.text;
          }).join("")}</h1>
          {scale !== 1 && step.timers.length > 0 && <p className="quiet">Times are for the original amount. Go by how it looks.</p>}
          <StepNotes story={story} step={step} tips />
          <div className="row">
            {step.timers.map((t) => <button key={t.label} type="button" className="button secondary"
              onClick={() => start(t.label, t.seconds)}>Start {t.label} timer</button>)}
            <details>
              <summary>Set my own timer</summary>
              <form className="row" onSubmit={(event) => {
                event.preventDefault();
                const minutes = Number(new FormData(event.currentTarget).get("minutes"));
                if (minutes > 0 && minutes <= 240) start(`${minutes} min`, minutes * 60);
              }}>
                <label className="field"><span>Minutes</span>
                  <input name="minutes" type="number" min="1" max="240" required defaultValue="5" /></label>
                <button className="button secondary" type="submit">Start timer</button>
              </form>
            </details>
          </div>
          {story.media.video && (
            <details>
              <summary>Watch her do it</summary>
              <Player key={step.id} ref={player} story={story} onExpired={onExpired} scale={scale} from={step.start} mini />
              <button type="button" className="button secondary" onClick={() => player.current?.playClip(step.start, step.end)}><Icon name="play" size={12} /> Play this step</button>
            </details>
          )}
          {!fixtureEnabled && !localApi && !isSample(id) && step.look_for && step.frame !== null && story.media.frames[String(step.frame)] &&
            <PhotoCoach key={step.id} recipeId={id} stepId={step.id} referenceUrl={story.media.frames[String(step.frame)]} />}
        </>
      ) : (
        <div className="block done">
          <PanPicture at={1} />
          <h1 ref={heading} tabIndex={-1} className="cook-text">That’s the whole recipe. Taste it.</h1>
          <p>You cooked {story.title} in {count} steps, the way she does.</p>
          <Link className="button primary" to={recipePath}>Back to recipe</Link>
        </div>
      )}
      <div className="cook-nav">
        <button className="button secondary" type="button" disabled={index === 0} onClick={() => put({ step: index })}>Previous</button>
        {step && <button className="button primary" type="button" onClick={() => put({ step: index + 2 })}>
          {index === count - 1 ? "Finish cooking" : "Next step"}</button>}
      </div>
    </section>
  );
}

function RunningTimer({ timer, onStop }: { timer: Timer; onStop: () => void }) {
  const left = () => Math.max(0, Math.ceil((timer.ends - Date.now()) / 1000));
  const [seconds, setSeconds] = useState(left);
  useEffect(() => {
    const tick = setInterval(() => {
      const now = left();
      setSeconds(now);
      if (!now) {
        clearInterval(tick);
        navigator.vibrate?.([300, 150, 300]);
      }
    }, 250);
    return () => clearInterval(tick);
  }, [timer.ends]);
  return (
    <div className={`timer ${seconds ? "" : "over"}`}>
      <span>{timer.label}</span>
      {seconds ? <strong role="timer" className="tabular-nums">{timecode(seconds)}</strong> : <strong role="alert">Time’s up</strong>}
      <button type="button" className="button secondary" onClick={onStop}>{seconds ? "Stop" : "Done"}</button>
    </div>
  );
}
