import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Icon } from "../components/Icon";
import { Moving, prepare } from "../components/Moving";
import { PanPicture } from "../components/Pan";
import { PhotoCoach } from "../components/CookTools";
import { fixtureEnabled, isSample } from "../lib/api";
import { actionFor, flameFor, pictureOf, toneFor } from "../lib/pantry";
import { amountOf, captionsAt, filmStep, lineAt, sourceOf, stepCuts, timecode } from "../lib/story";
import type { Cut, Story, StoryStep } from "../lib/story";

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

let sound: AudioContext | undefined;
/** Browsers only allow sound after a tap, so starting a timer gets it ready. */
function readySound() {
  try {
    sound ??= new AudioContext();
    void sound.resume();
  } catch { /* no sound: the timer still shows and vibrates */ }
}
/** Three soft bells. Phones in a kitchen lie face down, and iPhones don't vibrate for a web page. */
function ring() {
  if (!sound) return;
  for (let n = 0; n < 3; n += 1) {
    const at = sound.currentTime + n * 0.7;
    const bell = sound.createOscillator();
    const level = sound.createGain();
    bell.frequency.value = 880;
    level.gain.setValueAtTime(0.0001, at);
    level.gain.exponentialRampToValueAtTime(0.4, at + 0.02);
    level.gain.exponentialRampToValueAtTime(0.0001, at + 0.6);
    bell.connect(level).connect(sound.destination);
    bell.start(at);
    bell.stop(at + 0.65);
  }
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

/**
 * The recipe as a guided video. Each step plays its own part of the short film, then waits. With `auto` it goes on by
 * itself, which makes it the short film. The place lives in the address, so a reload or Back does not lose it.
 */
export function Cook({ id, story, onExpired, onAsk }: { id: string; story: Story; onExpired: () => Promise<void>; onAsk?: (at: number) => void }) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [timers, setTimers] = useTimers(id);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const now = useRef(0); // seconds into her video, so a question is about what is on screen
  useAwake();

  const count = story.steps.length;
  const index = Math.min(Math.max(Math.round(Number(params.get("step")) || 1), 1), count + 1) - 1;
  const scale = [0.5, 1, 2, 3, 4].find((x) => x === Number(params.get("size"))) ?? 1;
  const auto = params.get("auto") === "1";
  const step: StoryStep | undefined = story.steps[index];
  const coming = story.steps[index + 1];
  useEffect(() => { // so the next step moves at once
    for (const a of coming?.additions ?? []) {
      const addition = story.additions.find((x) => x.id === a);
      if (addition) prepare(pictureOf(story, addition));
    }
  }, [coming, story]);
  const back = `/recipes/${id}${scale === 1 ? "" : `?size=${scale}`}`;

  useEffect(() => { if (moved.current) heading.current?.focus({ preventScroll: true }); }, [index]);
  useEffect(() => {
    const page = document.documentElement.style;
    page.overflow = "hidden";
    const leave = (event: KeyboardEvent) => { if (event.key === "Escape" && !document.querySelector("dialog[open]")) navigate(back); };
    addEventListener("keydown", leave);
    return () => { page.overflow = ""; removeEventListener("keydown", leave); };
  }, [back, navigate]);

  function put(next: { step?: number; auto?: number }) {
    moved.current = next.step !== undefined;
    setParams((old) => {
      const all = new URLSearchParams(old);
      for (const [key, value] of Object.entries(next)) all.set(key, String(value));
      return all;
    }, { replace: true });
  }
  const start = (label: string, seconds: number) => {
    readySound();
    setTimers((all) => [...all, { id: Date.now(), label, ends: Date.now() + seconds * 1000 }]);
  };

  return (
    <section className={`guide ${step && story.media.video ? "" : "no-video"}`} style={{ "--tone": toneFor(story) } as React.CSSProperties} aria-label={`Cook ${story.title}`}>
      <div className="guide-top">
        <Link className="round plain" to={back} aria-label="Back to recipe"><Icon name="close" /></Link>
        <div className="guide-progress">
          {story.steps.map((s, n) => (
            <button key={s.id} type="button" aria-label={`Step ${n + 1}`} aria-current={n === index || undefined}
              className={n < index ? "past" : n === index ? "on" : ""} onClick={() => put({ step: n + 1 })} />
          ))}
        </div>
        {onAsk && <button type="button" className="button secondary" onClick={() => onAsk(now.current)}>Ask</button>}
      </div>
      {timers.length > 0 && <div className="guide-timers">
        {timers.map((t) => <RunningTimer key={t.id} timer={t} onStop={() => setTimers((all) => all.filter((x) => x.id !== t.id))} />)}</div>}
      {step ? (
        <Step key={step.id} id={id} story={story} step={step} number={index + 1} scale={scale} auto={auto} heading={heading} now={now}
          onExpired={onExpired} onTimer={start} onAuto={(on) => put({ auto: on ? 1 : 0 })}
          onGo={(n) => put({ step: n })} />
      ) : (
        <div className="guide-end">
          <PanPicture at={1} />
          <h1 ref={heading} tabIndex={-1}>{count ? "That’s it. Taste it." : "There are no steps yet."}</h1>
          <p className="lede">{!count ? "We couldn’t find any cooking steps in this video." : story.questions.length
            ? `If it isn’t quite hers, ask her about the ${story.questions.length === 1 ? "one thing" : `${story.questions.length} things`} we couldn’t work out.`
            : `You made ${story.title} the way she does.`}</p>
          <div className="actions">
            <Link className="button primary" to={back}>Back to recipe</Link>
            {count > 0 && <button type="button" className="button secondary" onClick={() => put({ step: 1 })}>Start again</button>}
          </div>
        </div>
      )}
    </section>
  );
}

