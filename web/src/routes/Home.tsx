import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Icon } from "../components/Icon";
import { PanPlay } from "../components/Pan";
import { sampleRecipeId } from "../lib/api";

/** `to` is how far the pan has cooked by the end of the panel. */
const panels = [
  { to: 21, tone: "ghee", title: "Film Dadi cooking.", text: "On any phone, in any of ten languages. She just cooks and talks." },
  { to: 50, tone: "carrot", title: "“Thoda sa” becomes 3–4 cups.", text: "When she doesn’t say how much, we work it out from the video, and tell you it’s an estimate." },
  { to: 76, tone: "milk", title: "A long video becomes a short one.", text: "Every ingredient and every change of the flame stays. The waiting goes." },
  { to: 100, tone: "carrot", title: "Cook beside her, step by step.", text: "One step at a time, with her own tips at the moment you need them." },
  { to: 119, tone: "ghee", title: "Something still missing? Ask Dadi.", text: "You get a short list of exactly what only she can answer." },
];
const seconds = 5.2;

function Panels() {
  const [now, setNow] = useState(0);
  const [playing, setPlaying] = useState(() => !matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    if (!playing) return;
    const next = setTimeout(() => setNow((n) => (n + 1) % panels.length), seconds * 1000);
    return () => clearTimeout(next);
  }, [playing, now]);
  const panel = panels[now];
  return (
    <section className={`hero ${panel.tone}`}>
      <div className="page hero-page">
        <div className="hero-text">
          <h1>Cook it the way Dadi does.</h1>
          <div className="panel" key={now}>
            <h2>{panel.title}</h2>
            <p>{panel.text}</p>
          </div>
          <div className="actions">
            <Link className="button primary" viewTransition to="/new">Upload a video <Icon name="arrow" /></Link>
            <Link className="button quiet-button" viewTransition to={`/recipes/${sampleRecipeId}`}>See an example</Link>
          </div>
          <div className="panel-dots">
            <button type="button" className="round plain" aria-label={playing ? "Pause the panels" : "Play the panels"} onClick={() => setPlaying(!playing)}>
              <Icon name={playing ? "pause" : "play"} size={16} /></button>
            {panels.map((p, n) => (
              <button key={p.title} type="button" aria-label={p.title} aria-current={n === now || undefined} onClick={() => { setNow(n); setPlaying(false); }}>
                <span className={n === now ? playing ? "filling" : "full" : ""} style={{ animationDuration: `${seconds}s` }} /></button>
            ))}
          </div>
        </div>
        <PanPlay to={panel.to} />
      </div>
    </section>
  );
}

/** One run of engine 2.1 on a 28-second excerpt, 19 December 2026. See the README. */
const run: [string, string, string, number, number][] = [
  ["Listen", "Amazon Transcribe, then Claude Haiku", "Her words with their times: what, how much, how strong the flame is", 3.4, 0.6],
  ["Watch", "Claude Haiku and Titan embeddings", "Every moment something goes into the pan, without hearing a word", 10.1, 4.1],
  ["Match", "Our own code, Claude Sonnet for doubts", "The two accounts side by side. Where they disagree, it becomes a question", 11.9, 3.3],
  ["Measure", "Claude Sonnet, which can ask for a closer look", "Each amount against something of known size in the picture. If it can’t tell, it says so", 8.6, 5.8],
  ["Write", "Claude Sonnet", "Steps in plain words. Numbers are filled in by code, never by the model", 8.7, 2.1],
];

export function Home() {
  return (
    <>
      <Panels />
      <section className="page made" aria-labelledby="made-title">
        <div>
          <h2 id="made-title">From video to recipe in 43 seconds</h2>
          <p className="lede">One measured run: a 28-second clip, for 16 cents. We started it from our own computer, with the models on AWS.</p>
        </div>
        <ol>
          {run.map(([name, by, what, time, cents]) => (
            <li key={name}>
              <h3>{name}</h3>
              <div><p>{what}</p><p className="quiet">{by}</p></div>
              <p className="tabular-nums numbers"><strong>{time.toFixed(1)} s</strong><span className="quiet">{cents.toFixed(1)} ¢</span></p>
            </li>
          ))}
        </ol>
        <p className="quiet">In the cloud, Step Functions and Lambda run these steps, Bedrock and Transcribe do the reading, S3 and DynamoDB store the result, and Cognito keeps it private.</p>
      </section>
    </>
  );
}
