import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { compareCookingPhoto } from "../lib/api";
import { timecode } from "./EvidencePlayer";

export function CookTimer() {
  const [minutes, setMinutes] = useState("5");
  const [deadline, setDeadline] = useState<number>();
  const [remaining, setRemaining] = useState<number>();

  useEffect(() => {
    if (!deadline) return;
    const tick = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setRemaining(seconds);
      if (!seconds) setDeadline(undefined);
    }, 250);
    return () => window.clearInterval(tick);
  }, [deadline]);

  return (
    <form className="cook-tool" onSubmit={(event) => {
      event.preventDefault();
      if (deadline) return;
      const seconds = Number(minutes) * 60;
      if (!Number.isInteger(seconds) || seconds < 60 || seconds > 7200) return;
      setRemaining(seconds);
      setDeadline(Date.now() + seconds * 1000);
    }}>
      <h3>Step timer</h3>
      <label className="field">
        <span>Minutes</span>
        <input type="number" min="1" max="120" required value={minutes} disabled={Boolean(deadline)}
          onChange={(event) => setMinutes(event.target.value)} />
      </label>
      <div className="actions">
        {deadline ? <button className="button secondary" type="button" onClick={() => {
          setDeadline(undefined);
          setRemaining(undefined);
        }}>Reset timer</button> : <button className="button secondary" type="submit">Start timer</button>}
        {remaining !== undefined && remaining > 0 && <span role="timer">{timecode(remaining)}</span>}
      </div>
      <p role="status">{remaining === 0 ? "Time’s up." : ""}</p>
    </form>
  );
}

async function readPhoto(file: File) {
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error("Choose a photo your browser can open, such as JPEG or PNG.");
  });
  const canvas = document.createElement("canvas");
  try {
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Photo conversion isn’t available in this browser.");
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const encoded = canvas.toDataURL("image/jpeg", 0.8).split(",")[1];
    if (!encoded || encoded.length > 2_796_204) throw new Error("This photo is too large to compare.");
    return encoded;
  } finally {
    bitmap.close();
  }
}

export function PhotoCoach({ recipeId, stepId, referenceUrl }: { recipeId: string; stepId: string; referenceUrl: string }) {
  const [photo, setPhoto] = useState<File>();
  const comparison = useMutation({
    mutationFn: async (file: File) => compareCookingPhoto(recipeId, stepId, await readPhoto(file)),
  });
  return (
    <form className="cook-tool" onSubmit={(event) => {
      event.preventDefault();
      if (photo && !comparison.isPending) comparison.mutate(photo);
    }}>
      <h3>Compare your pan</h3>
      <img src={referenceUrl} alt="The cook’s pan at this step" loading="lazy" />
      <p className="hint">Your photo is sent to AWS for comparison and isn’t saved by the app.</p>
      <label className="field">
        <span>Take or choose a photo</span>
        <input type="file" accept="image/*" capture="environment" disabled={comparison.isPending}
          onChange={(event) => {
            setPhoto(event.target.files?.[0]);
            comparison.reset();
          }} />
      </label>
      <button className="button secondary" type="submit" disabled={!photo || comparison.isPending}>
        {comparison.isPending ? "Comparing…" : "Compare photo"}
      </button>
      {comparison.data && <p role="status">{comparison.data.advice}</p>}
      {comparison.error && <p role="alert">{comparison.error.message}</p>}
    </form>
  );
}
