import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { Jaali } from "../components/Jaali";
import { Moving } from "../components/Moving";
import { PanPlay } from "../components/Pan";
import { sampleRecipeId } from "../lib/api";
import { action, flameFor, pictureFor } from "../lib/pantry";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** What each panel promises, with a small true example of it. */
const panels: { tone: string; title: string; text: string; proof: ReactNode }[] = [
  {
    tone: "#f8bf29", title: "Film her cooking. That’s all she has to do.",
    text: "Any phone, any of ten languages. She cooks and talks the way she always does, and you get a recipe you can follow.",
    proof: <div className="proof words"><span lang="hi">अंदाज़ से</span><span lang="ta">கண்ணளவு</span><span lang="bn">আন্দাজে</span><span lang="te">సుమారుగా</span><span lang="pa">ਅੰਦਾਜ਼ੇ ਨਾਲ</span></div>,
  },
  {
    tone: "#f58f45", title: "She says “thoda sa”. You need a number.",
    text: "We watch it go in and compare it with the pan and the spoon beside it. You get an amount, clearly marked as our estimate.",
    proof: <div className="proof sums"><span>“thoda sa gajar”</span><Icon name="arrow" /><span>half the kadhai</span><Icon name="arrow" /><strong>3–4 cups</strong></div>,
  },
  {
    tone: "#cfe4ee", title: "Two minutes of video, 38 seconds of cooking.",
    text: "The waiting goes. Every ingredient, every turn of the flame and every “when it looks like this” stays.",
    proof: <div className="proof film" aria-hidden="true">{[8, 12, 5, 16, 7, 10, 6].map((w, n) => <span key={n} style={{ flexGrow: w }} className={n % 2 ? "kept" : ""} />)}</div>,
  },
  {
    tone: "#a9cf7c", title: "Then cook right beside her.",
    text: "One step fills the screen: her hands, the amount as it goes in, the flame, a timer, and her own tip when it matters.",
    proof: <div className="proof sums"><span>Step 3</span><strong>1 litre milk</strong><span>Low flame</span><span className="tabular-nums">5:00</span></div>,
  },
  {
    tone: "#f2a58e", title: "We never make up what she didn’t say.",
    text: "Said, estimated or missing: you always see which. For what’s missing, you get the exact questions to ask her.",
    proof: <div className="proof ask">“How much sugar went in at 1:08?”</div>,
  },
];
const seconds = 6.5;

function Hero() {
  const [now, setNow] = useState(0);
  const [playing, setPlaying] = useState(() => !calm());
  useEffect(() => {
    if (!playing) return;
    const next = setTimeout(() => setNow((n) => (n + 1) % panels.length), seconds * 1000);
    return () => clearTimeout(next);
  }, [playing, now]);
  const panel = panels[now];
  return (
    <section className="hero" style={{ "--tone": panel.tone } as React.CSSProperties}>
      <Jaali tone={panel.tone} />
      <div className="page hero-page">
        <div className="hero-text">
          <h1>Cook it the way Dadi does.</h1>
          <div className="panel" key={now}>
            <h2>{panel.title}</h2>
            <p>{panel.text}</p>
            {panel.proof}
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
        <PanPlay />
      </div>
    </section>
  );
}

const features = [
  { name: "Measures by eye", tone: "#fbe3a0", picture: pictureFor("sugar", { low: 1, high: 1, unit: "cup" }),
    text: "She pours without measuring. We judge each amount against something of known size in the picture, and tell you when we can’t." },
  { name: "Watches the flame", tone: "#d5e6f0", picture: flameFor("high"),
    text: "Low, high, off. Every change of heat she makes is in the recipe and in the short film, because that is where dishes go wrong." },
  { name: "Cooks at your pace", tone: "#dcebc9", picture: action("chop"),
    text: "Each step plays, then waits for you. Timers keep running, the screen stays awake, and half or double the amount is one tap." },
  { name: "Compares your pan", tone: "#f9d7c6", picture: action("stir-curry"),
    text: "Not sure it’s brown enough? Photograph your pan. We put it next to hers at the same step and say what’s different." },
  { name: "Answers while you stir", tone: "#f4e3d3", picture: action("stir-rice"),
    text: "“Can I use curd instead?” Ask in your own words. Answers from her recipe and general kitchen help are never mixed up." },
];

function Features() {
  const [on, setOn] = useState(0);
  const feature = features[on];
  return (
    <section className="page features" aria-labelledby="features-title">
      <h2 id="features-title">What it does that a video can’t</h2>
      <div className="feature-grid">
        <ul>
          {features.map((f, n) => (
            <li key={f.name} className={n === on ? "on" : ""}>
              <button type="button" aria-expanded={n === on} onClick={() => setOn(n)} onPointerEnter={(event) => { if (event.pointerType === "mouse") setOn(n); }}>{f.name}</button>
              <div className="fold"><p>{f.text}</p></div>
            </li>
          ))}
        </ul>
        <div className="feature-stage" style={{ background: feature.tone }}>
          {feature.picture && <Moving key={on} picture={feature.picture} size={440} />}
        </div>
      </div>
    </section>
  );
}

