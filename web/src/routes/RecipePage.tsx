import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { AskDadiCard } from "../components/AskDadiCard";
import { CookTimer, PhotoCoach } from "../components/CookTools";
import { EvidencePlayer } from "../components/EvidencePlayer";
import type { EvidenceClip, EvidenceControls } from "../components/EvidencePlayer";
import { IngredientList } from "../components/IngredientList";
import { StepList } from "../components/StepList";
import { answerRecipe, deleteRecipe, fixtureEnabled, getRecipe, RecipeApiError, sampleRecipeId, startRecipe } from "../lib/api";
import type { AnswerInput, ProcessingStage, ReadyRecipe } from "../lib/api";

function CookSteps({ data, recipePath, id }: { data: ReadyRecipe; recipePath: string; id: string }) {
  const [index, setIndex] = useState(0);
  const navigate = useNavigate();
  const { recipe } = data;
  const step = recipe.steps[index];
  const last = index === recipe.steps.length - 1;
  const reference = step && data.frameUrls?.[step.id];

  return (
    <section className="screen narrow">
      <Link className="text-link" to={recipePath}>Back to recipe</Link>
      <h1>Cook along</h1>
      <p className="lede">{recipe.title}</p>
      {step ? (
        <>
          <article className="cook-step" aria-live="polite">
            <p className="step-counter tabular-nums">Step {index + 1} of {recipe.steps.length}</p>
            <h2>{step.instruction}</h2>
            {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
          </article>
          <div className="actions">
            <button
              className="button secondary" type="button" disabled={index === 0}
              onClick={() => setIndex(index - 1)}
            >Previous</button>
            <button
              className="button primary" type="button"
              onClick={() => last ? navigate(recipePath) : setIndex(index + 1)}
            >{last ? "Finish cooking" : "Next step"}</button>
          </div>
          <CookTimer key={step.id} />
          {!fixtureEnabled && reference && step.look_for &&
            <PhotoCoach key={step.id} recipeId={id} stepId={step.id} referenceUrl={reference} />}
        </>
      ) : <p className="notice">This recipe doesn’t have any cooking steps yet.</p>}
    </section>
  );
}

export function RecipePage({ cook = false }: { cook?: boolean }) {
  const { id = "" } = useParams();
  const recipePath = `/recipes/${id}`;
  const queryKey = ["recipe", id];
  const query = useQuery({
    queryKey, queryFn: () => getRecipe(id),
    refetchInterval: (query) => !fixtureEnabled && query.state.data?.status === "PROCESSING" ? 3000 : false,
  });
  const cache = useQueryClient();
  const ready = query.data?.status === "READY" ? query.data : undefined;

  if (query.isPending || (!query.data && query.isFetching && query.isError)) {
    return <section className="screen narrow state" role="status"><h1>Loading recipe…</h1></section>;
  }
  if (query.isError && !query.data) {
    return (
      <section className="screen narrow state" role="alert">
        <h1>{query.error.message}</h1>
        <p>Try loading the recipe again, or return to the start.</p>
        <div className="actions">
          <button type="button" className="button primary" onClick={() => void query.refetch()}>Try again</button>
          <Link to="/" className="button secondary">Go home</Link>
        </div>
      </section>
    );
  }
  if (!query.data) {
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
  if (query.data.status !== "READY" && !fixtureEnabled) {
    return <LiveRecipeState key={id} id={id} status={query.data.status} stage={query.data.stage} syncError={query.isError} />;
  }
  if (query.data.status === "PROCESSING" || query.data.status === "CREATED") {
    return (
      <section className="screen narrow state" role="status">
        <h1>Preparing the recipe</h1>
        <p>When the recording is ready, the ingredients and steps will appear here.</p>
      </section>
    );
  }
  if (query.data.status === "FAILED") {
    return (
      <section className="screen narrow state" role="alert">
        <h1>The recipe couldn’t be prepared</h1>
        <p>Try a short recording with clear speech and the cook’s hands in view.</p>
        <Link className="button primary" to="/new">Choose another recording</Link>
      </section>
    );
  }

  if (!ready) return null;
  if (cook) return <CookSteps key={id} id={id} data={ready} recipePath={recipePath} />;

  async function save(input: AnswerInput) {
    try {
      const updated = await answerRecipe(id, input, ready);
      cache.setQueryData(queryKey, updated);
    } catch (error) {
      if (error instanceof RecipeApiError && error.status === 409) {
        await query.refetch({ throwOnError: true });
      }
      throw error;
    }
  }

  return <RecipeDetails key={id} data={ready} recipePath={recipePath} onSave={save}
    deletion={fixtureEnabled ? undefined : <DeleteRecording id={id} />} />;
}

const stageNames: Record<ProcessingStage, string> = {
  PREPARE: "Preparing the video",
  TRANSCRIBE: "Transcribing the commentary",
  UNDERSTAND: "Turning the commentary and frames into a recipe",
};

function LiveRecipeState({ id, status, syncError, stage }: {
  id: string;
  status: "CREATED" | "PROCESSING" | "FAILED";
  syncError: boolean;
  stage?: ProcessingStage;
}) {
  const { state } = useLocation();
  const navigate = useNavigate();
  const cache = useQueryClient();
  const start = useMutation({
    mutationFn: () => startRecipe(id),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["recipe", id] });
      navigate(".", { replace: true, state: null });
    },
  });
  const canRetry = status !== "PROCESSING" || Boolean(state?.actionError);
  return (
    <section className="screen narrow state">
      <div role={status === "FAILED" ? "alert" : "status"}>
        <h1>{status === "PROCESSING" ? "Preparing the recipe" : status === "FAILED"
          ? "The recipe couldn’t be prepared" : "Recording draft"}</h1>
        <p>{status === "PROCESSING" ? "We’ll check for your recipe every few seconds." : status === "FAILED"
          ? "You can retry processing or choose a shorter recording with clear speech." : "Start processing after the video has uploaded."}</p>
        {status === "PROCESSING" && stage && <p>{stageNames[stage]}</p>}
      </div>
      {syncError && <p role="alert">Couldn’t check progress. We’ll try again shortly.</p>}
      {(start.error || state?.actionError) && <p role="alert">{start.error?.message ?? state.actionError}</p>}
      <div className="actions">
        {canRetry && <button type="button" className="button primary" disabled={start.isPending}
          onClick={() => start.mutate()}>{start.isPending ? "Starting…" : "Start processing"}</button>}
        <Link className="button secondary" to="/recipes">My recipes</Link>
      </div>
      {status !== "PROCESSING" && <DeleteRecording id={id} />}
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
      cache.removeQueries({ queryKey: ["recipe", id] });
      void cache.invalidateQueries({ queryKey: ["recipes"] });
      navigate("/recipes", { replace: true });
    },
  });
  return (
    <section className="recording-delete" aria-label="Delete recording">
      {confirm ? (
        <>
          <p>Delete this recipe and its source video?</p>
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

function RecipeDetails({ data, recipePath, onSave, deletion }: {
  data: ReadyRecipe;
  recipePath: string;
  onSave: (input: AnswerInput) => Promise<void>;
  deletion?: React.ReactNode;
}) {
  const { state } = useLocation();
  const { recipe, proxyUrl, version } = data;
  const player = useRef<EvidenceControls>(null);
  const [feedback, setFeedback] = useState("");
  const play = proxyUrl ? (clip: EvidenceClip) => player.current?.playClip(clip) : undefined;

  async function save(input: AnswerInput) {
    setFeedback("");
    try {
      await onSave(input);
      setFeedback("Amount confirmed. The recipe has been updated.");
    } catch (error) {
      if (!(error instanceof RecipeApiError) || error.status !== 409) throw error;
      setFeedback("The recipe changed. Review the refreshed amounts before trying again.");
    }
  }

  return (
    <article className="screen">
      <header className="recipe-header">
        <div>
          <h1>{recipe.title}</h1>
          {fixtureEnabled && <p className="lede">A sample from the family film archive.</p>}
        </div>
        {recipe.steps.length > 0 && <Link className="button primary" to={`${recipePath}/cook`}>Cook along</Link>}
      </header>
      {state?.fromRecording && <p className="notice" role="status">Your video was not uploaded. This recipe uses sample data.</p>}
      <p className="answer-feedback" role="status">{feedback}</p>
      <div className="recipe-layout">
        <section aria-labelledby="ingredients-title">
          <h2 id="ingredients-title">Ingredients</h2>
          <IngredientList ingredients={recipe.ingredients} />
          {recipe.questions.length > 0 && (
            <section className="ask-dadi" aria-labelledby="ask-dadi-title">
              <h2 id="ask-dadi-title">Ask Dadi</h2>
              {fixtureEnabled && <p className="hint">Sample answers reset when you reload.</p>}
              {recipe.questions.map((question) => (
                <AskDadiCard key={question.id} question={question} version={version} onSave={save} onPlay={play} />
              ))}
            </section>
          )}
        </section>
        <div>
          <EvidencePlayer key={proxyUrl} ref={player} proxyUrl={proxyUrl} />
          <section aria-labelledby="steps-title">
            <h2 id="steps-title">Steps</h2>
            <StepList steps={recipe.steps} onPlay={play} />
          </section>
        </div>
      </div>
      {deletion}
    </article>
  );
}
