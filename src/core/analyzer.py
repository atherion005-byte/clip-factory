"""Viral clip analyzer — LLM-powered segment scoring.

Uses Ollama (llama3.2-vision:11b by default) to analyze video frames and
a word-level transcript to identify 3-5 high-virality segments.
Returns structured clip metadata including per-dimension virality scores.

Falls back gracefully: model chain → heuristic extraction.
"""
import base64
import cv2
import json
import os
import re
import requests
from typing import Dict, List, Optional


# ── Model chain (try in order) ─────────────────────────────────────────
DEFAULT_MODELS = ["llama3.2-vision:11b", "qwen3:8b", "qwen2.5:7b", "qwen2.5:1.5b"]
OLLAMA_URL = "http://localhost:11434/api/generate"
TIMEOUT_S = 180  # Vision tasks take longer

# ── Virality dimensions ────────────────────────────────────────────────
VIRALITY_DIMS = [
    "hook_strength",
    "emotional_charge",
    "curiosity_gap",
    "payoff_density",
    "shareability",
]


def _build_prompt(text_with_times: str, has_images: bool = False) -> str:
    visual_instruction = ""
    if has_images:
        visual_instruction = """
You have been provided with 1 frame every 5 seconds from the video. 
Use these images to identify 'Visual Hooks' — moments where something 
visually interesting happens (e.g., an object is shown, a screen is shared, 
a dramatic gesture, or a shift in the environment). 

PRIORITIZE segments where the visual content strongly reinforces the 
speech or adds independent viral value.
"""

    return f"""/no_think
You are an expert viral content editor for TikTok, YouTube Shorts, and Reels.
{visual_instruction}
Analyze the following video transcript and identify EXACTLY 3-5 high-impact
viral short segments.

STRICT CRITERIA:
1. Duration: Each segment MUST be between 15 and 60 seconds.
2. Content: Focus on hooks, controversial statements, emotional peaks,
   surprising facts, visual highlights, or clear educational value.
3. NO FILLER: Avoid introductions, small talk, or meandering sections.
4. Score each clip on 5 virality dimensions (0-100 each):
   - hook_strength: How strong is the opening hook?
   - emotional_charge: Does it evoke a strong emotion?
   - curiosity_gap: Does it create a "need to know" feeling?
   - payoff_density: How much value per second?
   - shareability: Would someone share this with a friend?

Output ONLY valid JSON — a list of objects with these exact keys:
  "start", "end", "title", "reason", "score",
  "dimensions" (object with the 5 keys above, each 0-100)

No markdown wrappers. No explanation. Just the JSON array.

TRANSCRIPT:
{text_with_times}
"""


def extract_frames(video_path: str, interval: int = 5) -> List[str]:
    """Extract 1 frame every X seconds and return as base64 strings."""
    if not os.path.exists(video_path):
        return []

    print(f"  [analyzer] Extracting frames every {interval}s...")
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        cap.release()
        return []

    frames_b64 = []
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / fps

    for t in range(0, int(duration), interval):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ret, frame = cap.read()
        if not ret:
            break
        
        # Resize to save bandwidth/context (e.g., 448px height)
        h, w = frame.shape[:2]
        new_h = 448
        new_w = int(w * (new_h / h))
        frame = cv2.resize(frame, (new_w, new_h))
        
        _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        b64_str = base64.b64encode(buffer).decode('utf-8')
        frames_b64.append(b64_str)

    cap.release()
    print(f"  [analyzer] Extracted {len(frames_b64)} frames.")
    return frames_b64


def _try_model(prompt: str, model: str, images: Optional[List[str]] = None) -> Optional[str]:
    """Attempt to call a single Ollama model. Returns raw text or None."""
    payload = {"model": model, "prompt": prompt, "stream": False}
    if images:
        payload["images"] = images

    try:
        # Quick connectivity check first
        requests.get(OLLAMA_URL.replace("/generate", "/tags"), timeout=2)
        
        resp = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=TIMEOUT_S,
        )
        if resp.status_code == 200:
            return resp.json().get("response", "")
        else:
            print(f"  [analyzer] {model} returned status {resp.status_code}: {resp.text[:100]}")
    except requests.exceptions.ConnectionError:
        print(f"  [analyzer] Ollama connection refused at {OLLAMA_URL}. Is it running?")
    except Exception as e:
        print(f"  [analyzer] {model} failed: {e}")
    return None