/** Food by name, and things done in a kitchen, marked with a star. */
const shelf = ["tomato", "*dosa", "egg", "milk", "*microwave", "bread", "brinjal", "*pressure-cooker", "paneer", "lemon", "*temper", "chicken", "mango", "*mixer-grinder",
  "butter", "cauliflower", "*oven", "prawn", "honey", "*toss", "okra", "cheese", "*boil", "strawberry", "chocolate", "*grind", "avocado", "pasta", "*kettle-chai", "fish"];
const onShelf = (name: string) => name.startsWith("*") ? { ...action(name.slice(1))!, loop: false } : pictureFor(name);

/** Every kind of kitchen. Pointing at one sets it going. */
function Shelf() {
  return (
    <section className="shelf" aria-labelledby="shelf-title">
      <div className="page">
        <h2 id="shelf-title">Her kitchen, or anyone’s</h2>
        <p className="lede">Kadhai paneer, chicken breast, pancakes. Whatever goes into the pan, you see it go in. If we’ve never drawn it, it comes in a packet with its name on.</p>
      </div>
      <ul aria-hidden="true">
        {[...shelf, ...shelf].map((name, n) => <li key={n} data-pours><Bowl name={name} picture={onShelf(name)} size={176} /></li>)}
      </ul>
    </section>
  );
}

/** The average of three full runs on Cucumber poha, 20 December 2026. See evals/runs/poha.json. */
const run: [string, string, string, string, string][] = [
  ["Listen", "Amazon Transcribe", "Every word she says, with the time she says it", "3:48", "of sound"],
  ["Watch", "Claude Haiku and Titan on Amazon Bedrock", "Two frames a second, without being told the dish or her words", "20.4 s", "13.4 ¢"],
  ["Match", "Claude Sonnet on Amazon Bedrock, checked by code", "Her words and the pictures together. Where they disagree, it looks again at just that moment", "58.9 s", "25.6 ¢"],
  ["Measure", "A Strands agent on Amazon Bedrock, which can ask for more frames", "Each amount against something of known size in the picture. If it can’t tell, it says so", "8.1 s", "5.6 ¢"],
  ["Write", "Claude Sonnet on Amazon Bedrock", "Steps in plain words. Numbers are filled in by code, never by the model", "15.8 s", "4.9 ¢"],
];

/** The same three runs, scored against notes made by hand, and the free suite in evals/suite.py. */
const tested: [string, string, string, string, string][] = [
  ["Hard cases", "51 automatic checks, with scripted models", "She forgets a food, says it early, gives two amounts, or a model makes one up", "24 of 24", "handled"],
  ["Ingredients", "Three full runs on one video", "Every food that went in was found, and none was made up", "100%", "in all 3 runs"],
  ["Amounts", "Only the amounts she said out loud", "What she said is what the recipe says", "100%", "in all 3 runs"],
  ["Steps", "Even when she names it long before", "Each food is in the step where it really went in", "100%", "in all 3 runs"],
  ["Still to fix", "The exact second of some pours, and cuts inside long sentences", "Not every check passes yet", "12, 14, 17", "of 18 checks"],
];

function Rows({ rows }: { rows: typeof run }) {
  return (
    <ol>
      {rows.map(([name, by, what, figure, note]) => (
        <li key={name}>
          <h3>{name}</h3>
          <div><p>{what}</p><p className="quiet">{by}</p></div>
          <p className="tabular-nums numbers"><strong>{figure}</strong><span className="quiet">{note}</span></p>
        </li>
      ))}
    </ol>
  );
}

export function Home() {
  return (
    <>
      <Hero />
      <Features />
      <Shelf />
      <section className="page made" aria-labelledby="made-title">
        <div>
          <h2 id="made-title">How a video becomes a recipe</h2>
          <p className="lede">A video of 3 minutes 48 seconds, for 50 cents. This is the average of three full runs, started from our own computer with the models on AWS. The transcript was made once and reused, so it isn’t counted.</p>
        </div>
        <Rows rows={run} />
        <p className="quiet">In the cloud, Step Functions and Lambda run these steps, Bedrock and Transcribe do the reading, S3 and DynamoDB store the result, and Cognito keeps it private.</p>
      </section>
      <section className="page made tested" aria-labelledby="tested-title">
        <div>
          <h2 id="tested-title">How well it works</h2>
          <p className="lede">We ran the same Cucumber poha video three times, and checked each recipe against notes we made by hand.</p>
        </div>
        <Rows rows={tested} />
      </section>
    </>
  );
}
