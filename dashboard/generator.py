"""Generator module to convert an approved concept or topic into a full Faceless Short."""
import os
import sys
import json
import uuid
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from trend_engine.analysis.creative_director import AICreativeDirector, CreativeBrief
from dashboard.wan_provider import WanVideoProvider
from dashboard.branding import BrandIdentityManager
from dashboard.qc import VideoQualityController
from dashboard.captions import build_animated_captions_ass

SKILL_DIR = PROJECT_ROOT / ".agents" / "skills" / "faceless-shorts"
SHORTS_OUT_DIR = PROJECT_ROOT / "output" / "shorts_projects"
VIDEOS_OUT_DIR = PROJECT_ROOT / "output" / "videos"
VENV_PYTHON = Path.home() / ".faceless-shorts" / "venv" / "Scripts" / "python.exe"


def build_shots_for_project(proj_dir: Path, style: str, lines: List[Dict[str, str]], brief: Any):
    """Generates a dynamic src/shots.js customized for the generated script lines."""
    shots_js_path = proj_dir / "src" / "shots.js"
    if not shots_js_path.parent.exists():
        return

    lines_count = len(lines)
    
    if style == "deep-dive":
        # Dynamic 3D shot planner for Deep Dive (Three.js 3D human, x-ray, and camera paths)
        js_code = """// AdSync AI Creative Director — Dynamic Deep Dive 3D Shot Planner
import * as THREE from 'three';
import { ctx, W, H, clamp, lerp, seg, eo, eio, eob } from './core/lib.js';
import { L, T } from './core/timing.js';
import { camera } from './core/engine.js';
import { Human } from './core/human.js';
import * as SETS from './core/sets.js';
import { label, pill, warning } from './core/look2d.js';

const V3 = (x, y, z) => new THREE.Vector3(x, y, z);
const lerpV = (a, b, k) => a.clone().lerp(b, k);
function screen(p, cam) { const v = p.clone().project(cam); return [(v.x + 1) / 2 * W, (1 - v.y) / 2 * H]; }

export function buildShots(E) {
  const S = [], CUES = [], add = (o) => (S.push(o), o), cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const cam = camera(30);
  const KLOOK = { aperture: 0.003, maxblur: 0.01, bloom: 0.2 }, XLOOK = { aperture: 0.0015, bloom: 0.55, bloomThreshold: 0.4, vignette: 0.45 };

  const K = SETS.kitchen(E), hero = new Human({}); hero.group.position.set(0.1, 0, -0.6); K.scene.add(hero.group);
  const X = SETS.xrayStage(E), xh = new Human({}), xmat = SETS.xrayMaterial(); xh.setBodyMaterial(xmat); const I = SETS.insides(); xh.spine.add(I.group); X.scene.add(xh.group);
  const CYAN = new THREE.Color('#4FD1E8'), RED = new THREE.Color('#FF3B3B');
  const chest = (h, k) => h.parts[0].scale.set(1 + 0.03 * k, 1 + 0.012 * k, 1 + 0.08 * k);
  const lungs = (k) => I.lungs.forEach((l) => l.scale.set(1 + 0.12 * k, 1 + 0.1 * k, 1 + 0.12 * k));
  const reset = () => { hero.pose({}); chest(hero, 0); xh.pose({}); chest(xh, 0); lungs(0); I.heart.scale.setScalar(1); xmat.uniforms.uCol.value.copy(CYAN); };
  const kitchenRender = (focus, extra = {}) => E.render(K.scene, cam, { ...KLOOK, focus, ...extra });
  const FACE = V3(0.1, 1.68, -0.6);

"""
        for i in range(lines_count):
            raw_badge = lines[i].get("caps", "ADSYNC *INSIGHT").split("|")[0].replace("*", "").strip()[:20]
            badge_str = json.dumps(raw_badge)
            if i == 0:
                js_code += f"""  // Scene 1: Opening Hook
  add({{ id: 'S01', at: 0, note: 'opening hook', draw(lt, d, t, blit) {{
    reset(); const k = eo(seg(lt, 0.1, 1.1));
    hero.pose({{ head: [-8 * k, 4, 0], look: [0, -4 * k] }}); chest(hero, k);
    cam.position.copy(lerpV(V3(0.42, 1.72, 0.45), V3(0.3, 1.7, 0.12), eio(lt / d))); cam.lookAt(FACE); kitchenRender(cam.position.distanceTo(FACE)); blit();
    pill({badge_str}, 540, 1180, eob(seg(lt, 0, 0.25)), '#FFD43B', 'rgba(12,14,20,0.8)', 64);
  }} }});
  cue(0.1, 'inhale', {{ dur: 1.0 }});

"""
            elif i == lines_count - 1:
                js_code += f"""  // Scene {i+1}: Resolution & CTA
  {{ const st = cut({i});
    add({{ id: 'S{i+1:02d}', at: st, note: 'resolution', draw(lt, d, t, blit) {{
      reset(); hero.pose({{ head: [0, 0, 0], look: [0, 0] }});
      cam.position.set(0.1, 1.55, 1.2); cam.lookAt(FACE); kitchenRender(cam.position.distanceTo(FACE)); blit();
      pill({badge_str}, 540, 1180, eob(seg(lt, 0.1, 0.35)), '#00E676', 'rgba(12,14,20,0.8)', 70);
      warning(540, 520, eob(seg(lt, 0.4, 0.8)));
    }} }});
    cue(st, 'whoosh'); cue(st + 0.5, 'pop');
  }}

"""
            elif i % 2 == 1:
                js_code += f"""  // Scene {i+1}: 3D X-Ray Cutaway
  {{ const st = cut({i});
    add({{ id: 'S{i+1:02d}', at: st, note: 'xray step {i}', draw(lt, d, t, blit) {{
      reset(); lungs(1 + Math.sin(lt * 3) * 0.05); chest(xh, 1);
      cam.position.copy(lerpV(V3(0.55, 1.5, 1.6), V3(0.3, 1.42, 1.1), eio(lt / d))); cam.lookAt(0, 1.33, 0);
      E.render(X.scene, cam, {{ ...XLOOK, focus: cam.position.distanceTo(V3(0, 1.33, 0)) }}); blit();
      const [lx, ly] = screen(V3(0.1, 1.42, 0.05), cam); label({badge_str}, 760, 520, lx, ly, eob(seg(lt, 0.2, 0.45)));
    }} }});
    cue(st, 'whoosh'); cue(st + 0.1, 'pop', {{ gain: 0.5 }});
  }}

"""
            else:
                js_code += f"""  // Scene {i+1}: 3D Camera Orbit
  {{ const st = cut({i});
    add({{ id: 'S{i+1:02d}', at: st, note: 'room step {i}', draw(lt, d, t, blit) {{
      reset(); hero.pose({{ head: [2, Math.sin(lt * 2) * 3, 0] }}); chest(hero, 1);
      const a = lerp(0.55, 0.2, eio(lt / d)); cam.position.set(0.1 + Math.sin(a) * 2.1, 1.45, -0.6 + Math.cos(a) * 2.1); cam.lookAt(0.1, 1.25, -0.6); kitchenRender(2.1); blit();
      pill({badge_str}, 540, 1180, eob(seg(lt, 0, 0.25)), '#FFD43B', 'rgba(12,14,20,0.8)', 64);
    }} }});
    cue(st, 'whoosh'); cue(st + 0.05, 'pop', {{ gain: 0.6 }});
  }}

"""
        js_code += """  return { shots: S, cues: CUES };
}
"""
    else:
        # Default 2D stick-story shot planner
        js_code = """// AdSync AI Creative Director — Dynamic Shot Planner
import { ctx, W, H, clamp, lerp, seg, eo, eio, eob, rnd, rr, circle, ell, line } from './core/lib.js';
import { L, Le, T } from './core/timing.js';
import * as K from './core/kit.js';
const { P, GROUND } = K;

export function buildShots() {
  const S = [], CUES = [], add = (o) => (S.push(o), o), cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const blink = (t) => ((t % 3.1) < 0.12 ? 1 : 0);

"""

        for i in range(lines_count):
            step_num = i if i <= 3 else 3
            raw_badge = lines[i].get("caps", "ADSYNC *INSIGHT").split("|")[0].replace("*", "").strip()[:20]
            badge_str = json.dumps(raw_badge)
            
            if i == 0:
                js_code += f"""  // Scene 1: Opening Hook
  add({{ id: 'S01', at: 0, cam: [540, 1100], note: 'opening hook', draw(lt, d, t) {{
    K.livingRoom({{ night: true, lampOn: true }});
    const up = lt > d * 0.5;
    K.person({{ glow: true, x: 520, y: GROUND, h: 840, mood: up ? 'worried' : 'calm', look: up ? [0.2, -0.8] : [0.5, 0.5], blink: blink(t), arms: {{ L: [-6, 14], R: [65, 55] }}, hold: (x, y) => K.phone(x + 12, y - 40, 0.55, true) }});
    K.counterPill({badge_str}, 540, 300, eob(seg(lt, 0.2, 0.5)) * 1.3);
  }} }});
  cue(0.2, 'pop', {{ gain: 0.5 }});

"""
            elif i == lines_count - 1:
                js_code += f"""  // Scene {i+1}: Closing Call to Action
  {{ const st = cut({i});
    add({{ id: 'S{i+1:02d}', at: st, cam: [540, 1000], zoom: 0.1, note: 'resolution & CTA', draw(lt, d, t) {{
      K.livingRoom({{ night: false }});
      K.person({{ x: 500, y: GROUND, h: 860, mood: 'happy', look: [0, 0], blink: blink(t), arms: {{ L: [130, 40], R: [130, 40] }} }});
      K.counterPill({badge_str}, 540, 320, eob(seg(lt, 0.1, 0.35)) * 1.3);
      K.check(540, 520, eob(seg(lt, 0.8, 1.1)) * 1.5);
    }} }});
    cue(st, 'whoosh');
    cue(st + 0.8, 'sparkle', {{ dur: 1.2 }});
  }}

"""
            else:
                js_code += f"""  // Scene {i+1}: Educational / Action Step
  {{ const st = cut({i});
    add({{ id: 'S{i+1:02d}', at: st, cam: [540, 1050], zoom: 0.08, note: 'step {i}', draw(lt, d, t) {{
      K.kitchen({{ night: true }});
      ctx.fillStyle = 'rgba(5,8,18,0.35)';
      ctx.fillRect(-300, -300, W + 600, H + 600);
      K.person({{ glow: true, x: 500, y: GROUND, h: 840, dir: 1, mood: 'determined', look: [0.2, -0.4], arms: {{ L: [-10, 20], R: [80, 40] }}, blink: blink(t) }});
      K.stepCard({step_num}, {badge_str}, 540, 300, eob(seg(lt, 0.05, 0.3)));
    }} }});
    cue(st, 'whoosh');
    cue(st + 0.05, 'pop');
  }}

"""

        js_code += """  return { shots: S, cues: CUES };
}
"""
    with open(shots_js_path, "w", encoding="utf-8") as f:
        f.write(js_code)


