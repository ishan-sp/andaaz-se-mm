"""Transcribe output to words, and times to frame names."""
import unicodedata

from .contracts import Word

LANGUAGES = {"hi-IN", "en-IN", "ta-IN", "te-IN", "bn-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN"}
MIXED = {"hi-IN", "en-IN", "ta-IN", "te-IN"}  # the ones Transcribe can follow when a cook switches between them


def job_params(job: str, bucket: str, prefix: str, output: str, languages: list[str]) -> dict:
    """Arguments for Transcribe start_transcription_job."""
    if not 1 <= len(languages) <= 5 or set(languages) - LANGUAGES:
        raise ValueError("choose 1 to 5 supported languages")
    params = {
        "TranscriptionJobName": job,
        "Media": {"MediaFileUri": f"s3://{bucket}/{prefix}/audio.flac"},
        "OutputBucketName": bucket,
        "OutputKey": f"{prefix}/{output}",
        "Settings": {"ShowSpeakerLabels": True, "MaxSpeakerLabels": 4},
    }
    main = [x for x in languages if x != "en-IN"] or languages
    if len(languages) == 1 or len(main) == 1 and main[0] not in MIXED:  # Kannada with English words is sent as Kannada
        params["LanguageCode"] = main[0]
    elif set(languages) - MIXED:
        params.update(IdentifyLanguage=True, LanguageOptions=list(languages))  # one of them, whichever is spoken most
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


def frame_name(t: float) -> str:
    return f"{int(round(t * 2)) * 500:09d}.jpg"
