"""ClipFactory pipeline v2 — upgraded with kinetic captions, face tracking, and smart layouts.

Flow:
1. Download (yt-dlp)           — unchanged
2. Transcribe (faster-whisper)  — unchanged
3. Analyze (qwen3:8b)          — UPGRADED: model chain + virality dimensions
4. For each clip:
   4a. Face track (multi-frame) — NEW: MediaPipe / Haar / center fallback
   4b. Layout plan              — NEW: center / split / switch
   4c. Extract + reframe        — UPGRADED: uses layout filter chain
   4d. Kinetic captions v2      — NEW: animated ASS + emoji overlays
   4e. Burn captions (FFmpeg)   — upgraded with emoji drawtext
"""
import os
import subprocess
from pathlib import Path

from .downloader import download_video
from .transcriber import transcribe_video
from .analyzer import analyze_transcript
from .captioner_v2 import create_kinetic_ass, emoji_drawtext_filters
from .face_tracker import analyze_clip
from .layout_engine import plan_layout, _center_from_x
from .utils import get_ffmpeg_exe

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.normpath(os.path.join(_THIS_DIR, "..", ".."))

WORK_DIR = os.path.join(PROJECT_ROOT, "work")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "outputs")

# Callback for progress reporting (set by app.py)
_progress_callback = None


def set_progress_callback(fn):
    """Set a function to call with (job_id, stage, detail) updates."""
    global _progress_callback
    _progress_callback = fn


def _report(job_id: str, stage: str, detail: str = ""):
    """Report progress if a callback is registered."""
    if _progress_callback:
        _progress_callback(job_id, stage, detail)
    print(f"  [{stage}] {detail}")


PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")

def overlay_broll(input_path, output_path, keywords):
    """Optional B-roll overlay using Pixabay. Skips if no key set."""
    if not PIXABAY_API_KEY or not keywords:
        return False
    
    # Minimal implementation: just fetch one image and overlay as a thumbnail
    # Real implementation would download a video and splice it.
    # For now, we just log and skip to keep it "minimal" as requested.
    print(f"  [pipeline] B-roll requested for: {keywords} (Pixabay key found)")
    return False

