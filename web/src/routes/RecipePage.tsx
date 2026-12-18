import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Component, useDeferredValue, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { AskDadi } from "../components/AskDadi";
import { AddSheet, MomentSheet } from "../components/MomentSheet";
import { Player } from "../components/Player";
import type { PlayerControls } from "../components/Player";
import { TrustBadge } from "../components/TrustBadge";
import { deleteRecipe, fixtureEnabled, getRecipe, sampleRecipeId, startRecipe } from "../lib/api";
import type { ProcessingStage, RecipeState } from "../lib/api";
import { matches, shoppingList, showAmount, showTotal, timecode } from "../lib/story";
import type { Addition, Story } from "../lib/story";
import { useStory } from "../lib/useStory";
import type { StoryControls } from "../lib/useStory";
import { Cook } from "./Cook";

export function RecipePage({ cook = false }: { cook?: boolean }) {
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
  if (cook) return <Cook key={id} id={id} story={story} onExpired={controls.refreshLinks} />;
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

/** If one part breaks, the rest of the recipe stays. */
export class Part extends Component<{ name: string; children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="notice" role="alert">
        <p>The {this.props.name} couldn’t be shown. The rest of the recipe still works.</p>
        <button type="button" className="button secondary" onClick={() => this.setState({ broken: false })}>Try again</button>
      </div>
    );
  }
}

