"""Transcribe output to words, and words to time windows and frame names."""
import unicodedata

from .contracts import Word

LANGUAGES = {"hi-IN", "en-IN", "ta-IN", "te-IN", "bn-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN"}


def job_params(job: str, bucket: str, sub: str, recipe_id: str, languages: list[str]) -> dict:
    """Arguments for Transcribe start_transcription_job."""
    if not 1 <= len(languages) <= 5 or set(languages) - LANGUAGES:
        raise ValueError("choose 1 to 5 supported languages")
    prefix = f"work/{sub}/{recipe_id}"
    params = {
        "TranscriptionJobName": job,
        "Media": {"MediaFileUri": f"s3://{bucket}/{prefix}/audio.flac"},
        "OutputBucketName": bucket,
        "OutputKey": f"{prefix}/transcript.json",
        "Settings": {"ShowSpeakerLabels": True, "MaxSpeakerLabels": 4},
    }
    if len(languages) == 1:  # identification needs at least two options
        params["LanguageCode"] = languages[0]
    else:
        params.update(IdentifyMultipleLanguages=True, LanguageOptions=list(languages))
    return params


def parse_words(doc: dict) -> list[Word]:
    words: list[Word] = []
    for item in doc["results"]["items"]:
        alt = item["alternatives"][0]
        # Transcribe and keyboards encode letters such as \u095c differently; use one form.
        text = unicodedata.normalize("NFC", alt["content"])
        if item["type"] == "punctuation":
            if words:
                words[-1].text += text
            continue
        words.append(Word(i=len(words), text=text, start=float(item["start_time"]),
                          end=float(item["end_time"]), confidence=float(alt["confidence"]),
                          language=item.get("language_code")))
    return words


def window(words: list[Word], first: int, last: int, duration: float) -> tuple[float, float]:
    # Hands often move after the words, so pad more at the end.
    return max(0.0, words[first].start - 1.5), min(duration, words[last].end + 3.0)


def frame_times(start: float, end: float, n: int = 6) -> list[float]:
    step = (end - start) / max(n - 1, 1)
    return sorted({round((start + k * step) * 2) / 2 for k in range(n)})


def frame_name(t: float) -> str:
    return f"{int(round(t * 2)) * 500:09d}.jpg"