function Step({ id, story, step, number, scale, auto, heading, now, onExpired, onTimer, onAuto, onGo }: {
  id: string;
  story: Story;
  step: StoryStep;
  number: number;
  scale: number;
  auto: boolean;
  heading: React.RefObject<HTMLHeadingElement | null>;
  now: React.RefObject<number>;
  onExpired: () => Promise<void>;
  onTimer: (label: string, seconds: number) => void;
  onAuto: (on: boolean) => void;
  onGo: (step: number) => void;
}) {
  const count = story.steps.length;
  const short = stepCuts(story, step);
  const [clip, setClip] = useState<{ cuts: Cut[]; run: number; aside?: boolean }>({ cuts: short, run: 0 });
  const [t, setT] = useState(short[0].start);
  const [ended, setEnded] = useState(false);
  useEffect(() => { now.current = t; }, [now, t]);
  const whole = { start: Math.min(step.start, short[0].start), end: Math.max(step.end, short.at(-1)!.end), caption: "" };
  const saved = whole.end - whole.start - short.reduce((sum, c) => sum + c.end - c.start, 0);
  const watch = (cuts: Cut[], aside = false) => { setEnded(false); setClip((c) => ({ cuts, run: c.run + 1, aside })); };

  const additions = step.additions.map((a) => story.additions.find((x) => x.id === a)).filter((a) => a !== undefined);
  const going = story.media.video ? captionsAt(story, t).find((a) => step.additions.includes(a.id)) : undefined;
  const cut = clip.cuts.find((c) => c.start - 0.1 <= t && t <= c.end + 0.1);
  const flame = !going && cut && /\b(heat|flame|gas)\b/i.test(cut.caption) ? cut.caption : undefined;
  const first = additions[0];
  const picture = going ? pictureOf(story, going) : flame ? flameFor(flame)
    : story.media.video || !first ? actionFor(story, step, t) : pictureOf(story, first);
  // The flame comes on once. If she never said how high, we say so instead of leaving it out.
  const cooks = (s: StoryStep) => s.heat !== null || /\b(heat|melt|fry|roast|saut|boil|simmer|cook|brown|temper)/i.test(s.text);
  const lights = story.steps.find(cooks) === step;
  const tips = story.tips.filter((x) => x.step_id === step.id);
  const text = step.pieces.map((p) => {
    const a = p.addition && story.additions.find((x) => x.id === p.addition);
    return a && a.amount && scale !== 1 ? `${amountOf(a, scale)} ${a.name}` : p.text;
  }).join("");
  const name = (a: (typeof additions)[number]) => a.amount ? `${amountOf(a, scale)} ${a.name}` : a.name ?? "something";

  return (
    <>
      {story.media.video && (
        <GuideVideo key={clip.run} src={story.media.video} cuts={clip.cuts} onTime={setT} onExpired={onExpired}
          onEnd={() => {
            if (auto && !clip.aside) onGo(number + 1);
            else setEnded(true);
          }}>
          {going && <p key={going.id} className="callout"><span>Now</span>{name(going)}</p>}
          {flame && <p className="callout"><span>Flame</span>{flame}</p>}
          {lineAt(story, t) && <p className="subtitle">“{lineAt(story, t)!.text}”</p>}
          {ended && <button type="button" className="again" onClick={() => watch(short)}><Icon name="play" size={20} /> Watch again</button>}
        </GuideVideo>
      )}
      <div className="guide-panel">
        <div className="guide-scroll">
          <p className="step-counter tabular-nums">Step {number} of {count}</p>
          <h1 ref={heading} tabIndex={-1}>{text}</h1>
          {picture && <div className={`guide-picture ${going ? "adding" : ""}`}>
            <Moving key={going?.id ?? picture.src} picture={picture} size={350} />
          </div>}
          {additions.length > 0 && <ul className="goes-in" aria-label="What goes in">
            {additions.map((a) => (
              <li key={a.id} className={going?.id === a.id ? "now" : !going && t > a.end && story.media.video ? "in" : ""}>
                <strong>{name(a)}</strong>
                {a.source !== "heard" && a.source !== "confirmed" && <span>{sourceOf(a)}</span>}
              </li>
            ))}
          </ul>}
          {(step.heat || lights || step.look_for) && <dl className="signs">
            {(step.heat || lights) && <div><dt>{lights ? "Turn the flame on" : "Flame"}</dt>
              <dd>{step.heat ?? "She didn’t say how high. Medium is a safe start."}</dd></div>}
            {step.look_for && <div><dt>Ready when</dt><dd>{step.look_for}</dd></div>}
          </dl>}
          {tips.map((tip) => (
            <figure key={tip.start} className="her-tip">
              <figcaption>Dadi’s tip</figcaption>
              <p>{tip.text}</p>
              <blockquote>“{tip.quote}”</blockquote>
              {story.media.video && <button type="button" className="clip-button" onClick={() => watch([{ start: Math.max(0, tip.start - 0.3), end: tip.end + 0.5, caption: "" }], true)}>
                <Icon name="play" size={12} /> Hear her say it</button>}
            </figure>
          ))}
          <div className="row">
            {step.timers.map((x) => <button key={x.label} type="button" className="button secondary"
              onClick={() => onTimer(x.label, x.seconds)}>Start {x.label} timer</button>)}
            {story.media.video && saved > 4 && <button type="button" className="clip-button" onClick={() => watch([whole])}>
              See all of this step · {timecode(whole.end - whole.start)}</button>}
          </div>
          {scale !== 1 && step.timers.length > 0 && <p className="quiet">Times are for the original amount. Go by how it looks.</p>}
          {!fixtureEnabled && !isSample(id) && step.frame !== null && story.media.frames[String(step.frame)] &&
            <details><summary>Is mine ready? Compare my pan with hers</summary>
              <PhotoCoach recipeId={id} stepId={step.id} referenceUrl={story.media.frames[String(step.frame)]}
                onWatch={(from) => watch([{ start: from, end: Math.max(step.frame!, from + 3), caption: "" }], true)} /></details>}
        </div>
        <div className="guide-nav">
          {story.media.video && <label className="check-option"><input type="checkbox" checked={auto} onChange={(event) => {
            onAuto(event.target.checked);
            if (event.target.checked && ended) onGo(number + 1);
          }} /> Keep playing</label>}
          <button className="button secondary" type="button" disabled={number === 1} onClick={() => onGo(number - 1)}>Previous</button>
          <button className="button primary" type="button" onClick={() => onGo(number + 1)}>
            {number === count ? "Finish cooking" : "Next step"}</button>
        </div>
      </div>
    </>
  );
}

