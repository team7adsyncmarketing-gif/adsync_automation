"""
AdSync Marketing — Kinetic Word-by-Word Caption Engine
------------------------------------------------------
Generates high-retention, mobile-optimized ASS subtitles from word-level
timestamps (words.json):
- Real-time word pop / karaoke highlights (Hormozi / Zack D. Films style)
- Dynamic 2-to-4 word chunking split on natural punctuation
- AdSync Brand colorway: Cyan active highlight (&H00F8BD38), crisp white (&H00FFFFFF),
  bold black outline (&H00000000), subtle drop shadow
- Positioned strictly in the lower-third safe zone (MarginV: 440)
"""

import json
import os
import re
from pathlib import Path
from typing import List, Dict, Any, Optional


def format_ass_time(seconds: float) -> str:
    """Formats floating seconds into ASS timestamp: H:MM:SS.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h:01d}:{m:02d}:{s:02d}.{cs:02d}"


def build_animated_captions_ass(
    words_data: List[Dict[str, Any]],
    output_ass_path: Path,
    words_per_chunk: int = 3,
    font_name: Optional[str] = None,
    font_size: int = 68,
    active_color: str = "&H00F8BD38",     # Cyan #38BDF8 in &HAABBGGRR
    inactive_color: str = "&H00FFFFFF",   # Pure Crisp White
    outline_color: str = "&H00000000",    # Solid Black
    margin_v: int = 440                  # Lower-third vertical margin
) -> Path:
    """
    Constructs an Advanced SubStation Alpha (.ass) subtitle file where words
    animate and highlight in real-time as the narrator speaks them.
    """
    if not words_data:
        raise ValueError("words_data cannot be empty")

    # 1. Chunk words logically (split on natural pauses, punctuation, or length)
    chunks: List[List[Dict[str, Any]]] = []
    current_chunk: List[Dict[str, Any]] = []

    for item in words_data:
        word = str(item.get("w", "")).strip()
        if not word:
            continue
        current_chunk.append(item)
        has_break = bool(re.search(r'[.,!?:;]$', word))
        if len(current_chunk) >= words_per_chunk or has_break:
            chunks.append(current_chunk)
            current_chunk = []

    if current_chunk:
        chunks.append(current_chunk)

    if not font_name:
        font_name = "Segoe UI" if os.name == "nt" else "DejaVu Sans"

    # 2. Build ASS Header & Styles
    ass_lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Kinetic,{font_name},{font_size},{inactive_color},&H000000FF,{outline_color},&H90000000,-1,0,0,0,100,100,2,0,1,5.5,3.0,2,60,60,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
    ]

    # 3. Generate kinetic events for each chunk
    for chunk in chunks:
        if not chunk:
            continue

        for i, active_item in enumerate(chunk):
            w_start = float(active_item.get("s", 0.0))
            if i + 1 < len(chunk):
                w_end = float(chunk[i + 1].get("s", w_start + 0.3))
            else:
                w_end = float(active_item.get("e", w_start + 0.4))

            t_start_str = format_ass_time(w_start)
            t_end_str = format_ass_time(max(w_start + 0.08, w_end))

            words_formatted = []
            for j, item in enumerate(chunk):
                raw_w = str(item.get("w", "")).upper()
                if j == i:
                    # Active word: Highlight color + scale pop + bold
                    words_formatted.append(f"{{\\c{active_color}\\fscx108\\fscy108\\b1}}{raw_w}{{\\r}}")
                else:
                    # Inactive word: Crisp white + bold
                    words_formatted.append(f"{{\\c{inactive_color}\\b1}}{raw_w}{{\\r}}")

            line_text = " ".join(words_formatted)
            ass_lines.append(f"Dialogue: 0,{t_start_str},{t_end_str},Kinetic,,0,0,0,,{line_text}")

    output_ass_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(ass_lines))

    return output_ass_path
