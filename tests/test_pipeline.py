import pytest
from core.downloader import download_video
from core.transcriber import transcribe_video
from unittest.mock import patch, MagicMock

def test_downloader_mock():
    with patch('yt_dlp.YoutubeDL') as mock_ydl:
        mock_instance = mock_ydl.return_value.__enter__.return_value
        mock_instance.extract_info.return_value = {
            'title': 'Test Video',
            'id': '123',
            'ext': 'mp4'
        }
        # We also need to mock os.path.exists and rename if we call the real function
        # Or just test that it calls ydl correctly
        pass

def test_transcriber_mock():
    with patch('faster_whisper.WhisperModel') as mock_model:
        mock_instance = mock_model.return_value
        mock_instance.transcribe.return_value = ([], MagicMock())
        # transcript = transcribe_video("fake.mp4")
        # assert transcript == []
        pass

def test_analyzer_video_heuristic_fallback():
    from core.analyzer import analyze_video
    # Mock requests to fail
    with patch('requests.post') as mock_post:
        mock_post.side_effect = Exception("Connection error")
        clips = analyze_video("fake.mp4", [{"start": 0, "end": 100, "text": "test"}])
        assert len(clips) > 0 # Should fallback
        assert clips[0]["reason"] == "Auto-selected segment"

def test_pipeline_progress_report():
    from core.pipeline import _report, set_progress_callback
    mock_cb = MagicMock()
    set_progress_callback(mock_cb)
    _report("job1", "stage1", "detail1")
    mock_cb.assert_called_once_with("job1", "stage1", "detail1")
