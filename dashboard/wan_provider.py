"""
AdSync — Wan 2.2 Hosted Video Generation Provider Module
---------------------------------------------------------
Reusable client for generating cinematic AI video scene clips using the open-weight
Wan 2.2 (14B Text-to-Video) model hosted on Hugging Face Spaces (ZeroGPU).

Upgraded Capabilities (Phase 3):
- Script-to-scene intelligence mapping (Hook, Problem, Explanation, Solution, Benefit, CTA).
- 11-point cinematic prompt architecture (Subject, Environment, Movement, Camera, Lighting, Mood, etc.).
- Visual continuity engine preserving color grading and camera language across scenes.
- Robust queue polling with exponential backoff and quota tracking.
- Fail-fast error handling with automatic fallback to local FFmpeg/Pillow rendering.
"""

import os
import sys
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, Dict, Any, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
    load_dotenv(PROJECT_ROOT / "trend_engine" / ".env")
except ImportError:
    pass

DEFAULT_SPACE_HOST = "https://upsampler-wan-2-2-14b-text-to-video.hf.space"
QUOTA_FILE = PROJECT_ROOT / "output" / "wan_quota.json"
MAX_DAILY_GENERATIONS = 999  # Unlimited local ceiling; HF tokens rotate automatically


class WanProviderError(Exception):
    """Base exception for Wan 2.2 generation errors."""
    pass


class WanQuotaExceededError(WanProviderError):
    """Raised when daily generation quota is reached."""
    pass


# Scene Category Archetypes for Script-to-Scene Intelligence
SCENE_ARCHETYPES = {
    "hook": {
        "camera": "Dramatic slow push-in dolly forward, wide 35mm lens, centered composition",
        "lighting": "Bright sunlit architectural daylight with crisp gold rim highlights",
        "mood": "Urgent, captivating, high-stakes marketing dilemma",
        "action": "Glowing golden data stream stalling mid-air inside a bright glass atrium",
        "environment": "Sunlit modern glass architectural atrium overlooking a bustling city street",
    },
    "problem": {
        "camera": "Lateral tracking camera move from left to right, eye-level framing",
        "lighting": "Moody rainy evening neon lighting with amber and red warning reflections",
        "mood": "Tense, analytical, highlighting wasted ad spend and lost pipeline revenue",
        "action": "Rain-streaked storefront window with glowing red drop-off chart reflections",
        "environment": "Rainy downtown street corner at dusk with glowing neon storefronts",
    },
    "explanation": {
        "camera": "Smooth upward pedestal pan, 45-degree three-quarter isometric perspective",
        "lighting": "Clean bright white studio illumination with crisp cyan accents",
        "mood": "Educational, structured, authoritative, revealing the underlying mechanics",
        "action": "Sleek 3D kinetic sorting blocks routing high-intent signals into clean streams",
        "environment": "Minimalist bright white creative studio with floating glass panels",
    },
    "solution": {
        "camera": "Dynamic 360 orbital camera rotation around the central mechanism",
        "lighting": "Vibrant emerald green illumination interlocked with crisp warm white beams",
        "mood": "Empowering, technological breakthrough, automated efficiency",
        "action": "Autonomous growth engine activating, syncing multi-channel traffic smoothly",
        "environment": "Modern sunlit agency war room with greenery and sleek wood-and-glass desk",
    },
    "benefit": {
        "camera": "Slow cinematic pull-back reveal, majestic low-angle perspective",
        "lighting": "Warm golden hour sunset glow with celebratory bokeh lights",
        "mood": "Triumphant, scalable, validated revenue growth",
        "action": "Conversion metrics climbing upward while calendar bookings fill in real time",
        "environment": "Open-air rooftop terrace overlooking a golden sunset city skyline",
    },
    "cta": {
        "camera": "Direct centered lock-on shot, perfectly symmetrical framing",
        "lighting": "Crisp emerald and electric cyan dual-tone edge lighting on midnight backdrop",
        "mood": "Decisive, premium, inviting immediate conversion action",
        "action": "A central glowing conversion seal pulsing with steady light and directing focus forward",
        "environment": "Minimalist obsidian brand stage with subtle volumetric haze",
    }
}


