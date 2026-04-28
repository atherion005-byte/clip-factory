# ⚡ ClipFactory

**Turn Any Video Into Viral Shorts with Local AI**

ClipFactory is a powerful, local-first alternative to Opus Clip and Munch. It uses advanced multi-modal AI (via Ollama) to find high-impact moments in your videos, reframes them for mobile (9:16), and adds kinetic, TikTok-style captions.

## ✨ Features

- **🧠 Smart Analysis**: Uses Qwen2/Llama3 models to identify viral segments based on hook strength, emotion, and curiosity.
- **🎬 Auto-Reframing**: Face-tracking via MediaPipe ensures the speaker is always centered. Supports split-screen and speaker switching.
- **🔥 Kinetic Captions**: Animated ASS subtitles with word-level karaoke highlighting and emoji overlays.
- **⚡ Batch Processing**: Queue multiple YouTube URLs for sequential processing.
- **🛠 Manual Trim**: Fine-tune your clips with precise start/end time controls.
- **📁 Multi-Format Export**: Generates MP4, ASS, SRT, and VTT files for every clip.
- **🔒 Private & Local**: No data leaves your machine (requires a local Ollama instance).

## 🚀 Quickstart (Docker)

1. Ensure [Ollama](https://ollama.ai/) is running on your host machine.
2. Clone this repo.
3. Run:
   ```bash
   docker-compose up --build
   ```
4. Open `http://localhost:5000` in your browser.

## 🛠 Local Development

1. Create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the API:
   ```bash
   python src/api/app.py
   ```

## 📊 Feature Matrix

| Feature | ClipFactory | Opus Clip |
|---------|-------------|-----------|
| AI Clipping | ✅ (Local) | ✅ (Cloud) |
| Kinetic Captions | ✅ | ✅ |
| Face Tracking | ✅ | ✅ |
| Split Screen | ✅ | ✅ |
| Zero Cost | ✅ | ❌ |
| Privacy | ✅ | ❌ |
| Manual Trim | ✅ | ✅ |

## ⚖️ License

MIT
