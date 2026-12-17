import type { Step } from "../lib/types";
import { timecode } from "./EvidencePlayer";
import type { EvidenceClip } from "./EvidencePlayer";

export function StepList({ steps, onPlay }: { steps: Step[]; onPlay?: (clip: EvidenceClip) => void }) {
  if (!steps.length) return <p>No cooking steps yet.</p>;
  return (
    <ol className="steps">
      {steps.map((step, index) => (
        <li key={step.id}>
          <span className="timecode tabular-nums">{timecode(step.start)}–{timecode(step.end)}</span>
          <h3>{step.instruction}</h3>
          {step.look_for && <p><strong>Look for:</strong> {step.look_for}</p>}
          {onPlay && (
            <button className="clip-button" type="button" onClick={() => onPlay(step)}>
              Play step {index + 1} clip
            </button>
          )}
        </li>
      ))}
    </ol>
  );
}
