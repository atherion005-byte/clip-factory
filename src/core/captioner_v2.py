"""Kinetic caption compiler v2 — TikTok-style animated ASS subtitles.

Ported from video-factory/factory/captions.py and adapted for ClipFactory's
word-level transcript format.

Features:
- Multi-line layout (current phrase highlighted, previous phrase dimmed)
- Word-level karaoke highlight (dim → bright per-word transition)
- Power word detection with bounce/scale animation
- Emoji overlay events for FFmpeg drawtext filters
- 3 built-in style presets: bold_pop, clean_minimal, neon_glow
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ── Style Presets ──────────────────────────────────────────────────────
PRESETS = {
    "bold_pop": {
        "font": "Arial Black",
        "size": 72,
        "primary": "&H00FFFFFF",      # white
        "accent": "&H0000FFFF",       # yellow
        "outline": "&H00000000",      # black
        "outline_w": 4,
        "shadow": 2,
        "dim_alpha": "80",            # hex alpha for dim text
    },
    "clean_minimal": {
        "font": "Arial",
        "size": 64,
        "primary": "&H00FFFFFF",
        "accent": "&H0055FF55",       # green
        "outline": "&H00000000",
        "outline_w": 3,
        "shadow": 0,
        "dim_alpha": "60",
    },
    "neon_glow": {
        "font": "Impact",
        "size": 78,
        "primary": "&H00FFFFFF",
        "accent": "&H00FF88FF",       # magenta
        "outline": "&H00FF00FF",      # magenta outline
        "outline_w": 2,
        "shadow": 4,
        "dim_alpha": "90",
    },
}

# Power words that get special animation
POWER_WORDS = {
    "money", "rich", "millions", "billions", "secret", "hack", "free",
    "stop", "listen", "watch", "insane", "crazy", "shocking", "breaking",
    "never", "always", "best", "worst", "first", "last", "only",
    "powerful", "deadly", "massive", "huge", "tiny", "fast", "slow",
    "love", "hate", "fear", "kill", "die", "live", "win", "lose",
    "truth", "lie", "fake", "real", "now", "today", "forever",
}

WORDS_PER_GROUP = 4  # words per caption "pop"


# ── Emoji Overlay ──────────────────────────────────────────────────────
@dataclass
class EmojiEvent:
    """An emoji to overlay via FFmpeg drawtext at a specific time."""
    emoji: str
    start: float
    end: float
    x: int = 240
    y: int = 185

    def as_dict(self) -> dict:
        return {
            "emoji": self.emoji,
            "start": self.start,
            "end": self.end,
            "x": self.x,
            "y": self.y,
        }


# ── ASS Helpers ────────────────────────────────────────────────────────
def _ass_time(seconds: float) -> str:
    """Convert seconds to ASS timestamp format: H:MM:SS.cc"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_color(hex_bgr: str, alpha: str = "00") -> str:
    """Format an ASS color string with alpha."""
    return f"&H{alpha}{hex_bgr[2:]}"  # strip &H prefix, add alpha


def _group_words(words: List[dict], n: int = WORDS_PER_GROUP) -> List[List[dict]]:
    """Split word list into groups of n for caption pops."""
    groups = []
    for i in range(0, len(words), n):
        group = words[i : i + n]
        if group:
            groups.append(group)
    return groups


def _is_power_word(word: str) -> bool:
    """Check if a word is a power word that gets special animation."""
    return word.lower().strip(".,!?;:'\"") in POWER_WORDS


def _vtt_time(seconds: float) -> str:
    """Convert seconds to VTT timestamp format: HH:MM:SS.mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def _srt_time(seconds: float) -> str:
    """Convert seconds to SRT timestamp format: HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds * 1000) % 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def create_srt_vtt(words: List[dict], base_path: str, clip_start: float = 0.0):
    """Create SRT and VTT files from word-level timestamps."""
    if not words:
        return
    
    # Simple grouping for SRT/VTT (usually phrase-based)
    groups = _group_words(words)
    
    srt_lines = []
    vtt_lines = ["WEBVTT\n"]
    
    for i, group in enumerate(groups):
        start = group[0]["start"] - clip_start
        end = group[-1]["end"] - clip_start
        text = " ".join(w["word"].strip() for w in group)
        
        # SRT
        srt_lines.append(f"{i+1}")
        srt_lines.append(f"{_srt_time(start)} --> {_srt_time(end)}")
        srt_lines.append(text + "\n")
        
        # VTT
        vtt_lines.append(f"{_vtt_time(start)} --> {_vtt_time(end)}")
        vtt_lines.append(text + "\n")
        
    srt_path = base_path.replace(".ass", ".srt")
    vtt_path = base_path.replace(".ass", ".vtt")
    
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_lines))
    
    with open(vtt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(vtt_lines))
        
    return srt_path, vtt_path


