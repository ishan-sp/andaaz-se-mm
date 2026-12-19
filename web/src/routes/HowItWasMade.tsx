import "../making.css";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ComponentType } from "react";
import { Link, useSearchParams } from "react-router";
import { Icon } from "../components/Icon";
import { Again, Match, matchHeight, Measure } from "../components/making/Decide";
import { Cut, Run, runHeight, Write, writeHeight } from "../components/making/Finish";
import type { Act, Room } from "../components/making/room";
import { Apart, Listen, Remember, Watch } from "../components/making/Senses";
import { Sheet } from "../components/MomentSheet";
import { Reel } from "../components/Reel";
import { ViewSwitch } from "../components/ViewSwitch";
import { getMaking, isSample } from "../lib/api";
import { clock, count, dollars, spent, took } from "../lib/making";
import type { Call, Making } from "../lib/making";
import { timecode } from "../lib/story";
import type { Story } from "../lib/story";

interface Chapter {
  id: string; name: string; by: string; View: ComponentType<Room>;
  /** What happened to this very video. */
  tell: (made: Making, story: Story) => string;
  /** The model calls behind it. */
  calls?: string[];
  has?: (made: Making, story: Story) => boolean;
  tall?: (made: Making, phone: boolean) => number;
}

const of = (made: Making, ...names: string[]) => made.calls.filter((c) => names.includes(c.for));

const CHAPTERS: Chapter[] = [
  { id: "apart", name: "Take it apart", by: "ffmpeg on Lambda", View: Apart,
    tell: (m) => `${timecode(m.duration)} of cooking becomes ${count(Math.floor(m.duration * 2), "picture")}, its sound, and a measure of how much each moment changed.` },
  { id: "listen", name: "Listen", by: "Transcribe, Claude Haiku", View: Listen, tall: (_, phone) => (phone ? 720 : 0), calls: ["speech"], has: (m) => m.words.length > 0,
    tell: (m) => `She said ${count(m.word_count, "word")}. ${m.mentions.length} places matter for the recipe. Amounts are read from her words by code, so a wrong guess by the model is dropped.` },
  { id: "watch", name: "Watch", by: "Claude Haiku", View: Watch, calls: ["sweep", "closeup"],
    tell: (m) => {
      const adds = m.events.filter((e) => e.kind === "add").length;
      return m.recorded ? `${count(of(m, "sweep").length, "sheet")} of nine frames cover the whole video. Wherever something seemed to happen, ${count(of(m, "closeup").length, "closer look")} followed. ${count(adds, "time")} something went in.`
        : `Nine frames at a time, the model watched the whole video. ${count(adds, "time")} something went in.`;
    } },
  { id: "remember", name: "Remember", by: "Titan embeddings", View: Remember, has: (m) => m.map.length > 0,
    tell: (m) => `${count(m.map.length, "frame")} became lists of 384 numbers, so the video can be searched by meaning. Here they float in three dimensions, neighbours by likeness.` },
  { id: "match", name: "Match", by: "plain code, no model", View: Match, tall: matchHeight, has: (m) => m.pairs.length > 0,
    tell: (m) => {
      const sides = { matched: 0, silent: 0, unseen: 0 };
      for (const i of m.items) sides[i.group] += 1;
      return `Her words and her hands are rarely in step. Each pair gets a score, and the best fit wins: ${[`${sides.matched} matched`, sides.silent && `${sides.silent} seen but never said`, sides.unseen && `${sides.unseen} said but not seen`].filter(Boolean).join(", ")}.`;
    } },
  { id: "again", name: "Look again", by: "an agent, Claude Sonnet", View: Again, calls: ["case"], has: (m) => m.cases.some((c) => c.tools.length > 0),
    tell: (m) => `${count(m.cases.length, "case")} the rules couldn’t settle went to an agent. It picks its own tools, five uses at most, and may answer that it can’t tell.` },
  { id: "measure", name: "Measure", by: "Claude Sonnet, checked by code", View: Measure, calls: ["amount"], has: (m) => m.amounts.length > 0,
    tell: (m) => `She didn’t say these amounts, so they were judged against things of known size. Code accepted ${m.amounts.filter((a) => a.kept).length} of ${m.amounts.length}. The rest are left open, not guessed.` },
  { id: "write", name: "Write and check", by: "Claude Sonnet, checked by code", View: Write, calls: ["steps", "help"], tall: writeHeight, has: (m) => m.steps.length > 0,
    tell: (m) => {
      const tries = of(m, "steps").length;
      return `The model writes sentences with empty slots, and code fills in the amounts. ${tries > 1 ? `The check sent the first draft back, and try ${tries} passed.` : "Every slot must be used once, in order, or the draft goes back."}`;
    } },
  { id: "cut", name: "Cut the film", by: "plain code, no model", View: Cut, has: (_, s) => Boolean(s.films.short?.cuts.length),
    tell: (m, s) => `${timecode(m.duration)} becomes ${timecode(s.films.short!.seconds)} in ${count(s.films.short!.cuts.length, "cut")}. Everything that went in stays, and no cut lands inside a word.` },
  { id: "run", name: "The whole run", by: "Step Functions", View: Run, tall: runHeight, has: (m) => m.recorded, calls: [],
    tell: (m) => `${count(m.calls.length, "model call")} in ${took(clock(m).total)}, for ${dollars(spent(m))}. Each stage has its own spending limit, and a failed one is retried without paying for the others again.` },
];

