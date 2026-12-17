import type { Ingredient, Quantity } from "../lib/types";
import { TrustBadge } from "./TrustBadge";

function amount(quantity: Quantity) {
  if (quantity.source === "unknown") return "Ask Dadi";
  const { low, high, unit } = quantity;
  return `${low === high ? low : `${low}–${high}`} ${unit}`;
}

export function IngredientList({ ingredients }: { ingredients: Ingredient[] }) {
  if (!ingredients.length) return <p>No ingredients yet.</p>;
  return (
    <dl className="ingredients">
      {ingredients.map((ingredient, index) => (
        <div key={`${ingredient.cue_id ?? ingredient.name}-${index}`}>
          <dt>{ingredient.name}</dt>
          <dd>
            <span>{amount(ingredient.quantity)}</span>
            <TrustBadge source={ingredient.quantity.source} />
          </dd>
        </div>
      ))}
    </dl>
  );
}
