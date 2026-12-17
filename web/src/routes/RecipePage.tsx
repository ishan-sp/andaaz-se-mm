import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { getRecipe, sampleRecipeId } from "../lib/api";
import type { Quantity, Recipe, Source } from "../lib/types";

const trust: Record<Source, string> = {
  heard: "Heard",
  seen: "Seen",
  confirmed: "Confirmed",
  unknown: "Unknown",
};

function amount(quantity: Quantity) {
  if (quantity.source === "unknown") return "Ask Dadi";
  const { low, high, unit } = quantity;
  return `${low === high ? low : `${low}–${high}`} ${unit}`;
}

function timecode(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

function CookSteps({ recipe, recipePath }: { recipe: Recipe; recipePath: string }) {
  const [index, setIndex] = useState(0);
  const navigate = useNavigate();
  const step = recipe.steps[index];
  const last = index === recipe.steps.length - 1;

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
        </>
      ) : <p className="notice">This recipe doesn’t have any cooking steps yet.</p>}
    </section>
  );
}

export function RecipePage({ cook = false }: { cook?: boolean }) {
  const { id = "" } = useParams();
  const { state } = useLocation();
  const recipePath = `/recipes/${id}`;
  const query = useQuery({ queryKey: ["recipe", id], queryFn: () => getRecipe(id) });

  if (query.isPending || query.isFetching && query.isError) {
    return <section className="screen narrow state" role="status"><h1>Loading recipe…</h1></section>;
  }
  if (query.isError) {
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
        <p>Check the link or open the sample recipe.</p>
        <Link className="button primary" to={`/recipes/${sampleRecipeId}`}>Open the sample recipe</Link>
      </section>
    );
  }
  if (query.data.status === "PROCESSING") {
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

  const { recipe } = query.data;
  if (cook) return <CookSteps key={id} recipe={recipe} recipePath={recipePath} />;

  return (
    <article className="screen">
      <header className="recipe-header">
        <div>
          <h1>{recipe.title}</h1>
          <p className="lede">A sample from the family film archive.</p>
        </div>
        {recipe.steps.length > 0 && <Link className="button primary" to={`${recipePath}/cook`}>Cook along</Link>}
      </header>
      {state?.fromRecording && <p className="notice" role="status">Your video was not uploaded. This recipe uses sample data.</p>}
      <div className="recipe-layout">
        <section aria-labelledby="ingredients-title">
          <h2 id="ingredients-title">Ingredients</h2>
          {recipe.ingredients.length > 0 ? (
            <dl className="ingredients">
              {recipe.ingredients.map((ingredient) => (
                <div key={ingredient.cue_id ?? ingredient.name}>
                  <dt>{ingredient.name}</dt>
                  <dd><span>{amount(ingredient.quantity)}</span><small>{trust[ingredient.quantity.source]}</small></dd>
                </div>
              ))}
            </dl>
          ) : <p>No ingredients yet.</p>}
          {recipe.questions.length > 0 && (
            <aside className="question">
              <h3>Ask Dadi</h3>
              <ul>{recipe.questions.map((question) => <li key={question.id}>{question.prompt}</li>)}</ul>
            </aside>
          )}
        </section>
        <section aria-labelledby="steps-title">
          <h2 id="steps-title">Steps</h2>
          {recipe.steps.length > 0 ? (
            <ol className="steps">
              {recipe.steps.map((step) => (
                <li key={step.id}>
                  <span className="timecode tabular-nums">{timecode(step.start)}–{timecode(step.end)}</span>
                  <h3>{step.instruction}</h3>
                  {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
                </li>
              ))}
            </ol>
          ) : <p>No cooking steps yet.</p>}
        </section>
      </div>
    </article>
  );
}
