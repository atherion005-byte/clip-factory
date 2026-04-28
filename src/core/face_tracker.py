"""Multi-frame face tracker for smart reframing.

Ported from video-factory/factory/face_detector.py and adapted for
ClipFactory's clip-oriented workflow.

Uses MediaPipe Face Detection to:
1. Sample frames across a clip's duration (not just one midpoint frame)
2. Detect face bounding boxes per frame
3. Cluster faces into persistent speaker IDs via spatial proximity
4. Return a SpeakerLayout recommendation (center / split / switch)

Falls back gracefully: MediaPipe → OpenCV Haar → dead center.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from .utils import get_ffmpeg_exe, get_ffprobe_exe

# ── MediaPipe availability ─────────────────────────────────────────────
try:
    import mediapipe as mp
    _HAS_MEDIAPIPE = True
except ImportError:
    mp = None  # type: ignore
    _HAS_MEDIAPIPE = False

# ── OpenCV fallback ────────────────────────────────────────────────────
try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    cv2 = None  # type: ignore
    _HAS_CV2 = False


# ── Data classes ───────────────────────────────────────────────────────
@dataclass
class FaceDetection:
    """A single face detected in a single frame."""
    frame_idx: int
    time_s: float
    x: float       # normalized 0-1 (left edge)
    y: float       # normalized 0-1 (top edge)
    w: float       # normalized width
    h: float       # normalized height
    confidence: float = 0.0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class FaceTrack:
    """A persistent speaker identified across multiple frames."""
    speaker_id: int
    detections: List[FaceDetection] = field(default_factory=list)

    @property
    def avg_cx(self) -> float:
        if not self.detections:
            return 0.5
        return sum(d.cx for d in self.detections) / len(self.detections)

    @property
    def avg_cy(self) -> float:
        if not self.detections:
            return 0.5
        return sum(d.cy for d in self.detections) / len(self.detections)

    @property
    def avg_bbox(self) -> Tuple[float, float, float, float]:
        if not self.detections:
            return (0.25, 0.1, 0.5, 0.6)
        return (
            sum(d.x for d in self.detections) / len(self.detections),
            sum(d.y for d in self.detections) / len(self.detections),
            sum(d.w for d in self.detections) / len(self.detections),
            sum(d.h for d in self.detections) / len(self.detections),
        )


@dataclass
class SpeakerLayout:
    """Result of face detection analysis."""
    speaker_count: int
    tracks: List[FaceTrack]
    recommended_layout: str  # "center" | "split" | "switch"
    source_width: int = 0
    source_height: int = 0
    duration_s: float = 0.0
    avg_face_x: float = 0.5  # average face center x (normalized)


# ── Frame extraction ───────────────────────────────────────────────────
def _extract_frames(
    video_path: str,
    start_s: float,
    end_s: float,
    sample_rate: float = 2.0,
    max_frames: int = 30,
) -> List[Tuple[str, float]]:
    """Extract frames from a clip segment at the given sample rate."""
    tmpdir = tempfile.mkdtemp(prefix="cf_faces_")
    out_pattern = os.path.join(tmpdir, "frame_%04d.jpg")
    duration = end_s - start_s

    cmd = [
        get_ffmpeg_exe(), "-y",
        "-ss", f"{start_s:.3f}",
        "-t", f"{duration:.3f}",
        "-i", video_path,
        "-vf", f"fps={sample_rate}",
        "-frames:v", str(max_frames),
        "-q:v", "3",
        out_pattern,
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"  [face_tracker] Frame extraction failed: {e}")
        return []

    frames = []
    for i, fp in enumerate(sorted(Path(tmpdir).glob("frame_*.jpg"))):
        frames.append((str(fp), start_s + i / sample_rate))
    return frames


# ── MediaPipe detection ────────────────────────────────────────────────
def _detect_mediapipe(frame_path: str, frame_idx: int, time_s: float, detector) -> List[FaceDetection]:
    """Run MediaPipe face detection on a single frame."""
    try:
        img = cv2.imread(frame_path)
        if img is None:
            return []
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = detector.detect(mp_image)

        faces = []
        h, w = img.shape[:2]
        for det in result.detections:
            bb = det.bounding_box
            faces.append(FaceDetection(
                frame_idx=frame_idx,
                time_s=time_s,
                x=bb.origin_x / w,
                y=bb.origin_y / h,
                w=bb.width / w,
                h=bb.height / h,
                confidence=det.categories[0].score if det.categories else 0.0,
            ))
        return faces
    except Exception as e:
        return []


# ── Haar cascade fallback ──────────────────────────────────────────────
def _detect_haar(frame_path: str, frame_idx: int, time_s: float) -> List[FaceDetection]:
    """OpenCV Haar cascade face detection (fallback)."""
    if not _HAS_CV2:
        return []
    try:
        img = cv2.imread(frame_path)
        if img is None:
            return []
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces_raw = cascade.detectMultiScale(gray, 1.1, 4)

        faces = []
        h, w = img.shape[:2]
        for (fx, fy, fw, fh) in faces_raw:
            faces.append(FaceDetection(
                frame_idx=frame_idx,
                time_s=time_s,
                x=fx / w,
                y=fy / h,
                w=fw / w,
                h=fh / h,
                confidence=0.7,
            ))
        return faces
    except Exception:
        return []


# ── Spatial clustering ─────────────────────────────────────────────────
def _cluster_faces(
    all_detections: List[FaceDetection],
    distance_threshold: float = 0.15,
) -> List[FaceTrack]:
    """Simple spatial clustering by centroid proximity."""
    tracks: List[FaceTrack] = []

    for det in all_detections:
        best_track: Optional[FaceTrack] = None
        best_dist = float("inf")
        for track in tracks:
            dist = ((track.avg_cx - det.cx) ** 2 + (track.avg_cy - det.cy) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best_track = track
        if best_track and best_dist < distance_threshold:
            best_track.detections.append(det)
        else:
            tracks.append(FaceTrack(speaker_id=len(tracks), detections=[det]))

    # Filter noise: tracks with fewer than 2 detections
    tracks = [t for t in tracks if len(t.detections) >= 2]
    for i, t in enumerate(tracks):
        t.speaker_id = i
    return tracks


# ── Video probe ────────────────────────────────────────────────────────
def _probe_dimensions(video_path: str) -> Tuple[int, int]:
    """Get video width and height via ffprobe or ffmpeg."""
    try:
        result = subprocess.run(
            [get_ffprobe_exe(), "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0",
             video_path],
            capture_output=True, text=True,
        )
        w, h = map(int, result.stdout.strip().split("x"))
        return w, h
    except Exception:
        return 1920, 1080


# ── Main API ───────────────────────────────────────────────────────────
def analyze_clip(
    video_path: str,
    start_s: float,
    end_s: float,
    sample_rate: float = 2.0,
    max_frames: int = 30,
) -> SpeakerLayout:
    """Analyze a clip segment for faces and recommend a layout.

    Parameters
    ----------
    video_path : str
        Source video file.
    start_s, end_s : float
        Clip boundaries in seconds.
    sample_rate : float
        Frames per second to sample.
    max_frames : int
        Cap on frames to analyze.

    Returns
    -------
    SpeakerLayout with speaker count, tracks, layout recommendation,
    and average face x-position for simple crop centering.
    """
    w, h = _probe_dimensions(video_path)
    duration = end_s - start_s

    # Extract frames
    frames = _extract_frames(video_path, start_s, end_s, sample_rate, max_frames)
    if not frames:
        return SpeakerLayout(0, [], "center", w, h, duration, 0.5)

    # Detect faces with MediaPipe (preferred) or Haar (fallback)
    all_detections: List[FaceDetection] = []

    if _HAS_MEDIAPIPE and _HAS_CV2:
        print("  [face_tracker] Using MediaPipe face detection")
        base_options = mp.tasks.BaseOptions(model_asset_path=None)
        options = mp.tasks.vision.FaceDetectorOptions(
            base_options=base_options,
            min_detection_confidence=0.5,
        )
        detector = mp.tasks.vision.FaceDetector.create_from_options(options)
        for i, (fp, ts) in enumerate(frames):
            dets = _detect_mediapipe(fp, i, ts, detector)
            all_detections.extend(dets)
        detector.close()
    elif _HAS_CV2:
        print("  [face_tracker] MediaPipe unavailable, using Haar cascade")
        for i, (fp, ts) in enumerate(frames):
            dets = _detect_haar(fp, i, ts)
            all_detections.extend(dets)
    else:
        print("  [face_tracker] No face detection available — center crop")
        return SpeakerLayout(0, [], "center", w, h, duration, 0.5)

    # Cleanup temp frames
    for fp, _ in frames:
        try:
            os.unlink(fp)
        except Exception:
            pass

    if not all_detections:
        return SpeakerLayout(0, [], "center", w, h, duration, 0.5)

    # Cluster into speaker tracks
    tracks = _cluster_faces(all_detections)
    n = len(tracks)

    # Average face x for simple centering
    avg_x = sum(d.cx for d in all_detections) / len(all_detections)

    # Determine layout
    if n <= 1:
        layout = "center"
    elif n == 2:
        overlap = sum(
            1 for d1 in tracks[0].detections
            for d2 in tracks[1].detections
            if d1.frame_idx == d2.frame_idx
        )
        total_frames = len(frames)
        overlap_ratio = overlap / max(1, total_frames)
        layout = "split" if overlap_ratio > 0.4 else "switch"
    else:
        layout = "switch"

    print(f"  [face_tracker] {n} speakers, layout={layout}, {len(all_detections)} detections from {len(frames)} frames")

    return SpeakerLayout(
        speaker_count=n,
        tracks=tracks,
        recommended_layout=layout,
        source_width=w,
        source_height=h,
        duration_s=duration,
        avg_face_x=avg_x,
    )


def get_face_center(video_path: str, time_s: float) -> float:
    """Backward-compatible single-frame face center detection.

    Drop-in replacement for the original processor.get_face_center().
    Samples a 2-second window around time_s for more stable results.
    """
    layout = analyze_clip(
        video_path,
        start_s=max(0, time_s - 1.0),
        end_s=time_s + 1.0,
        sample_rate=2.0,
        max_frames=4,
    )
    return layout.avg_face_x
