import pytest
import os
from core.utils import get_ffmpeg_exe, get_ffprobe_exe

def test_ffmpeg_resolution():
    exe = get_ffmpeg_exe()
    assert exe is not None
    assert "ffmpeg" in exe.lower()

def test_ffprobe_resolution():
    exe = get_ffprobe_exe()
    assert exe is not None
    assert "ffprobe" in exe.lower()