# ── Main Compiler ──────────────────────────────────────────────────────
def create_kinetic_ass(
    words: List[dict],
    output_path: str,
    clip_start: float = 0.0,
    preset: str = "bold_pop",
    accent_color: Optional[str] = None,
    emoji_map: Optional[Dict[str, str]] = None,
) -> Tuple[Optional[str], List[EmojiEvent]]:
    """Compile a kinetic ASS subtitle file from word-level timestamps.

    Parameters
    ----------
    words : list[dict]
        Word-level timestamps: [{word, start, end, probability}, ...]
    output_path : str
        Path to write the .ass file.
    clip_start : float
        Offset to subtract from word timestamps (for clip-relative timing).
    preset : str
        Style preset name: bold_pop, clean_minimal, neon_glow.
    accent_color : str, optional
        Override accent color (ASS BGR format).
    emoji_map : dict, optional
        keyword → emoji mapping for overlay events.

    Returns
    -------
    (ass_path, emoji_events) or (None, []) on failure.
    """
    if not words:
        return None, []

    style = PRESETS.get(preset, PRESETS["bold_pop"])
    if accent_color:
        style = {**style, "accent": accent_color}

    emoji_map = emoji_map or {}
    emoji_events: List[EmojiEvent] = []

    # Group words into caption pops
    groups = _group_words(words)
    if not groups:
        return None, []

    # ── ASS Header ─────────────────────────────────────────────────
    header = f"""[Script Info]
Title: ClipFactory Kinetic Captions v2
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Pop,{style['font']},{style['size']},{style['primary']},{style['accent']},{style['outline']},&H00000000,-1,0,0,0,100,100,0,0,1,{style['outline_w']},{style['shadow']},2,40,40,450,1
Style: PopDim,{style['font']},{int(style['size'] * 0.85)},&H{style['dim_alpha']}{style['primary'][2:]},{style['accent']},{style['outline']},&H00000000,0,0,0,0,100,100,0,0,1,{max(1, style['outline_w'] - 1)},0,2,40,40,520,1
Style: PopAccent,{style['font']},{style['size']},{style['accent']},{style['accent']},{style['outline']},&H00000000,-1,0,0,0,100,100,0,0,1,{style['outline_w']},{style['shadow']},2,40,40,450,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: List[str] = []

    for gi, group in enumerate(groups):
        g_start = group[0]["start"] - clip_start
        g_end = group[-1]["end"] - clip_start

        if g_start < 0 or g_end <= g_start:
            continue

        # ── Build karaoke text with per-word highlight ─────────
        parts = []
        for wi, w in enumerate(group):
            word_text = w["word"].strip().upper()
            w_start = w["start"] - clip_start
            w_dur_cs = max(1, int((w["end"] - w["start"]) * 100))

            if _is_power_word(w["word"]):
                # Power word: accent color + scale bounce
                parts.append(
                    f"{{\\kf{w_dur_cs}\\1c{style['accent']}\\fscx130\\fscy130"
                    f"\\t({int((w_start - g_start) * 1000)},{int((w_start - g_start) * 1000 + 200)},\\fscx100\\fscy100)}}"
                    f"{word_text}"
                )
            else:
                # Normal word: dim → bright karaoke
                parts.append(f"{{\\kf{w_dur_cs}}}{word_text}")

        line_text = " ".join(parts)

        # Current pop (bright, main position)
        events.append(
            f"Dialogue: 0,{_ass_time(g_start)},{_ass_time(g_end)},Pop,,0,0,0,,"
            f"{line_text}"
        )

        # Previous pop (dimmed, lower position) — show previous group
        if gi > 0:
            prev = groups[gi - 1]
            prev_text = " ".join(pw["word"].strip().upper() for pw in prev)
            events.append(
                f"Dialogue: 0,{_ass_time(g_start)},{_ass_time(g_end)},PopDim,,0,0,0,,"
                f"{prev_text}"
            )

        # ── Emoji detection ────────────────────────────────────
        for w in group:
            clean = w["word"].strip().lower().strip(".,!?;:'\"")
            if clean in emoji_map:
                emoji_events.append(EmojiEvent(
                    emoji=emoji_map[clean],
                    start=w["start"] - clip_start,
                    end=w["end"] - clip_start + 0.5,
                    x=540,  # center of 1080
                    y=380,  # above caption area
                ))

    # ── Write file ─────────────────────────────────────────────────
    try:
        with open(output_path, "w", encoding="utf-8-sig") as f:
            f.write(header)
            f.write("\n".join(events))
            f.write("\n")
        print(f"  [captions v2] Wrote {len(events)} events, {len(emoji_events)} emoji overlays")
        return output_path, emoji_events
    except Exception as e:
        print(f"  [captions v2] Write failed: {e}")
        return None, []


def emoji_drawtext_filters(events: List[EmojiEvent]) -> List[str]:
    """Convert EmojiEvent list into FFmpeg drawtext filter strings."""
    filters = []
    # Common emoji font locations
    font_candidates = [
        "C:/Windows/Fonts/seguiemj.ttf",  # Windows Emoji
        "C:/Windows/Fonts/segoeui.ttf",    # Windows Fallback
        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",  # Linux
        "/System/Library/Fonts/Apple Color Emoji.ttc",        # macOS
    ]
    font = next((f for f in font_candidates if os.path.exists(f)), "")
    if not font:
        # If no emoji font, just use a standard one and hope for the best
        standard_fonts = [
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/Library/Fonts/Arial.ttf"
        ]
        font = next((f for f in standard_fonts if os.path.exists(f)), "Arial")

    # Escape backslashes and colons for FFmpeg
    font_esc = font.replace("\\", "/").replace(":", "\\:")

    for evt in events:
        filters.append(
            f"drawtext=fontfile='{font_esc}':"
            f"text='{evt.emoji}':fontsize=48:"
            f"x={evt.x - 24}:y={evt.y - 24}:"
            f"enable='between(t,{evt.start:.3f},{evt.end:.3f})'"
        )
    return filters


# ── Legacy compatibility wrapper ───────────────────────────────────────
def create_ass_file(words: List[dict], output_ass: str, clip_start: float = 0.0):
    """Drop-in replacement for the original captioner.create_ass_file."""
    result, _ = create_kinetic_ass(words, output_ass, clip_start)
    return result