export function HowItWasMade({ id, story }: { id: string; story: Story }) {
  const query = useQuery({ queryKey: ["making", id], queryFn: () => getMaking(id), staleTime: 10 * 60_000 });
  const title = isSample(id) ? story.title.replace(" (sample data)", "") : story.title;
  return (
    <article className="screen making">
      <header className="making-head"><h1>{title}</h1><ViewSwitch id={id} made /></header>
      {query.isPending ? <div className="skeleton making-wait" role="status"><span className="sr-only">Opening the engine’s notes…</span></div>
        : query.isError ? <div className="notice warn" role="alert"><p>{query.error.message}</p>
          <button type="button" className="button secondary" onClick={() => void query.refetch()}>Try again</button></div>
          : <Tour made={query.data} story={story} />}
    </article>
  );
}

function Tour({ made, story }: { made: Making; story: Story }) {
  const chapters = CHAPTERS.filter((c) => c.has?.(made, story) ?? true);
  const [params, setParams] = useSearchParams();
  const at = Math.max(0, chapters.findIndex((c) => c.id === params.get("part")));
  const chapter = chapters[at];
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [image, setImage] = useState<HTMLImageElement>();
  const [acting, act] = useState<Act>();
  const [clip, setClip] = useState<{ start: number; end: number; label?: string; nth: number }>();
  const [answers, setAnswers] = useState(false);
  const [touring, setTouring] = useState(false);
  const go = useCallback((n: number) => {
    setClip(undefined);
    setParams(n ? { part: chapters[n].id } : {}, { replace: true, preventScrollReset: true });
  }, [chapters.length, setParams]); // eslint-disable-line

  useLayoutEffect(() => {
    const watch = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)));
    watch.observe(box.current!);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    const picture = new Image();
    picture.src = made.image;
    picture.decode().then(() => setImage(picture), () => undefined); // without it, the words still stand
  }, [made.image]);
  useEffect(() => {
    if (!touring) return;
    if (at === chapters.length - 1) { setTouring(false); return; }
    const timer = setTimeout(() => go(at + 1), 8500);
    return () => clearTimeout(timer);
  }, [touring, at, go, chapters.length]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.target as HTMLElement).closest("input, textarea, dialog, video")) return;
      const to = event.key === "ArrowRight" ? at + 1 : event.key === "ArrowLeft" ? at - 1 : -1;
      if (to >= 0 && to < chapters.length) { setTouring(false); go(to); }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [at, go, chapters.length]);

  const play = useCallback((start: number, end: number, label?: string) => {
    if (story.media.video) setClip({ start: Math.max(0, start), end: Math.min(end, made.duration), label, nth: Date.now() });
  }, [story.media.video, made.duration]);
  const phone = width < 620;
  const height = Math.max(phone ? 520 : Math.min(Math.max(innerHeight - 325, 520), 700), chapter.tall?.(made, phone) ?? 0);
  const calls = chapter.calls ? (chapter.id === "run" ? made.calls : of(made, ...chapter.calls)) : [];
  const room: Room = { made, story, w: width, h: height, act, play };
  const missing = !made.recorded;

  return (
    <>
      {missing && <p className="notice">This recipe was made before the engine kept its notes, so the model’s answers can’t be shown. What follows was worked out again from what it left behind.</p>}
      <div className="tour">
        <nav aria-label="How it was made">
          <ol className="parts">
            {chapters.map((c, n) => (
              <li key={c.id} className={n === at ? "now" : ""}>
                <button type="button" aria-current={n === at ? "step" : undefined} aria-label={c.name} onClick={() => { setTouring(false); go(n); }}>
                  <i className="tabular-nums">{n + 1}</i><span><strong>{c.name}</strong><small>{c.by}</small></span></button>
              </li>
            ))}
          </ol>
          <div className="tour-play">
            <button type="button" className="button secondary" onClick={() => { if (at === chapters.length - 1) go(0); setTouring(!touring); }}>
              <Icon name={touring ? "pause" : "play"} /> {touring ? "Stop" : "Play it through"}</button>
          </div>
          {made.example && <p className="quiet honest">This example’s video is an illustration, so its model answers are written by hand. The frames, scores, rules and cuts come from the real code.</p>}
        </nav>
        <section className="floor" aria-labelledby="part-name">
          <header key={chapter.id}>
            <div><h2 id="part-name">{chapter.name}<small>{chapter.by}</small></h2><p>{chapter.tell(made, story)}</p></div>
            {calls.length > 0 && <button type="button" className="button secondary" onClick={() => setAnswers(true)}>
              {calls.length === 1 ? "See the model’s answer" : `See all ${calls.length} answers`}</button>}
          </header>
          <div className="platform" ref={box} style={{ height }}>
            {width > 0 && <>
              {acting && <Reel image={image} board={made.frames} width={width} height={height} scene={acting.scene} onFrame={acting.onFrame} onTurn={acting.onTurn} />}
              <div className="overlay" key={chapter.id}><chapter.View {...room} /></div>
            </>}
            {clip && story.media.video && <Clip key={clip.nth} start={clip.start} end={clip.end} label={clip.label} src={story.media.video} onClose={() => setClip(undefined)} />}
          </div>
          <footer>
            <button type="button" className="button secondary" disabled={!at} onClick={() => { setTouring(false); go(at - 1); }}><Icon name="back" /> Back</button>
            <span className="quiet tabular-nums">{at + 1} of {chapters.length}</span>
            {at < chapters.length - 1 ? <button type="button" className="button primary" onClick={() => { setTouring(false); go(at + 1); }}>{chapters[at + 1].name} <Icon name="arrow" /></button>
              : <Link className="button primary" viewTransition to="..?" relative="path">See the recipe <Icon name="arrow" /></Link>}
          </footer>
        </section>
      </div>
      {answers && <Sheet title={chapter.name} notice={null} onClose={() => setAnswers(false)}><Answers calls={calls} made={made} /></Sheet>}
    </>
  );
}

