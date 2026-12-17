// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { answerRecipe, getRecipe, RecipeApiError } from "../lib/api";
import type { ReadyRecipe } from "../lib/api";
import { RecipePage } from "./RecipePage";

vi.mock(import("../lib/api"), async (original) => ({
  ...await original(),
  answerRecipe: vi.fn(),
  getRecipe: vi.fn(),
}));

afterEach(cleanup);

it("refreshes a stale version and shows the other saved answer", async () => {
  const initial: ReadyRecipe = {
    status: "READY",
    version: 0,
    recipe: {
      title: "Halwa",
      ingredients: [{ name: "ghee", cue_id: "ghee", quantity: { source: "unknown" } }],
      steps: [],
      questions: [{ id: "q-ghee", cue_id: "ghee", prompt: "How much ghee?", start: 0, end: 2 }],
    },
  };
  vi.mocked(getRecipe)
    .mockResolvedValueOnce(initial)
    .mockResolvedValueOnce({
      ...initial,
      version: 1,
      recipe: {
        ...initial.recipe,
        ingredients: [{ name: "ghee", cue_id: "ghee", quantity: { source: "confirmed", low: 3, high: 3, unit: "spoon" } }],
        questions: [],
      },
    });
  vi.mocked(answerRecipe).mockRejectedValueOnce(new RecipeApiError(409, "Version changed."));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/recipes/sample"]}>
        <Routes><Route path="/recipes/:id" element={<RecipePage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  const card = within(await screen.findByRole("form", { name: "How much ghee?" }));
  fireEvent.change(card.getByLabelText("Amount", { exact: true }), { target: { value: "1" } });
  fireEvent.change(card.getByLabelText("Unit", { exact: true }), { target: { value: "tsp" } });
  fireEvent.click(card.getByRole("button", { name: "Save amount" }));

  expect(await screen.findByText("3 spoon")).toBeTruthy();
  await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/recipe changed/));
  expect(getRecipe).toHaveBeenCalledTimes(2);
  expect(screen.queryByRole("form", { name: "How much ghee?" })).toBeNull();
});
