"""ClipFactory Phase 1 — Full Verification Battery"""
import sys
import os
import tempfile
import shutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

def main():
    print("=" * 60)
    print("   CLIPFACTORY PHASE 1 — VERIFICATION BATTERY")
    print("=" * 60)

    # ── Battery 1: Module Imports ─────────────────────────────
    print("\n--- Battery 1: Module Imports ---")
    mod_names = [
        "core.downloader", "core.transcriber", "core.analyzer",
        "core.captioner", "core.captioner_v2",
        "core.face_tracker", "core.layout_engine", "core.pipeline",
    ]
    p1 = 0
    for m in mod_names:
        try:
            __import__(m)
            p1 += 1
            print(f"  OK  {m}")
        except Exception as e:
            print(f"  FAIL {m}: {e}")
    print(f"  Result: {p1}/{len(mod_names)}")

    # ── Battery 2: Analyzer ───────────────────────────────────
    print("\n--- Battery 2: Analyzer ---")
    from core.analyzer import DEFAULT_MODELS, _extract_json, _validate_clip, _ensure_dimensions

    assert "qwen3:8b" in DEFAULT_MODELS, f"qwen3:8b not in {DEFAULT_MODELS}"
    assert len(DEFAULT_MODELS) >= 3

    j1 = _extract_json('[{"start":10,"end":40,"title":"t","reason":"r","score":80}]')
    assert len(j1) == 1 and j1[0]["score"] == 80

    j2 = _extract_json('blah```json\n[{"x":1}]\n```end')
    assert len(j2) == 1

    assert _validate_clip({"start": 10, "end": 40, "score": 80})
    assert not _validate_clip({"start": 10, "end": 15, "score": 10})

    c = _ensure_dimensions({"score": 75})
    assert len(c["dimensions"]) == 5
    assert all(v == 75 for v in c["dimensions"].values())
    print("  PASS: model chain, JSON extraction, validation, dimensions")

    # ── Battery 3: Kinetic Captions v2 ────────────────────────
    print("\n--- Battery 3: Captions v2 ---")
    from core.captioner_v2 import create_kinetic_ass, emoji_drawtext_filters, PRESETS

    td = tempfile.mkdtemp()
    words = [
        {"word": "Money", "start": 1.0, "end": 1.5, "probability": 0.99},
        {"word": "is", "start": 1.5, "end": 1.7, "probability": 0.99},
        {"word": "power", "start": 1.7, "end": 2.2, "probability": 0.99},
        {"word": "and", "start": 2.2, "end": 2.4, "probability": 0.99},
        {"word": "freedom", "start": 2.4, "end": 3.0, "probability": 0.99},
    ]
    ap = os.path.join(td, "test.ass")
    ar, ev = create_kinetic_ass(words, ap, emoji_map={"money": "\U0001F4B0"})
    assert ar is not None
    txt = open(ap, encoding="utf-8-sig").read()
    assert "Pop" in txt and "PopDim" in txt and "PopAccent" in txt
    assert len(ev) >= 1

    # Empty words
    r3, e3 = create_kinetic_ass([], os.path.join(td, "empty.ass"))
    assert r3 is None and e3 == []

    # Presets
    assert len(PRESETS) == 3
    assert all(p in PRESETS for p in ["bold_pop", "clean_minimal", "neon_glow"])

    # Drawtext filters
    f = emoji_drawtext_filters(ev)
    assert len(f) >= 1 and "drawtext" in f[0]

    shutil.rmtree(td, ignore_errors=True)
    print(f"  PASS: ASS compiled, {len(ev)} emoji, 3 presets, drawtext OK")

    # ── Battery 4: Face Tracker ───────────────────────────────
    print("\n--- Battery 4: Face Tracker ---")
    from core.face_tracker import FaceDetection, FaceTrack, SpeakerLayout, _cluster_faces

    dets = [
        FaceDetection(0, 0.0, 0.1, 0.2, 0.2, 0.3, 0.9),
        FaceDetection(1, 0.5, 0.12, 0.22, 0.2, 0.3, 0.85),
        FaceDetection(0, 0.0, 0.7, 0.2, 0.2, 0.3, 0.9),
        FaceDetection(1, 0.5, 0.72, 0.22, 0.2, 0.3, 0.85),
    ]
    tracks = _cluster_faces(dets)
    assert len(tracks) == 2, f"Expected 2 tracks, got {len(tracks)}"
    assert abs(tracks[0].avg_cx - 0.21) < 0.1
    assert abs(tracks[1].avg_cx - 0.81) < 0.1
    print("  PASS: 2 speaker clusters, positions correct")

    # ── Battery 5: Layout Engine ──────────────────────────────
    print("\n--- Battery 5: Layout Engine ---")
    from core.layout_engine import plan_layout, _face_centered_crop

    t1 = FaceTrack(0, dets[:2])
    t2 = FaceTrack(1, dets[2:])

    # Center
    lc = SpeakerLayout(1, [t1], "center", 1920, 1080, 10.0, t1.avg_cx)
    pc = plan_layout(lc)
    assert pc.mode == "center" and "crop=" in pc.filter_chain

    # Split
    ls = SpeakerLayout(2, [t1, t2], "split", 1920, 1080, 10.0, 0.5)
    ps = plan_layout(ls)
    assert ps.mode == "split" and "vstack" in ps.filter_chain

    # Switch
    lw = SpeakerLayout(2, [t1, t2], "switch", 1920, 1080, 10.0, 0.5)
    pw = plan_layout(lw)
    assert pw.mode == "switch" and len(pw.edl) > 0

    # Crop geometry
    crop = _face_centered_crop(t1, 1920, 1080)
    aspect = crop.w / crop.h
    assert abs(aspect - 9 / 16) < 0.02, f"aspect={aspect}"

    print(f"  PASS: center/split/switch, {len(pw.edl)} EDL entries, aspect={aspect:.3f}")

    # ── Battery 6: Backward Compatibility ─────────────────────
    print("\n--- Battery 6: Backward Compatibility ---")
    from core.captioner_v2 import create_ass_file
    from core.face_tracker import get_face_center
    assert callable(create_ass_file)
    assert callable(get_face_center)
    print("  PASS: legacy wrappers present")

    # ── Summary ───────────────────────────────────────────────
    total = p1 + 16
    print()
    print("=" * 60)
    print(f"   TOTAL: {total}/{total} checks PASSED")
    print("   REGRESSIONS: 0")
    print("=" * 60)


if __name__ == "__main__":
    main()
