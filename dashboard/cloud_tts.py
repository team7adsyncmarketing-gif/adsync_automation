"""Lightweight Cloud TTS + Word-Level Timestamp Engine via edge-tts (~5 MB RAM, $0).

Produces the exact same data/narration.wav, data/lines.json, and data/words.json
schema as Kokoro + Whisper, without downloading 340+ MB of local model weights.
"""
import asyncio
import json
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Tuple

VOICE_MAP = {
    "am_puck": "en-US-AndrewMultilingualNeural",
    "am_michael": "en-US-BrianMultilingualNeural",
    "am_adam": "en-US-GuyNeural",
    "af_bella": "en-US-AvaMultilingualNeural",
    "af_heart": "en-US-EmmaMultilingualNeural",
    "bf_emma": "en-GB-SoniaNeural",
}


async def _synthesize_line_async(text: str, voice_id: str, out_mp3: Path) -> List[Dict[str, Any]]:
    import edge_tts

    edge_voice = VOICE_MAP.get(voice_id, "en-US-AndrewMultilingualNeural")
    communicate = edge_tts.Communicate(text, edge_voice, boundary="WordBoundary")
    words: List[Dict[str, Any]] = []

    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_s = chunk.get("offset", 0) / 10_000_000.0
                dur_s = chunk.get("duration", 200_000) / 10_000_000.0
                words.append({
                    "w": str(chunk.get("text", "")).strip(),
                    "s": round(offset_s, 3),
                    "e": round(offset_s + max(0.08, dur_s), 3),
                })
    return words


def _probe_duration(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return float(res.stdout.strip())
    except Exception:
        return 3.0


def generate_cloud_narration(proj_dir: Path, script_data: Dict[str, Any]) -> bool:
    """Generates data/narration.wav, data/lines.json, and data/words.json using edge-tts + ffmpeg."""
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return False

    lines = script_data.get("lines", [])
    if not lines:
        return False

    data_dir = proj_dir / "data"
    tmp_dir = data_dir / "edge_tmp"
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    voice_id = script_data.get("voice", "am_puck")
    lead = float(script_data.get("lead", 0.35))
    gap = float(script_data.get("gap", 0.26))
    outro = float(script_data.get("outro", 1.0))

    # Build lead silence wav
    lead_wav = tmp_dir / "lead.wav"
    gap_wav = tmp_dir / "gap.wav"
    outro_wav = tmp_dir / "outro.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", f"{lead:.3f}", str(lead_wav)], capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", f"{gap:.3f}", str(gap_wav)], capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", f"{outro:.3f}", str(outro_wav)], capture_output=True)

    concat_parts: List[Path] = [lead_wav]
    lines_timing: List[Dict[str, Any]] = []
    all_words: List[Dict[str, Any]] = []
    cursor = lead

    for idx, ln in enumerate(lines):
        text = str(ln.get("text", "")).strip()
        if not text:
            continue
        mp3_path = tmp_dir / f"line_{idx:03d}.mp3"
        wav_path = tmp_dir / f"line_{idx:03d}.wav"

        line_words = asyncio.run(_synthesize_line_async(text, voice_id, mp3_path))
        subprocess.run(["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "24000", "-ac", "1", str(wav_path)], capture_output=True)
        if not wav_path.is_file():
            return False

        dur = _probe_duration(wav_path)
        if not line_words:
            raw_tokens = text.split()
            step = dur / max(1, len(raw_tokens))
            line_words = [
                {"w": tok, "s": round(i * step, 3), "e": round((i + 1) * step, 3)}
                for i, tok in enumerate(raw_tokens)
            ]
        lines_timing.append({
            "i": idx,
            "text": text,
            "caps": ln.get("caps", ""),
            "visual_prompt": ln.get("visual_prompt", ""),
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
        })

        for w in line_words:
            if w["w"]:
                all_words.append({
                    "w": w["w"],
                    "s": round(cursor + w["s"], 3),
                    "e": round(cursor + w["e"], 3),
                })

        concat_parts.append(wav_path)
        cursor += dur
        if idx < len(lines) - 1:
            concat_parts.append(gap_wav)
            cursor += gap

    concat_parts.append(outro_wav)
    cursor += outro

    concat_txt = tmp_dir / "audio_concat.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in concat_parts:
            f.write(f"file '{p.resolve().as_posix()}'\n")

    narration_wav = data_dir / "narration.wav"
    res = subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:a", "pcm_s16le", "-ar", "24000", "-ac", "1", str(narration_wav)
    ], capture_output=True, text=True)

    if res.returncode != 0 or not narration_wav.is_file():
        return False

    with open(data_dir / "lines.json", "w", encoding="utf-8") as f:
        json.dump({
            "duration": round(cursor, 3),
            "voice": voice_id,
            "speed": script_data.get("speed", 1.0),
            "lines": lines_timing,
        }, f, indent=2)

    with open(data_dir / "words.json", "w", encoding="utf-8") as f:
        json.dump(all_words, f, indent=2)

    return True
