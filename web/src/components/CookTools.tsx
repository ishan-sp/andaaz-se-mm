import { useEffect, useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { compareCookingPhoto } from "../lib/api";
import { timecode } from "../lib/story";
import { Icon } from "./Icon";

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

const verdicts = { ready: "Like hers", not_yet: "Not yet", past: "A little past hers", cannot_tell: "Can’t tell" };

/** Your pan next to hers. When it isn't there yet, it shows which moment of hers you are at, and what comes next. */
export function PhotoCoach({ recipeId, stepId, referenceUrl, onWatch }: {
  recipeId: string; stepId: string; referenceUrl: string; onWatch: (from: number) => void;
}) {
  const [photo, setPhoto] = useState<File>();
  const mine = useMemo(() => photo && URL.createObjectURL(photo), [photo]);
  useEffect(() => () => { if (mine) URL.revokeObjectURL(mine); }, [mine]);
  const comparison = useMutation({
    mutationFn: async (file: File) => compareCookingPhoto(recipeId, stepId, await readPhoto(file)),
  });
  return (
    <form className="cook-tool" onSubmit={(event) => {
      event.preventDefault();
      if (photo && !comparison.isPending) comparison.mutate(photo);
    }}>
      <div className="two-pans">
        <figure><img src={referenceUrl} alt="Her pan when she moved on" loading="lazy" /><figcaption>Hers, when she moved on</figcaption></figure>
        {mine && <figure><img src={mine} alt="Your pan" /><figcaption>Yours now</figcaption></figure>}
      </div>
      <p className="hint">It goes by looks only, and can’t tell if food is safe to eat. Your photo is sent to AWS and isn’t saved.</p>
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
      {comparison.data && (
        <div className={`pan-check ${comparison.data.verdict}`} role="status">
          {comparison.data.matchUrl && <img src={comparison.data.matchUrl} alt="" />}
          <div>
            <strong>{verdicts[comparison.data.verdict]}</strong>
            <p>{comparison.data.advice}</p>
            {comparison.data.match !== null && <button type="button" className="clip-button" onClick={() => onWatch(comparison.data.match!)}>
              <Icon name="play" size={12} /> You’re here · {timecode(comparison.data.match)}</button>}
          </div>
        </div>
      )}
      {comparison.error && <p role="alert">{comparison.error.message}</p>}
    </form>
  );
}
