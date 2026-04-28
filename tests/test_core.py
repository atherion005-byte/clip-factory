import pytest
import os
import tempfile
import shutil
from core.analyzer import DEFAULT_MODELS, _extract_json, _validate_clip, _ensure_dimensions
from core.captioner_v2 import create_kinetic_ass, emoji_drawtext_filters, PRESETS
from core.face_tracker import FaceDetection, FaceTrack, SpeakerLayout, _cluster_faces
from core.layout_engine import plan_layout, _face_centered_crop

def test_analyzer_basics():
    assert "qwen3:8b" in DEFAULT_MODELS
    
    j1 = _extract_json('[{"start":10,"end":40,"title":"t","reason":"r","score":80}]')
    assert len(j1) == 1 and j1[0]["score"] == 80

    j2 = _extract_json('blah```json\n[{"x":1}]\n```end')
    assert len(j2) == 1

    assert _validate_clip({"start": 10, "end": 40, "score": 80})
    assert not _validate_clip({"start": 10, "end": 15, "score": 10})

    c = _ensure_dimensions({"score": 75})
    assert "dimensions" in c
    assert all(v == 75 for v in c["dimensions"].values())

def test_captioner_v2():
    with tempfile.TemporaryDirectory() as td:
        words = [
            {"word": "Money", "start": 1.0, "end": 1.5, "probability": 0.99},
            {"word": "is", "start": 1.5, "end": 1.7, "probability": 0.99},
            {"word": "power", "start": 1.7, "end": 2.2, "probability": 0.99},
        ]
        ap = os.path.join(td, "test.ass")
        ar, ev = create_kinetic_ass(words, ap, emoji_map={"money": "💰"})
        assert ar is not None
        assert os.path.exists(ap)
        with open(ap, encoding="utf-8-sig") as f:
            txt = f.read()
            assert "Pop" in txt
        assert len(ev) >= 1

def test_face_tracker_clustering():
    dets = [
        FaceDetection(0, 0.0, 0.1, 0.2, 0.2, 0.3, 0.9),
        FaceDetection(1, 0.5, 0.12, 0.22, 0.2, 0.3, 0.85),
        FaceDetection(0, 0.0, 0.7, 0.2, 0.2, 0.3, 0.9),
        FaceDetection(1, 0.5, 0.72, 0.22, 0.2, 0.3, 0.85),
    ]
    tracks = _cluster_faces(dets)
    assert len(tracks) == 2
    assert abs(tracks[0].avg_cx - 0.21) < 0.1
    assert abs(tracks[1].avg_cx - 0.81) < 0.1

def test_layout_engine():
    dets = [
        FaceDetection(0, 0.0, 0.1, 0.2, 0.2, 0.3, 0.9),
        FaceDetection(1, 0.5, 0.12, 0.22, 0.2, 0.3, 0.85),
    ]
    t1 = FaceTrack(0, dets)
    lc = SpeakerLayout(1, [t1], "center", 1920, 1080, 10.0, t1.avg_cx)
    pc = plan_layout(lc)
    assert pc.mode == "center"
    assert "crop=" in pc.filter_chain

def test_ensure_dimensions_empty():
    c = _ensure_dimensions({})
    assert "dimensions" in c
    assert len(c["dimensions"]) == 5
    assert all(v == 50 for v in c["dimensions"].values())

def test_extract_json_no_json():
    assert _extract_json("no json here") == []

def test_extract_json_markdown():
    raw = "Here is the json: ```json\n[{\"start\": 0}]\n```"
    assert len(_extract_json(raw)) == 1

def test_validate_clip_bounds():
    assert not _validate_clip({"start": -1, "end": 10})
    assert not _validate_clip({"start": 0, "end": 5}) # Too short
    assert _validate_clip({"start": 0, "end": 20, "score": 80})

def test_group_words():
    from core.captioner_v2 import _group_words
    words = [{"w": i} for i in range(10)]
    groups = _group_words(words, n=3)
    assert len(groups) == 4
    assert len(groups[0]) == 3
    assert len(groups[-1]) == 1

def test_layout_split():
    dets1 = [FaceDetection(0, 0.0, 0.1, 0.1, 0.1, 0.1, 0.9)]
    dets2 = [FaceDetection(0, 0.0, 0.8, 0.1, 0.1, 0.1, 0.9)]
    t1 = FaceTrack(0, dets1)
    t2 = FaceTrack(1, dets2)
    ls = SpeakerLayout(2, [t1, t2], "split", 1920, 1080, 10.0, 0.5)
    ps = plan_layout(ls)
    assert ps.mode == "split"
    assert "vstack" in ps.filter_chain

def test_layout_switch():
    dets1 = [FaceDetection(0, 0.0, 0.1, 0.1, 0.1, 0.1, 0.9)]
    dets2 = [FaceDetection(0, 5.0, 0.8, 0.1, 0.1, 0.1, 0.9)]
    t1 = FaceTrack(0, dets1)
    t2 = FaceTrack(1, dets2)
    lw = SpeakerLayout(2, [t1, t2], "switch", 1920, 1080, 10.0, 0.5)
    pw = plan_layout(lw)
    assert pw.mode == "switch"
    assert "overlay" in pw.filter_chain

def test_emoji_drawtext_no_font(monkeypatch):
    import os
    # Mock os.path.exists to return False for all common font paths
    monkeypatch.setattr(os.path, "exists", lambda x: False)
    from core.captioner_v2 import emoji_drawtext_filters, EmojiEvent
    ev = [EmojiEvent("🔥", 0, 1)]
    # Should fallback to "Arial" and still return filters
    filters = emoji_drawtext_filters(ev)
    assert len(filters) == 1
    assert "drawtext" in filters[0]
    assert "fontfile='Arial'" in filters[0]

def test_heuristic_fallback():
    from core.analyzer import _heuristic_fallback
    transcript = [{"start": 0, "end": 100, "text": "blah"}]
    clips = _heuristic_fallback(transcript)
    assert len(clips) == 3
    assert clips[0]["start"] == 0
    assert clips[0]["end"] == 30

def test_power_words_list():
    from core.captioner_v2 import POWER_WORDS
    assert "money" in POWER_WORDS
    assert "insane" in POWER_WORDS

def test_ass_header():
    from core.captioner_v2 import PRESETS, create_kinetic_ass
    import tempfile
    import os
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "test.ass")
        create_kinetic_ass([{"word": "X", "start": 0, "end": 1}], p)
        content = open(p).read()
        assert "Arial Black" in content # Default preset font