def _extract_json(raw: str) -> list:
    """Robustly extract a JSON array from LLM output."""
    # Strip markdown wrappers
    if "```json" in raw:
        raw = raw.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in raw:
        raw = raw.split("```", 1)[1].split("```", 1)[0]

    # Find the outermost [ ... ]
    start = raw.find("[")
    end = raw.rfind("]")
    if start != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass

    # Try parsing the whole thing
    try:
        result = json.loads(raw)
        if isinstance(result, list):
            return result
        if isinstance(result, dict) and "clips" in result:
            return result["clips"]
    except json.JSONDecodeError:
        pass

    return []


def _validate_clip(clip: dict) -> bool:
    """Ensure a clip has required fields and sane values."""
    try:
        start = float(clip.get("start", -1))
        end = float(clip.get("end", -1))
        duration = end - start
        score = int(clip.get("score", 0))
        return 10 <= duration <= 90 and score >= 20 and start >= 0
    except (ValueError, TypeError):
        return False


def _ensure_dimensions(clip: dict) -> dict:
    """Fill in missing virality dimensions and metadata."""
    dims = clip.get("dimensions", {})
    if not isinstance(dims, dict):
        dims = {}
    fallback = int(clip.get("score", 50))
    for dim in VIRALITY_DIMS:
        if dim not in dims:
            dims[dim] = fallback
        else:
            dims[dim] = max(0, min(100, int(dims[dim])))
    clip["dimensions"] = dims
    
    if "hashtags" not in clip:
        clip["hashtags"] = ["#viral", "#clip", "#short"]
    if "headline" not in clip:
        clip["headline"] = clip.get("title", "Viral Moment")
        
    return clip


def _heuristic_fallback(transcript: list) -> list:
    """Create basic clips when AI fails entirely."""
    if not transcript:
        return []
    duration = transcript[-1]["end"] if transcript else 60
    clips = []
    # Split into 3 roughly equal segments
    seg_dur = min(30, duration / 3)
    for i in range(3):
        start = max(0, i * (duration / 3))
        end = min(start + seg_dur, duration)
        if end - start < 10:
            continue
        clips.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "title": f"Highlight {i + 1}",
            "reason": "Auto-selected segment",
            "score": 70 - i * 5,
            "dimensions": {d: 70 - i * 5 for d in VIRALITY_DIMS},
        })
    return clips


def analyze_video(
    video_path: str,
    transcript: list,
    models: Optional[List[str]] = None,
) -> List[dict]:
    """Multi-modal analysis using video frames and transcript.

    Parameters
    ----------
    video_path : str
        Path to the source video file.
    transcript : list
        List of segment dicts with keys: start, end, text, words.
    models : list[str], optional
        Ollama model names to try in order.

    Returns
    -------
    list[dict]
        Up to 5 clips sorted by score, each with virality dimensions.
    """
    models = models or DEFAULT_MODELS

    # 1. Extract frames (only if vision models are present in the list)
    has_vision_in_chain = any("vision" in m or "vl" in m.lower() for m in models)
    frames = []
    if has_vision_in_chain and video_path:
        frames = extract_frames(video_path)

    # Build timestamped text for the LLM
    text_with_times = ""
    for seg in transcript:
        text_with_times += f"[{seg['start']:.2f} - {seg['end']:.2f}] {seg['text']}\n"

    # Try each model in the chain
    raw_response = None
    used_model = None
    for model in models:
        print(f"  [analyzer] Trying {model}...")
        is_vision = "vision" in model or "vl" in model.lower()
        prompt = _build_prompt(text_with_times, has_images=is_vision and len(frames) > 0)
        prompt += "\nAlso, for each clip, include 'hashtags' (list), 'headline' (string), and 'broll_keywords' (list of 2-3 search terms for stock footage)."
        
        raw_response = _try_model(prompt, model, images=frames if is_vision else None)
        if raw_response:
            used_model = model
            break

    if not raw_response:
        print("  [analyzer] All models failed — using heuristic fallback")
        return _heuristic_fallback(transcript)

    print(f"  [analyzer] Got response from {used_model}")

    # Parse and validate
    clips = _extract_json(raw_response)
    if not clips:
        print("  [analyzer] JSON parsing failed — using heuristic fallback")
        return _heuristic_fallback(transcript)

    # Validate and enrich each clip
    valid_clips = []
    for clip in clips:
        if _validate_clip(clip):
            clip = _ensure_dimensions(clip)
            clip["model_used"] = used_model
            valid_clips.append(clip)

    if not valid_clips:
        print("  [analyzer] No valid clips after filtering — using heuristic fallback")
        return _heuristic_fallback(transcript)

    # Sort by score, take top 5
    valid_clips.sort(key=lambda x: x.get("score", 0), reverse=True)
    return valid_clips[:5]


def analyze_transcript(transcript: list, models: Optional[List[str]] = None) -> List[dict]:
    """Legacy wrapper for text-only analysis."""
    return analyze_video("", transcript, models)
