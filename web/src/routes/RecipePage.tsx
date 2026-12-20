import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { AskDadi } from "../components/AskDadi";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { MomentSheet, Sheet } from "../components/MomentSheet";
import { OneBox } from "../components/OneBox";
import { Offline, Toast } from "../components/Parts";
import { Player } from "../components/Player";
import type { PlayerControls } from "../components/Player";
import { PanPicture } from "../components/Pan";
import { ViewSwitch } from "../components/ViewSwitch";
import { deleteRecipe, fixtureEnabled, getRecipe, isSample, gonguraRecipeId, sampleRecipeId, startRecipe } from "../lib/api";
import type { ProcessingStage, RecipeState } from "../lib/api";
import { toneFor } from "../lib/pantry";
import { instruction, shoppingList, showAmount, showTotal, sourceOf, timecode } from "../lib/story";
import type { IngredientLine, Story } from "../lib/story";
import { useStory } from "../lib/useStory";
import type { StoryControls } from "../lib/useStory";
import { Cook } from "./Cook";
import { FullVideo } from "./FullVideo";

const HowItWasMade = lazy(() => import("./HowItWasMade").then((m) => ({ default: m.HowItWasMade })));

export type RecipeView = "recipe" | "cook" | "video" | "making";

export function RecipePage({ view = "recipe" }: { view?: RecipeView }) {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["recipe", id], queryFn: () => getRecipe(id),
    refetchInterval: (query) => !fixtureEnabled && query.state.data?.status === "PROCESSING" ? 3000 : false,
  });
  const controls = useStory(id, query.data?.status === "READY");
  const story = controls.query.data;

  if (query.isError && !query.data) return <Problem error={query.error} retry={() => void query.refetch()} />;
  if (query.data === null) {
    return (
      <section className="screen narrow state">
        <h1>Recipe not found</h1>
        <p>{fixtureEnabled ? "Check the link or open the sample recipe." : "It may have been deleted or belong to a different account."}</p>
        <Link className="button primary" to={fixtureEnabled ? `/recipes/${sampleRecipeId}` : "/recipes"}>
          {fixtureEnabled ? "Open the sample recipe" : "My recipes"}
        </Link>
      </section>
    );
  }
  if (query.data && query.data.status !== "READY") return <NotReady key={id} id={id} state={query.data} syncError={query.isError} />;
  if (controls.query.isError && !story) {
    return <Problem error={controls.query.error} retry={() => void controls.query.refetch()} />;
  }
  if (!story) return <Loading />;
  if (view === "cook") return <Cooking key={id} id={id} story={story} controls={controls} />;
  if (view === "video") return <FullVideo key={id} id={id} story={story} controls={controls} />;
  if (view === "making") return <Suspense fallback={<Loading />}><HowItWasMade key={id} id={id} story={story} /></Suspense>;
  return <Recipe key={id} id={id} story={story} controls={controls} />;
}

function Loading() {
  return (
    <section className="screen" role="status" aria-label="Loading recipe">
      <span className="sr-only">Loading recipe…</span>
      <div className="skeleton" style={{ height: "3.5rem", width: "60%" }} />
      <div className="recipe">
        <div className="skeleton" style={{ aspectRatio: "16 / 9" }} />
        <div className="skeleton" style={{ height: "20rem" }} />
      </div>
    </section>
  );
}

function Problem({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <section className="screen narrow state" role="alert">
      <h1>{error.message}</h1>
      <p>Try loading the recipe again, or return to the start.</p>
      <div className="actions">
        <button type="button" className="button primary" onClick={retry}>Try again</button>
        <Link to="/" className="button secondary">Go home</Link>
      </div>
    </section>
  );
}

const range = ([low, high]: number[]) => low === high ? `${low}` : `${low}–${high}`;

