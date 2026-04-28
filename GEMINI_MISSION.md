# MISSION: Ship ClipFactory — A Public, Production-Grade Opus Clip Clone

You are the lead engineer. You have YOLO mode (full tool autonomy). Do not ask the user for anything until either (a) you have a concrete quality-check artifact to demonstrate, or (b) the whole project is shipped. Make decisions, write code, run commands, fix what breaks. Keep going.

---

## Current Repo State (verified audit)

Path: `d:\AI\clip-factory`

Layout (already implemented):
- `src/core/downloader.py` — yt-dlp wrapper (caches by video id)
- `src/core/transcriber.py` — faster-whisper (CUDA→CPU fallback)
- `src/core/analyzer.py` — Ollama LLM viral segmenter (model chain qwen3:8b → llama3.2-vision → qwen2.5), 5-dimension virality scoring, frame extraction every 5s, JSON repair, heuristic fallback
- `src/core/face_tracker.py` — MediaPipe + Haar fallback, spatial clustering → SpeakerLayout
- `src/core/layout_engine.py` — center / split / switch FFmpeg filter chains, 1080×1920
- `src/core/captioner_v2.py` — Kinetic ASS captions, 3 presets (bold_pop, clean_minimal, neon_glow), power-word bounce, emoji drawtext events
- `src/core/text_editor.py` — word-level transcript→re-cut via FFmpeg select filter
- `src/core/pipeline.py` — orchestrator with progress callbacks
- `src/api/app.py` — Flask, endpoints `/api/process`, `/api/job/<id>`, `/api/edit`, serves `ui/index.html`
- `ui/index.html` — vanilla HTML/CSS/JS dashboard, 5-stage pipeline tracker, Chart.js radar of virality dims
- `test_smoke.py` (basic imports) and `test_phase1.py` (24-check verification)
- `START_CLIPFACTORY.bat` launcher
- `.venv/` exists (Python 3.11)
- 12 sample output clips already in `outputs/`

## Known Bugs / Gaps (fix these)

1. **Missing requirements.txt / pyproject.toml** — dependencies are implicit. Create one. Pin versions.
2. **Hardcoded absolute paths** `D:/AI/clip-factory/...` in `pipeline.py` and `api/app.py`. Replace with paths derived from `__file__` + env-overridable config.
3. **`pipeline.py` reframe-fallback bug** — when the first FFmpeg run fails, the code does `extract_cmd[-3] = fallback_vf` to swap the `-vf` value, but the actual `-vf` value is at index `-9` (since `-vf <filter> -c:v libx264 -crf 18 -preset veryfast -c:a copy temp_reframed`). Verify and fix the index, or rebuild the command.
4. **`_progress_callback` is a module-level global** in `pipeline.py` — concurrent jobs race. Make it a per-job mechanism (queue or pass callback into `run_pipeline`).
5. **`api/app.py` job ids** are `str(len(JOBS)+1)` — race condition under load. Use `uuid.uuid4().hex`.
6. **`api/app.py` `data = request.json`** — will 500 if no body. Use `request.get_json(silent=True) or {}`.
7. **`text_editor.update_transcript_timestamps`** — `total_kept_before` is reset per word and only accumulates when the word is NOT in the current interval; the inner loop `break`s early so the cumulative offset is wrong for words in the second+ intervals. Audit + fix.
8. **`captioner_v2`** — `_ass_color` is defined but unused; `dim_alpha` interpolation in PopDim style assumes hex order — verify ASS color format is `&HAABBGGRR`.
9. **`face_tracker.analyze_clip`** — when MediaPipe is available it constructs `mp.tasks.vision.FaceDetector` with `model_asset_path=None` which will fail; either ship a model or skip MediaPipe path when no asset is present and rely on Haar.
10. **`extra_model_paths.yaml` / Ollama dependency** — not validated at startup. Add a healthcheck endpoint and a startup warning if Ollama isn't reachable.
11. **No CORS origin restrictions / no auth** on the API — fine for local, but document it.
12. **No tests for**: pipeline integration, text_editor, api routes, face_tracker fallbacks.
13. **No CI / no lint config / no Dockerfile / no deploy artifact** for "shipping to the public."
14. **Parity gaps vs Opus Clip**: B-roll/stock overlays, multiple subtitle export formats (SRT/VTT), batch URL processing, model-switcher in UI, clip-trim handles, virality-threshold filter, branded watermark toggle, hashtag/title generator.

