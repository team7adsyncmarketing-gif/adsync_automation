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
MAX_DAILY_GENERATIONS = 20  # Daily safety ceiling (failed retries do not count)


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
        "lighting": "High-contrast dark-field lighting with dramatic cyan rim light and amber warning accents",
        "mood": "Urgent, captivating, high-stakes marketing dilemma",
        "action": "Glowing data stream funnel suddenly stalling and leaking prospective customers",
        "environment": "Futuristic dark glass marketing command center with suspended holographic monitors",
    },
    "problem": {
        "camera": "Lateral tracking camera move from left to right, eye-level framing",
        "lighting": "Moody deep indigo atmosphere with amber fault indicators and red drop-off highlights",
        "mood": "Tense, analytical, highlighting inefficient ad spend and lost pipeline revenue",
        "action": "Ad spend budget graph showing flatlined customer conversion and disconnected pipeline nodes",
        "environment": "Architectural high-tech strategy room with dim ambient lighting and floating analytics panes",
    },
    "explanation": {
        "camera": "Smooth upward pedestal pan, 45-degree three-quarter isometric perspective",
        "lighting": "Clean volumetric studio illumination with balanced soft cyan fill light",
        "mood": "Educational, structured, authoritative, revealing the underlying mechanics",
        "action": "Algorithmic data sorting nodes routing high-intent buyer signals cleanly into separate streams",
        "environment": "Sleek glassmorphic workspace with luminous lead qualification flowcharts",
    },
    "solution": {
        "camera": "Dynamic 360 orbital camera rotation around the central mechanism",
        "lighting": "Vibrant emerald green illumination interlocked with crisp cyan laser beams",
        "mood": "Empowering, technological breakthrough, automated efficiency",
        "action": "Autonomous marketing engine activating, syncing multi-channel traffic into qualified appointments",
        "environment": "State-of-the-art automated growth lab with polished dark granite and holographic glass",
    },
    "benefit": {
        "camera": "Slow cinematic pull-back reveal, majestic low-angle perspective",
        "lighting": "Luminous emerald green glow with golden celebratory particle sparkles",
        "mood": "Triumphant, scalable, validated revenue growth",
        "action": "Conversion rate metrics skyrocketing upwards, calendar booking notifications filling smoothly",
        "environment": "Executive panoramic boardroom overlooking a futuristic tech skyline with radiant green graphs",
    },
    "cta": {
        "camera": "Direct centered lock-on shot, perfectly symmetrical framing",
        "lighting": "Crisp emerald and electric cyan dual-tone edge lighting on pure dark slate backdrop",
        "mood": "Decisive, premium, inviting immediate conversion action",
        "action": "A central glowing conversion seal pulsing with steady light and directing focus forward",
        "environment": "Minimalist premium brand stage with reflective dark glass floor and subtle volumetric haze",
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
        data = {"date": today, "count": 0}
        try:
            from dashboard.supabase_state import load_state_json
            sb_data = load_state_json("_state/wan_quota.json")
            if isinstance(sb_data, dict) and sb_data.get("date") == today:
                data["count"] = max(data["count"], int(sb_data.get("count", 0)))
        except Exception:
            pass
        if QUOTA_FILE.is_file():
            try:
                with open(QUOTA_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    if saved.get("date") == today:
                        data["count"] = max(data["count"], int(saved.get("count", 0)))
            except Exception:
                pass
        return data

    def _check_and_increment_quota(self) -> int:
        """Track and enforce daily generation count per calendar day (synced via Supabase)."""
        QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = self._load_quota_data()

        if data["count"] >= self.max_daily_limit:
            raise WanQuotaExceededError(
                f"Wan 2.2 daily free quota reached ({data['count']}/{self.max_daily_limit} generations for {data['date']})."
            )

        data["count"] += 1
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
        visual_mode: str = "human-story"
    ) -> str:
        """
        Transforms marketing script text into an 11-point cinematic visual prompt for Wan 2.2.
        Supports both 'human-story' (consistent character narrative) and 'tech' (3D octane tech concept).
        Ensures consistent lighting, camera language, and topical relevance.
        """
        clean_text = scene_text.replace("\n", " ").replace("'", "").replace('"', '').strip()
        role = self.classify_scene_role(scene_idx, total_scenes, clean_text)
        arch = SCENE_ARCHETYPES.get(role, SCENE_ARCHETYPES["explanation"])

        if visual_mode == "human-story":
            char_anchor = (
                "A 30-year-old male entrepreneur with short dark hair, wearing a clean navy-blue crewneck sweater "
                "and thin metal-rimmed glasses"
            )
            setting_anchor = (
                "contemporary glass-walled agency office, warm natural window light, teal and slate architectural interior, "
                "35mm lens, shallow depth of field"
            )

            if role in ["hook", "problem"]:
                action_desc = (
                    f"{char_anchor} sitting late at night at modern wooden desk, head in hands looking exhausted "
                    f"at laptop screen showing an empty calendar, overwhelmed expression, realistic acting. "
                    f"Dark moody ambient desk lamp and dim blue screen glow."
                )
                camera_desc = "Cinematic slow push-in dolly forward, eye-level framing, 35mm lens, shallow depth of field"
                mood_desc = "Intense, frustrated, relatable entrepreneurial struggle"
            elif role in ["explanation", "solution"]:
                action_desc = (
                    f"{char_anchor} sitting at desk in {setting_anchor}, turning towards laptop screen with confident realization, "
                    f"pointing to high-converting campaign dashboard, slight smile and relief on face, natural movement."
                )
                camera_desc = "Smooth lateral tracking shot, eye-level framing, cinematic film grain"
                mood_desc = "Clarity, breakthrough, focused execution"
            else:  # benefit, cta
                action_desc = (
                    f"{char_anchor} standing in sunlit modern boardroom in {setting_anchor}, smiling warmly and shaking hands "
                    f"with a happy business client, genuine success moment, professional partnership."
                )
                camera_desc = "Medium shot slowly pushing forward, low-angle confident perspective"
                mood_desc = "Triumphant, validated business growth and partnership"

            prompt = (
                f"Cinematic photorealistic 35mm film scene. "
                f"Subject action: {action_desc}. "
                f"Environment: {setting_anchor}. "
                f"Camera direction: {camera_desc}. "
                f"Lighting: Natural volumetric cinematic lighting, photorealistic skin texture, soft shadows. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third. "
                f"Mood: {mood_desc}. "
                f"Visual style: High-end Netflix documentary aesthetic, ARRI Alexa 35, ultra-sharp 8k resolution, authentic human acting."
            )
            return prompt

        if visual_mode == "3d-story":
            char_3d = "A stylized 3D animated young entrepreneur character with expressive eyes, neat dark hair, wearing a navy hoodie and glasses"
            if role in ["hook", "problem"]:
                action_3d = f"{char_3d} slumped over a glowing desk late at night, staring in shock at an empty holographic calendar"
            elif role in ["explanation", "solution"]:
                action_3d = f"{char_3d} leaning forward with a bright lightbulb-moment grin as colorful 3D automation gears click together"
            else:
                action_3d = f"{char_3d} celebrating in a sunlit 3D studio as golden client notifications pop up around him"
            return (
                f"Stylized 3D animated short film scene, Pixar and Blender Cycles aesthetic. "
                f"Subject action: {action_3d}. "
                f"Context: '{clean_text[:80]}'. "
                f"Camera direction: {arch['camera']}. "
                f"Lighting: Soft global illumination, warm rim light, vibrant cyan and amber accents. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third. "
                f"Visual style: High-budget 3D character animation, subsurface scattering, smooth motion, 8k render."
            )

        if visual_mode == "2d-story":
            char_2d = "A clean 2D cel-shaded anime-style founder character with short dark hair, navy jacket, and thin glasses"
            if role in ["hook", "problem"]:
                action_2d = f"{char_2d} looking stressed at a desk surrounded by floating red warning notifications"
            elif role in ["explanation", "solution"]:
                action_2d = f"{char_2d} sketching a glowing cyan blueprint on a digital tablet with focused determination"
            else:
                action_2d = f"{char_2d} smiling confidently in a bright modern studio with rising emerald growth charts behind him"
            return (
                f"High-quality 2D illustrated animation, Studio Ghibli meets modern motion-design aesthetic. "
                f"Subject action: {action_2d}. "
                f"Context: '{clean_text[:80]}'. "
                f"Camera direction: {arch['camera']}. "
                f"Lighting: Crisp 2D cel shading, vibrant flat color palette with cyan and emerald highlights. "
                f"Composition: Vertical 9:16 framing, clean negative space in bottom third. "
                f"Visual style: Smooth 2D vector and hand-drawn anime motion, sharp linework, 8k."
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

        total_attempts = max(max_retries + 1, len(self.hf_tokens))
        for attempt in range(total_attempts):
            try:
                rem = self.get_remaining_quota()
                if rem <= 0:
                    raise WanQuotaExceededError(f"Wan 2.2 daily quota reached ({self.max_daily_limit}/{self.max_daily_limit}).")
                active_tok = self._current_token()
                print(f"[WanProvider] Remaining quota: {rem}/{self.max_daily_limit} (Token {self._token_idx + 1}/{max(1, len(self.hf_tokens))}). Enqueueing to {self.space_host}...")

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