/** A moment of the real recording. */
function Clip({ src, start, end, label, onClose }: { src: string; start: number; end: number; label?: string; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  return (
    <figure className="clip">
      <video ref={video} src={`${src}#t=${start}`} autoPlay playsInline onLoadedMetadata={(event) => { event.currentTarget.currentTime = start; }}
        onTimeUpdate={(event) => { if (event.currentTarget.currentTime >= end) { event.currentTarget.pause(); } }} />
      <figcaption><span><b className="tabular-nums">{timecode(start)}</b> {label}</span>
        <button type="button" className="round plain" aria-label="Play this moment again" onClick={() => { const v = video.current!; v.currentTime = start; void v.play(); }}><Icon name="play" /></button>
        <button type="button" className="round plain" aria-label="Close this moment" onClick={onClose}><Icon name="close" /></button></figcaption>
    </figure>
  );
}

const WHY: Record<string, string> = {
  speech: "Read her words", sweep: "First look", closeup: "Closer look", case: "Settle a question", counter: "What was laid out",
  amount: "Judge an amount", steps: "Write the steps", help: "General kitchen help",
};

function Answers({ calls, made }: { calls: Call[]; made: Making }) {
  const [most, setMost] = useState(30);
  const about = (c: Call) => c.for === "case" ? made.cases.find((x) => x.call === c.id)?.question
    : c.for === "amount" ? made.amounts.find((x) => x.call === c.id)?.name
      : c.times?.length ? `${timecode(c.times[0])} to ${timecode(c.times[c.times.length - 1])}` : undefined;
  return (
    <div className="raw">
      <p className="quiet">{made.example ? "Written by hand for this example, in the shape the model answers in." : "Exactly what the model gave back, before any rule in code was applied."}</p>
      {calls.slice(0, most).map((c, n) => (
        <details key={c.id} open={calls.length === 1 || undefined} name="answer">
          <summary><span><strong>{WHY[c.for] ?? c.for}</strong>{about(c) ?? (calls.length > 1 ? `call ${n + 1}` : "")}</span>
            <small className="tabular-nums">{c.role === "fast" ? "Haiku" : "Sonnet"}, {took(c.seconds)}, {dollars(c.cost)}</small></summary>
          {c.tools.length > 0 && <ol>{c.tools.map((t, k) => <li key={k}><code>{t.name}({Object.entries(t.input).map(([a, b]) => `${a}: ${JSON.stringify(b)}`).join(", ")})</code><span>{t.result}</span></li>)}</ol>}
          <pre>{c.answer ?? `No answer (${c.failed ?? "stopped"}). The engine went on without it.`}</pre>
          <p className="quiet tabular-nums">{c.tokens[0].toLocaleString("en")} tokens in, {c.tokens[1].toLocaleString("en")} out</p>
        </details>
      ))}
      {calls.length > most && <button type="button" className="button secondary" onClick={() => setMost(most + 60)}>Show more</button>}
    </div>
  );
}
