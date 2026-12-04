"""Live API credential storage and validators for Instagram Graph API and YouTube Data API v3."""
import os
import json
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, Optional

from publisher.config import PublisherConfig
from publisher.youtube.client import YouTubePublisher

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "trend_engine" / "data" / "trends.db"

CREDENTIAL_KEYS = [
    "INSTAGRAM_ACCOUNT_ID",
    "INSTAGRAM_ACCESS_TOKEN",
    "YOUTUBE_CLIENT_ID",
    "YOUTUBE_CLIENT_SECRET",
    "YOUTUBE_REFRESH_TOKEN",
    "YOUTUBE_ACCESS_TOKEN",
    "GITHUB_TOKEN",
    "HF_TOKENS",
    "GEMINI_API_KEY",
]


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_credentials_schema():
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS platform_credentials (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                creds_json TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()


init_credentials_schema()


def load_saved_credentials_into_env() -> Dict[str, str]:
    """Loads saved dashboard credentials from Supabase (if configured) or SQLite and applies them to os.environ."""
    PublisherConfig.from_env()
    saved: Dict[str, str] = {}

    try:
        from dashboard.supabase_state import load_state_json
        sb_data = load_state_json("_state/credentials.json")
        if isinstance(sb_data, dict):
            saved.update({k: str(v) for k, v in sb_data.items() if v})
    except Exception:
        pass

    if not saved:
        with _get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT creds_json FROM platform_credentials WHERE id = 1")
            row = c.fetchone()
        if row:
            try:
                saved = json.loads(row["creds_json"])
            except Exception:
                saved = {}

    for k in CREDENTIAL_KEYS:
        val = str(saved.get(k, "")).strip()
        if val:
            os.environ[k] = val
    return saved


def save_platform_credentials(updates: Dict[str, Optional[str]]) -> Dict[str, str]:
    """Saves non-empty credential updates to SQLite, Supabase, and updates os.environ immediately."""
    current = load_saved_credentials_into_env()
    for k in CREDENTIAL_KEYS:
        if k in updates and updates[k] is not None:
            val = str(updates[k]).strip()
            if val:
                if k == "HF_TOKENS":
                    merged_hf: list = []
                    for existing_t in str(current.get("HF_TOKENS", "")).split(","):
                        ec = existing_t.strip()
                        if ec and ec not in merged_hf:
                            merged_hf.append(ec)
                    for new_t in val.split(","):
                        nc = new_t.strip()
                        if nc and nc not in merged_hf:
                            merged_hf.append(nc)
                    val = ",".join(merged_hf)
                current[k] = val
                os.environ[k] = val
    with _get_conn() as conn:
        c = conn.cursor()
        c.execute("""
            INSERT INTO platform_credentials (id, creds_json, updated_at)
            VALUES (1, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                creds_json = excluded.creds_json,
                updated_at = CURRENT_TIMESTAMP
        """, (json.dumps(current),))
        conn.commit()
    try:
        from dashboard.supabase_state import save_state_json
        save_state_json("_state/credentials.json", current)
    except Exception:
        pass
    return current


def _mask_secret(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 10:
        return "*" * len(val)
    return f"{val[:4]}...{val[-4:]}"


def get_credentials_summary() -> Dict[str, Any]:
    """Returns current account IDs and masked token status without exposing full secrets."""
    load_saved_credentials_into_env()
    PublisherConfig.from_env()

    hf_list: list = []
    for t in os.environ.get("HF_TOKENS", "").split(","):
        tc = t.strip()
        if tc and tc not in hf_list:
            hf_list.append(tc)
    single_hf = os.environ.get("HF_TOKEN", "").strip()
    if single_hf and single_hf not in hf_list:
        hf_list.append(single_hf)

    return {
        "instagram_account_id": os.environ.get("INSTAGRAM_ACCOUNT_ID", "").strip(),
        "instagram_token_masked": _mask_secret(os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()),
        "youtube_client_id": os.environ.get("YOUTUBE_CLIENT_ID", "").strip(),
        "youtube_secret_masked": _mask_secret(os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()),
        "youtube_refresh_masked": _mask_secret(os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()),
        "github_token_masked": _mask_secret(os.environ.get("GITHUB_TOKEN", "").strip()),
        "gemini_masked": _mask_secret(os.environ.get("GEMINI_API_KEY", "").strip()),
        "hf_tokens_count": len(hf_list),
        "hf_tokens_masked": [_mask_secret(t) for t in hf_list],
    }


def validate_instagram_credentials() -> Dict[str, Any]:
    """Verifies that INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_ACCOUNT_ID are valid against Meta Graph API."""
    load_saved_credentials_into_env()
    cfg = PublisherConfig.from_env()
    if not cfg.access_token or not cfg.instagram_account_id:
        return {
            "valid": False,
            "error": "Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_ACCOUNT_ID.",
        }

    url = (
        f"{cfg.base_url.rstrip('/')}/{cfg.api_version}/{cfg.instagram_account_id}"
        f"?fields=id,username&access_token={cfg.access_token}"
    )
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("id"):
            return {
                "valid": True,
                "account_id": data.get("id"),
                "username": data.get("username") or cfg.instagram_account_id,
                "dry_run_env": cfg.dry_run,
            }
        return {"valid": False, "error": f"Unexpected Graph API response: {data}"}
    except urllib.error.HTTPError as e:
        try:
            err_body = json.loads(e.read().decode("utf-8"))
            msg = err_body.get("error", {}).get("message") or str(e)
        except Exception:
            msg = f"HTTP {e.code}: {e.reason}"
        return {"valid": False, "error": msg}
    except Exception as e:
        return {"valid": False, "error": str(e)}


def validate_youtube_credentials() -> Dict[str, Any]:
    """Verifies YouTube OAuth2 token / refresh token against YouTube Data API v3."""
    load_saved_credentials_into_env()
    yt = YouTubePublisher(dry_run=False)
    token = yt.refresh_access_token() if yt.refresh_token else yt.access_token
    if not token:
        return {
            "valid": False,
            "error": "Missing YouTube credentials (Client ID, Client Secret, and Refresh Token).",
        }

    url = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data.get("items", [])
        if items:
            title = items[0].get("snippet", {}).get("title", "Connected Channel")
            return {"valid": True, "channel": title, "channel_id": items[0].get("id")}
        return {"valid": False, "error": "Token is valid, but no YouTube channel was found on this account."}
    except urllib.error.HTTPError as e:
        try:
            err_body = json.loads(e.read().decode("utf-8"))
            msg = err_body.get("error", {}).get("message") or str(e)
        except Exception:
            msg = f"HTTP {e.code}: {e.reason}"
        return {"valid": False, "error": msg}
    except Exception as e:
        return {"valid": False, "error": str(e)}
