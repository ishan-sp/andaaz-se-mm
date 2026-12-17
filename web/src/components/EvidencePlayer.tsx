import { useImperativeHandle, useRef, useState } from "react";
import type { Ref } from "react";

export interface EvidenceClip {
  start: number;
  end: number;
}

export interface EvidenceControls {
  playClip: (clip: EvidenceClip) => void;
}

function seek(video: HTMLVideoElement, clip: EvidenceClip) {
  if (!Number.isFinite(clip.start) || !Number.isFinite(clip.end)
    || clip.start < 0 || clip.end <= clip.start || clip.start >= video.duration) return false;
  video.currentTime = clip.start;
  return true;
}

export function EvidencePlayer({ ref, proxyUrl }: { ref: Ref<EvidenceControls>; proxyUrl?: string }) {
  const player = useRef<HTMLVideoElement>(null);
  const selected = useRef<EvidenceClip | null>(null);
  const [error, setError] = useState("");

  useImperativeHandle(ref, () => ({
    playClip(clip) {
      const video = player.current;
      if (!video) return;
      setError("");
      selected.current = clip;
      if (video.readyState >= 1 && !seek(video, clip)) {
        selected.current = null;
        setError("This clip is outside the recording.");
        video.pause();
        return;
      }
      video.focus();
      void video.play().catch((cause: unknown) => {
        if (selected.current === clip && !(cause instanceof DOMException && cause.name === "AbortError")) {
          setError("The clip couldn’t start. Use the video controls to try again.");
        }
      });
    },
  }));

  return (
    <section className="evidence" aria-label="Recording evidence">
      <h2>Original recording</h2>
      {proxyUrl ? (
        <video
          ref={player} src={proxyUrl} controls playsInline preload="metadata"
          tabIndex={0} aria-label="Original cooking video"
          onLoadedMetadata={(event) => {
            if (selected.current && !seek(event.currentTarget, selected.current)) {
              selected.current = null;
              event.currentTarget.pause();
              setError("This clip is outside the recording.");
            }
          }}
          onTimeUpdate={(event) => {
            const video = event.currentTarget;
            const clip = selected.current;
            if (clip && video.currentTime >= clip.end) {
              selected.current = null;
              video.pause();
              video.currentTime = clip.end;
            }
          }}
          onError={() => setError("The recording couldn’t be loaded.")}
        />
      ) : <p className="notice">This sample has timestamps but no source video.</p>}
      {error && <p className="form-error evidence-error" role="alert">{error}</p>}
    </section>
  );
}

export function timecode(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}
