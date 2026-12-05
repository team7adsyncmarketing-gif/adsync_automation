"""AdSync Daily Autopilot Engine — Automated Video Generation & Multi-Platform Publishing."""
import json
import random
import sqlite3
import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from trend_engine.analysis.creative_director import AICreativeDirector
from dashboard.generator import generate_short
from publisher.config import PublisherConfig
from publisher.manager import ReelPublishManager
from publisher.youtube.client import YouTubePublisher
from publisher.supabase_uploader import SupabaseStorageClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "trend_engine" / "data" / "trends.db"

WAN_STYLES = [
    "wan2-human-story",
    "wan2-3d-story",
    "wan2-2d-story",
    "wan2-cinematic",
]

VOICE_POOL = [
    "am_puck",
    "am_michael",
    "am_adam",
    "af_bella",
    "af_heart",
    "bf_emma",
]

DEFAULT_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "auto_instagram": False,
    "auto_youtube": False,
    "live_mode": False,
    "duration_mode": "random",
    "voice_mode": "random",
    "timezone_offset_minutes": 330,
    "slots": [
        {"id": 1, "enabled": True, "time": "09:00", "style": "random", "last_run_date": ""},
        {"id": 2, "enabled": True, "time": "18:00", "style": "random", "last_run_date": ""},
    ],
}


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_autopilot_schema():
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS video_catalog (
                video_id TEXT PRIMARY KEY,
                video_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                storage_url TEXT,
                title TEXT NOT NULL,
                topic TEXT,
                style TEXT,
                caption TEXT,
                hashtags_json TEXT,
                approved INTEGER DEFAULT 0,
                approved_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                engine_used TEXT,
                qc_json TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS autopilot_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                config_json TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS autopilot_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                slot_id INTEGER,
                topic TEXT,
                style TEXT,
                duration_sec INTEGER,
                video_id TEXT,
                ig_status TEXT,
                yt_status TEXT,
                status TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()


init_autopilot_schema()


def load_autopilot_config() -> Dict[str, Any]:
    try:
        from dashboard.supabase_state import load_state_json
        sb_cfg = load_state_json("_state/autopilot.json")
        if isinstance(sb_cfg, dict):
            merged = json.loads(json.dumps(DEFAULT_CONFIG))
            merged.update(sb_cfg)
            return merged
    except Exception:
        pass

    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT config_json FROM autopilot_config WHERE id = 1")
        row = c.fetchone()
        if not row:
            save_autopilot_config(DEFAULT_CONFIG)
            return json.loads(json.dumps(DEFAULT_CONFIG))
        try:
            saved = json.loads(row["config_json"])
            merged = json.loads(json.dumps(DEFAULT_CONFIG))
            merged.update(saved)
            return merged
        except Exception:
            return json.loads(json.dumps(DEFAULT_CONFIG))


def save_autopilot_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("""
            INSERT INTO autopilot_config (id, config_json, updated_at)
            VALUES (1, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                config_json = excluded.config_json,
                updated_at = CURRENT_TIMESTAMP
        """, (json.dumps(cfg),))
        conn.commit()
    try:
        from dashboard.supabase_state import save_state_json
        save_state_json("_state/autopilot.json", cfg)
    except Exception:
        pass
    return cfg


def get_autopilot_logs(limit: int = 15) -> List[Dict[str, Any]]:
    try:
        from dashboard.supabase_state import load_state_json
        sb_logs = load_state_json("_state/autopilot_logs.json")
        if isinstance(sb_logs, dict) and isinstance(sb_logs.get("logs"), list):
            return sb_logs["logs"][:limit]
    except Exception:
        pass
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM autopilot_logs ORDER BY log_id DESC LIMIT ?", (limit,))
        return [dict(r) for r in c.fetchall()]


def _record_log(
    slot_id: Optional[int],
    topic: str,
    style: str,
    duration_sec: int,
    video_id: str,
    ig_status: str,
    yt_status: str,
    status: str,
    error_message: str = "",
    ig_permalink: str = "",
    yt_permalink: str = "",
):
    now_iso = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("""
            INSERT INTO autopilot_logs (slot_id, topic, style, duration_sec, video_id, ig_status, yt_status, status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (slot_id, topic, style, duration_sec, video_id, ig_status, yt_status, status, error_message))
        conn.commit()
    try:
        from dashboard.supabase_state import load_state_json, save_state_json
        existing = load_state_json("_state/autopilot_logs.json")
        logs_list = existing.get("logs", []) if isinstance(existing, dict) else []
        logs_list.insert(0, {
            "created_at": now_iso,
            "slot_id": slot_id,
            "topic": topic,
            "style": style,
            "duration_sec": duration_sec,
            "video_id": video_id,
            "ig_status": ig_status,
            "ig_permalink": ig_permalink,
            "yt_status": yt_status,
            "yt_permalink": yt_permalink,
            "status": status,
            "error_message": error_message,
        })
        save_state_json("_state/autopilot_logs.json", {"logs": logs_list[:30]})
    except Exception:
        pass


def _resolve_duration(duration_mode: str) -> int:
    if duration_mode == "fixed_16":
        return 16
    if duration_mode == "fixed_18":
        return 18
    if duration_mode == "fixed_20":
        return 20
    return random.choice([15, 16, 18, 20])


def run_autopilot_pipeline(slot: Optional[Dict[str, Any]] = None, cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Executes one complete Autopilot cycle: Gemini topic -> Wan 2.2 render -> Supabase -> IG/YT publish."""
    cfg = cfg or load_autopilot_config()
    slot_id = slot.get("id") if slot else None
    requested_style = (slot or {}).get("style", "random")
    chosen_style = random.choice(WAN_STYLES) if requested_style == "random" or requested_style not in WAN_STYLES else requested_style
    chosen_duration = _resolve_duration(cfg.get("duration_mode", "random"))
    requested_voice = cfg.get("voice_mode", "random")
    chosen_voice = random.choice(VOICE_POOL) if requested_voice == "random" or requested_voice not in VOICE_POOL else requested_voice

    director = AICreativeDirector()
    recent_topics = [str(l.get("topic", "")).strip() for l in get_autopilot_logs(12) if l.get("topic")]
    topic_data = director.generate_topic_with_gemini(avoid_topics=recent_topics)
    topic = topic_data.get("topic") or "Why Cheap Leads Quietly Kill Your Agency Margin"

    is_dry_run = not bool(cfg.get("live_mode", False))
    ig_status = "SKIPPED"
    ig_permalink = ""
    yt_status = "SKIPPED"
    yt_permalink = ""
    video_id = ""

    try:
        res = generate_short(
            topic=topic,
            style=chosen_style,
            voice=chosen_voice,
            speed=1.0,
            music="bed",
            duration=chosen_duration,
            allow_fallback=False,
        )
        if not str(res.get("engine_used", "")).startswith("wan"):
            raise RuntimeError(f"Refused to publish non-Wan video (engine={res.get('engine_used')}).")
        video_id = res["slug"]
        cta_text = res.get("cta") or "Tap the link in bio to scale your pipeline."
        social = director.generate_caption_and_hashtags(topic=topic, cta=cta_text)
        hashtags = social["hashtags"]
        caption_copy = f"{social['caption']}\n\n" + " ".join(f"#{t}" for t in hashtags)

        storage_url = None
        pub_cfg = PublisherConfig.from_env()
        if not is_dry_run and cfg.get("auto_instagram") and pub_cfg.supabase_url and pub_cfg.supabase_key:
            try:
                sb = SupabaseStorageClient(
                    supabase_url=pub_cfg.supabase_url,
                    supabase_key=pub_cfg.supabase_key,
                    bucket_name=pub_cfg.supabase_bucket,
                )
                storage_url = sb.upload_file(
                    local_path=res["video_path"],
                    destination_path=f"reels/{res['video_name']}",
                    content_type="video/mp4",
                )
            except Exception as sb_err:
                print(f"[Autopilot] Supabase upload notice: {sb_err}")

        with _get_conn() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO video_catalog (video_id, video_name, file_path, storage_url, title, topic, style, caption, hashtags_json, approved, engine_used, qc_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    storage_url = excluded.storage_url,
                    approved = 1
            """, (
                video_id,
                res["video_name"],
                res["video_path"],
                storage_url,
                res["title"],
                topic,
                chosen_style,
                caption_copy,
                json.dumps(hashtags),
                res.get("engine_used", "wan-2.2"),
                json.dumps(res.get("qc_report", {})),
            ))
            conn.commit()

        publish_errors: List[str] = []

        if cfg.get("auto_instagram"):
            ig_mgr = ReelPublishManager(pub_cfg)
            ig_res = ig_mgr.publish_reel(
                video_path=res["video_path"],
                caption_text=caption_copy,
                hashtags=hashtags,
                video_url=storage_url,
                dry_run=is_dry_run,
            )
            ig_status = ig_res.status
            ig_permalink = ig_res.permalink or ""
            print(f"[Autopilot] Instagram result: status={ig_status}, error={ig_res.error_message}")
            if ig_status == "FAILED":
                publish_errors.append(f"Instagram: {ig_res.error_message or 'Unknown Instagram error'}")
            if not is_dry_run and ig_status == "PUBLISHED" and storage_url and pub_cfg.supabase_url and pub_cfg.supabase_key:
                try:
                    sb_cleanup = SupabaseStorageClient(
                        supabase_url=pub_cfg.supabase_url,
                        supabase_key=pub_cfg.supabase_key,
                        bucket_name=pub_cfg.supabase_bucket,
                    )
                    sb_cleanup.delete_file(f"reels/{res['video_name']}")
                except Exception as cl_err:
                    print(f"[Autopilot] Supabase cleanup notice: {cl_err}")

        if cfg.get("auto_youtube"):
            yt_pub = YouTubePublisher(dry_run=is_dry_run)
            yt_res = yt_pub.publish_video(
                video_path=res["video_path"],
                title=res["title"][:95],
                description=caption_copy,
                tags=hashtags,
                privacy_status="public",
                dry_run=is_dry_run,
            )
            yt_status = yt_res.status
            yt_permalink = yt_res.permalink or ""
            print(f"[Autopilot] YouTube result: status={yt_status}, error={yt_res.error_message}")
            if yt_status == "FAILED":
                publish_errors.append(f"YouTube: {yt_res.error_message or 'Unknown YouTube error'}")

        any_published = ig_status in ("PUBLISHED", "DRY_RUN_SUCCESS") or yt_status in ("PUBLISHED", "DRY_RUN_SUCCESS")
        overall_status = "COMPLETED"
        if publish_errors:
            overall_status = "PARTIAL" if any_published else "FAILED"
        combined_err = " | ".join(publish_errors)

        _record_log(slot_id, topic, chosen_style, chosen_duration, video_id, ig_status, yt_status, overall_status, combined_err, ig_permalink, yt_permalink)
        return {
            "status": overall_status,
            "error": combined_err,
            "video_id": video_id,
            "topic": topic,
            "style": chosen_style,
            "duration_sec": chosen_duration,
            "ig_status": ig_status,
            "ig_permalink": ig_permalink,
            "yt_status": yt_status,
            "yt_permalink": yt_permalink,
        }
    except Exception as e:
        _record_log(slot_id, topic, chosen_style, chosen_duration, video_id, ig_status, yt_status, "FAILED", str(e), ig_permalink, yt_permalink)
        return {"status": "FAILED", "error": str(e), "topic": topic, "style": chosen_style}


def check_and_run_due_slots() -> Optional[Dict[str, Any]]:
    """Checks if any enabled daily Autopilot slot is due now and executes it once per day."""
    cfg = load_autopilot_config()
    if not cfg.get("enabled"):
        return None

    offset = datetime.timedelta(minutes=int(cfg.get("timezone_offset_minutes", 330)))
    now_local = datetime.datetime.utcnow() + offset
    today_str = now_local.strftime("%Y-%m-%d")
    now_hhmm = now_local.strftime("%H:%M")

    for slot in cfg.get("slots", []):
        if not slot.get("enabled"):
            continue
        if slot.get("last_run_date") == today_str:
            continue
        target_hhmm = str(slot.get("time", "")).strip()
        if target_hhmm and now_hhmm >= target_hhmm:
            # Mark today's date before running to prevent duplicate concurrent runs
            slot["last_run_date"] = today_str
            save_autopilot_config(cfg)
            print(f"[Autopilot] Triggering daily slot {slot.get('id')} ({target_hhmm})...")
            return run_autopilot_pipeline(slot=slot, cfg=cfg)
    return None
