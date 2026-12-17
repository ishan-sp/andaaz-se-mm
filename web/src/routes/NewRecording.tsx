import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { fixtureEnabled, sampleRecipeId } from "../lib/api";

const languages = [
  ["hi-IN", "Hindi"], ["en-IN", "English"], ["ta-IN", "Tamil"],
  ["te-IN", "Telugu"], ["bn-IN", "Bengali"], ["mr-IN", "Marathi"],
  ["gu-IN", "Gujarati"], ["kn-IN", "Kannada"], ["ml-IN", "Malayalam"], ["pa-IN", "Punjabi"],
];
const maxVideoBytes = 1_073_741_824;

function videoError(video: File | null) {
  if (!video) return "";
  if (!video.size) return "Choose a video file that isn’t empty.";
  if (video.type && !video.type.startsWith("video/")) return "Choose a video file.";
  if (video.size > maxVideoBytes) return "Choose a video no larger than 1 GB.";
  return "";
}

export function NewRecording() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [video, setVideo] = useState<File | null>(null);
  const [selected, setSelected] = useState(["hi-IN", "en-IN"]);
  const [consent, setConsent] = useState(false);
  const error = videoError(video);
  const ready = Boolean(title.trim() && video && !error && selected.length && consent);

  function openPreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (ready) navigate(`/recipes/${sampleRecipeId}`, { state: { fromRecording: true } });
  }

  return (
    <section className="screen narrow">
      <h1>New recording</h1>
      <p className="lede">Choose a cooking video and tell us which languages we’ll hear.</p>
      {fixtureEnabled ? (
        <>
          <p className="notice">Preview mode. You can try this form without uploading your video.</p>
          <form className="recording-form" onSubmit={openPreview}>
            <label className="field">
              <span>Recipe title</span>
              <input
                value={title} onChange={(event) => setTitle(event.target.value)}
                placeholder="e.g. Dadi’s gajar ka halwa" maxLength={150} required
              />
            </label>
            <label className="field">
              <span>Cooking video</span>
              <input
                type="file" accept="video/*" required
                aria-invalid={Boolean(error)}
                aria-describedby={error ? "video-help video-error" : "video-help"}
                onChange={(event) => setVideo(event.target.files?.[0] ?? null)}
              />
            </label>
            <p id="video-help" className="hint">Up to 1 GB. Keep her hands and the pan in view.</p>
            {error && <p id="video-error" className="form-error" role="alert">{error}</p>}
            <fieldset>
              <legend>Languages in the video</legend>
              <p id="language-help" className="hint">Choose one to five languages.</p>
              <div className="language-list" aria-describedby="language-help">
                {languages.map(([code, name]) => {
                  const checked = selected.includes(code);
                  return (
                    <label className="check-option" key={code}>
                      <input
                        type="checkbox" checked={checked} disabled={!checked && selected.length === 5}
                        onChange={(event) => {
                          if (event.target.checked) setSelected([...selected, code]);
                          else setSelected(selected.filter((language) => language !== code));
                        }}
                      />
                      {name}
                    </label>
                  );
                })}
              </div>
            </fieldset>
            <label className="check-option consent">
              <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} required />
              The person in the video agreed to have it used to make a recipe.
            </label>
            <button className="button primary" type="submit" disabled={!ready}>Continue to sample recipe</button>
          </form>
        </>
      ) : (
        <div className="state" role="alert">
          <h2>Recipe service isn’t connected</h2>
          <p>Recording uploads are unavailable in this build.</p>
          <Link className="button secondary" to="/">Go home</Link>
        </div>
      )}
    </section>
  );
}
