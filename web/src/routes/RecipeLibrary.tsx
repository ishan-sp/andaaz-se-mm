import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { Icon } from "../components/Icon";
import { Moving } from "../components/Moving";
import { PanPicture } from "../components/Pan";
import { examples, getStory, listRecipes } from "../lib/api";
import type { RecipeSummary } from "../lib/api";
import { pictureFor, toneFor } from "../lib/pantry";
import { timecode } from "../lib/story";

const waiting = { CREATED: "Not started yet", PROCESSING: "Being prepared…", FAILED: "Couldn’t be prepared" };

/** A dish, in its own colour, with a look at the video and what went in. */
function Dish({ recipe }: { recipe: RecipeSummary }) {
  const ready = recipe.status === "READY";
  const { data: story } = useQuery({ queryKey: ["story", recipe.recipeId], queryFn: () => getStory(recipe.recipeId), enabled: ready });
  const video = story?.media.video;
  const film = story?.films.short;
  const end = film?.cuts.at(-1)?.start ?? story?.steps.at(-1)?.start ?? 0;
  return (
    <li className="dish" style={{ "--tone": toneFor(story ?? { title: recipe.title, ingredients: [] }) } as React.CSSProperties}>
      <Link viewTransition to={`/recipes/${encodeURIComponent(recipe.recipeId)}`}>
        <span className="dish-picture">
          {video ? <video src={`${video}#t=${end + 0.5}`} muted playsInline preload="metadata" tabIndex={-1} aria-hidden="true" />
            : <PanPicture at={ready ? 1 : recipe.status === "PROCESSING" ? 0.55 : 0} />}
          {film && <span className="dish-time tabular-nums"><Icon name="play" size={11} /> {timecode(film.seconds)}</span>}
        </span>
        <strong>{recipe.title}</strong>
        <span className="quiet">{recipe.status !== "READY" ? waiting[recipe.status]
          : story ? `${story.ingredients.length} ingredients, ${story.steps.length} steps` : "\u00a0"}</span>
        {story && <span className="dish-food">{story.ingredients.slice(0, 5).map((l) => <Moving key={l.key} picture={pictureFor(l.name)} size={62} still />)}</span>}
      </Link>
    </li>
  );
}

/** The same page a person sees after signing in, for a guest, with recipes that are already made. */
export function Examples() {
  return (
    <section className="screen library">
      <div className="library-head">
        <h1>Example recipes</h1>
        <span className="chip check">Guest, demo mode</span>
      </div>
      <p className="notice"><strong>You are looking around as a guest.</strong> These two recipes were made earlier, so you can see what comes out
        once a video has been processed. Nothing is processed here, and anything you change stays in this tab.</p>
      <ul className="dishes">
        {examples.map((recipe) => <Dish key={recipe.recipeId} recipe={recipe} />)}
        <li className="dish add"><Link viewTransition to="/new">
          <PanPicture at={0} />
          <strong>Make your own</strong>
          <span className="quiet">Upload someone cooking. You’ll need to sign in.</span></Link></li>
      </ul>
    </section>
  );
}

export function RecipeLibrary() {
  const query = useQuery({ queryKey: ["recipes"], queryFn: listRecipes, staleTime: 0 });
  const [text, setText] = useState("");
  const all = query.data?.recipes ?? [];
  const shown = all.filter((r) => r.title.toLowerCase().includes(text.trim().toLowerCase()));
  return (
    <section className="screen library">
      <div className="library-head">
        <h1>My recipes</h1>
        {all.length > 5 && <label className="field"><span className="sr-only">Find a recipe</span>
          <input type="search" placeholder="Find a recipe" value={text} onChange={(event) => setText(event.target.value)} /></label>}
      </div>
      {query.isPending ? <p role="status">Loading recipes…</p>
        : query.isError ? (
          <div role="alert">
            <p>{query.error.message}</p>
            <button className="button secondary" onClick={() => void query.refetch()}>Try again</button>
          </div>
        ) : (
          <ul className="dishes">
            <li className="dish add"><Link viewTransition to="/new">
              <PanPicture at={0} />
              <strong>{all.length ? "Add another" : "Add your first video"}</strong>
              <span className="quiet">Upload someone cooking. It takes a few minutes.</span></Link></li>
            {shown.map((recipe) => <Dish key={recipe.recipeId} recipe={recipe} />)}
          </ul>
        )}
      <div className="library-more">
        <Link className="measure-card" viewTransition to="/measures">
          <Moving picture={pictureFor("rice")} size={128} still />
          <span><strong>Dadi’s measures</strong>Her katori isn’t a standard cup. Tell us what it holds, and every amount gets closer to hers.</span>
          <Icon name="arrow" />
        </Link>
        <div className="film-tips">
          <h2>Filming her next dish</h2>
          <ul>
            <li>Keep the pan and her hands in the picture.</li>
            <li>Show each ingredient before it goes in.</li>
            <li>Leave a spoon or cup in view. That is how we judge size.</li>
          </ul>
        </div>
      </div>
    </section>
  );
}
