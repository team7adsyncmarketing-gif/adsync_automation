"""Standalone GitHub Actions Runner for AdSync Daily Autopilot (7 GB RAM, FFmpeg pre-installed).

Reads the latest company Instagram/YouTube credentials and Autopilot settings
directly from Supabase (configured via the Dashboard UI), so you never need to
edit GitHub Secrets when switching accounts.
"""
import os
import sys
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Force lightweight edge-tts + word timings on GitHub Actions
os.environ.setdefault("USE_CLOUD_TTS", "1")

from dashboard.credentials import load_saved_credentials_into_env
from dashboard.autopilot import load_autopilot_config, run_autopilot_pipeline


def main():
    # 1. Pull latest company accounts & Autopilot config saved from Dashboard UI
    load_saved_credentials_into_env()
    dash_cfg = load_autopilot_config()

    event_name = os.environ.get("GITHUB_EVENT_NAME", "workflow_dispatch")
    if event_name == "schedule" and not dash_cfg.get("enabled", False):
        print("[GitHub Autopilot] Autopilot is PAUSED in Dashboard UI. Skipping scheduled run.")
        return

    style = os.environ.get("AUTOPILOT_STYLE", "").strip()
    if not style:
        slots = dash_cfg.get("slots", [])
        style = (slots[0].get("style") if slots else None) or "random"

    duration_mode = os.environ.get("AUTOPILOT_DURATION_MODE", "").strip() or dash_cfg.get("duration_mode", "random")
    live_env = os.environ.get("AUTOPILOT_LIVE_MODE", "").strip().lower()
    live_mode = (live_env in ("1", "true", "yes")) if live_env else bool(dash_cfg.get("live_mode", False))

    ig_env = os.environ.get("AUTOPILOT_INSTAGRAM", "").strip().lower()
    auto_ig = (ig_env in ("1", "true", "yes")) if ig_env else bool(dash_cfg.get("auto_instagram", True))

    yt_env = os.environ.get("AUTOPILOT_YOUTUBE", "").strip().lower()
    auto_yt = (yt_env in ("1", "true", "yes")) if yt_env else bool(dash_cfg.get("auto_youtube", False))

    if live_mode and auto_ig and not (os.environ.get("INSTAGRAM_ACCESS_TOKEN") and os.environ.get("INSTAGRAM_ACCOUNT_ID")):
        print("[GitHub Autopilot] Warning: Instagram token/ID missing; switching IG to dry-run.")
        live_mode = False

    cfg = {
        "enabled": True,
        "auto_instagram": auto_ig,
        "auto_youtube": auto_yt,
        "live_mode": live_mode,
        "duration_mode": duration_mode,
        "voice_mode": dash_cfg.get("voice_mode", "random"),
    }
    slot = {"id": 99, "style": style, "enabled": True}

    print(f"[GitHub Autopilot] Starting run (style={style}, duration={duration_mode}, live={live_mode}, ig={auto_ig}, yt={auto_yt})...")
    res = run_autopilot_pipeline(slot=slot, cfg=cfg)
    print("[GitHub Autopilot] Result:", json.dumps(res, indent=2))
    if res.get("status") == "FAILED":
        sys.exit(1)


if __name__ == "__main__":
    main()