/** Plays a list of cuts as if they were one clip. */
function GuideVideo({ src, cuts, onTime, onEnd, onExpired, children }: {
  src: string;
  cuts: Cut[];
  onTime: (t: number) => void;
  onEnd: () => void;
  onExpired: () => Promise<void>;
  children: React.ReactNode;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const place = useRef(0);
  const at = useRef(cuts[0].start);
  const retried = useRef(false);
  const [playing, setPlaying] = useState(false);
  const [problem, setProblem] = useState("");
  const [muted, setMuted] = useState(false);
  const [speed, setSpeed] = useState(1);
  const frame = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const done = useRef(false);
  const tell = useRef({ onTime, onEnd });
  tell.current = { onTime, onEnd };

  const play = () => {
    const element = video.current!;
    if (done.current) {
      done.current = false;
      place.current = 0;
      element.currentTime = cuts[0].start;
    }
    element.play().catch((cause: unknown) => { // browsers may refuse sound until the page is touched: the play button stays
      if (cause instanceof DOMException && cause.name === "NotAllowedError") setPlaying(false);
    });
  };

  // One line for the whole step, though it is made of several cuts.
  const length = cuts.reduce((sum, c) => sum + c.end - c.start, 0);
  const show = (t: number) => {
    const before = cuts.slice(0, place.current).reduce((sum, c) => sum + c.end - c.start, 0);
    const c = cuts[place.current];
    if (fill.current) fill.current.style.transform = `scaleX(${Math.min(1, (before + Math.min(Math.max(t - c.start, 0), c.end - c.start)) / length)})`;
  };
  function jump(share: number) {
    let left = Math.min(Math.max(share, 0), 0.99) * length;
    const n = cuts.findIndex((c) => (left -= c.end - c.start) < 0);
    place.current = Math.max(n, 0);
    done.current = false;
    const c = cuts[place.current];
    video.current!.currentTime = c.end + left;
    show(c.end + left);
    void video.current!.play().catch(() => {});
  }

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      const element = video.current;
      if (element && !element.seeking) {
        at.current = element.currentTime;
        tell.current.onTime(element.currentTime);
        show(element.currentTime);
        const next = element.ended ? undefined : filmStep(cuts, place.current, element.currentTime);
        if (!next) {
          done.current = true;
          element.pause();
          tell.current.onEnd();
          return;
        }
        if (next.jump !== undefined) {
          place.current = next.index;
          element.currentTime = next.jump;
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, cuts]);

  return (
    <div className="guide-video" ref={frame}>
      <video ref={video} src={src} playsInline preload="auto" aria-label="Her cooking, this step"
        onClick={() => video.current?.paused ? play() : video.current?.pause()}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
        onLoadedMetadata={() => { video.current!.currentTime = at.current; play(); }}
        onError={() => {
          if (retried.current) { setProblem("The video couldn’t be loaded. The steps still work without it."); return; }
          retried.current = true; // links last 15 minutes
          onExpired().then(() => video.current?.load(), () => setProblem("The video couldn’t be loaded. The steps still work without it."));
        }} />
      {!playing && !done.current && !problem && <button type="button" className="big-play" aria-label="Play this step" onClick={play}><Icon name="play" size={30} /></button>}
      {problem && <p className="stage-note" role="alert">{problem}</p>}
      {children}
      <div className={`bar ${playing ? "" : "resting"}`}>
        <button type="button" className="bar-button" aria-label={playing ? "Pause" : "Play"} onClick={() => playing ? video.current?.pause() : play()}><Icon name={playing ? "pause" : "play"} size={22} /></button>
        <div className="bar-line" role="presentation" onPointerDown={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          jump((event.clientX - box.left) / box.width);
        }}><div>{cuts.slice(0, -1).map((c, n) => <i key={c.start} style={{ left: `${100 * cuts.slice(0, n + 1).reduce((sum, x) => sum + x.end - x.start, 0) / length}%` }} />)}<b ref={fill} /></div></div>
        <button type="button" className="bar-button tabular-nums" aria-label={`Speed ${speed}`} onClick={() => {
          const next = speed === 1 ? 0.5 : speed === 0.5 ? 1.5 : 1;
          setSpeed(next);
          video.current!.playbackRate = next;
        }}>{speed}×</button>
        <button type="button" className="bar-button" aria-label={muted ? "Turn sound on" : "Turn sound off"} onClick={() => { video.current!.muted = !muted; setMuted(!muted); }}><Icon name={muted ? "mute" : "sound"} /></button>
        <button type="button" className="bar-button" aria-label="Full screen" onClick={() => void (document.fullscreenElement ? document.exitFullscreen() : frame.current?.requestFullscreen?.())}><Icon name="expand" /></button>
      </div>
    </div>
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
        ring();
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
