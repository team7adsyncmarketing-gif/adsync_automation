"""Live API credential validators for Instagram Graph API and YouTube Data API v3."""
import json
import urllib.request
import urllib.error
from typing import Dict, Any

from publisher.config import PublisherConfig
from publisher.youtube.client import YouTubePublisher


def validate_instagram_credentials() -> Dict[str, Any]:
    """Verifies that INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_ACCOUNT_ID are valid against Meta Graph API."""
    cfg = PublisherConfig.from_env()
    if not cfg.access_token or not cfg.instagram_account_id:
        return {
            "valid": False,
            "error": "Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_ACCOUNT_ID in environment.",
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
    yt = YouTubePublisher(dry_run=False)
    token = yt.refresh_access_token() if yt.refresh_token else yt.access_token
    if not token:
        return {
            "valid": False,
            "error": "Missing YouTube credentials (set YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN or YOUTUBE_ACCESS_TOKEN).",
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
