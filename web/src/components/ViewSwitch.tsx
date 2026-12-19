import { Link } from "react-router";

/** The same recipe from two sides: what to cook, and how the engine worked it out. */
export function ViewSwitch({ id, made = false }: { id: string; made?: boolean }) {
  return (
    <nav className={`view-switch no-print ${made ? "made" : ""}`} aria-label="Two sides of this recipe">
      <Link to={`/recipes/${id}`} viewTransition aria-current={made ? undefined : "page"}>Recipe</Link>
      <Link to={`/recipes/${id}/making`} viewTransition aria-current={made ? "page" : undefined}>How it was made</Link>
    </nav>
  );
}
