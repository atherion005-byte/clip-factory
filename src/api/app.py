"""ClipFactory API — Flask server with real-time progress tracking.

Endpoints:
- POST /api/process       — Start a new clipping job
- GET  /api/job/<job_id>  — Get job status, stage, and clips
- GET  /outputs/<file>    — Serve finished MP4 files
"""
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import threading
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.normpath(os.path.join(_THIS_DIR, "..", ".."))
sys.path.append(os.path.join(PROJECT_ROOT, "src"))

from core.pipeline import run_pipeline, set_progress_callback, WORK_DIR, OUTPUT_DIR
try:
    from core.text_editor import edit_video_by_transcript, update_transcript_timestamps
    _HAS_EDITOR = True
except ImportError:
    _HAS_EDITOR = False
from core.captioner_v2 import create_kinetic_ass

UI_DIR = os.path.join(PROJECT_ROOT, "ui")

app = Flask(__name__, static_folder=None)
CORS(app)

JOBS = {}


def _progress_handler(job_id, stage, detail=""):
    """Update job status with current processing stage."""
    if job_id in JOBS:
        JOBS[job_id]["stage"] = stage
        JOBS[job_id]["stage_detail"] = detail


# Register the progress callback
set_progress_callback(_progress_handler)


@app.route("/api/health", methods=["GET"])
def health():
    import shutil
    import requests
    from core.utils import get_ffmpeg_exe
    
    # Check FFmpeg
    ffmpeg_ok = False
    try:
        subprocess.run([get_ffmpeg_exe(), "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ffmpeg_ok = True
    except:
        pass
        
    # Check Ollama
    ollama_ok = False
    from core.analyzer import OLLAMA_URL
    try:
        requests.get(OLLAMA_URL.replace("/generate", "/tags"), timeout=2)
        ollama_ok = True
    except:
        pass
        
    # Check disk space
    total, used, free = shutil.disk_usage(PROJECT_ROOT)
    
    return jsonify({
        "status": "ok" if (ffmpeg_ok and ollama_ok) else "partial",
        "ffmpeg": "present" if ffmpeg_ok else "missing",
        "ollama": "reachable" if ollama_ok else "unreachable",
        "disk_free_gb": round(free / (1024**3), 2),
        "project_root": PROJECT_ROOT
    })


@app.route("/api/models", methods=["GET"])
def list_models():
    import requests
    from core.analyzer import OLLAMA_URL
    try:
        resp = requests.get(OLLAMA_URL.replace("/generate", "/tags"), timeout=2)
        if resp.status_code == 200:
            models = [m["name"] for m in resp.json().get("models", [])]
            return jsonify({"models": models})
    except:
        pass
    
    from core.analyzer import DEFAULT_MODELS
    return jsonify({"models": DEFAULT_MODELS, "warning": "Ollama unreachable, showing defaults"})


@app.route("/api/process", methods=["POST"])
def process():
    data = request.json
    url = data.get("url")
    watermark = data.get("watermark", True)
    model = data.get("model")
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    job_id = str(len(JOBS) + 1)
    JOBS[job_id] = {
        "status": "processing",
        "stage": "starting",
        "stage_detail": "",
        "url": url,
        "watermark": watermark,
        "model": model,
        "clips": [],
    }

    def background_task():
        try:
            # We need to update run_pipeline to accept model
            from core.pipeline import run_pipeline
            clips = run_pipeline(url, job_id=job_id, watermark=watermark, model=model)
            JOBS[job_id]["status"] = "completed"
            JOBS[job_id]["stage"] = "completed"
            JOBS[job_id]["clips"] = clips
        except Exception as e:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["stage"] = "failed"
            JOBS[job_id]["error"] = str(e)
            print(f"Job {job_id} failed: {e}")

    threading.Thread(target=background_task, daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/job/<job_id>", methods=["GET"])
def get_job(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.route("/api/edit", methods=["POST"])
def edit():
    if not _HAS_EDITOR:
        return jsonify({"error": "Text editor module not available"}), 501
    data = request.json
    job_id = data.get("job_id")
    clip_index = data.get("clip_index")
    kept_word_indices = data.get("kept_word_indices")
    manual_start = data.get("start")
    manual_end = data.get("end")

    if not job_id or clip_index is None:
        return jsonify({"error": "Missing job_id or clip_index"}), 400

    job = JOBS.get(job_id)
    if not job or clip_index >= len(job["clips"]):
        return jsonify({"error": "Job or clip not found"}), 404

    clip = job["clips"][clip_index]
    original_words = clip.get("words", [])
    clip_start = clip.get("start", 0)

    keep_intervals = []
    kept_words = []

    if manual_start is not None and manual_end is not None:
        keep_intervals = [(float(manual_start), float(manual_end))]
        kept_words = [w for w in original_words if w["start"] >= float(manual_start) and w["end"] <= float(manual_end)]
    elif kept_word_indices is not None:
        kept_words = [original_words[i] for i in kept_word_indices]
        if not kept_words:
            return jsonify({"error": "No words kept"}), 400
        start = kept_words[0]["start"]
        prev_end = kept_words[0]["end"]
        for i in range(1, len(kept_words)):
            if kept_words[i]["start"] - prev_end > 0.1:
                keep_intervals.append((start, prev_end))
                start = kept_words[i]["start"]
            prev_end = kept_words[i]["end"]
        keep_intervals.append((start, prev_end))
    else:
        return jsonify({"error": "Missing editing parameters"}), 400

    clip_num = clip_index + 1
    reframed_input = os.path.join(WORK_DIR, f"clip_{clip_num}_reframed.mp4")
    edited_video = os.path.join(WORK_DIR, f"clip_{clip_num}_edited.mp4")
    final_output = os.path.join(OUTPUT_DIR, f"clip_{clip_num}_edited.mp4")
    ass_path = os.path.join(WORK_DIR, f"clip_{clip_num}_edited.ass")

    relative_intervals = [(s - clip_start, e - clip_start) for s, e in keep_intervals]

    success = edit_video_by_transcript(reframed_input, edited_video, relative_intervals)
    if not success:
        return jsonify({"error": "Video edit failed"}), 500

    rel_words = []
    for w in kept_words:
        new_w = w.copy()
        new_w["start"] -= clip_start
        new_w["end"] -= clip_start
        rel_words.append(new_w)
        
    updated_words = update_transcript_timestamps(rel_words, relative_intervals)

    ass_result, emoji_events = create_kinetic_ass(updated_words, ass_path, clip_start=0.0)
    
    if ass_result:
        from core.pipeline import burn_captions
        burn_captions(edited_video, final_output, ass_path, emoji_events)
        from core.captioner_v2 import create_srt_vtt
        create_srt_vtt(updated_words, ass_path, clip_start=0.0)
    else:
        import shutil
        shutil.copy2(edited_video, final_output)

    clip["path"] = final_output
    clip["words"] = updated_words
    
    return jsonify({
        "status": "success",
        "new_path": f"/outputs/{os.path.basename(final_output)}",
        "updated_words": updated_words
    })


@app.route("/")
def serve_dashboard():
    return send_from_directory(UI_DIR, "index.html")


@app.route("/outputs/<path:filename>")
def serve_output(filename):
    return send_from_directory(OUTPUT_DIR, filename)


if __name__ == "__main__":
    print("ClipFactory API starting on http://localhost:5000")
    app.run(port=5000, debug=False)