function Recipe({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const { state } = useLocation();
  const [params, setParams] = useSearchParams();
  const [open, setOpen] = useState<{ id: string; from: number }>();
  const [asking, setAsking] = useState(false);
  const [said, setSaid] = useState("");
  const say = (words: string) => { setSaid(words); setTimeout(() => setSaid(""), 2200); };
  const { change, saving } = controls;
  const { glance } = story;
  const film = story.films.short;
  const video = story.media.video;
  const title = isSample(id) ? story.title.replace(" (sample data)", "") : story.title;
  const scale = [0.5, 1, 2, 3, 4].find((x) => x === Number(params.get("size"))) ?? 1;
  const cook = (auto = false) => `/recipes/${id}/cook?size=${scale}${auto ? "&auto=1" : ""}`;
  const byId = new Map(story.additions.map((a) => [a.id, a]));
  const opened = story.additions.find((a) => a.id === open?.id);
  const toast = <Toast controls={controls} />;
  const where = (line: IngredientLine) => !line.total.amounts.length ? "missing"
    : line.additions.some((a) => byId.get(a)!.source === "seen") ? "estimated" : "told";
  const names = (kind: string) => story.ingredients.filter((line) => where(line) === kind).map((line) => line.name);
  const found: [string, string, string[]][] = [
    ["told", "She said how much", names("told")],
    ["estimated", "She didn’t say, so we estimated it from the video", names("estimated")],
    ["missing", "She didn’t say, and the video doesn’t show enough", names("missing")],
  ];
  const poster = film?.cuts.at(-1)?.start ?? story.steps.at(-1)?.start ?? 0;

  return (
    <article className="screen recipe-page" style={{ "--tone": toneFor(story) } as React.CSSProperties}>
      <Offline />
      {story.mode !== "recipe_only" && <ViewSwitch id={id} />}
      <header className={`intro ${video ? "" : "no-video"}`}>
        {video && (
          <Link className="poster" to={cook(true)} aria-label={`Watch the short film of ${title}`}>
            <video src={`${video}#t=${poster + 0.5}`} muted playsInline preload="metadata" aria-hidden="true" tabIndex={-1} />
            <span className="big-play" aria-hidden="true"><Icon name="play" size={30} /></span>
            <span className="poster-note"><strong>Watch the short film</strong>
              {film && story.duration > 0 && <> {timecode(story.duration)} of cooking in {timecode(film.seconds)}</>}</span>
          </Link>
        )}
        <div className="intro-text">
          <h1>{title}{isSample(id) && <span className="sr-only"> (sample data)</span>}</h1>
          <ul className="glance" aria-label="At a glance">
            {glance.usual_minutes && <li>Usually {range(glance.usual_minutes)} min</li>}
            {!glance.usual_minutes && glance.minutes && <li>At least {glance.minutes} min</li>}
            {glance.serves ? <li>Serves {glance.serves}</li> : glance.usual_serves && <li>Usually serves {range(glance.usual_serves)}</li>}
            <li>{story.steps.length} steps</li>
          </ul>
          {isSample(id) && <p className="quiet">{state?.fromRecording && "Your video was not uploaded. "}
            {id === gonguraRecipeId ? "This is an example, already made from a real video. " : "This is an example, made with an illustrated video. "}
            Your own recipes look the same. <Link className="text-link" viewTransition to="/examples">All examples</Link></p>}
          {id === gonguraRecipeId && <p className="quiet">Video: <a className="text-link" href="https://www.youtube.com/watch?v=siIUIM5bpuQ" target="_blank" rel="noreferrer">Gongura Pulihora Recipe in Hindi</a> by
            Annapurna’s Food Stories, used under <a className="text-link" href="https://www.youtube.com/t/creative_commons" target="_blank" rel="noreferrer">Creative Commons Attribution</a>. Made smaller, and cut into clips.</p>}
          <dl className="found" aria-label="Where the amounts come from">
            {found.map(([kind, label, list]) => list.length > 0 && (
              <div key={kind} className={kind}><dt>{label}</dt><dd>{list.join(", ")}</dd></div>
            ))}
          </dl>
          <div className="actions">
            {story.steps.length > 0 && <Link className="button primary large" viewTransition to={cook()}>Start cooking <Icon name="arrow" /></Link>}
            {story.questions.length > 0 && !story.read_only && <button type="button" className="button secondary large" onClick={() => setAsking(true)}>
              Ask Dadi {story.questions.length} {story.questions.length === 1 ? "question" : "questions"}</button>}
          </div>
        </div>
      </header>
      {(glance.covers === "stops_early" || glance.covers === "starts_late") && (
        <p className="notice"><strong>{glance.covers === "stops_early" ? "The video stops before the dish is done."
          : "The video starts after she began."}</strong> {glance.missing}</p>
      )}
      {(story.read_only || story.reread) && <div className="notice row between"><p>{story.read_only ?? story.notes[0]}</p>
        {story.reread && <ReadAgain id={id} />}</div>}

      <section className="needs" aria-labelledby="needs-title">
        <div className="row between">
          <h2 id="needs-title">What you need</h2>
          <div className="row" role="group" aria-label="How much to make">
            {[0.5, 1, 2, 3, 4].map((x) => (
              <button key={x} type="button" className="chip" aria-pressed={scale === x}
                onClick={() => setParams(x === 1 ? {} : { size: String(x) }, { replace: true })}>{x === 0.5 ? "½" : x}×</button>
            ))}
          </div>
        </div>
        <ul className="ingredients">
          {story.ingredients.map((line) => {
            const all = line.additions.map((a) => byId.get(a)!);
            const unsure = all.find((a) => a.source === "unknown") ?? all.find((a) => a.source === "seen") ?? all[0];
            const extra = [line.preparation, line.optional && "optional"].filter(Boolean).join(", ");
            const known = line.total.amounts.length > 0;
            return (
              <li key={line.key} data-pours>
                <button type="button" onClick={(event) => setOpen({ id: unsure.id, from: event.currentTarget.getBoundingClientRect().top })}>
                  <Bowl name={[line.preparation, line.name].filter(Boolean).join(" ")} amount={all[0].amount} size={150} />
                  <span className="ingredient-text">
                    <strong>{line.name}</strong>
                    {extra && <span className="quiet">{extra}</span>}
                    <span className={`how-much ${known ? "" : "unknown"}`}>{known ? showTotal({ ...line.total, unknown: 0 }, scale)
                      : unsure.typical ? `Try ${showAmount(unsure.typical, scale)}` : "Amount missing"}</span>
                    <span className={`source ${unsure.source}`}>{known && unsure.source === "unknown"
                      ? "and a little more, which she didn’t measure"
                      : unsure.typical && unsure.source === "unknown" ? "She didn’t say. This is what recipes usually use" : sourceOf(unsure)}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        {story.tools.length > 0 && <p className="counter-note">You’ll use: {story.tools.join(", ")}.</p>}
      </section>

      {story.steps.length > 0 && <section className="method" aria-labelledby="method-title">
        <h2 id="method-title">Method</h2>
        <ol>{story.steps.map((s, n) => (
          <li key={s.id}>
            <span className="method-number tabular-nums" aria-hidden="true">{n + 1}</span>
            <div>
              {s.title && <h3>{s.title}</h3>}
              <p>{instruction(story, s, scale)}</p>
              {s.heat && <p className="method-note"><strong>Flame:</strong> {s.heat}</p>}
              {s.look_for && <p className="method-note"><strong>Ready when:</strong> {s.look_for}</p>}
              {video && <Link className="clip-button no-print" to={`${cook()}&step=${n + 1}`}><Icon name="play" size={12} /> Watch this step</Link>}
            </div>
          </li>
        ))}</ol>
        <div className="start-bar no-print"><span>Got everything?</span>
          <Link className="button primary large" viewTransition to={cook()}>Start cooking <Icon name="arrow" /></Link></div>
      </section>}

      <footer className="recipe-more no-print">
        {video && <Link viewTransition to={`/recipes/${id}/video`}><Icon name="film" /> Watch the uncut video</Link>}
        <button type="button" onClick={() => {
          navigator.clipboard.writeText(shoppingList(story, scale)).then(() => say("Copied"), () => say("Couldn’t copy"));
        }}><Icon name={said === "Copied" ? "check" : "copy"} /> <span role="status">{said || "Copy ingredients"}</span></button>
        <button type="button" onClick={() => window.print()}><Icon name="print" /> Print</button>
        {!fixtureEnabled && !isSample(id) && <DeleteRecording id={id} />}
      </footer>

      {opened && <MomentSheet key={opened.id} story={story} addition={opened} from={open!.from} notice={toast} saving={saving}
        onChange={change} onExpired={controls.refreshLinks} onClose={() => setOpen(undefined)} />}
      {asking && <AskSheet story={story} controls={controls} notice={toast} onClose={() => setAsking(false)} />}
      {!opened && !asking && toast}
    </article>
  );
}

function AskSheet({ story, controls, notice, onClose }: { story: Story; controls: StoryControls; notice: ReactNode; onClose: () => void }) {
  const player = useRef<PlayerControls>(null);
  return (
    <Sheet title="Only she knows" notice={notice} onClose={onClose}>
      <p className="quiet">Call her, or sit with her. The recipe works without these answers, and gets closer to hers with each one.</p>
      {story.media.video && <Player ref={player} story={story} onExpired={controls.refreshLinks} from={story.questions[0]?.start} mini />}
      <AskDadi story={story} saving={controls.saving} onPlay={story.media.video ? (start, end) => player.current?.playClip(start, end) : undefined}
        onAnswer={(answer) => controls.change({ action: "answer", answer })} />
    </Sheet>
  );
}

/** For recipes made before the current engine. It costs the same as a new recording, so it is never automatic. */
function ReadAgain({ id }: { id: string }) {
  const cache = useQueryClient();
  const start = useMutation({
    mutationFn: () => startRecipe(id),
    onSuccess: () => {
      cache.removeQueries({ queryKey: ["story", id] });
      return cache.invalidateQueries({ queryKey: ["recipe", id] });
    },
  });
  return (
    <>
      <button type="button" className="button secondary" disabled={start.isPending} onClick={() => start.mutate()}>
        {start.isPending ? "Starting…" : "Read it again"}</button>
      {start.error && <p role="alert">{start.error.message}</p>}
    </>
  );
}

function Cooking({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const [asking, setAsking] = useState<number>(); // where her video was when they asked
  const [text, setText] = useState("");
  const [clip, setClip] = useState<{ start: number; end: number; nth: number }>();
  const close = () => { setAsking(undefined); setText(""); setClip(undefined); };
  return (
    <>
      <Cook id={id} story={story} onExpired={controls.refreshLinks} onAsk={(at) => { document.querySelector<HTMLVideoElement>("video.front")?.pause(); setAsking(at); }} />
      {asking !== undefined && (
        <Sheet title="Ask while you cook" notice={<Toast controls={controls} />} onClose={close}>
          <OneBox id={id} story={story} text={text} onText={setText} now={() => asking} saving={controls.saving} onChange={controls.change}
            onPlay={story.media.video ? (start, end) => setClip({ start, end, nth: Date.now() }) : undefined} />
          {clip && <video key={clip.nth} className="ask-clip" src={`${story.media.video}#t=${clip.start}`} autoPlay controls playsInline
            aria-label="Her video at this moment" onLoadedMetadata={(event) => { event.currentTarget.currentTime = clip.start; }}
            onTimeUpdate={(event) => { if (event.currentTarget.currentTime >= clip.end) { event.currentTarget.pause(); setClip({ ...clip, end: Infinity }); } }} />}
        </Sheet>
      )}
    </>
  );
}

const stages: [ProcessingStage, string][] = [
  ["PREPARE", "Preparing the video"], ["TRANSCRIBE", "Listening and watching"],
  ["UNDERSTAND", "Matching her words to what went in"], ["MEASURE", "Working out the amounts"],
  ["COMPOSE", "Writing and checking the steps"],
];

function NotReady({ id, state, syncError }: { id: string; state: RecipeState; syncError: boolean }) {
  const { state: place } = useLocation();
  const navigate = useNavigate();
  const cache = useQueryClient();
  const [now, setNow] = useState(Date.now);
  const start = useMutation({
    mutationFn: () => startRecipe(id),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["recipe", id] });
      navigate(".", { replace: true, state: null });
    },
  });
  const { status, stage, reason } = state;
  useEffect(() => {
    if (status !== "PROCESSING") return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [status]);
  const current = Math.max(0, stages.findIndex(([name]) => name === stage));
  const began = state.startedAt ? Date.parse(state.startedAt) : undefined;
  const canRetry = !fixtureEnabled && (status !== "PROCESSING" || Boolean(place?.actionError));
  return (
    <section className="screen narrow state preparing">
      {status === "PROCESSING" ? (
        <div role="status">
          <PanPicture at={(current + 1) / (stages.length + 1)} />
          <h1>Preparing the recipe</h1>
          <p>You can leave this page. The recipe will be here when you come back.</p>
          <ol className="stages">
            {stages.map(([name, label], n) => (
              <li key={name} className={n < current ? "past" : n === current ? "current" : ""}>
                <span className="dot" aria-hidden="true">{n < current && <Icon name="check" size={13} />}</span>
                {label}<span className="sr-only">{n < current ? ", done" : n === current ? ", in progress" : ", waiting"}</span>
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <div role={status === "FAILED" ? "alert" : "status"}>
          <h1>{status === "FAILED" ? "The recipe couldn’t be prepared" : "Recording draft"}</h1>
          <p>{status === "FAILED" ? reason ?? "Something went wrong on our side. Your video is safe, so you can try again without uploading it."
            : "Start processing after the video has uploaded."}</p>
        </div>
      )}
      {status === "PROCESSING" && began && <p className="quiet tabular-nums">{timecode((now - began) / 1000)} so far</p>}
      {syncError && <p role="alert">Couldn’t check progress. We’ll try again shortly.</p>}
      {(start.error || place?.actionError) && <p role="alert">{start.error?.message ?? place.actionError}</p>}
      <div className="actions">
        {canRetry && <button type="button" className="button primary" disabled={start.isPending}
          onClick={() => start.mutate()}>{start.isPending ? "Starting…" : status === "FAILED" ? "Try again" : "Start processing"}</button>}
        {status === "FAILED" && <Link className="button secondary" to="/new">Choose another recording</Link>}
        {!fixtureEnabled && <Link className="button secondary" to="/recipes">My recipes</Link>}
      </div>
      {!fixtureEnabled && status !== "PROCESSING" && <DeleteRecording id={id} />}
    </section>
  );
}

function DeleteRecording({ id }: { id: string }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const deletion = useMutation({
    mutationFn: () => deleteRecipe(id),
    onSuccess: () => {
      navigate("/recipes", { replace: true });
      cache.removeQueries({ queryKey: ["recipe", id] });
      cache.removeQueries({ queryKey: ["story", id] });
      void cache.invalidateQueries({ queryKey: ["recipes"] });
    },
  });
  return (
    <section className="recording-delete no-print" aria-label="Delete recording">
      {confirm ? (
        <>
          <p>Delete this recipe and its source video? This can’t be undone.</p>
          <div className="actions">
            <button className="button primary" type="button" disabled={deletion.isPending}
              onClick={() => deletion.mutate()}>{deletion.isPending ? "Deleting…" : "Delete recipe and video"}</button>
            <button className="button secondary" type="button" disabled={deletion.isPending}
              onClick={() => { setConfirm(false); deletion.reset(); }}>Cancel</button>
          </div>
          {deletion.error && <p role="alert">{deletion.error.message}</p>}
        </>
      ) : <button className="button secondary" type="button" onClick={() => setConfirm(true)}><Icon name="trash" /> Delete recording</button>}
    </section>
  );
}