def render_fast_marketing_video(proj_dir: Path, final_mp4: Path, script_data: Dict[str, Any]) -> bool:
    """Fast, ultra-reliable FFmpeg + Pillow marketing video generator (<5 seconds, <50MB RAM)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    audio_file = proj_dir / "data" / "mix.wav"
    if not audio_file.is_file():
        audio_file = proj_dir / "data" / "narration.wav"
    if not audio_file.is_file():
        # Synthesize audio bed using FFmpeg so rendering NEVER halts
        audio_file = proj_dir / "data" / "audio_bed.wav"
        audio_file.parent.mkdir(parents=True, exist_ok=True)
        fallback_dur = max(15.0, len(script_data.get("lines", [])) * 3.5)
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"sine=frequency=220:beep_factor=2:duration={fallback_dur}",
            "-c:a", "pcm_s16le", "-ar", "44100", str(audio_file)
        ], capture_output=True)

    # 1. Determine duration & line timings
    lines_file = proj_dir / "data" / "lines.json"
    lines_timing = []
    if lines_file.is_file():
        try:
            with open(lines_file, "r", encoding="utf-8") as f:
                lines_timing = json.load(f).get("lines", [])
        except Exception:
            pass

    script_lines = script_data.get("lines", [])
    if not lines_timing and script_lines:
        t = 0.4
        for ln in script_lines:
            txt = ln.get("text", "")
            d = max(2.0, len(txt.split()) * 0.4)
            lines_timing.append({"start": t, "end": t + d, "text": txt})
            t += d

    if not lines_timing:
        return False

    # Get total audio duration
    try:
        cmd_dur = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio_file)]
        dur_res = subprocess.run(cmd_dur, capture_output=True, text=True)
        total_audio_dur = float(dur_res.stdout.strip())
    except Exception:
        total_audio_dur = lines_timing[-1]["end"] + 1.0

    # Auto-trim duration to narration end + 1.0s outro so video never hangs or loops dead music
    narration_end = lines_timing[-1].get("end", 15.0) if lines_timing else 15.0
    total_audio_dur = min(total_audio_dur, narration_end + 1.0)

    slides_dir = proj_dir / "fast_slides"
    slides_dir.mkdir(parents=True, exist_ok=True)

    W, H = 1080, 1920
    try:
        font_badge = ImageFont.load_default(size=26)
        font_title = ImageFont.load_default(size=44)
        font_body = ImageFont.load_default(size=48)
        font_sub = ImageFont.load_default(size=30)
        font_cta = ImageFont.load_default(size=38)
    except Exception:
        font_badge = font_title = font_body = font_sub = font_cta = ImageFont.load_default()

    def wrap_text(text: str, max_chars: int = 30) -> str:
        words = text.split()
        lines_arr, cur, cur_len = [], [], 0
        for w in words:
            if cur_len + len(w) + 1 > max_chars:
                lines_arr.append(" ".join(cur))
                cur = [w]
                cur_len = len(w)
            else:
                cur.append(w)
                cur_len += len(w) + 1
        if cur:
            lines_arr.append(" ".join(cur))
        return "\n".join(lines_arr)

    topic_title = script_data.get("title", "AdSync Marketing Intelligence").upper()
    total_scenes = len(lines_timing)
    slide_files = []

    for idx, item in enumerate(lines_timing):
        slide_img = Image.new("RGB", (W, H), color=(12, 16, 26))
        draw = ImageDraw.Draw(slide_img)

        # Brand Accent Lines & Top Bar
        draw.rectangle([(0, 0), (W, 16)], fill=(56, 189, 248))
        draw.rectangle([(0, H - 16), (W, H)], fill=(56, 189, 248))

        # Top Badge Pill
        draw.rounded_rectangle([(100, 100), (520, 165)], radius=32, fill=(24, 34, 53), outline=(56, 189, 248), width=2)
        draw.text((135, 118), "⚡ ADSYNC MARKETING LABS", fill=(56, 189, 248), font=font_badge)

        # Scene Counter
        draw.text((820, 118), f"{idx + 1:02d} / {total_scenes:02d}", fill=(148, 163, 184), font=font_badge)

        # Title Header
        title_wrapped = wrap_text(topic_title, max_chars=34)
        draw.text((100, 240), title_wrapped, fill=(255, 255, 255), font=font_title)

        # Central Visual Card
        card_y = 620
        card_h = 760
        card_color = (20, 28, 45) if idx % 2 == 0 else (24, 34, 56)
        draw.rounded_rectangle([(80, card_y), (1000, card_y + card_h)], radius=36, fill=card_color, outline=(71, 85, 105), width=2)

        # Scene Badge Inside Card
        badge_text = "HOOK & PROBLEM" if idx == 0 else ("CONVERSION PAYOFF" if idx == total_scenes - 1 else f"KEY INSIGHT {idx + 1}")
        badge_color = (255, 212, 59) if idx == 0 else ((0, 230, 118) if idx == total_scenes - 1 else (56, 189, 248))
        draw.text((130, card_y + 60), f"● {badge_text}", fill=badge_color, font=font_sub)

        # Spoken Text Body
        body_wrapped = wrap_text(item.get("text", ""), max_chars=28)
        draw.text((130, card_y + 160), body_wrapped, fill=(248, 250, 252), font=font_body, spacing=16)

        # Bottom Call to Action
        if idx == total_scenes - 1:
            draw.rounded_rectangle([(120, 1540), (960, 1680)], radius=70, fill=(0, 230, 118))
            draw.text((220, 1585), "👉 TAP LINK IN BIO TO FIX YOUR FUNNEL", fill=(15, 23, 42), font=font_cta)
        else:
            draw.rounded_rectangle([(120, 1560), (960, 1660)], radius=50, fill=(24, 34, 53), outline=(51, 65, 85), width=2)
            draw.text((280, 1595), "AUDIENCE ACQUISITION BLUEPRINT", fill=(148, 163, 184), font=font_sub)

        slide_path = slides_dir / f"slide_{idx:03d}.png"
        slide_img.save(slide_path)

        st = item.get("start", 0.0)
        next_st = lines_timing[idx + 1]["start"] if idx + 1 < len(lines_timing) else total_audio_dur
        dur = max(1.0, next_st - st)
        slide_files.append((slide_path, dur))

    concat_txt = proj_dir / "fast_slides.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p, dur in slide_files:
            p_posix = p.resolve().as_posix()
            f.write(f"file '{p_posix}'\n")
            f.write(f"duration {dur:.3f}\n")
        last_posix = slide_files[-1][0].resolve().as_posix()
        f.write(f"file '{last_posix}'\n")

    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-i", str(audio_file),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(final_mp4)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0 and final_mp4.is_file() and final_mp4.stat().st_size > 10000:
        return True
    return False


def render_wan_marketing_video(
    proj_dir: Path,
    final_mp4: Path,
    script_data: Dict[str, Any],
    topic: str,
    visual_mode: str = "human-story"
) -> bool:
    """
    Renders an AI-generated vertical video short using Wan 2.2 (14B Text-to-Video)
    for visual scenes, composited with Kokoro narration, background audio, and glassmorphic captions.
    Returns True if rendering succeeded, or False on any failure (triggering fallback).
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    audio_file = proj_dir / "data" / "mix.wav"
    if not audio_file.is_file():
        audio_file = proj_dir / "data" / "narration.wav"
    if not audio_file.is_file():
        audio_file = proj_dir / "data" / "audio_bed.wav"
        audio_file.parent.mkdir(parents=True, exist_ok=True)
        fallback_dur = max(15.0, len(script_data.get("lines", [])) * 3.5)
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"sine=frequency=220:beep_factor=2:duration={fallback_dur}",
            "-c:a", "pcm_s16le", "-ar", "44100", str(audio_file)
        ], capture_output=True)

    # 1. Determine line timings & scenes
    lines_file = proj_dir / "data" / "lines.json"
    lines_timing = []
    if lines_file.is_file():
        try:
            with open(lines_file, "r", encoding="utf-8") as f:
                lines_timing = json.load(f).get("lines", [])
        except Exception:
            pass

    script_lines = script_data.get("lines", [])
    if not lines_timing and script_lines:
        t = 0.4
        for ln in script_lines:
            txt = ln.get("text", "")
            d = max(2.5, len(txt.split()) * 0.45)
            lines_timing.append({"start": t, "end": t + d, "text": txt, "caps": ln.get("caps", "")})
            t += d

    if not lines_timing:
        return False

    try:
        cmd_dur = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio_file)]
        dur_res = subprocess.run(cmd_dur, capture_output=True, text=True)
        total_audio_dur = float(dur_res.stdout.strip())
    except Exception:
        total_audio_dur = lines_timing[-1]["end"] + 1.0

    # Auto-trim duration to narration end + 1.0s outro so video never hangs or loops dead music
    narration_end = lines_timing[-1].get("end", 15.0) if lines_timing else 15.0
    total_audio_dur = min(total_audio_dur, narration_end + 1.0)

    total_scenes = len(lines_timing)
    provider = WanVideoProvider()
    wan_clips_dir = proj_dir / "wan_clips"
    wan_clips_dir.mkdir(parents=True, exist_ok=True)

    # 2. Check for word-level timestamps to generate kinetic ASS subtitles
    words_file = proj_dir / "data" / "words.json"
    ass_subtitle_path = None
    has_animated_captions = False

    if words_file.is_file():
        try:
            with open(words_file, "r", encoding="utf-8") as wf:
                words_data = json.load(wf)
            if words_data:
                ass_file = wan_clips_dir / "animated_captions.ass"
                build_animated_captions_ass(words_data, ass_file)
                if ass_file.is_file():
                    ass_subtitle_path = ass_file
                    has_animated_captions = True
                    print(f"[WanRenderer] Built kinetic word-by-word captions: {ass_file.name}")
        except Exception as e_ass:
            print(f"[WanRenderer] Notice: Kinetic subtitles skipped due to: {e_ass}")

    # 3. Plan and generate 1:1 unique scene clips from Wan 2.2
    act_map = {idx: idx for idx in range(total_scenes)}

    distinct_acts = sorted(list(set(act_map.values())))
    act_clip_files = {}

    print(f"[WanRenderer] Planning {len(distinct_acts)} Wan 2.2 AI clip(s) for {total_scenes} scene(s)...")
    for act_idx in distinct_acts:
        rep_scenes = [i for i, a in act_map.items() if a == act_idx]
        rep_scene_idx = rep_scenes[0]
        rep_item = lines_timing[rep_scene_idx]
        rep_text = rep_item.get("text", "")
        script_item = script_lines[rep_scene_idx] if rep_scene_idx < len(script_lines) else {}
        rep_visual = rep_item.get("visual_prompt") or script_item.get("visual_prompt") or ""
        rep_char = script_item.get("character") or ""

        prompt = provider.build_scene_prompt(
            topic=topic,
            scene_text=rep_text,
            scene_idx=act_idx,
            total_scenes=len(distinct_acts),
            visual_mode=visual_mode,
            custom_scene_prompt=rep_visual,
            character_anchor=rep_char
        )
        clip_path = wan_clips_dir / f"act_{act_idx}.mp4"

        print(f"[WanRenderer] Requesting Act {act_idx + 1}/{len(distinct_acts)} clip from Wan 2.2 ZeroGPU...")
        clip = provider.generate_scene_clip(
            prompt=prompt,
            duration=4.0,
            output_path=clip_path,
            inference_steps=4
        )
        if not clip or not clip.is_file():
            reason = getattr(provider, "last_error", "") or "Unknown Wan 2.2 error"
            if len(act_clip_files) >= 2:
                print(f"[WanRenderer] ZeroGPU quota reached at act {act_idx + 1}/{len(distinct_acts)} ({reason}). Completing video with {len(act_clip_files)} real AI clips.")
                for rem_idx in range(act_idx, len(distinct_acts)):
                    act_clip_files[rem_idx] = act_clip_files[rem_idx % len(act_clip_files)]
                break
            print(f"[WanRenderer] Wan 2.2 clip generation failed for act {act_idx}: {reason}")
            raise RuntimeError(f"Wan 2.2 ZeroGPU error: {reason}")
        act_clip_files[act_idx] = clip

    # 3. Build scene composite MP4s with captions and branding overlays
    branding = BrandIdentityManager()
    topic_title = topic.upper()
    scene_mp4s = []

    for idx, item in enumerate(lines_timing):
        st = item.get("start", 0.0)
        next_st = lines_timing[idx + 1]["start"] if idx + 1 < len(lines_timing) else total_audio_dur
        dur = max(1.0, next_st - st)
        is_final = (idx == total_scenes - 1)

        badge_text = item.get("caps", "").split("|")[0].replace("*", "").strip()
        if not badge_text:
            badge_text = "HOOK & PROBLEM" if idx == 0 else ("CONVERSION PAYOFF" if is_final else f"KEY INSIGHT {idx + 1}")

        overlay_img = branding.draw_scene_overlay(
            scene_idx=idx,
            total_scenes=total_scenes,
            topic=topic_title,
            scene_text=item.get("text", ""),
            badge_text=badge_text,
            is_final_scene=is_final,
            animated_captions=has_animated_captions
        )
        overlay_path = wan_clips_dir / f"overlay_{idx:03d}.png"
        overlay_img.save(overlay_path)

        act_id = act_map.get(idx, 0)
        source_clip = act_clip_files[act_id]
        scene_mp4 = wan_clips_dir / f"scene_{idx:03d}.mp4"

        # Dynamic camera choreography (Ken Burns push-in & cinematic tracking)
        # Keeps viewers engaged and prevents footage from ever feeling static or frozen
        if idx == 0:
            # Hook scene: Dynamic forward push-in to grab immediate viewer attention
            scale_expr = "w='trunc(1080*(1+0.04*t)/2)*2':h='trunc(1920*(1+0.04*t)/2)*2'"
            crop_expr = "crop=1080:1920:x='(in_w-out_w)/2':y='(in_h-out_h)/2'"
        elif is_final:
            # Payoff/CTA scene: Strong energetic zoom-in towards the resolution
            scale_expr = "w='trunc(1080*(1+0.045*t)/2)*2':h='trunc(1920*(1+0.045*t)/2)*2'"
            crop_expr = "crop=1080:1920:x='(in_w-out_w)/2':y='(in_h-out_h)/2'"
        else:
            # Body/Agitation scenes: Cinematic tracking with subtle lateral drift & gentle zoom
            scale_expr = "w='trunc(1080*(1.06+0.02*t)/2)*2':h='trunc(1920*(1.06+0.02*t)/2)*2'"
            crop_expr = "crop=1080:1920:x='(in_w-out_w)/2 + 16*sin(t*1.2)':y='(in_h-out_h)/2'"

        # Smooth continuous motion: probe actual clip duration and stretch PTS cleanly
        # so the video NEVER freezes on a static last frame (no tpad clone stall).
        clip_dur = 4.0625
        try:
            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(source_clip),
                ],
                capture_output=True, text=True, timeout=5,
            )
            probed_val = float((probe.stdout or "").strip())
            if probed_val > 0.5:
                clip_dur = probed_val
        except Exception:
            pass

        target_span = dur + 0.08  # tiny buffer so -t cuts while still moving
        if target_span <= clip_dur * 1.55:
            pts_scale = max(0.75, target_span / clip_dur)
            base_v = f"[0:v]setpts={pts_scale:.4f}*PTS"
        else:
            # Smooth forward-reverse ping-pong for extra-long scenes (zero freeze, zero jump cut)
            pts_scale = target_span / (clip_dur * 2.0)
            base_v = (
                f"[0:v]split[fwd][rev];"
                f"[rev]reverse[rvid];"
                f"[fwd][rvid]concat=n=2:v=1:a=0,setpts={pts_scale:.4f}*PTS"
            )

        filter_str = (
            f"{base_v},scale=eval=frame:{scale_expr},{crop_expr},"
            "unsharp=5:5:0.8:5:5:0.0,eq=contrast=1.05:saturation=1.06,setsar=1[bg];"
            "[bg][1:v]overlay=0:0[v]"
        )

        cmd_scene = [
            "ffmpeg", "-y",
            "-i", str(source_clip),
            "-i", str(overlay_path),
            "-filter_complex", filter_str,
            "-map", "[v]",
            "-t", f"{dur:.3f}",
            "-r", "25",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
            "-pix_fmt", "yuv420p",
            str(scene_mp4)
        ]
        res_scene = subprocess.run(cmd_scene, capture_output=True, text=True)
        if res_scene.returncode != 0 or not scene_mp4.is_file():
            print(f"[WanRenderer] FFmpeg composite failed for scene {idx}: {res_scene.stderr}")
            return False

        scene_mp4s.append(scene_mp4)

    # 4. Concatenate scene MP4s and merge with audio
    concat_txt = wan_clips_dir / "scenes_concat.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in scene_mp4s:
            p_posix = p.resolve().as_posix()
            f.write(f"file '{p_posix}'\n")

    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    if has_animated_captions and ass_subtitle_path and ass_subtitle_path.is_file():
        ass_escaped = str(ass_subtitle_path.resolve()).replace("\\", "/").replace(":", "\\:")
        cmd_final = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(audio_file),
            "-filter_complex", f"[0:v]ass='{ass_escaped}'[v]",
            "-map", "[v]",
            "-map", "1:a",
            "-c:v", "libx264", "-preset", "fast", "-crf", "25",
            "-maxrate", "2500k", "-bufsize", "5000k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            "-shortest",
            str(final_mp4)
        ]
    else:
        cmd_final = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(audio_file),
            "-c:v", "libx264", "-preset", "fast", "-crf", "25",
            "-maxrate", "2500k", "-bufsize", "5000k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            "-shortest",
            str(final_mp4)
        ]
    res_final = subprocess.run(cmd_final, capture_output=True, text=True)
    if res_final.returncode == 0 and final_mp4.is_file() and final_mp4.stat().st_size > 10000:
        # Ensure MP4 stays compact (<8 MB) so Supabase Storage bucket limits are never exceeded
        if final_mp4.stat().st_size > 8 * 1024 * 1024:
            compact_tmp = wan_clips_dir / "final_compact.mp4"
            res_cmp = subprocess.run([
                "ffmpeg", "-y", "-i", str(final_mp4),
                "-c:v", "libx264", "-preset", "fast", "-b:v", "1200k",
                "-maxrate", "1500k", "-bufsize", "3000k", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                str(compact_tmp)
            ], capture_output=True, text=True)
            if res_cmp.returncode == 0 and compact_tmp.is_file() and compact_tmp.stat().st_size > 10000:
                shutil.move(str(compact_tmp), str(final_mp4))
        print(f"[WanRenderer] Video generated successfully: {final_mp4} ({final_mp4.stat().st_size / 1024:.1f} KB)")
        return True

    print(f"[WanRenderer] Final concat failed: {res_final.stderr}")
    return False