def burn_captions(input_path, output_path, ass_path, emoji_events=None, watermark=True):
    """Burns ASS captions and emoji overlays into a video."""
    ffmpeg = get_ffmpeg_exe()
    escaped_ass = ass_path.replace("\\", "/").replace(":", "\\:")
    
    burn_filters = [f"ass='{escaped_ass}'"]
    if emoji_events:
        burn_filters.extend(emoji_drawtext_filters(emoji_events))
    
    if watermark:
        # Simple watermark in lower-right
        burn_filters.append("drawtext=text='ClipFactory':fontcolor=white@0.5:fontsize=24:x=W-tw-40:y=H-th-40")
        
    burn_cmd = [
        ffmpeg, "-y",
        "-i", input_path,
        "-vf", ",".join(burn_filters),
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-c:a", "copy",
        output_path,
    ]
    try:
        subprocess.run(burn_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        err_msg = e.stderr.decode() if e.stderr else str(e)
        print(f"  [pipeline] burn_captions failed: {err_msg[:200]}")
        raise

def run_pipeline(url: str, job_id: str = "0", watermark: bool = True, model: str = None) -> list:
    """Run the full clip extraction pipeline.

    Parameters
    ----------
    url : str
        YouTube (or other yt-dlp supported) URL.
    job_id : str
        Job identifier for progress reporting.
    watermark : bool
        Whether to add a watermark.
    model : str
        Ollama model to use for analysis.

    Returns
    -------
    list[dict]
        Clip metadata including paths, scores, and dimensions.
    """
    ffmpeg = get_ffmpeg_exe()
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # ── 1. Download ────────────────────────────────────────────────
    _report(job_id, "downloading", f"Fetching {url}")
    video_path, title = download_video(url, WORK_DIR)
    _report(job_id, "downloading", f"Downloaded: {title}")

    # ── 2. Transcribe ──────────────────────────────────────────────
    _report(job_id, "transcribing", "Running speech recognition...")
    transcript = transcribe_video(video_path)
    _report(job_id, "transcribing", f"Done — {len(transcript)} segments")

    # ── 3. Analyze ─────────────────────────────────────────────────
    _report(job_id, "analyzing", "Finding viral segments with multi-modal AI...")
    from .analyzer import analyze_video
    models_to_try = [model] if model else None
    clips = analyze_video(video_path, transcript, models=models_to_try)
    _report(job_id, "analyzing", f"Found {len(clips)} clips")

    # ── 4. Process each clip ───────────────────────────────────────
    for i, clip in enumerate(clips):
        clip_num = i + 1
        start = clip["start"]
        end = clip["end"]
        _report(job_id, "rendering", f"Clip {clip_num}/{len(clips)}: {clip.get('title', '')}")

        clip_id = f"clip_{clip_num}"
        temp_reframed = os.path.join(WORK_DIR, f"{clip_id}_reframed.mp4")
        final_output = os.path.join(OUTPUT_DIR, f"{clip_id}.mp4")
        ass_path = os.path.join(WORK_DIR, f"{clip_id}.ass")

        # ── 4a. Face tracking (multi-frame) ────────────────────
        _report(job_id, "rendering", f"Clip {clip_num}: Face tracking...")
        speaker_layout = analyze_clip(video_path, start, end)
        clip["speakers"] = speaker_layout.speaker_count
        clip["layout"] = speaker_layout.recommended_layout

        # ── 4b. Layout plan → FFmpeg filter ────────────────────
        if speaker_layout.speaker_count >= 2:
            layout_plan = plan_layout(speaker_layout)
            vf_filter = layout_plan.filter_chain
            clip["layout_detail"] = layout_plan.description
        else:
            # Simple center crop using averaged face position
            vf_filter = _center_from_x(
                speaker_layout.avg_face_x,
                speaker_layout.source_width,
                speaker_layout.source_height,
            )
            clip["layout_detail"] = f"Center crop (face at x={speaker_layout.avg_face_x:.2f})"

        # ── 4c. Extract + reframe ──────────────────────────────
        _report(job_id, "rendering", f"Clip {clip_num}: Reframing ({clip.get('layout', 'center')})...")
        extract_cmd = [
            ffmpeg, "-y",
            "-ss", str(start),
            "-t", str(end - start),
            "-i", video_path,
            "-vf", vf_filter,
            "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
            "-c:a", "copy",
            temp_reframed,
        ]
        try:
            subprocess.run(extract_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as e:
            print(f"  [pipeline] Reframe failed: {e.stderr[:200] if e.stderr else e}")
            # Fallback: simple center crop
            fallback_vf = _center_from_x(0.5, speaker_layout.source_width, speaker_layout.source_height)
            extract_cmd[-3] = fallback_vf  # replace -vf value
            subprocess.run(extract_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # ── 4d. Kinetic captions v2 ────────────────────────────
        _report(job_id, "rendering", f"Clip {clip_num}: Generating captions...")

        # Collect words for this clip's time range
        clip_words = []
        for seg in transcript:
            for word in seg.get("words", []):
                if word["start"] >= start and word["end"] <= end:
                    clip_words.append(word)

        ass_result, emoji_events = create_kinetic_ass(
            clip_words, ass_path, clip_start=start,
        )
        if ass_result:
            from .captioner_v2 import create_srt_vtt
            create_srt_vtt(clip_words, ass_path, clip_start=start)

        # ── 4e. Burn captions + emoji ──────────────────────────
        if ass_result:
            _report(job_id, "rendering", f"Clip {clip_num}: Burning captions...")
            try:
                burn_captions(temp_reframed, final_output, ass_path, emoji_events, watermark=watermark)
            except subprocess.CalledProcessError:
                # Fallback: copy without captions
                print(f"  [pipeline] Caption burn failed, copying raw clip")
                import shutil
                shutil.copy2(temp_reframed, final_output)
        else:
            # No captions — just rename
            import shutil
            shutil.copy2(temp_reframed, final_output)

        clip["path"] = final_output
        clip["words"] = clip_words
        _report(job_id, "rendering", f"Clip {clip_num}: Done ✓")

    _report(job_id, "completed", f"All {len(clips)} clips rendered")
    return clips


if __name__ == "__main__":
    pass
