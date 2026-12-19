import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { PanPicture } from "../components/Pan";
import { createRecipe, deleteRecipe, fixtureEnabled, liveConfigured, localApi, sampleRecipeId, startRecipe, uploadVideo } from "../lib/api";

const languages = [
  ["hi-IN", "Hindi", "हिन्दी"], ["en-IN", "English", ""], ["ta-IN", "Tamil", "தமிழ்"], ["te-IN", "Telugu", "తెలుగు"],
  ["bn-IN", "Bengali", "বাংলা"], ["mr-IN", "Marathi", "मराठी"], ["gu-IN", "Gujarati", "ગુજરાતી"], ["kn-IN", "Kannada", "ಕನ್ನಡ"],
  ["ml-IN", "Malayalam", "മലയാളം"], ["pa-IN", "Punjabi", "ਪੰਜਾਬੀ"],
];
const maxVideoBytes = 1_073_741_824;

function videoError(video: File | null) {
  if (!video) return "";
  if (!video.size) return "Choose a video file that isn’t empty.";
  if (video.type && !video.type.startsWith("video/")) return "Choose a video file.";
  if (video.size > maxVideoBytes) return "Choose a video no larger than 1 GB.";
  return "";
}

const size = (bytes: number) => bytes < 1_048_576 ? `${Math.ceil(bytes / 1024)} KB` : `${Math.round(bytes / 1_048_576)} MB`;

export function NewRecording() {
  const navigate = useNavigate();
  const cache = useQueryClient();
  const [title, setTitle] = useState("");
  const [video, setVideo] = useState<File | null>(null);
  const [selected, setSelected] = useState(["hi-IN", "en-IN"]);
  const [consent, setConsent] = useState(false);
  const [activity, setActivity] = useState("");
  const [submitError, setSubmitError] = useState("");
  const error = videoError(video);
  const [preview, setPreview] = useState<string>();
  useEffect(() => {
    if (!video || error) { setPreview(undefined); return; }
    const url = URL.createObjectURL(video);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [video, error]);
  const ready = Boolean(title.trim() && video && !error && selected.length && consent);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || !video || activity) return;
    if (fixtureEnabled) {
      navigate(`/recipes/${sampleRecipeId}`, { state: { fromRecording: true } });
      return;
    }

    setSubmitError("");
    setActivity("Getting an upload link…");
    let id: string | undefined;
    try {
      const draft = await createRecipe({ title: title.trim(), languages: selected, consent });
      id = draft.recipeId;
      setActivity("Uploading video…");
      await uploadVideo(draft.upload, video, (percent) => setActivity(`Uploading video… ${percent}%`));
    } catch (error) {
      if (id) {
        try {
          await deleteRecipe(id);
        } catch {
          void cache.invalidateQueries({ queryKey: ["recipes"] });
          navigate(`/recipes/${id}`, { state: { actionError: "Upload failed. Delete this recording before trying a new upload." } });
          return;
        }
      }
      setSubmitError(error instanceof Error ? error.message : "The upload failed. Try again.");
      setActivity("");
      return;
    }

    setActivity("Starting recipe processing…");
    let actionError: string | undefined;
    try {
      await startRecipe(id);
    } catch (error) {
      actionError = error instanceof Error ? error.message : "Couldn’t confirm the start. Try again from the recipe.";
    }
    void cache.invalidateQueries({ queryKey: ["recipes"] });
    navigate(`/recipes/${id}`, { state: { actionError } });
  }

  return (
    <section className="screen new-recording">
      <h1>New recording</h1>
      {fixtureEnabled || liveConfigured ? (
        <>
          {fixtureEnabled ? (
            <p className="notice">Preview mode. You can try this form without uploading your video.</p>
          ) : localApi ? (
            <p className="notice">Running on this computer. The video stays here, and only the saved clip becomes a recipe.</p>
          ) : (
            <p className="notice">Your video is uploaded privately to AWS. Selected frames may be processed outside India.</p>
          )}
          <form className="recording-form" onSubmit={submit}>
            <fieldset className="recording-fields" disabled={Boolean(activity)}>
            <div className="recording-video">
            <label className={`field drop ${preview ? "filled" : ""}`}>
              <span>Cooking video</span>
              {preview ? <video src={preview} muted playsInline autoPlay loop aria-hidden="true" /> : <PanPicture at={0} />}
              <span className="drop-text">{video ? <><strong>{video.name}</strong><br />{size(video.size)} · choose another</>
                : <><strong>Drop her video here</strong><br />or choose a file</>}</span>
              <input
                type="file" accept="video/*" required
                aria-invalid={Boolean(error)}
                aria-describedby={error ? "video-help video-error" : "video-help"}
                onChange={(event) => setVideo(event.target.files?.[0] ?? null)}
              />
            </label>
            <p id="video-help" className="hint">Up to 1 GB. Keep her hands and the pan in view.</p>
            {error && <p id="video-error" className="form-error" role="alert">{error}</p>}
            </div>
            <div className="recording-details">
            <label className="field">
              <span>Recipe title</span>
              <input
                value={title} onChange={(event) => setTitle(event.target.value)}
                placeholder="e.g. Dadi’s gajar ka halwa" maxLength={150} required
              />
            </label>
            <fieldset>
              <legend>Languages in the video</legend>
              <p id="language-help" className="hint">Choose one to five languages.</p>
              <div className="language-list" aria-describedby="language-help">
                {languages.map(([code, name, own]) => {
                  const checked = selected.includes(code);
                  return (
                    <label className="check-option" key={code}>
                      <input
                        type="checkbox" aria-label={name} checked={checked} disabled={!checked && selected.length === 5}
                        onChange={(event) => {
                          if (event.target.checked) setSelected([...selected, code]);
                          else setSelected(selected.filter((language) => language !== code));
                        }}
                      />
                      <span>{name}{own && <span className="own-script" lang={code.slice(0, 2)} aria-hidden="true">{own}</span>}</span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
            <label className="check-option consent">
              <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} required />
              The person in the video agreed to have it used to make a recipe.
            </label>
            <button className="button primary" type="submit" disabled={!ready || Boolean(activity)}>
              {fixtureEnabled ? "Continue to sample recipe" : "Upload and make recipe"}
            </button>
            {activity && <p role="status">{activity}</p>}
            {submitError && <p className="form-error" role="alert">{submitError}</p>}
            </div>
            </fieldset>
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
