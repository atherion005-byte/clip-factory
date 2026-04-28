"""Layout engine for multi-speaker video composition.

Ported from video-factory/factory/layout_engine.py and adapted for
ClipFactory's clip-oriented workflow.

Consumes a SpeakerLayout from face_tracker.py and produces an FFmpeg
filter chain string for:
- Center crop: face-centered 9:16 with optional slow pan
- Split screen: top/bottom stack for 2 visible speakers
- Active speaker switch: time-gated crops that cut between speakers
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .face_tracker import FaceTrack, SpeakerLayout


# Default output geometry (vertical short-form)
OUT_W = 1080
OUT_H = 1920


@dataclass
class CropRect:
    """Pixel-space crop rectangle."""
    x: int
    y: int
    w: int
    h: int


@dataclass
class EditDecision:
    """A single cut in the edit decision list."""
    start_s: float
    end_s: float
    speaker_id: int
    crop: CropRect


@dataclass
class LayoutPlan:
    """Complete layout plan with FFmpeg filter chain."""
    mode: str  # "center" | "split" | "switch"
    filter_chain: str
    edl: List[EditDecision] = field(default_factory=list)
    description: str = ""


def _face_centered_crop(
    track: Optional[FaceTrack],
    src_w: int,
    src_h: int,
    target_aspect: float = 9 / 16,
) -> CropRect:
    """Compute a 9:16 crop rectangle centered on a face track."""
    if track:
        cx = track.avg_cx * src_w
        cy = track.avg_cy * src_h
    else:
        cx = src_w / 2
        cy = src_h / 2

    crop_h = src_h
    crop_w = int(crop_h * target_aspect)
    if crop_w > src_w:
        crop_w = src_w
        crop_h = int(crop_w / target_aspect)

    crop_x = max(0, min(int(cx - crop_w / 2), src_w - crop_w))
    crop_y = max(0, min(int(cy - crop_h / 2), src_h - crop_h))

    return CropRect(x=crop_x, y=crop_y, w=crop_w, h=crop_h)


def _center_from_x(
    face_x: float,
    src_w: int,
    src_h: int,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
) -> str:
    """Simple center crop filter using a normalized x-position."""
    target_aspect = out_w / out_h
    crop_h = src_h
    crop_w = int(crop_h * target_aspect)
    if crop_w > src_w:
        crop_w = src_w
        crop_h = int(crop_w / target_aspect)

    cx = int(face_x * src_w)
    crop_x = max(0, min(cx - crop_w // 2, src_w - crop_w))
    crop_y = max(0, (src_h - crop_h) // 2)

    return f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale={out_w}:{out_h}:flags=lanczos"


def _center_crop_filter(
    layout: SpeakerLayout,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
) -> str:
    """Center crop filter, optionally with a slow pan toward the face."""
    track = layout.tracks[0] if layout.tracks else None
    crop = _face_centered_crop(track, layout.source_width, layout.source_height)

    # Gentle slow pan (3px/s drift toward face center)
    if track and layout.duration_s > 2.0:
        drift = min(30, int(layout.duration_s * 3))
        start_x = max(0, crop.x - drift // 2)
        end_x = min(layout.source_width - crop.w, crop.x + drift // 2)
        return (
            f"crop={crop.w}:{crop.h}:"
            f"'min({end_x},max({start_x},{start_x}+(t/{layout.duration_s:.1f})*{end_x - start_x}))':{crop.y},"
            f"scale={out_w}:{out_h}:flags=lanczos"
        )

    return f"crop={crop.w}:{crop.h}:{crop.x}:{crop.y},scale={out_w}:{out_h}:flags=lanczos"


def _split_screen_filter(
    layout: SpeakerLayout,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
) -> str:
    """Top/bottom split-screen filter for 2 speakers."""
    if len(layout.tracks) < 2:
        return _center_crop_filter(layout, out_w, out_h)

    half_h = out_h // 2
    src_w, src_h = layout.source_width, layout.source_height

    crops = []
    for track in layout.tracks[:2]:
        strip_aspect = out_w / half_h
        crop_h = src_h
        crop_w = int(crop_h * strip_aspect)
        if crop_w > src_w:
            crop_w = src_w
            crop_h = int(crop_w / strip_aspect)

        cx = track.avg_cx * src_w
        cy = track.avg_cy * src_h
        x = max(0, min(int(cx - crop_w / 2), src_w - crop_w))
        y = max(0, min(int(cy - crop_h / 2), src_h - crop_h))
        crops.append(CropRect(x=x, y=y, w=crop_w, h=crop_h))

    c1, c2 = crops[0], crops[1]
    return (
        f"split=2[_s1][_s2];"
        f"[_s1]crop={c1.w}:{c1.h}:{c1.x}:{c1.y},scale={out_w}:{half_h}:flags=lanczos[_top];"
        f"[_s2]crop={c2.w}:{c2.h}:{c2.x}:{c2.y},scale={out_w}:{half_h}:flags=lanczos[_bot];"
        f"[_top][_bot]vstack"
    )


def _active_speaker_edl(
    layout: SpeakerLayout,
    segment_duration: float = 3.0,
) -> List[EditDecision]:
    """Generate edit decisions that cut between speakers."""
    if not layout.tracks or layout.duration_s <= 0:
        return []

    edl: List[EditDecision] = []
    t = 0.0
    while t < layout.duration_s:
        seg_end = min(t + segment_duration, layout.duration_s)

        best_speaker = 0
        best_count = 0
        for track in layout.tracks:
            count = sum(1 for d in track.detections if t <= d.time_s < seg_end)
            if count > best_count:
                best_count = count
                best_speaker = track.speaker_id

        track = layout.tracks[best_speaker] if best_speaker < len(layout.tracks) else layout.tracks[0]
        crop = _face_centered_crop(track, layout.source_width, layout.source_height)

        edl.append(EditDecision(start_s=t, end_s=seg_end, speaker_id=best_speaker, crop=crop))
        t = seg_end

    return edl


def _active_speaker_filter(
    layout: SpeakerLayout,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
) -> Tuple[str, List[EditDecision]]:
    """Filter for active speaker switching with time-gated crops."""
    edl = _active_speaker_edl(layout)
    if not edl:
        return _center_crop_filter(layout, out_w, out_h), []

    speakers = set(e.speaker_id for e in edl)
    if len(speakers) <= 1:
        track = layout.tracks[edl[0].speaker_id] if layout.tracks else None
        crop = _face_centered_crop(track, layout.source_width, layout.source_height)
        return (
            f"crop={crop.w}:{crop.h}:{crop.x}:{crop.y},"
            f"scale={out_w}:{out_h}:flags=lanczos"
        ), edl

    parts = [f"color=black:{out_w}:{out_h}:d={layout.duration_s:.3f}[_base]"]
    for i, ed in enumerate(edl):
        c = ed.crop
        parts.append(
            f"[0:v]crop={c.w}:{c.h}:{c.x}:{c.y},"
            f"scale={out_w}:{out_h}:flags=lanczos,"
            f"setpts=PTS-STARTPTS[_seg{i}]"
        )

    prev = "_base"
    for i, ed in enumerate(edl):
        out = f"_out{i}" if i < len(edl) - 1 else ""
        enable = f"between(t,{ed.start_s:.3f},{ed.end_s:.3f})"
        overlay = f"[{prev}][_seg{i}]overlay=enable='{enable}'"
        if out:
            overlay += f"[{out}]"
        parts.append(overlay)
        if out:
            prev = out

    return ";".join(parts), edl


def plan_layout(
    layout: SpeakerLayout,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
) -> LayoutPlan:
    """Create a complete layout plan from a SpeakerLayout analysis.

    Returns a LayoutPlan with the FFmpeg filter chain string.
    """
    mode = layout.recommended_layout

    if mode == "split" and len(layout.tracks) >= 2:
        return LayoutPlan(
            mode="split",
            filter_chain=_split_screen_filter(layout, out_w, out_h),
            description=f"Split-screen: {len(layout.tracks)} speakers",
        )

    elif mode == "switch" and len(layout.tracks) >= 2:
        chain, edl = _active_speaker_filter(layout, out_w, out_h)
        return LayoutPlan(
            mode="switch",
            filter_chain=chain,
            edl=edl,
            description=f"Speaker switch: {len(layout.tracks)} speakers, {len(edl)} cuts",
        )

    else:
        return LayoutPlan(
            mode="center",
            filter_chain=_center_crop_filter(layout, out_w, out_h),
            description="Center crop" + (
                f" on speaker {layout.tracks[0].speaker_id}" if layout.tracks else ""
            ),
        )
