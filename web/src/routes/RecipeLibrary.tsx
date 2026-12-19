import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { PanPicture } from "../components/Pan";
import { listRecipes } from "../lib/api";

const statuses = { CREATED: "Draft", PROCESSING: "Processing", READY: "Ready", FAILED: "Couldn’t process" };

/** How far the pan has got. */
const looks = { CREATED: 0, PROCESSING: 0.55, READY: 1, FAILED: 0 };

export function RecipeLibrary() {
  const query = useQuery({ queryKey: ["recipes"], queryFn: listRecipes, staleTime: 0 });
  return (
    <section className="screen">
      <h1>My recipes</h1>
      <p className="lede">Open a recording or add one to your collection.</p>
      <div className="actions">
        <Link className="button primary" to="/new">New recording</Link>
        <Link className="button secondary" to="/measures">Dadi’s measures</Link>
      </div>
      {query.isPending ? <p className="library-items" role="status">Loading recipes…</p>
        : query.isError ? (
          <div className="library-items" role="alert">
            <p>{query.error.message}</p>
            <button className="button secondary" onClick={() => void query.refetch()}>Try again</button>
          </div>
        ) : query.data.recipes.length ? (
          <ul className="library-items cards">
            {query.data.recipes.map((recipe) => (
              <li key={recipe.recipeId}>
                <Link viewTransition to={`/recipes/${encodeURIComponent(recipe.recipeId)}`}>
                  <PanPicture at={looks[recipe.status]} /><strong>{recipe.title}</strong></Link>
                <span className={`status ${recipe.status.toLowerCase()}`}>{statuses[recipe.status]}</span>
              </li>
            ))}
          </ul>
        ) : <p className="library-items">You haven’t added a recording yet.</p>}
    </section>
  );
}
