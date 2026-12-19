import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Component, useDeferredValue, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { PointerEvent, ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { AskDadi } from "../components/AskDadi";
import { Bowl } from "../components/Bowl";
import { Icon } from "../components/Icon";
import { AddSheet, MomentSheet } from "../components/MomentSheet";
import { OneBox } from "../components/OneBox";
import { Player } from "../components/Player";
import type { PlayerControls, Scene } from "../components/Player";
import { PanPicture } from "../components/Pan";
import { StepNotes } from "../components/StepNotes";
import { TrustBadge } from "../components/TrustBadge";
import { deleteRecipe, fixtureEnabled, getRecipe, isSample, sampleRecipeId, startRecipe } from "../lib/api";
import type { ProcessingStage, RecipeState } from "../lib/api";
import { amountOf, matches, shoppingList, showTotal, timecode } from "../lib/story";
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

const parts = [["ready", "Get ready"], ["steps", "Cook"], ["tips", "Her way"], ["help", "If something goes wrong"]] as const;

/** Which part of the recipe is at the top of the screen. */
function useCurrentPart() {
  const [part, setPart] = useState<string>("ready");
  useEffect(() => {
    const look = () => setPart(parts.findLast(([key]) => {
      const top = document.getElementById(`${key}-title`)?.getBoundingClientRect().top;
      return top !== undefined && top < innerHeight * 0.45;
    })?.[0] ?? "ready");
    look();
    addEventListener("scroll", look, { passive: true });
    return () => removeEventListener("scroll", look);
  }, []);
  return part;
}

function Recipe({ id, story, controls }: { id: string; story: Story; controls: StoryControls }) {
  const { state } = useLocation();
  const player = useRef<PlayerControls>(null);
  const [open, setOpen] = useState<{ id: string; from: number }>();
  const [adding, setAdding] = useState<{ at: number; name: string }>();
  const [asking, setAsking] = useState(false);
  const [text, setText] = useState("");
  const [scene, setScene] = useState<Scene>({ adding: "" });
  const [lit, setLit] = useState<string[]>();
  const [carried, setCarried] = useState<{ name: string; x: number; y: number; over: boolean }>();
  const dragged = useRef(false);
  const query = useDeferredValue(text.trim());
  const current = useCurrentPart();
  const { change, changed, saving } = controls;
  const { glance, help } = story;
  const film = story.films.short;
  const video = story.media.video;
  const play = video ? (start: number, end: number) => player.current?.playClip(start, end) : undefined;
  const playFilm = video && film?.cuts.length ? () => player.current?.playFilm(film.cuts) : undefined;
  const now = () => player.current?.now() ?? 0;
  const show = (addition: Addition, from: HTMLElement) => {
    document.querySelector("video")?.pause();
    setOpen({ id: addition.id, from: from.getBoundingClientRect().top });
  };
  const opened = story.additions.find((a) => a.id === open?.id);
  const found = matches(story, query).additions;
  const toast = <Toast controls={controls} />;
  const byId = new Map(story.additions.map((a) => [a.id, a]));
  const mark = (a: Addition) => `${a.status} ${changed.has(a.id) ? "changed" : ""}`;
  const going = scene.adding.split(" ");
  const point = (additions: string[]) => ({
    onPointerEnter: () => setLit(additions), onPointerLeave: () => setLit(undefined),
    onFocus: () => setLit(additions), onBlur: () => setLit(undefined),
  });
  const shown = parts.filter(([key]) => key === "tips" ? story.tips.length > 0
    : key !== "help" || help && (help.problems.length > 0 || help.swaps.length > 0 || help.keep));
  const counter = story.waiting[0] && story.media.frames[String(story.waiting[0].frame)];

  /** From the counter to the moment it went in. A tap opens the form instead. */
  const carry = (name: string) => ({
    onPointerDown: (event: PointerEvent<HTMLButtonElement>) => {
      dragged.current = false;
      if (event.button || event.pointerType !== "mouse" || !video) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      setCarried({ name, x: event.clientX, y: event.clientY, over: false });
    },
    onPointerMove: (event: PointerEvent) => {
      if (carried?.name !== name) return;
      if (!dragged.current && Math.hypot(event.clientX - carried.x, event.clientY - carried.y) < 6) return;
      dragged.current = true;
      setCarried({ name, x: event.clientX, y: event.clientY, over: player.current?.aim(event.clientX, event.clientY) !== undefined });
    },
    onPointerUp: (event: PointerEvent) => {
      const at = dragged.current ? player.current?.aim(event.clientX, event.clientY) : undefined;
      player.current?.drop();
      setCarried(undefined);
      if (at === undefined) return;
      const start = Math.min(at, story.duration - 1);
      void change({ action: "correct", correction: { op: "add", name, start, end: Math.min(start + 2, story.duration) } });
    },
    onPointerCancel: () => { player.current?.drop(); setCarried(undefined); },
    onClick: () => { if (!dragged.current) setAdding({ at: now(), name }); },
  });

  return (
    <article className="screen recipe-page">
      <header className="recipe-header">
        <div>
          <h1>{isSample(id) ? story.title.replace(" (sample data)", "") : story.title}
            {isSample(id) && <span className="sr-only"> (sample data)</span>}</h1>
          <ul className="glance" aria-label="At a glance">
            {glance.usual_minutes && <li><strong>{range(glance.usual_minutes)}</strong> min usually</li>}
            {!glance.usual_minutes && glance.minutes && <li>At least <strong>{glance.minutes}</strong> min</li>}
            {glance.serves ? <li>Serves <strong>{glance.serves}</strong></li>
              : glance.usual_serves && <li>Usually serves <strong>{range(glance.usual_serves)}</strong></li>}
            <li><strong>{story.ingredients.length}</strong> ingredients</li>
            <li><strong>{story.steps.length}</strong> steps</li>
          </ul>
        </div>
        <div className="actions">
          {playFilm && <button type="button" className="button secondary" onClick={playFilm}>
            <Icon name="film" /> Short film · {timecode(film!.seconds)}{film!.left_out > 0 && ` · ${film!.left_out} moments left out`}</button>}
          {story.steps.length > 0 && <Link className="button primary" viewTransition to={`/recipes/${id}/cook`}>Cook along <Icon name="arrow" /></Link>}
        </div>
      </header>
      {isSample(id) && <p className="sample-note">{state?.fromRecording && "Your video was not uploaded. "}
        This is a sample with an illustrated video. Change anything you like: it stays in this tab.</p>}
      {(glance.covers === "stops_early" || glance.covers === "starts_late") && (
        <p className="notice warn"><strong>{glance.covers === "stops_early" ? "This isn’t the whole dish."
          : "The start is missing."}</strong> {glance.missing}</p>
      )}
      {story.read_only && <p className="notice">{story.read_only}</p>}
      <Offline />
      {story.notes.map((note) => <p className="notice" key={note}>{note}</p>)}
      <div className="recipe">
        <Part name="video">
          <Player ref={player} story={story} onExpired={controls.refreshLinks} onOpen={show} onScene={setScene} lit={lit}
            onRetime={story.read_only || saving ? undefined : (addition, start) => void change({ action: "correct", correction: {
              op: "retime", item_id: addition.id, start, end: Math.min(start + addition.end - addition.start, story.duration) } })} />
        </Part>
        <div className="recipe-text">
          <Part name="search"><OneBox id={id} story={story} text={text} onText={setText} now={now} saving={saving}
            onPlay={play} onChange={change} /></Part>
          <Part name="questions">
            {story.questions.length > 0 && !asking ? (
              <button type="button" className="ask-banner" onClick={() => setAsking(true)}>
                <span><strong>{story.questions.length} {story.questions.length === 1 ? "thing" : "things"} only she can tell you</strong>
                  <br /><span className="quiet">The recipe works without them.</span></span><span className="go">Settle <Icon name="arrow" size={16} /></span></button>
            ) : asking && <AskDadi story={story} saving={saving} onPlay={play} onFilm={playFilm}
              onAnswer={(answer) => change({ action: "answer", answer })} />}
          </Part>

          <nav className="parts no-print" aria-label="Parts of the recipe">
            {shown.map(([key, name]) => <a key={key} href={`#${key}-title`} aria-current={current === key ? "true" : undefined}>{name}</a>)}
          </nav>

          <section className="block" aria-labelledby="ready-title">
            <h2 id="ready-title">Get ready</h2>
            <ul className="lines">
              {story.ingredients.map((line) => {
                const all = line.additions.map((a) => byId.get(a)!);
                const one = all.length === 1 ? all[0] : undefined;
                const extra = [line.preparation, line.optional && "optional"].filter(Boolean).join(", ");
                const active = line.additions.some((a) => going.includes(a));
                return (
                  <li key={line.key} data-pours {...point(line.additions)}
                    className={`line ${active ? "active" : ""} ${query && found.size > 0 && !line.additions.some((a) => found.has(a)) ? "dim" : ""}`}>
                    <Bowl name={line.name} size={64} pour={active} />
                    <div>
                      <h3>{line.name}{extra && <span className="quiet">, {extra}</span>}</h3>
                      {one ? <TrustBadge source={one.source} /> : <div className="row">
                        {all.map((a) => (
                          <button key={a.id} type="button" className={`chip ${mark(a)}`} onClick={(event) => show(a, event.currentTarget)}>
                            {a.moments.length > 0 && `${timecode(a.start)} · `}{a.amount ? amountOf(a) : "not known yet"}</button>
                        ))}
                      </div>}
                    </div>
                    {one ? <button type="button" className={`total amount-link ${mark(one)}`}
                      aria-label={`${line.name}: ${one.amount ? amountOf(one) : "not known yet"}. Check or change`}
                      onClick={(event) => show(one, event.currentTarget)}>{one.amount ? amountOf(one) : "Not known yet"}</button>
                      : <span className="total">{showTotal(line.total)}</span>}
                  </li>
                );
              })}
            </ul>
            {story.waiting.length > 0 && (
              <div className="waiting">
                {counter && <img src={counter} alt="Ingredients laid out before cooking" loading="lazy" />}
                <div className="block">
                  <p><strong>On the counter, but we never saw it go in</strong>
                    {!story.read_only && video && <span className="quiet drag-hint"><br />Drag it onto the timeline, to the moment it went in.</span>}</p>
                  <div className="row">{story.waiting.map((w) => story.read_only ? <span key={w.name} className="chip">{w.name}</span>
                    : <button key={w.name} type="button" data-pours className={`chip carry ${carried?.name === w.name && dragged.current ? "carried" : ""}`}
                      aria-label={`Add ${w.name} to the recipe`} {...carry(w.name)}><Bowl name={w.name} size={34} />{w.name}<Icon name="grip" size={15} /></button>)}</div>
                </div>
              </div>
            )}
            {story.tools.length > 0 && <p className="tools"><strong>Tools</strong> {story.tools.join(", ")}</p>}
            <ListTools story={story} />
          </section>

          <section className="block" aria-labelledby="steps-title">
            <h2 id="steps-title">Cook</h2>
            <ol className="steps">
              {story.steps.map((step) => (
                <li key={step.id} className={scene.step === step.id ? "current" : undefined} aria-current={scene.step === step.id ? "step" : undefined}
                  {...point(step.additions)}>
                  <h3>{step.pieces.map((p, n) => {
                    const a = p.addition ? byId.get(p.addition) : undefined;
                    // Not a <button>: those can't wrap like words, which leaves commas alone on a line.
                    return a ? <span key={n} role="button" tabIndex={0} className={`amount-link ${mark(a)}`}
                      onClick={(event) => show(a, event.currentTarget)}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter" && event.key !== " ") return;
                        event.preventDefault();
                        show(a, event.currentTarget);
                      }}>{p.text}</span> : p.text;
                  })}</h3>
                  <StepNotes story={story} step={step} />
                  {play ? <button className="clip-button" type="button" onClick={() => play(step.start, step.end)}>
                    <Icon name="play" size={13} /> Watch this step · {timecode(step.start)}–{timecode(step.end)}</button>
                    : <span className="timecode tabular-nums">{timecode(step.start)}–{timecode(step.end)}</span>}
                </li>
              ))}
            </ol>
            {!story.steps.length && <p>No cooking steps yet.</p>}
          </section>

          {story.tips.length > 0 && (
            <section className="block" aria-labelledby="tips-title">
              <h2 id="tips-title">Her way</h2>
              <ul className="block">
                {story.tips.map((tip) => (
                  <li key={tip.start} className="tip">
                    <blockquote>“{tip.quote}”</blockquote>
                    <p>{tip.text}</p>
                    {play && <button type="button" className="clip-button" onClick={() => play(tip.start, tip.end)}>
                      <Icon name="play" size={13} /> Hear her say it · {timecode(tip.start)}</button>}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {help && shown.some(([key]) => key === "help") && (
            <section className="block" aria-labelledby="help-title">
              <h2 id="help-title">If something goes wrong</h2>
              <p className="origin kitchen">Kitchen help, not from her</p>
              <dl className="help">
                {help.problems.map((p) => <div key={p.problem}><dt>{p.problem}</dt><dd>{p.rescue}</dd></div>)}
                {help.swaps.map((s) => <div key={s.ingredient + s.instead}><dt>No {s.ingredient}?</dt>
                  <dd>Use {s.instead}. {s.changes}</dd></div>)}
                {help.keep && <div><dt>Keeping it</dt><dd>{help.keep}</dd></div>}
              </dl>
            </section>
          )}

          <section className="changes no-print" aria-label="Changes">
            {!story.read_only && <button type="button" className="button secondary"
              onClick={() => setAdding({ at: now(), name: "" })}><Icon name="plus" /> Add something we missed</button>}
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
            <History story={story} controls={controls} />
            {!fixtureEnabled && !isSample(id) && <DeleteRecording id={id} />}
          </section>
        </div>
      </div>
      {carried && dragged.current && (
        <div className={`ghost ${carried.over ? "over" : ""}`} style={{ transform: `translate(${carried.x}px, ${carried.y}px)` }} aria-hidden="true">
          <Bowl name={carried.name} size={84} pour={carried.over} /><span>{carried.name}</span></div>
      )}
      {opened && <MomentSheet key={opened.id} story={story} addition={opened} from={open!.from} notice={toast} saving={saving}
        onChange={change} onExpired={controls.refreshLinks} onClose={() => setOpen(undefined)} />}
      {adding && <AddSheet story={story} at={adding.at} suggested={adding.name} notice={toast} saving={saving} onChange={change}
        onClose={() => setAdding(undefined)} />}
      {!opened && !adding && toast}
    </article>
  );
}

const range = ([low, high]: number[]) => low === high ? `${low}` : `${low}–${high}`;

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
          <button type="button" className="button" aria-label="Dismiss" onClick={dismiss}><Icon name="close" size={16} /></button>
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
      ) : <button className="button secondary" type="button" onClick={() => setConfirm(true)}>Delete recording</button>}
    </section>
  );
}