class WanVideoProvider:
    def __init__(
        self,
        space_host: str = DEFAULT_SPACE_HOST,
        max_daily_limit: int = MAX_DAILY_GENERATIONS,
        hf_token: Optional[str] = None
    ):
        self.space_host = space_host.rstrip("/")
        self.api_endpoint = f"{self.space_host}/gradio_api/call/generate_video"
        self.max_daily_limit = max_daily_limit

        tokens: List[str] = []
        raw_multi = os.environ.get("HF_TOKENS", "")
        for t in raw_multi.split(","):
            t_clean = t.strip()
            if t_clean and t_clean not in tokens:
                tokens.append(t_clean)
        single = (hf_token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
        if single and single not in tokens:
            tokens.append(single)

        self.hf_tokens: List[str] = tokens
        self._token_idx: int = 0
        self._idx_synced: bool = False
        self.hf_token: Optional[str] = self.hf_tokens[0] if self.hf_tokens else None
        self.last_error: str = ""

    def _current_token(self) -> Optional[str]:
        if not self.hf_tokens:
            return None
        return self.hf_tokens[self._token_idx % len(self.hf_tokens)]

    def _rotate_token(self) -> bool:
        """Rotates to the next HF token if multiple are configured. Returns True if rotated."""
        if len(self.hf_tokens) <= 1:
            return False
        self._token_idx = (self._token_idx + 1) % len(self.hf_tokens)
        self.hf_token = self._current_token()
        print(f"[WanProvider] Rotated to HF token #{self._token_idx + 1}/{len(self.hf_tokens)}")
        return True

    def _load_quota_data(self) -> Dict[str, Any]:
        today = time.strftime("%Y-%m-%d")
        data = {"date": today, "count": 0, "next_token_idx": 0}
        try:
            from dashboard.supabase_state import load_state_json
            sb_data = load_state_json("_state/wan_quota.json")
            if isinstance(sb_data, dict):
                if sb_data.get("date") == today:
                    data["count"] = max(data["count"], int(sb_data.get("count", 0)))
                if "next_token_idx" in sb_data:
                    data["next_token_idx"] = int(sb_data.get("next_token_idx", 0))
        except Exception:
            pass
        if QUOTA_FILE.is_file():
            try:
                with open(QUOTA_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    if saved.get("date") == today:
                        data["count"] = max(data["count"], int(saved.get("count", 0)))
                    if "next_token_idx" in saved and not data["next_token_idx"]:
                        data["next_token_idx"] = int(saved.get("next_token_idx", 0))
            except Exception:
                pass
        return data

    def _check_and_increment_quota(self) -> int:
        """Records daily generation count and advances round-robin token pointer (never blocks)."""
        QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = self._load_quota_data()
        data["count"] += 1
        if self.hf_tokens:
            data["next_token_idx"] = (self._token_idx + 1) % len(self.hf_tokens)
        try:
            with open(QUOTA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[WanProvider] Quota save warning: {e}")
        try:
            from dashboard.supabase_state import save_state_json
            save_state_json("_state/wan_quota.json", data)
        except Exception:
            pass

        return data["count"]

    def get_remaining_quota(self) -> int:
        """Returns the number of generations remaining today under the free limit."""
        QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = self._load_quota_data()
        return max(0, self.max_daily_limit - data.get("count", 0))

    @staticmethod
    def _mask_hf_tok(tok: str) -> str:
        if not tok:
            return ""
        if len(tok) <= 10:
            return "*" * len(tok)
        return f"{tok[:4]}...{tok[-4:]}"

    @staticmethod
    def _format_ist(iso_ts: Optional[str]) -> str:
        if not iso_ts:
            return "Ready / Unused"
        try:
            import datetime
            clean = str(iso_ts).replace("Z", "+00:00")
            dt = datetime.datetime.fromisoformat(clean)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            ist = dt.astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
            return ist.strftime("%b %d, %I:%M %p IST")
        except Exception:
            return str(iso_ts)

    def fetch_token_zerogpu_quota(self, token: str, timeout: int = 6) -> Dict[str, Any]:
        """Queries Hugging Face ZeroGPU API for live remaining GPU seconds and exact reset time."""
        masked = self._mask_hf_tok(token)
        url = "https://huggingface.co/api/spaces/zero-gpu/quota"
        headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": "AdSync-WanProvider/2.0",
            "Accept": "application/json",
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            rem = raw.get("current", raw.get("left"))
            base = raw.get("base", raw.get("total"))
            resets_raw = raw.get("resetsAt", raw.get("resets_at"))
            return {
                "token_masked": masked,
                "valid": True,
                "remaining_sec": int(rem) if rem is not None else None,
                "base_sec": int(base) if base is not None else 300,
                "resets_at": resets_raw,
                "resets_at_ist": self._format_ist(resets_raw),
                "raw": raw,
            }
        except urllib.error.HTTPError as e:
            return {
                "token_masked": masked,
                "valid": False,
                "remaining_sec": None,
                "base_sec": None,
                "resets_at": None,
                "resets_at_ist": f"HTTP {e.code}",
                "error": f"HTTP {e.code}: {e.reason}",
            }
        except Exception as e:
            return {
                "token_masked": masked,
                "valid": False,
                "remaining_sec": None,
                "base_sec": None,
                "resets_at": None,
                "resets_at_ist": "Unavailable",
                "error": str(e),
            }

    def get_all_tokens_quota_status(self) -> List[Dict[str, Any]]:
        """Returns live ZeroGPU remaining seconds and reset times for all configured HF_TOKENS."""
        results = []
        for idx, tok in enumerate(self.hf_tokens):
            info = self.fetch_token_zerogpu_quota(tok)
            info["index"] = idx + 1
            results.append(info)
        return results

    def classify_scene_role(self, scene_idx: int, total_scenes: int, scene_text: str) -> str:
        """Determines the narrative function of a scene within the 6-step marketing arc."""
        lower_text = scene_text.lower()
        if scene_idx == 0:
            return "hook"
        if scene_idx == total_scenes - 1:
            return "cta"
        if any(w in lower_text for w in ["problem", "struggle", "fail", "empty", "waste", "cost", "lose"]):
            return "problem"
        if any(w in lower_text for w in ["how", "step", "because", "mean", "system", "understand"]):
            return "explanation"
        if any(w in lower_text for w in ["fix", "solve", "automate", "switch", "strategy", "engine"]):
            return "solution"
        if any(w in lower_text for w in ["result", "revenue", "grow", "conversion", "sales", "client"]):
            return "benefit"
        
        # Default middle scene progression
        ratio = scene_idx / max(1, total_scenes - 1)
        if ratio <= 0.35:
            return "problem"
        elif ratio <= 0.65:
            return "solution"
        else:
            return "benefit"

    def build_scene_prompt(
        self,
        topic: str,
        scene_text: str,
        scene_idx: int = 0,
        total_scenes: int = 1,
        category: Optional[str] = None,
        visual_mode: str = "human-story",
        custom_scene_prompt: Optional[str] = None,
        character_anchor: Optional[str] = None
    ) -> str:
        """
        Transforms marketing script text into an 11-point cinematic visual prompt for Wan 2.2.
        Uses Gemini's per-scene visual_prompt when provided so every video has a unique
        character and every scene takes place in a distinct setting/angle.
        """
        clean_text = scene_text.replace("\n", " ").replace("'", "").replace('"', '').strip()
        role = self.classify_scene_role(scene_idx, total_scenes, clean_text)
        arch = SCENE_ARCHETYPES.get(role, SCENE_ARCHETYPES["explanation"])

        if custom_scene_prompt and custom_scene_prompt.strip():
            style_suffix = {
                "human-story": "Cinematic photorealistic 35mm film, ARRI Alexa 35, natural volumetric lighting, authentic human acting, vertical 9:16 framing, clean negative space in bottom third, 8k resolution.",
                "3d-story": "Stylized 3D animated short film, Pixar and Blender Cycles aesthetic, expressive character animation, soft global illumination, vertical 9:16 framing, clean negative space in bottom third, 8k render.",
                "2d-story": "High-quality 2D cel-shaded anime illustration, Studio Ghibli meets modern motion design, vibrant flat colors, sharp linework, vertical 9:16 framing, clean negative space in bottom third, 8k.",
                "tech": "High-end commercial 3D Octane Render, sleek dark slate and cyan volumetric lighting, vertical 9:16 framing, clean negative space in bottom third, 8k resolution.",
            }.get(visual_mode, "Cinematic 9:16 vertical video, 8k resolution.")
            char_prefix = f"Character: {character_anchor.strip()}. " if character_anchor and character_anchor.strip() else ""
            return f"{char_prefix}Scene {scene_idx + 1}: {custom_scene_prompt.strip()}. {style_suffix}"

        # Diverse fallback character pool (varies by topic so every video feels fresh)
        fallback_chars = [
            "a confident 29-year-old female marketing director in an olive blazer",
            "a 32-year-old creative agency founder in a charcoal turtleneck",
            "a 27-year-old startup founder in a crisp white button-down shirt",
            "a 34-year-old B2B growth strategist in a camel coat",
        ]
        char_anchor = character_anchor or fallback_chars[abs(hash(topic)) % len(fallback_chars)]

        distinct_settings = [
            "busy downtown sidewalk at dusk with neon reflections, checking phone with urgent expression, handheld tracking shot",
            "quiet minimalist coffee shop by rain-streaked window, sketching strategy in a notebook, warm morning side-light, 35mm close-up",
            "bright glass-walled war room standing beside a transparent whiteboard covered in clean diagrams, lateral dolly move",
            "sunlit rooftop terrace overlooking city skyline, smiling confidently while reviewing rising metrics on a tablet, golden hour light",
            "modern executive lounge shaking hands warmly with a delighted client, celebratory partnership moment, medium low-angle shot",
        ]
        scene_beat = distinct_settings[scene_idx % len(distinct_settings)]

        if visual_mode == "human-story":
            return (
                f"Cinematic photorealistic 35mm film scene featuring {char_anchor}. "
                f"Action & Setting: {scene_beat}. "
                f"Lighting: Natural volumetric cinematic lighting, photorealistic skin texture. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third. "
                f"Visual style: High-end Netflix documentary aesthetic, ARRI Alexa 35, 8k resolution."
            )

        if visual_mode == "3d-story":
            return (
                f"Stylized 3D animated short film scene, Pixar and Blender Cycles aesthetic, featuring a 3D animated version of {char_anchor}. "
                f"Action & Setting: {scene_beat}. "
                f"Lighting: Soft global illumination, warm rim light, vibrant cyan and amber accents. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third, 8k render."
            )

        if visual_mode == "2d-story":
            return (
                f"High-quality 2D illustrated animation, modern anime cel-shaded aesthetic, featuring a 2D illustrated version of {char_anchor}. "
                f"Action & Setting: {scene_beat}. "
                f"Lighting: Crisp 2D cel shading, vibrant color palette with cyan and emerald highlights. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third, sharp linework, 8k."
            )

        # Determine topic-specific visual subjects for 'tech' mode
        lower_topic = topic.lower()
        if "instagram" in lower_topic or "reels" in lower_topic:
            context_subject = "Instagram marketing analytics interface with rising engagement graphs and audience funnels"
        elif "lead" in lower_topic or "conversion" in lower_topic or "client" in lower_topic:
            context_subject = "B2B client acquisition pipeline funnel sorting prospective leads into closed clients"
        elif "automation" in lower_topic or "ai" in lower_topic or "system" in lower_topic:
            context_subject = "Automated digital marketing neural workflow engine executing autonomous advertising campaigns"
        else:
            context_subject = "Corporate marketing intelligence command hub with glowing performance benchmarks"

        # 11-Point Cinematic Prompt Architecture:
        # 1. Subject | 2. Environment | 3. Movement | 4. Camera | 5. Lighting | 6. Style | 7. Composition | 8. Mood | 9. Quality | 10. Color Harmony | 11. Narrative Link
        prompt = (
            f"Cinematic 3D concept representing '{context_subject}'. "
            f"Subject action: {arch['action']}. "
            f"Environment: {arch['environment']}. "
            f"Camera direction: {arch['camera']}. "
            f"Lighting: {arch['lighting']}, volumetric light rays. "
            f"Color palette: deep slate background with vibrant cyan and emerald green neon accents. "
            f"Composition: vertical 9:16 framing, clean negative space in bottom third. "
            f"Mood: {arch['mood']}. "
            f"Visual style: high-end commercial 3D render, Octane Render style, photorealistic textures, 8k resolution, smooth motion."
        )

        return prompt

    def generate_scene_clip(
        self,
        prompt: str,
        duration: float = 4.0,
        aspect_ratio: str = "9:16 (480x832)",
        output_path: Optional[Path] = None,
        inference_steps: int = 4,
        negative_prompt: str = "low quality, blurry, distorted, glitch, static, watermark, text watermark, amateur, low frame rate, morphing faces, washed out colors",
        timeout: int = 150,
        max_retries: int = 2
    ) -> Optional[Path]:
        """
        Generates a single video clip from text using Wan 2.2 on Hugging Face Spaces.
        Returns the local Path to the downloaded MP4, or None on failure (triggering fallback).
        """
        if output_path is None:
            out_name = f"wan2_clip_{int(time.time())}.mp4"
            output_path = PROJECT_ROOT / "output" / "wan_clips" / out_name

        output_path.parent.mkdir(parents=True, exist_ok=True)
        clamped_duration = max(0.5, min(5.0, duration))

        payload = {
            "data": [
                prompt,
                aspect_ratio,
                inference_steps,
                negative_prompt,
                clamped_duration,
                1.0,  # Guidance Scale - high noise
                1.0,  # Guidance Scale - low noise
                42,   # Seed
                True  # Randomize seed
            ]
        }

        if not self._idx_synced and len(self.hf_tokens) > 0:
            self._idx_synced = True
            try:
                live_quotas = self.get_all_tokens_quota_status()
                for qinfo in live_quotas:
                    print(
                        f"[WanProvider] HF #{qinfo['index']} ({qinfo['token_masked']}): "
                        f"{qinfo.get('remaining_sec')}s / {qinfo.get('base_sec')}s left | resets: {qinfo.get('resets_at_ist')}"
                    )
                # Prefer tokens with the highest remaining ZeroGPU seconds first
                best_pair = sorted(
                    zip(self.hf_tokens, live_quotas),
                    key=lambda pair: (pair[1].get("remaining_sec") if pair[1].get("remaining_sec") is not None else -1),
                    reverse=True,
                )
                if best_pair and any(p[1].get("remaining_sec") is not None for p in best_pair):
                    self.hf_tokens = [p[0] for p in best_pair]
                    self._token_idx = 0
                else:
                    q = self._load_quota_data()
                    self._token_idx = int(q.get("next_token_idx", 0)) % len(self.hf_tokens)
                self.hf_token = self._current_token()
            except Exception:
                pass

        total_attempts = max(max_retries + 1, len(self.hf_tokens))
        for attempt in range(total_attempts):
            try:
                active_tok = self._current_token()
                print(f"[WanProvider] Token {self._token_idx + 1}/{max(1, len(self.hf_tokens))}. Enqueueing to {self.space_host}...")

                t_start = time.time()
                req_body = json.dumps(payload).encode("utf-8")
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": "AdSync-WanProvider/2.0"
                }
                if active_tok:
                    headers["Authorization"] = f"Bearer {active_tok}"

                req = urllib.request.Request(
                    self.api_endpoint,
                    data=req_body,
                    headers=headers,
                    method="POST"
                )

                with urllib.request.urlopen(req, timeout=35) as resp:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    event_id = res_json.get("event_id")

                if not event_id:
                    raise WanProviderError(f"No event_id returned: {res_json}")

                print(f"[WanProvider] Job enqueued! Event ID: {event_id}. Waiting for ZeroGPU...")

                stream_url = f"{self.api_endpoint}/{event_id}"
                stream_headers = {
                    "User-Agent": "AdSync-WanProvider/2.0",
                    "Accept": "text/event-stream"
                }
                if active_tok:
                    stream_headers["Authorization"] = f"Bearer {active_tok}"

                stream_req = urllib.request.Request(
                    stream_url,
                    headers=stream_headers
                )

                video_remote_url = None
                current_event = None

                with urllib.request.urlopen(stream_req, timeout=timeout) as sse_stream:
                    for raw_line in sse_stream:
                        line = raw_line.decode("utf-8").strip()
                        if not line:
                            continue
                        if line.startswith("event:"):
                            current_event = line.replace("event:", "").strip()
                        elif line.startswith("data:"):
                            data_str = line.replace("data:", "").strip()
                            if current_event == "complete":
                                results = json.loads(data_str)
                                if results and isinstance(results, list):
                                    video_obj = results[0]
                                    video_remote_url = video_obj.get("url")
                                break
                            elif current_event == "error":
                                raise WanProviderError(f"Gradio generation error: {data_str}")

                if not video_remote_url:
                    raise WanProviderError("Stream ended without completion event.")

                gen_elapsed = time.time() - t_start
                print(f"[WanProvider] Video generated in {gen_elapsed:.1f}s! Downloading from remote URL...")

                dl_req = urllib.request.Request(
                    video_remote_url,
                    headers={"User-Agent": "AdSync-WanProvider/2.0"}
                )
                with urllib.request.urlopen(dl_req, timeout=50) as dl_resp, open(output_path, "wb") as f:
                    f.write(dl_resp.read())

                if output_path.is_file() and output_path.stat().st_size > 5000:
                    self._check_and_increment_quota()
                    self._rotate_token()
                    print(f"[WanProvider] Clip verified & saved to {output_path} ({output_path.stat().st_size / 1024:.1f} KB).")
                    return output_path
                else:
                    raise WanProviderError("Downloaded video file is corrupt or empty.")

            except WanQuotaExceededError as q_err:
                self.last_error = str(q_err)
                print(f"[WanProvider] Quota notice: {q_err}")
                return None
            except Exception as err:
                self.last_error = str(err)
                print(f"[WanProvider] Attempt {attempt + 1}/{total_attempts} notice: {err}")
                rotated = self._rotate_token()
                if attempt < total_attempts - 1:
                    wait_s = 2 if rotated else 8 * (attempt + 1)
                    print(f"[WanProvider] Waiting {wait_s}s before retry...")
                    time.sleep(wait_s)
                else:
                    print("[WanProvider] Attempts exhausted. Returning None for fallback.")
                    return None

        return None
