"""Lightweight JSON state sync using Supabase Storage (no SQL migrations needed)."""
import json
import os
import urllib.request
import urllib.error
from typing import Optional, Dict, Any


def _get_sb_cfg():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_BUCKET", "adsync-reels").strip() or "adsync-reels"
    return url, key, bucket


def save_state_json(object_name: str, data: Dict[str, Any], timeout: int = 10) -> bool:
    """Uploads a JSON config object to Supabase Storage using the service_role key."""
    url, key, bucket = _get_sb_cfg()
    if not (url and key):
        return False
    clean_obj = object_name.lstrip("/")
    endpoint = f"{url}/storage/v1/object/{bucket}/{clean_obj}"
    body = json.dumps(data, indent=2).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "application/json",
        "x-upsert": "true",
    }
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status in (200, 201)
    except Exception as e:
        print(f"[SupabaseState] Save notice for {clean_obj}: {e}")
        return False


def load_state_json(object_name: str, timeout: int = 10) -> Optional[Dict[str, Any]]:
    """Downloads a JSON config object from Supabase Storage using authenticated GET."""
    url, key, bucket = _get_sb_cfg()
    if not (url and key):
        return None
    clean_obj = object_name.lstrip("/")
    endpoint = f"{url}/storage/v1/object/authenticated/{bucket}/{clean_obj}"
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
    }
    req = urllib.request.Request(endpoint, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[SupabaseState] Load notice for {clean_obj}: HTTP {e.code}")
        return None
    except Exception:
        return None
