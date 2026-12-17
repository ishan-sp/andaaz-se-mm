from andaaz.transcript import frame_name, frame_times, parse_words, window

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


def test_window_pads_and_clips():
    assert window(parse_words(DOC), 0, 1, duration=4.0) == (0.0, 4.0)


def test_frames_snap_to_half_seconds():
    assert frame_times(0, 2, n=3) == [0.0, 1.0, 2.0]
    assert frame_name(1.5) == "000001500.jpg"
