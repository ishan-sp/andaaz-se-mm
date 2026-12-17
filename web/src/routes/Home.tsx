import { Link } from "react-router";
import { fixtureEnabled, sampleRecipeId } from "../lib/api";

export function Home() {
  return (
    <div className="home">
      <section className="hero">
        <div>
          <h1>Her hands know how much.</h1>
          <p className="lede">
            Turn a family cooking video into a recipe you can follow, with cues
            for what to look for and a question when the amount isn’t clear.
          </p>
          <div className="actions">
            <Link className="button primary" to="/new">Choose a recording</Link>
            {fixtureEnabled && (
              <Link className="button secondary" to={`/recipes/${sampleRecipeId}`}>Open the sample recipe</Link>
            )}
          </div>
        </div>
        <figure className="archive">
          <div className="archive-head">
            <span>Gajar ka halwa</span>
            <time className="tabular-nums" dateTime="PT1M12S">01:12</time>
          </div>
          <div className="film-quote">
            <blockquote lang="hi-Latn">“Thoda sa…”</blockquote>
            <span className="cue-label">Amount unclear</span>
          </div>
          <div className="filmstrip" aria-hidden="true">
            <span /><span /><span /><span /><span /><span /><span /><span /><span />
          </div>
          <figcaption>Sample cue · How much cardamom did she add here?</figcaption>
        </figure>
      </section>
      <ol className="method" aria-label="How it works">
        <li><strong>Record the way she cooks.</strong><span>Keep the pan and her hands in frame.</span></li>
        <li><strong>Keep the cues that matter.</strong><span>See what she said, showed, or confirmed.</span></li>
        <li><strong>Cook one step at a time.</strong><span>Know what to do and what to look for.</span></li>
      </ol>
    </div>
  );
}
