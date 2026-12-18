import type { Source } from "../lib/story";

const labels: Record<Source, string> = {
  heard: "From her",
  seen: "From the video",
  confirmed: "Confirmed",
  unknown: "Ask her",
};

const icons: Record<Source, string> = {
  heard: "M3 8v2m3-4v6m3-9v12m3-9v6m3-4v2",
  seen: "M2 9s2.5-4.5 7-4.5S16 9 16 9s-2.5 4.5-7 4.5S2 9 2 9Zm9 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
  confirmed: "m4 9 3.5 3.5L14 6",
  unknown: "M6.5 6.5a2.5 2.5 0 1 1 4 2c-1 .7-1.5 1-1.5 2m0 2.5h.01",
};

export function TrustBadge({ source }: { source: Source }) {
  return (
    <small className="trust-badge">
      <svg width="16" height="16" viewBox="0 0 18 18" fill="none" aria-hidden="true">
        <path d={icons[source]} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {labels[source]}
    </small>
  );
}
