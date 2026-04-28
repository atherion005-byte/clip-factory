import os
import subprocess

def get_ffmpeg_exe():
    """Resolve FFmpeg binary path and ensure it's in the system PATH."""
    try:
        from imageio_ffmpeg import get_ffmpeg_exe as get_imageio_ffmpeg
        exe = get_imageio_ffmpeg()
        # Add to PATH so yt-dlp and other tools can find it
        ffmpeg_dir = os.path.dirname(exe)
        if ffmpeg_dir not in os.environ["PATH"]:
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ["PATH"]
        return exe
    except ImportError:
        return "ffmpeg"

def get_ffprobe_exe():
    """Resolve ffprobe binary path."""
    # imageio_ffmpeg usually only provides ffmpeg.
    # ffprobe is often in the same directory.
    ffmpeg = get_ffmpeg_exe()
    if ffmpeg == "ffmpeg":
        return "ffprobe"
    
    ffprobe = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe")
    if os.path.exists(ffprobe):
        return ffprobe
    return "ffprobe"
