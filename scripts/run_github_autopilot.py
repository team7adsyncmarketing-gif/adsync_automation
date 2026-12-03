"""Standalone GitHub Actions Runner for AdSync Daily Autopilot (7 GB RAM, FFmpeg pre-installed)."""
import os
import sys
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Force lightweight edge-tts + word timings on GitHub Actions so no 340MB Kokoro download is needed
os.environ.setdefault("USE_CLOUD_TTS", "1")

from dashboard.autopilot import run_autopilot_pipeline


def main():
    style = os.environ.get("AUTOPILOT_STYLE", "random").strip() or "random"
    duration_mode = os.environ.get("AUTOPILOT_DURATION_MODE", "random").strip() or "random"
    live_mode = os.environ.get("AUTOPILOT_LIVE_MODE", "0").strip().lower() in ("1", "true", "yes")
    auto_ig = os.environ.get("AUTOPILOT_INSTAGRAM", "1").strip().lower() in ("1", "true", "yes")
    auto_yt = os.environ.get("AUTOPILOT_YOUTUBE", "0").strip().lower() in ("1", "true", "yes")

    # Safety: if live_mode requested for Instagram, require token & account ID
    if live_mode and auto_ig and not (os.environ.get("INSTAGRAM_ACCESS_TOKEN") and os.environ.get("INSTAGRAM_ACCOUNT_ID")):
        print("[GitHub Autopilot] Warning: INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_ACCOUNT_ID missing; switching IG to dry-run.")
        live_mode = False

    cfg = {
        "enabled": True,
        "auto_instagram": auto_ig,
        "auto_youtube": auto_yt,
        "live_mode": live_mode,
        "duration_mode": duration_mode,
    }
    slot = {"id": 99, "style": style, "enabled": True}

    print(f"[GitHub Autopilot] Starting run (style={style}, duration={duration_mode}, live={live_mode}, ig={auto_ig}, yt={auto_yt})...")
    res = run_autopilot_pipeline(slot=slot, cfg=cfg)
    print("[GitHub Autopilot] Result:", json.dumps(res, indent=2))
    if res.get("status") == "FAILED":
        sys.exit(1)


if __name__ == "__main__":
    main()
