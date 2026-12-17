// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { EvidencePlayer } from "./EvidencePlayer";
import type { EvidenceControls } from "./EvidencePlayer";
import { IngredientList } from "./IngredientList";
import { StepList } from "./StepList";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("seeks to the selected step and pauses at its end", () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  const pause = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "readyState", "get").mockReturnValue(1);
  vi.spyOn(HTMLMediaElement.prototype, "duration", "get").mockReturnValue(60);

  function Page() {
    const player = useRef<EvidenceControls>(null);
    return (
      <>
        <EvidencePlayer ref={player} proxyUrl="/sample.mp4" />
        <StepList
          steps={[{ id: "stir", instruction: "Stir the carrots.", start: 12, end: 24, cue_ids: [] }]}
          onPlay={(clip) => player.current?.playClip(clip)}
        />
      </>
    );
  }

  const { container } = render(<Page />);
  fireEvent.click(screen.getByRole("button", { name: "Play step 1 clip" }));
  const video = container.querySelector("video")!;
  expect(container.querySelectorAll("video")).toHaveLength(1);
  expect(video.currentTime).toBe(12);
  expect(play).toHaveBeenCalledOnce();
  video.currentTime = 23;
  fireEvent.timeUpdate(video);
  expect(pause).not.toHaveBeenCalled();
  video.currentTime = 25;
  fireEvent.timeUpdate(video);
  expect(pause).toHaveBeenCalledOnce();
  expect(video.currentTime).toBe(24);
});

it("renders no numeric quantity when an ingredient is unknown", () => {
  render(<IngredientList ingredients={[{ name: "cardamom", quantity: { source: "unknown" } }]} />);
  const quantity = within(screen.getByRole("definition"));
  expect(quantity.getByText("Ask Dadi")).toBeTruthy();
  expect(quantity.getByText("Unknown")).toBeTruthy();
  expect(screen.getByRole("definition").textContent).not.toMatch(/\d/);
});
