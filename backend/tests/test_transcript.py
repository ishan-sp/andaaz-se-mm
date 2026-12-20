import json
import unicodedata
from pathlib import Path

import pytest

from andaaz.transcript import frame_name, job_params, parse_words

DOC = {"results": {"items": [
    {"type": "pronunciation", "start_time": "1.0", "end_time": "1.4", "language_code": "hi-IN",
     "alternatives": [{"content": "thoda", "confidence": "0.9"}]},
    {"type": "punctuation", "alternatives": [{"content": ",", "confidence": "0.0"}]},
    {"type": "pronunciation", "start_time": "1.5", "end_time": "1.7",
     "alternatives": [{"content": "sa", "confidence": "0.8"}]}]}}


def test_punctuation_joins_previous_word():
    words = parse_words(DOC)
    assert [w.text for w in words] == ["thoda,", "sa"]
    assert words[1].i == 1


def test_frames_are_named_by_their_time():
    assert frame_name(1.5) == "000001500.jpg"


def test_job_settings_for_more_than_one_language():
    p = job_params("job1", "bucket", "work/sub/rid", "engine/x/transcript.json", ["hi-IN", "en-IN"])
    assert p["Media"]["MediaFileUri"] == "s3://bucket/work/sub/rid/audio.flac"
    assert p["OutputKey"] == "work/sub/rid/engine/x/transcript.json"
    assert p["IdentifyMultipleLanguages"] and p["LanguageOptions"] == ["hi-IN", "en-IN"]


def test_job_settings_for_a_single_language():
    p = job_params("job1", "bucket", "work/sub/rid", "engine/x/transcript.json", ["ta-IN"])
    assert p["LanguageCode"] == "ta-IN" and "IdentifyMultipleLanguages" not in p


def test_a_language_that_cannot_be_mixed_is_sent_alone():
    p = job_params("job1", "bucket", "p", "o", ["en-IN", "kn-IN"])
    assert p["LanguageCode"] == "kn-IN" and "LanguageOptions" not in p
    p = job_params("job1", "bucket", "p", "o", ["mr-IN", "hi-IN"])
    assert p["IdentifyLanguage"] and "IdentifyMultipleLanguages" not in p


@pytest.mark.parametrize("bad", [[], ["xx-XX"], ["hi-IN"] * 6])
def test_job_settings_reject_bad_languages(bad):
    with pytest.raises(ValueError):
        job_params("job1", "bucket", "work/sub/rid", "engine/x/transcript.json", bad)


def test_parses_a_real_transcribe_response():
    # Recorded from a synthetic (Amazon Polly) Hindi-English clip.
    doc = json.loads((Path(__file__).parent / "fixtures" / "transcribe.json").read_text(encoding="utf-8"))
    words = parse_words(doc)
    assert len(words) == 27 and words[2].text == unicodedata.normalize("NFC", "\u0925\u094b\u095c\u093e")
    assert [w.i for w in words] == list(range(27))
    assert all(a.start <= b.start and w.end > w.start for a, b, w in zip(words, words[1:], words))
    assert words[5].text.endswith("।")  # punctuation joined to its word
