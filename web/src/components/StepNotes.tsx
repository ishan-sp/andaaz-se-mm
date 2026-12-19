import type { StoryStep } from "../lib/story";

/** What she says about a step, beyond what to do. */
export function StepNotes({ step }: { step: StoryStep }) {
  return (
    <>
      {step.heat && <p><strong>Heat:</strong> {step.heat}</p>}
      {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
    </>
  );
}
