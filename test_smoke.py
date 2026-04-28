import os
import sys

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

# Mock dependencies if needed for a "dry run" or use real ones
from core.downloader import download_video
# from core.transcriber import transcribe_video # This might be heavy
# from core.analyzer import analyze_transcript

def test_imports():
    print("Testing imports...")
    try:
        from core.downloader import download_video
        from core.transcriber import transcribe_video
        from core.analyzer import analyze_transcript
        from core.processor import get_face_center, extract_clip
        from core.captioner import create_ass_file
        from core.pipeline import run_pipeline
        print("✅ All imports successful.")
    except Exception as e:
        print(f"❌ Import failed: {e}")
        sys.exit(1)

def test_downloader():
    print("Testing downloader (metadata only)...")
    try:
        # Just check metadata to avoid heavy download
        import yt_dlp
        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
            info = ydl.extract_info(url, download=False)
            print(f"✅ Downloader metadata OK: {info.get('title')}")
    except Exception as e:
        print(f"❌ Downloader test failed: {e}")

if __name__ == "__main__":
    test_imports()
    test_downloader()