def generate_short(
    topic: str,
    style: str = "stick-story",
    voice: str = "am_puck",
    speed: float = 1.0,
    music: str = "bed",
    lines: Optional[List[Dict[str, str]]] = None,
    custom_name: Optional[str] = None,
    duration: int = 16,
    allow_fallback: bool = True
) -> Dict[str, Any]:
    """Build a faceless short project end-to-end using AICreativeDirector and skill scripts."""
    SHORTS_OUT_DIR.mkdir(parents=True, exist_ok=True)
    VIDEOS_OUT_DIR.mkdir(parents=True, exist_ok=True)

    slug = custom_name or (
        "".join(c if c.isalnum() else "-" for c in topic.lower())
        .strip("-")[:32]
        + f"-{uuid.uuid4().hex[:6]}"
    )
    proj_dir = SHORTS_OUT_DIR / slug

    if voice == "random" or not voice:
        import random
        voice = random.choice(["am_puck", "am_michael", "am_adam", "af_bella", "af_heart", "bf_emma"])

    # 1. Use AICreativeDirector to plan script and creative brief
    director = AICreativeDirector(output_dir=SHORTS_OUT_DIR)
    brief = director.create_brief_from_user_prompt(
        prompt=topic,
        style=style,
        voice=voice,
        music=music,
        duration=duration,
        save_project=False
    )

    chosen_lines = lines or brief.script_lines
    chosen_style = brief.decisions.video_style or style
    chosen_voice = brief.decisions.voice or voice
    chosen_music = brief.decisions.music or music

    # 2. Initialize project workspace from style
    base_style_for_init = "stick-story" if chosen_style in ["wan2-cinematic", "wan2-human-story", "wan2-3d-story", "wan2-2d-story"] else chosen_style
    new_video_script = SKILL_DIR / "scripts" / "new_video.py"
    cmd_init = [
        sys.executable,
        str(new_video_script),
        base_style_for_init,
        slug,
        "--dir",
        str(SHORTS_OUT_DIR)
    ]
    res_init = subprocess.run(cmd_init, capture_output=True, text=True)
    if res_init.returncode != 0 and not proj_dir.is_dir():
        raise RuntimeError(f"Failed to initialize project: {res_init.stderr}")

    # 3. Write official script.json and creative_brief.json in project dir
    script_data = {
        "title": brief.topic.title(),
        "style": chosen_style,
        "voice": chosen_voice,
        "speed": speed,
        "lead": 0.35,
        "outro": 1.0,
        "gap": 0.26,
        "music": chosen_music,
        "sources": [
            "AdSync Marketing Intelligence & Performance Benchmarks",
            f"AdSync Creative Director — {brief.decisions.target_category}"
        ],
        "lines": chosen_lines
    }

    script_path = proj_dir / "script.json"
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(script_data, f, indent=2)

    brief.project_directory = str(proj_dir)
    brief.rendering_config = script_data
    brief_path = proj_dir / "creative_brief.json"
    with open(brief_path, "w", encoding="utf-8") as f:
        json.dump(brief.to_dict(), f, indent=2)

    # 4. Generate dynamic src/shots.js for the chosen style and lines
    build_shots_for_project(proj_dir, chosen_style, chosen_lines, brief)

    # 5. Generate Audio & Timestamps (Kokoro/Whisper local, or edge-tts cloud fallback)
    use_cloud_tts = os.environ.get("USE_CLOUD_TTS", "").strip().lower() in ("1", "true", "yes")
    narration_wav = proj_dir / "data" / "narration.wav"
    words_json = proj_dir / "data" / "words.json"

    if not use_cloud_tts:
        py_cmd = SKILL_DIR / "scripts" / "py.cmd"
        if py_cmd.is_file() and os.name == "nt":
            exec_prefix = ["cmd.exe", "/c", str(py_cmd)]
        elif VENV_PYTHON.is_file():
            exec_prefix = [str(VENV_PYTHON)]
        else:
            exec_prefix = [sys.executable]

        voice_script = SKILL_DIR / "scripts" / "voice.py"
        words_script = SKILL_DIR / "scripts" / "words.py"

        try:
            subprocess.run(exec_prefix + [str(voice_script), str(proj_dir)], capture_output=True, text=True, timeout=45)
        except Exception as v_err:
            print(f"[Generator] Voice generation notice: {v_err}")

        try:
            subprocess.run(exec_prefix + [str(words_script), str(proj_dir)], capture_output=True, text=True, timeout=45)
        except Exception as w_err:
            print(f"[Generator] Word timing notice: {w_err}")

    if use_cloud_tts or not narration_wav.is_file() or not words_json.is_file():
        print("[Generator] Using lightweight edge-tts cloud voice + word timings...")
        try:
            from dashboard.cloud_tts import generate_cloud_narration
            generate_cloud_narration(proj_dir, script_data)
        except Exception as c_err:
            print(f"[Generator] Cloud TTS notice: {c_err}")

    # 6. Mix soundtrack
    mix_script = proj_dir / "tools" / "mix.py"
    if mix_script.is_file():
        try:
            subprocess.run(exec_prefix + [str(mix_script), str(proj_dir)], capture_output=True, text=True, timeout=20)
        except Exception:
            pass

    # 7. Render MP4: Wan 2.2 AI Video Engine with automatic Fast FFmpeg fallback
    mp4_name = f"{slug}.mp4"
    final_mp4 = VIDEOS_OUT_DIR / mp4_name

    rendered = False
    engine_used = "fast-slide-fallback"

    if chosen_style in ["wan2-cinematic", "wan2-human-story", "wan2-3d-story", "wan2-2d-story"]:
        mode_map = {
            "wan2-human-story": "human-story",
            "wan2-3d-story": "3d-story",
            "wan2-2d-story": "2d-story",
            "wan2-cinematic": "tech",
        }
        v_mode = mode_map.get(chosen_style, "human-story")
        print(f"[Generator] Rendering with Wan 2.2 AI Video engine ({slug}) [Mode: {v_mode}]...")
        last_wan_err = ""
        try:
            rendered = render_wan_marketing_video(
                proj_dir,
                final_mp4,
                script_data,
                topic=brief.topic,
                visual_mode=v_mode
            )
            if rendered:
                engine_used = f"wan-2.2-{v_mode}"
        except Exception as wan_err:
            last_wan_err = str(wan_err)
            print(f"[Generator] Wan 2.2 render exception: {wan_err}. Triggering fallback.")
            rendered = False

    if not rendered:
        if not allow_fallback:
            detail = last_wan_err or "Wan 2.2 returned False (check ffmpeg/HF_TOKEN)"
            raise RuntimeError(f"Render failed: {detail}. Refused to fall back to static slideshow.")
        print(f"[Generator] Rendering via Fast FFmpeg/Pillow fallback engine ({slug})...")
        try:
            rendered = render_fast_marketing_video(proj_dir, final_mp4, script_data)
            engine_used = "fast-slide-fallback"
        except Exception as fast_err:
            print(f"[Generator] Fast render error: {fast_err}")

    if not final_mp4.is_file() or final_mp4.stat().st_size < 1000:
        raise RuntimeError("Video rendering failed to generate an MP4 file.")

    # 8. Automated Quality Control (QC) inspection
    qc = VideoQualityController()
    qc_report = qc.inspect_video(final_mp4, engine_used=engine_used)
    print(f"[Generator] Quality Control: Passed={qc_report['passed']} (Engine: {engine_used})")

    return {
        "slug": slug,
        "project_dir": str(proj_dir),
        "video_path": str(final_mp4),
        "video_name": mp4_name,
        "title": script_data["title"],
        "lines_count": len(chosen_lines),
        "category": brief.decisions.target_category,
        "audience": brief.decisions.target_audience,
        "cta": brief.decisions.call_to_action,
        "script_path": str(script_path),
        "brief_path": str(brief_path),
        "engine_used": engine_used,
        "qc_report": qc_report,
    }