## Mandate — execute in this order

### Phase 1 — PLAN
Read the entire `src/` tree. Produce a one-page `PLAN.md` in repo root summarizing:
- Architecture diagram (ASCII)
- The exact list of bugs you will fix (with file:line)
- The exact list of new features you will add for parity
- The shipping target (Docker image + one-click installer + hosted demo OR a downloadable Windows zip — pick the most realistic for a local-AI app and justify in 2 lines)

### Phase 2 — DEBUG
Fix every bug listed above. For each fix, run `python test_phase1.py` and `python test_smoke.py` to confirm no regression. Use the existing `.venv` (`d:\AI\clip-factory\.venv\Scripts\python.exe`). If a dependency is missing, install it into `.venv` with that python's `-m pip install`.

### Phase 3 — TEST
- Generate `requirements.txt` with pinned versions (introspect `.venv` via `pip freeze`).
- Add `pytest` and convert `test_phase1.py` + `test_smoke.py` into proper pytest tests under `tests/`.
- Add new pytest modules for: `text_editor`, `layout_engine` filter syntax, `captioner_v2` ASS validity (parse with regex, check time format), `api/app.py` (use Flask test client; mock `run_pipeline`).
- Target: `pytest -q` returns 0 with at least 30 tests passing.

### Phase 4 — IMPLEMENT (parity + ship)
Add these features (smallest-first):
1. SRT + VTT subtitle export alongside ASS in `outputs/`.
2. `/api/health` endpoint (checks Ollama reachable, FFmpeg present, disk space).
3. Hashtag + title generator (reuse Ollama call, append to clip metadata, surface in UI).
4. Watermark toggle in UI (drawtext "ClipFactory" lower-right, opt-out).
5. Batch URL input in UI (textarea, one per line; backend queues sequentially).
6. Model-switcher dropdown in UI (lists `ollama list` output via new `/api/models` endpoint).
7. Clip trim handles in UI (numeric start/end inputs that POST to `/api/edit` with manual intervals).
8. Virality threshold slider (filter clip cards client-side).
9. B-roll: optional overlay of stock thumbnails. Implement minimally — pick a free source like `https://pixabay.com/api` and skip if no key set. Document.

Then ship:
- Write a `Dockerfile` (python:3.11-slim, install ffmpeg, copy `src/` + `ui/`, expose 5000, run Flask via gunicorn). Note Ollama is external — point to a sidecar or `host.docker.internal:11434` via env var `OLLAMA_URL`.
- Write `docker-compose.yml` that runs ClipFactory + Ollama + a volume for `outputs/`.
- Write a polished `README.md` with: hero pitch, screenshot placeholder, 1-command quickstart (`docker compose up`), local dev quickstart, feature matrix vs Opus Clip, and a "deploy to Fly.io / Railway / Render" section.
- Add a `LICENSE` (MIT).
- Add a `.gitignore` (Python, venv, node, outputs/, work/, .env).
- Add GitHub Actions workflow `.github/workflows/ci.yml` running pytest on push.
- Initialize git if not already, commit with a clean message, and STOP before pushing — at the final quality-check moment, ask the user for the GitHub remote URL and whether to push.

### Quality-check moments (these are the ONLY times you may pause for input)
- After Phase 1 PLAN.md is written → ping user with the plan and proceed by default after a one-line summary unless they object.
- Before `git push` to a public remote → ask for the remote URL + confirmation.
- When work is fully done → summarize.

Everything else: just do it. Pick reasonable defaults. Fix what's broken. Move forward.

## Environment Notes

- Python: `d:\AI\clip-factory\.venv\Scripts\python.exe`
- FFmpeg: bundled via `imageio_ffmpeg` (already a dep)
- Ollama: assumed at `http://localhost:11434` — if missing, the analyzer falls back to heuristic split. Don't block on it.
- OS: Windows (PowerShell 5.1). Use Windows-friendly paths in shell commands, but make code cross-platform via `pathlib`.
- Existing models on this machine: check `ollama list` and adjust `DEFAULT_MODELS` in `analyzer.py` to start with whatever vision-capable model is actually present.

## Output discipline

- After each phase, emit a `PROGRESS.md` line like `Phase 2: 11/14 bugs fixed, regression suite green`.
- Don't ask permission for individual file edits, package installs, or test runs.
- When you finish: print a SHIPPED summary and stop.

GO.
