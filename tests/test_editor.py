import pytest
import os
import tempfile
from core.captioner_v2 import create_kinetic_ass, _ass_time

def test_ass_time_format():
    assert _ass_time(0) == "0:00:00.00"
    assert _ass_time(61.5) == "0:01:01.50"
    assert _ass_time(3661.05) == "1:01:01.05"

def test_kinetic_ass_validity():
    with tempfile.TemporaryDirectory() as td:
        words = [
            {"word": "Test", "start": 0.0, "end": 1.0, "probability": 0.9}
        ]
        ass_path = os.path.join(td, "valid.ass")
        create_kinetic_ass(words, ass_path)
        
        with open(ass_path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
            assert any("[Script Info]" in l for l in lines)
            assert any("[V4+ Styles]" in l for l in lines)
            assert any("[Events]" in l for l in lines)
            assert any("Dialogue:" in l for l in lines)

def test_text_editor_intervals():
    from core.text_editor import update_transcript_timestamps
    words = [
        {"word": "A", "start": 1.0, "end": 2.0},
        {"word": "B", "start": 3.0, "end": 4.0},
        {"word": "C", "start": 5.0, "end": 6.0},
    ]
    # Keep A and C, skip B
    keep_intervals = [(1.0, 2.0), (5.0, 6.0)]
    new_words = update_transcript_timestamps(words, keep_intervals)
    
    assert len(new_words) == 2
    assert new_words[0]["word"] == "A"
    assert new_words[0]["start"] == 0.0
    assert new_words[0]["end"] == 1.0
    assert new_words[1]["word"] == "C"
    assert new_words[1]["start"] == 1.0
    assert new_words[1]["end"] == 2.0
