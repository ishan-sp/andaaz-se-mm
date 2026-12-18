import type { Story, StoryStep } from "../lib/story";

/** What she says about a step, beyond what to do. The same in the recipe and while cooking. */
export function StepNotes({ story, step, tips = false }: { story: Story; step: StoryStep; tips?: boolean }) {
  return (
    <>
      {step.heat && <p><strong>Heat:</strong> {step.heat}</p>}
      {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
      {tips && story.tips.filter((t) => t.step_id === step.id).map((t) => <p key={t.start}><strong>Her tip:</strong> {t.text}</p>)}
      {tips && story.help?.problems.filter((p) => p.step === step.id).map((p) => (
        <details key={p.problem}>
          <summary>{p.problem}</summary>
          <p className="origin kitchen">Kitchen help, not from her</p>
          <p>{p.rescue}</p>
        </details>
      ))}
    </>
  );
}
