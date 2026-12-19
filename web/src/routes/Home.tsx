import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { PanPicture, PanScroll } from "../components/Pan";
import { TrustBadge } from "../components/TrustBadge";
import { sampleRecipeId } from "../lib/api";

const sample = `/recipes/${sampleRecipeId}`;

/** Where each part of the story starts, as a share of the scroll. They follow the pictures: ghee, carrot, milk, cooking, done. */
const starts = [0, 0.17, 0.43, 0.64, 0.85];

const calmQuery = "(prefers-reduced-motion: reduce)";

const beats: { title: ReactNode; text: string; proof?: ReactNode; picture: number }[] = [
  {
    title: "Her hands know how much.", picture: 0.12,
    text: "Film her cooking once. Get a recipe that a first-timer can follow, with the amounts she never says out loud.",
  },
  {
    title: "She says “thoda sa”. We watch her hands.", picture: 0.42,
    text: "What she says and what the camera sees are read separately, then matched. Amounts are judged against things of known size in the picture.",
    proof: (
      <div className="proof">
        <Bowl name="carrot" size={72} />
        <div><blockquote>“gajar daal do”</blockquote><strong className="big">about 3–4 cups</strong><TrustBadge source="seen" /></div>
      </div>
    ),
  },
  {
    title: "Every amount leads back to its moment.", picture: 0.6,
    text: "Tap any ingredient and watch it go in. Drag it along the video if we got the moment wrong.",
    proof: (
      <div className="proof stack">
        <div className="proof-line"><span style={{ left: "8%" }} /><span style={{ left: "18%", width: "7%" }} /><span className="on" style={{ left: "38%", width: "4%" }} />
          <span style={{ left: "57%" }} /><span style={{ left: "74%" }} /><span style={{ left: "83%" }} /></div>
        <div className="row"><Bowl name="milk" size={52} /><div><strong className="big">1 litre milk</strong>
          <span className="quiet">“ek litre doodh” · goes in at 0:45</span></div></div>
      </div>
    ),
  },
  {
    title: "When it isn’t sure, it asks.", picture: 0.78,
    text: "No made-up numbers. Each doubt becomes one short question for her, and the recipe works without the answer.",
    proof: (
      <div className="proof stack">
        <strong>She said more than one amount of sugar. Which is right?</strong>
        <div className="row"><span className="chip">½ cup</span><span className="chip">¾ cup</span><span className="quiet">Heard at 1:08</span></div>
      </div>
    ),
  },
  { title: "Now anyone can make it.", picture: 1, text: "Her recipe, in her words, on one page. Open the sample and change anything you like. You don’t need an account." },
];

function Story() {
  const track = useRef<HTMLElement>(null);
  const [beat, setBeat] = useState(0);
  const [calm, setCalm] = useState(() => matchMedia(calmQuery).matches);

  useEffect(() => {
    const query = matchMedia(calmQuery);
    const change = () => setCalm(query.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    if (calm) return;
    const look = () => {
      const box = track.current!.getBoundingClientRect();
      const p = -box.top / (box.height - innerHeight);
      setBeat(Math.max(0, starts.findLastIndex((s) => p >= s)));
    };
    look();
    addEventListener("scroll", look, { passive: true });
    return () => removeEventListener("scroll", look);
  }, [calm]);

  /** Reached with the keyboard: bring its part of the story into view. */
  const goTo = (n: number) => {
    const box = track.current!.getBoundingClientRect();
    if (!calm && n !== beat) scrollTo(0, scrollY + box.top + (starts[n] + 0.04) * (box.height - innerHeight));
  };

  return (
    <section ref={track} className={calm ? "story calm" : "story"} aria-label="How it works">
      <div className="story-stage">
        {!calm && <PanScroll track={track} />}
        <div className="page story-text">
          {beats.map(({ title, text, proof, picture }, n) => (
            <div key={n} className={`beat ${n === beat || calm ? "on" : n < beat ? "past" : ""}`} onFocus={() => goTo(n)}>
              {calm && <PanPicture at={picture} />}
              {n === 0 ? <h1>{title}</h1> : <h2>{title}</h2>}
              <p className="lede">{text}</p>
              {proof}
              {(n === 0 || n === beats.length - 1) && (
                <div className="actions">
                  <Link className="button primary" viewTransition to={n ? sample : "/new"}>{n ? "Open the finished recipe" : "Use my video"} <Icon name="arrow" /></Link>
                  <Link className="button secondary" viewTransition to={n ? "/new" : sample}>{n ? "Use my video" : "Open the sample recipe"}</Link>
                </div>
              )}
            </div>
          ))}
        </div>
        {!calm && <div className="page story-progress" aria-hidden="true">
          {beats.map((_, n) => <span key={n} className={n === beat ? "on" : ""} />)}</div>}
      </div>
    </section>
  );
}

const littles: [string, string, string][] = [
  ["थोड़ा सा", "hi", "Hindi"], ["கொஞ்சம்", "ta", "Tamil"], ["కొంచెం", "te", "Telugu"], ["একটু", "bn", "Bengali"], ["थोडंसं", "mr", "Marathi"],
  ["થોડું", "gu", "Gujarati"], ["ಸ್ವಲ್ಪ", "kn", "Kannada"], ["കുറച്ച്", "ml", "Malayalam"], ["ਥੋੜ੍ਹਾ ਜਿਹਾ", "pa", "Punjabi"], ["just a little", "en", "English"],
];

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
      <Story />
      <section className="page littles" aria-labelledby="littles-title">
        <h2 id="littles-title">A little, in ten languages</h2>
        <ul>{littles.map(([word, lang, name]) => <li key={lang}><span lang={lang}>{word}</span><small>{name}</small></li>)}</ul>
      </section>
      <section className="page made" aria-labelledby="made-title">
        <div>
          <h2 id="made-title">From video to recipe in 43 seconds</h2>
          <p className="lede">One measured run: a 28-second clip, for 16 cents. We started it from our own computer, with the models on AWS.</p>
        </div>
        <ol>
          {run.map(([name, by, what, seconds, cents]) => (
            <li key={name}>
              <h3>{name}</h3>
              <div><p>{what}</p><p className="quiet">{by}</p></div>
              <p className="tabular-nums numbers"><strong>{seconds.toFixed(1)} s</strong><span className="quiet">{cents.toFixed(1)} ¢</span></p>
              <span className="bar" style={{ width: `${100 * seconds / 11.9}%` }} aria-hidden="true" />
            </li>
          ))}
        </ol>
        <p className="quiet">In the cloud, Step Functions and Lambda run these steps, Bedrock and Transcribe do the reading, S3 and DynamoDB store the result, and Cognito keeps it private.</p>
      </section>
      <section className="page ending">
        <h2>Film the next one before you forget to ask.</h2>
        <div className="actions">
          <Link className="button primary" viewTransition to="/new">Use my video <Icon name="arrow" /></Link>
          <Link className="button secondary" viewTransition to={sample}>See a finished recipe</Link>
        </div>
      </section>
    </>
  );
}