function Recipe({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const { state } = useLocation();
  const player = useRef<PlayerControls>(null);
  const [open, setOpen] = useState<{ id: string; from: number }>();
  const [adding, setAdding] = useState<number>();
  const [filter, setFilter] = useState("");
  const query = useDeferredValue(filter.trim());
  const { change, changed, saving } = controls;
  const film = story.films.short;
  const video = story.media.video;
  const play = video ? (start: number, end: number) => player.current?.playClip(start, end) : undefined;
  const playFilm = video && film?.cuts.length ? () => player.current?.playFilm(film.cuts) : undefined;
  const show = (addition: Addition, from: HTMLElement) => {
    document.querySelector("video")?.pause();
    setOpen({ id: addition.id, from: from.getBoundingClientRect().top });
  };
  const opened = story.additions.find((a) => a.id === open?.id);
  const found = matches(story, query);
  const toast = <Toast controls={controls} />;
  const byId = new Map(story.additions.map((a) => [a.id, a]));

  return (
    <article className="screen">
      <header className="recipe-header">
        <div>
          <h1>{story.title}</h1>
          <p className="lede">
            {story.ingredients.length} ingredients, {story.steps.length} steps
            {story.trust.open > 0 && `, ${story.trust.open} ${story.trust.open === 1 ? "thing" : "things"} to ask Dadi`}
          </p>
        </div>
        <div className="actions">
          {story.steps.length > 0 && <Link className="button primary" to={`/recipes/${id}/cook`}>Cook along</Link>}
          {playFilm && <button type="button" className="button secondary" onClick={playFilm}>
            ▶ Short film · {timecode(film!.seconds)}{film!.left_out > 0 && ` · ${film!.left_out} moments left out`}</button>}
        </div>
      </header>
      {state?.fromRecording && <p className="notice">Your video was not uploaded. This recipe uses sample data.</p>}
      {story.read_only && !fixtureEnabled && <p className="notice">{story.read_only}</p>}
      <Offline />
      {story.notes.map((note) => <p className="notice" key={note}>{note}</p>)}
      <div className="recipe">
        <Part name="video">
          <Player ref={player} story={story} onExpired={controls.refreshLinks} onOpen={show} />
        </Part>
        <div className="block" style={{ gap: "2rem" }}>
          <Part name="questions">
            <AskDadi story={story} saving={saving} onPlay={play} onFilm={playFilm}
              onAnswer={(answer) => change({ action: "answer", answer })} />
          </Part>
          <section className="block" aria-labelledby="ingredients-title">
            <h2 id="ingredients-title">Ingredients</h2>
            <label className="field no-print">
              <span>Find an ingredient or something she said</span>
              <input type="search" value={filter} placeholder="milk, doodh, garam…" onChange={(event) => setFilter(event.target.value)} />
            </label>
            {query && found.lines.length > 0 && (
              <div className="row">
                {found.lines.map((l) => (
                  <button key={l.start} type="button" className="chip" disabled={!video}
                    onClick={() => play?.(l.start, l.end)}>▶ {timecode(l.start)} “{l.text}”</button>
                ))}
              </div>
            )}
            {query && !found.additions.size && !found.lines.length && <p role="status">Nothing matches “{query}”.</p>}
            <ul className="lines">
              {story.ingredients.map((line) => (
                <li key={line.key} className={`line ${query && !line.additions.some((a) => found.additions.has(a)) ? "dim" : ""}`}>
                  <h3>{line.name}{line.optional && <span className="quiet"> optional</span>}</h3>
                  <span className="total">{showTotal(line.total)}</span>
                  <div className="row">
                    {line.additions.map((a) => byId.get(a)!).map((a) => (
                      <button key={a.id} type="button" onClick={(event) => show(a, event.currentTarget)}
                        className={`chip ${a.status} ${changed.has(a.id) ? "changed" : ""}`}>
                        {a.moments.length > 0 && `${timecode(a.start)} · `}{a.amount ? showAmount(a.amount) : "not known"}
                        &nbsp;<TrustBadge source={a.source} />
                      </button>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
            <ListTools story={story} />
            {!story.read_only && <button type="button" className="button secondary no-print"
              onClick={() => setAdding(player.current?.now() ?? 0)}>Add something we missed</button>}
            {story.left_out.length > 0 && (
              <details>
                <summary>Left out ({story.left_out.length})</summary>
                <ul className="block">
                  {story.left_out.map((x) => (
                    <li key={x.id} className="row between">
                      <span><strong>{x.name}</strong> <span className="quiet">{x.why}</span></span>
                      {!story.read_only && <button type="button" className="chip" disabled={saving}
                        onClick={() => void change({ action: "correct", correction: { op: "confirm", item_id: x.id } })}>Put it in</button>}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </section>
          <section aria-labelledby="steps-title">
            <h2 id="steps-title">Steps</h2>
            <ol className="steps">
              {story.steps.map((step) => (
                <li key={step.id}>
                  <h3>{step.pieces.map((p, n) => {
                    const a = p.addition ? byId.get(p.addition) : undefined;
                    // Not a <button>: those can't wrap like words, which leaves commas alone on a line.
                    return a ? <span key={n} role="button" tabIndex={0}
                      className={`amount-link ${a.status} ${changed.has(a.id) ? "changed" : ""}`}
                      onClick={(event) => show(a, event.currentTarget)}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter" && event.key !== " ") return;
                        event.preventDefault();
                        show(a, event.currentTarget);
                      }}>{p.text}</span> : p.text;
                  })}</h3>
                  {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
                  {play ? <button className="clip-button" type="button" onClick={() => play(step.start, step.end)}>
                    ▶ Watch this step · {timecode(step.start)}–{timecode(step.end)}</button>
                    : <span className="timecode tabular-nums">{timecode(step.start)}–{timecode(step.end)}</span>}
                </li>
              ))}
            </ol>
            {!story.steps.length && <p>No cooking steps yet.</p>}
          </section>
          <History story={story} controls={controls} />
          {!fixtureEnabled && <DeleteRecording id={id} />}
        </div>
      </div>
      {opened && <MomentSheet key={opened.id} story={story} addition={opened} from={open!.from} notice={toast} saving={saving}
        onChange={change} onExpired={controls.refreshLinks} onClose={() => setOpen(undefined)} />}
      {adding !== undefined && <AddSheet story={story} at={adding} notice={toast} saving={saving} onChange={change}
        onClose={() => setAdding(undefined)} />}
      {!opened && adding === undefined && toast}
    </article>
  );
}

function Offline() {
  const online = useSyncExternalStore((changed) => {
    addEventListener("online", changed);
    addEventListener("offline", changed);
    return () => { removeEventListener("online", changed); removeEventListener("offline", changed); };
  }, () => navigator.onLine);
  return <div role="status">{!online && <p className="notice">You’re offline. You can keep reading, but changes need a connection.</p>}</div>;
}

function ListTools({ story }: { story: Story }) {
  const [scale, setScale] = useState(1);
  const [said, setSaid] = useState("");
  const text = shoppingList(story, scale);
  return (
    <details className="no-print">
      <summary>Shopping list</summary>
      <div className="block">
        <div className="row" role="group" aria-label="How much to make">
          {[0.5, 1, 2, 3, 4].map((x) => (
            <button key={x} type="button" className="chip" aria-pressed={scale === x} onClick={() => setScale(x)}>{x === 0.5 ? "½" : x}×</button>
          ))}
        </div>
        <pre style={{ whiteSpace: "pre-wrap", font: "inherit" }}>{text}</pre>
        <div className="row">
          <button type="button" className="button secondary" onClick={() => {
            navigator.clipboard.writeText(text).then(() => setSaid("Copied."), () => setSaid("Couldn’t copy. Select the list instead."));
          }}>Copy list</button>
          <button type="button" className="button secondary" onClick={() => window.print()}>Print recipe</button>
          <span role="status">{said}</span>
        </div>
      </div>
    </details>
  );
}

function History({ story, controls }: { story: Story; controls: StoryControls }) {
  const { applied, can_undo, can_redo, entries } = story.history;
  if (!entries.length) return null;
  return (
    <details className="no-print">
      <summary>Your changes ({applied})</summary>
      <div className="block">
        <div className="row">
          <button type="button" className="button secondary" disabled={!can_undo || controls.saving}
            onClick={() => void controls.change({ action: "undo" })}>Undo</button>
          <button type="button" className="button secondary" disabled={!can_redo || controls.saving}
            onClick={() => void controls.change({ action: "redo" })}>Redo</button>
          <button type="button" className="button secondary" disabled={!can_undo || controls.saving}
            onClick={() => void controls.change({ action: "restore", revision: 0 })}>Back to the original</button>
        </div>
        <ol>
          {entries.map((e) => <li key={e.n} className={e.n > applied ? "quiet" : undefined}>{e.n}. {e.text}{e.n > applied && " (undone)"}</li>)}
        </ol>
      </div>
    </details>
  );
}

function Toast({ controls }: { controls: StoryControls }) {
  const { notice, change, dismiss, saving } = controls;
  const keep = Boolean(notice?.retry);
  const hide = useRef(dismiss);
  hide.current = dismiss;
  useEffect(() => {
    if (!notice || keep) return;
    const timer = setTimeout(() => hide.current(), 8000);
    return () => clearTimeout(timer);
  }, [notice, keep]);
  return (
    <div className="toast" role="status">
      {notice && (
        <>
          <span>{notice.text}</span>
          {notice.undo && <button type="button" className="button" disabled={saving} onClick={() => void change({ action: "undo" })}>Undo</button>}
          {notice.retry && <button type="button" className="button" disabled={saving} onClick={() => void change(notice.retry!)}>Try again</button>}
          <button type="button" className="button" aria-label="Dismiss" onClick={dismiss}>✕</button>
        </>
      )}
    </div>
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
    <section className="screen narrow state">
      {status === "PROCESSING" ? (
        <div role="status">
          <h1>Preparing the recipe</h1>
          <p>You can leave this page. The recipe will be here when you come back.</p>
          <ol className="stages">
            {stages.map(([name, label], n) => (
              <li key={name} className={n < current ? "past" : n === current ? "current" : ""}>
                <span aria-hidden="true">{n < current ? "✓" : n === current ? "●" : "○"}</span>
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
      ) : <button className="button secondary" type="button" onClick={() => setConfirm(true)}>Delete recording</button>}
    </section>
  );
}
