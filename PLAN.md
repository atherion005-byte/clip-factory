# ClipFactory Development Plan

## Architecture Diagram (ASCII)
```
[User Input: URL] 
      |
      v
[Downloader (yt-dlp)] -> Raw Video (.mp4)
      |
      v
[Transcriber (faster-whisper)] -> Word-level Transcript (.json)
      |
      v
[Analyzer (Ollama/LLM)] -> Viral Segment Candidates (.json)
      |
      v
[Face Tracker (MediaPipe)] -> Speaker Clusters & Positions
      |
      v
[Layout Engine (FFmpeg)] -> Reframing Filters (Center/Split/Switch)
      |
      v
[Captioner V2 (ASS)] -> Kinetic Animated Subtitles & Emoji
      |
      v
[FFmpeg Pipeline] -> Rendered Clips (.mp4)
      |
      v
[API (Flask)] <-> [UI (HTML/JS)]
```

## Bug Fixes
1.  **Path Normalization:** Replace hardcoded `D:/AI/clip-factory/` paths with relative paths or environment-aware constants in `app.py`, `pipeline.py`, and `layout_engine.py`.
2.  **FFmpeg Filter Escaping:** Improve ASS path escaping for Windows in `pipeline.py` to handle spaces and special characters.
3.  **Dependency Consolidation:** Unify FFmpeg resolution across `pipeline.py`, `text_editor.py`, and `processor.py`.
4.  **Emoji Font Portability:** Update `captioner_v2.py` to use a more robust font detection or bundle a free emoji font.
5.  **UI/Static Paths:** Fix `app.py` static folder and output serving to use relative paths.
6.  **Error Handling:** Add robust error handling for Ollama connection failures and FFmpeg subprocess crashes.

## New Features for Parity
1.  **SRT + VTT Export:** Generate standard subtitle formats alongside ASS in `outputs/`.
2.  **System Health API:** New `/api/health` endpoint checking Ollama status, FFmpeg availability, and disk space.
3.  **Metadata Generation:** LLM-powered hashtag and title generation for each clip.
4.  **Watermark Toggle:** UI-switchable "ClipFactory" watermark overlay via FFmpeg.
5.  **Batch Processing:** Support for multiple URLs in the UI, queued sequentially in the backend.
6.  **Model Configuration:** UI dropdown to switch between Ollama models via `/api/models`.
7.  **Manual Trim Handles:** Numeric start/end overrides in the UI that trigger `/api/edit`.
8.  **Virality Filter:** Client-side slider to hide low-score clips.
9.  **B-roll Placeholders:** Optional Pixabay API integration for stock b-roll overlays.

## Shipping Target
**Target:** Docker Compose + One-Click Windows Launcher.
**Justification:** Docker ensures FFmpeg, MediaPipe, and Python dependencies are isolated and consistent. A `.bat` launcher provides the "one-click" experience for local Windows users.

---
*Progress: Phase 1 Complete.*
