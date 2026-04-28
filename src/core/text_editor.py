import os
import json
import subprocess
from .utils import get_ffmpeg_exe

def edit_video_by_transcript(input_path, output_path, keep_intervals):
    """
    Cuts and re-stitches a video based on kept intervals.
    
    keep_intervals: list of (start, end) tuples.
    """
    if not keep_intervals:
        return False

    ffmpeg = get_ffmpeg_exe()
    
    # Build select/aselect filter strings
    # Example: select='between(t,0,1)+between(t,2,4)',setpts=N/FRAME_RATE/TB
    v_select = "+".join([f"between(t,{start},{end})" for start, end in keep_intervals])
    a_select = "+".join([f"between(t,{start},{end})" for start, end in keep_intervals])
    
    # We use the 'select' filter and then reset timestamps
    # Note: setpts=N/FRAME_RATE/TB is common but can be tricky with variable frame rate.
    # setpts=PTS-STARTPTS is simpler if we only have one segment, but here we have multiple.
    # Better to use the 'concat' approach for seamlessness if possible, but select is more robust for small cuts.
    
    filter_complex = (
        f"[0:v]select='{v_select}',setpts=N/FRAME_RATE/TB[v];"
        f"[0:a]aselect='{a_select}',asetpts=N/SR/TB[a]"
    )
    
    cmd = [
        ffmpeg, "-y",
        "-i", input_path,
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k",
        output_path
    ]
    
    print(f"Executing FFmpeg Edit: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"FFmpeg Error: {result.stderr}")
        return False
        
    return True

def update_transcript_timestamps(words, keep_intervals):
    """
    Updates word timestamps after cutting the video.
    Only keeps words that fall within the keep_intervals and shifts their times.
    """
    new_words = []
    
    # Sort keep intervals just in case
    keep_intervals.sort()
    
    for word in words:
        w_start = word['start']
        w_end = word['end']
        
        # Check which interval this word falls into
        # We also need to calculate the cumulative shift
        cumulative_shift = 0
        total_kept_before = 0
        
        found = False
        for start, end in keep_intervals:
            if w_start >= start and w_end <= end:
                # Word is kept
                # Its new start time is total_kept_before + (w_start - start)
                word_offset = w_start - start
                word['start'] = total_kept_before + word_offset
                word['end'] = total_kept_before + (w_end - start)
                new_words.append(word)
                found = True
                break
            total_kept_before += (end - start)
            
    return new_words
