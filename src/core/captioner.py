import os

def format_time(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:01d}:{m:02d}:{s:05.2f}"

def create_ass_file(words, output_ass, clip_start):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,80,&H00FFFFFF,&H0000FFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,2,10,10,500,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    
    with open(output_ass, 'w', encoding='utf-8') as f:
        f.write(header)
        for word in words:
            start = format_time(word['start'] - clip_start)
            end = format_time(word['end'] - clip_start)
            # Yellow highlight for the current word
            text = f"{{\\1c&H00FFFF&}}{word['word']}{{\\1c&HFFFFFF&}}"
            # Simplified: just show one word at a time for that classic "high energy" look
            f.write(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{word['word'].upper()}\n")

if __name__ == "__main__":
    pass
