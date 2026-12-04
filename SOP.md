# AdSync Labs — Autonomous AI Video & Multi-Platform Publishing SOP

> **Live Dashboard:** `https://adsync-automation.onrender.com`  
> **Repository:** `team7adsyncmarketing-gif/adsync_automation` (`main` branch)

---

## 1. System Architecture Overview

AdSync Automation is a zero-laptop, cloud-native AI short-form video studio and autonomous publishing system built for B2B lead generation and agency growth (`adsyncmarketing.com`).

```text
+-------------------+      POST /api/autopilot/run-now      +-----------------------------+
|  cron-job.org     | ------------------------------------> |  Render Web App (Docker)    |
|  (9 AM / 6 PM IST)|                                       |  FastAPI Control Center     |
+-------------------+                                       +--------------+--------------+
                                                                           |
                                                   GitHub workflow_dispatch |
                                                                           v
+-------------------+   _state/credentials.json             +-----------------------------+
|  Supabase Storage | <-----------------------------------> |  GitHub Actions Runner      |
|  Bucket:          |   _state/autopilot.json               |  ubuntu-latest (7 GB RAM)   |
|  adsync-reels     |   _state/autopilot_logs.json          |  FFmpeg + DejaVu + edge-tts |
+---------+---------+                                       +--------------+--------------+
          ^                                                                |
          |  1. Upload MP4 (reels/*.mp4)                                   | 2. Generate 4-5 clips
          |  2. Instagram/YouTube pull public URL                          v
          |  3. Auto-delete MP4 after IG publish            +-----------------------------+
          +-------------------------------------------------|  Gemini + Wan 2.2 ZeroGPU   |
                                                            |  Multi-HF Token Rotation    |
                                                            +-----------------------------+
```

### Core Services & Responsibilities
1. **Render Web Service (`Dockerfile`, `render.yaml`)**
   - Serves the Swiss Editorial Studio SPA (`dashboard/static/index.html`) and FastAPI backend (`dashboard/server.py`).
   - Validates Instagram/YouTube credentials live, stores settings into SQLite + Supabase Storage (`_state/*.json`), syncs `GEMINI_API_KEY` to Supabase, and dispatches `.github/workflows/daily-autopilot.yml` when **Run 1 Video Now** or `/api/autopilot/run-now` is triggered.
2. **GitHub Actions Compute Runner (`.github/workflows/daily-autopilot.yml`, `scripts/run_github_autopilot.py`)**
   - Provides 7 GB RAM, FFmpeg, and `fonts-dejavu-core` for heavy AI video stitching and subtitle burning without overflowing Render's 512 MB free-tier memory.
   - Pulls the latest credentials and Autopilot settings directly from Supabase Storage at runtime so you never need to edit GitHub Secrets when rotating social accounts or Hugging Face tokens.
3. **Supabase Storage (`dashboard/supabase_state.py`, `publisher/supabase_uploader.py`)**
   - Acts as persistent cloud state storage across ephemeral Render/GitHub Actions containers (`_state/credentials.json`, `_state/autopilot.json`, `_state/autopilot_logs.json`, `_state/wan_quota.json`).
   - Temporarily hosts rendered MP4s under `reels/<video_name>` so Instagram Graph API can ingest the public video URL, then automatically deletes the remote MP4 once published to keep storage usage near 0 MB.
4. **External Exact-Time Cron (`cron-job.org`)**
   - Pings `POST https://adsync-automation.onrender.com/api/autopilot/run-now` at `09:00` and `18:00` `Asia/Kolkata` (IST), waking Render and dispatching GitHub Actions on the exact minute without relying on GitHub's best-effort `schedule:` triggers.

---

## 2. End-to-End Video Production Pipeline

Executed by `dashboard/autopilot.py` (`run_autopilot_pipeline`) → `dashboard/generator.py` (`generate_short`):

1. **Topic Generation & Deduplication (`trend_engine/analysis/creative_director.py`)**
   - Fetches the last 12 topics from `get_autopilot_logs(12)` (synced via Supabase `_state/autopilot_logs.json`).
   - Calls Gemini (`gemini-3-flash-preview` → fallback `gemini-2.5-flash` → `gemini-flash-latest`) via `generate_topic_with_gemini(avoid_topics=...)` to invent a fresh story topic, hook, and 5 hashtags.
   - If Gemini is unavailable, selects an unused entry from an 8-topic B2B agency fallback pool so the same video is never repeated.
2. **Story Script, Character & Per-Scene Direction (`creative_director.py`)**
   - Target length is randomized (`15`, `16`, `18`, or `20` seconds) or fixed via `duration_mode` (`4` scenes for `<=17s`, `5` scenes for `18-20s`).
   - Generates a unique main character per video and distinct per-scene `visual_prompt`s (different locations, lighting, color moods, and camera angles).
3. **Cloud Voiceover & Word-Level Captions (`dashboard/cloud_tts.py`, `dashboard/captions.py`)**
   - Randomly rotates or locks voices from `VOICE_POOL` (`am_puck`, `am_michael`, `am_adam`, `af_bella`, `af_heart`, `bf_emma`).
   - Generates audio via `edge-tts` with `boundary="WordBoundary"` to capture exact word-by-word millisecond timestamps (`words.json`), then compiles kinetic ASS subtitles (`DejaVu Sans`) with cyan keyword highlights.
4. **AI Video Clip Generation (`dashboard/wan_provider.py`)**
   - Rotates styles across `wan2-human-story`, `wan2-3d-story`, `wan2-2d-story`, and `wan2-cinematic` (matching each prompt's visual style).
   - Streams Wan 2.2 14B Text-to-Video clips (`4.0s` each) from `https://upsampler-wan-2-2-14b-text-to-video.hf.space`.
   - Automatically rotates across every comma-separated token in `HF_TOKENS` when a token hits ZeroGPU quota; completes cleanly if `>= 2` real Wan clips succeed (`refuses static slideshow fallback` in Autopilot when `< 2` succeed).
5. **Continuous Motion Composition & Branding (`dashboard/generator.py`, `dashboard/branding.py`)**
   - Probes each clip's exact duration via `ffprobe` and scales `setpts` continuously across the full narration duration (or forward-reverse ping-pong for long scenes) — eliminating freeze-frame stalls between clips.
   - Applies Ken Burns push-in / lateral camera motion, overlays top hook badges + `adsync-logo.png` dark glass watermark, concatenates scenes with AAC audio, and burns `.ass` captions.
6. **Multi-Platform Publishing & Cleanup (`publisher/manager.py`, `publisher/youtube/client.py`)**
   - Uploads MP4 to Supabase Storage (`reels/<slug>.mp4`).
   - If `LIVE Publishing Mode` is ON:
     - **Instagram Reels:** Publishes via Meta Graph API (`v21.0`) using `INSTAGRAM_ACCOUNT_ID` + `INSTAGRAM_ACCESS_TOKEN`, records `ig_permalink`, and deletes `reels/<slug>.mp4` from Supabase Storage.
     - **YouTube Shorts:** Refreshes OAuth2 access token via `YOUTUBE_REFRESH_TOKEN` and uploads via YouTube Data API v3 (`videos.insert`), recording `yt_permalink`.
   - Records status, platform outcomes, permalinks, and errors into `_state/autopilot_logs.json`.

---

## 3. Environment Variables & Secrets Reference

| Key | Where Configured | Purpose |
| :--- | :--- | :--- |
| `SUPABASE_URL` | Render Env + GitHub Secrets | Supabase project URL for storage & state JSONs |
| `SUPABASE_KEY` | Render Env + GitHub Secrets | Supabase `service_role` key |
| `SUPABASE_BUCKET` | Render Env + GitHub Secrets | Storage bucket name (`adsync-reels`) |
| `GEMINI_API_KEY` | Render Env / GitHub Secrets (auto-synced to Supabase) | Gemini topic, script, caption, and hashtag generation |
| `HF_TOKENS` | Dashboard Account Settings (auto-appends) | Comma-separated Hugging Face tokens for ZeroGPU rotation |
| `GITHUB_TOKEN` | Dashboard Account Settings | Fine-grained GitHub PAT with `Actions: Read and write` on `adsync_automation` |
| `INSTAGRAM_ACCOUNT_ID` | Dashboard Account Settings | Instagram Business Account numeric ID |
| `INSTAGRAM_ACCESS_TOKEN` | Dashboard Account Settings | Long-lived Meta Graph API page/IG token |
| `YOUTUBE_CLIENT_ID` | Dashboard Account Settings | Google Cloud OAuth 2.0 Web Client ID |
| `YOUTUBE_CLIENT_SECRET` | Dashboard Account Settings | Google Cloud OAuth 2.0 Client Secret |
| `YOUTUBE_REFRESH_TOKEN` | Dashboard Account Settings | Long-lived OAuth 2.0 Refresh Token (`youtube.upload` scope) |
| `USE_CLOUD_TTS` | Dockerfile (`1`) & GitHub Workflow (`1`) | Uses `edge-tts` instead of local Kokoro weights |

---

## 4. Standard Operating Procedures

### A. Daily Operations Checklist
1. Open the **Autopilot** tab on `https://adsync-automation.onrender.com`.
2. Verify:
   - Master button shows **`AUTOPILOT ACTIVE`** (orange button toggled ON).
   - **`Auto-Upload to Instagram Reels`** shows green `✅ Valid (@handle)` and is checked.
   - **`LIVE Publishing Mode (No Dry-Run)`** is checked when you want real public posts (leave unchecked for safe dry-run simulations).
   - **Account Settings → Hugging Face Tokens** has enough active tokens (`~3 tokens` per daily 16–20s Reel; `~6 tokens` for 2 Reels/day).
3. Monitor **Recent Autopilot Runs** (auto-refreshes every 15s) for `COMPLETED`, `View Reel ↗`, or any error messages.

### B. Connecting YouTube Shorts Auto-Upload (One-Time Setup)
Because `publisher/youtube/client.py` uploads via OAuth2 (`videos.insert`), you need 3 values: **Client ID**, **Client Secret**, and **Refresh Token**.

1. **Create Google Cloud OAuth Credentials:**
   - Open Google Cloud Console → select or create a project.
   - Go to **APIs & Services → Library**, search for **YouTube Data API v3**, and click **Enable**.
   - Go to **APIs & Services → OAuth consent screen**:
     - Choose **External** → fill App Name (`AdSync Automation`), support email, and developer contact email.
     - Under **Scopes**, add `https://www.googleapis.com/auth/youtube.upload` (and optionally `https://www.googleapis.com/auth/youtube.readonly`).
     - Under **Test users**, add the exact Gmail/Google account that owns your YouTube channel *(critical while the app is in Testing mode!)*.
   - Go to **APIs & Services → Credentials → + CREATE CREDENTIALS → OAuth client ID**:
     - Application type: **Web application**
     - Under **Authorized redirect URIs**, add: `https://developers.google.com/oauthplayground`
     - Click **Create** and copy your **`Client ID`** and **`Client Secret`**.

2. **Generate Your Refresh Token (via OAuth Playground):**
   - Open https://developers.google.com/oauthplayground
   - Click the **⚙️ Gear icon** (top-right) → check **Use your own OAuth credentials** → paste your **`OAuth Client ID`** and **`OAuth Client secret`**.
   - In the left Step 1 list, enter/select both scopes:
     - `https://www.googleapis.com/auth/youtube.upload`
     - `https://www.googleapis.com/auth/youtube.readonly`
   - Click **Authorize APIs**, sign in with the Google account that owns your YouTube channel, and click **Continue / Allow** on any unverified-app warning.
   - In Step 2, click **Exchange authorization code for tokens** and copy the **`Refresh token`**.

3. **Connect in AdSync Dashboard:**
   - Open `https://adsync-automation.onrender.com` → **Autopilot** tab → **Company Social Accounts & API Keys**.
   - Paste **`YouTube Client ID`**, **`YouTube Client Secret`**, and **`YouTube Refresh Token`**.
   - Click **💾 Save Account Credentials**.
   - Confirm **`Auto-Upload to YouTube Shorts`** turns green (`✅ Valid (<Channel Name>)`), then check the **`Auto-Upload to YouTube Shorts`** box.

> **Important Note on Testing Mode:** If your Google OAuth Consent Screen remains in **Testing** status, Google expires refresh tokens every **7 days** (you would need to click **Publish App** on OAuth consent screen to avoid weekly expiry, or re-generate a refresh token). Uploading via API while in Testing/Unverified mode may also lock uploaded videos to private unless Google verifies the app or your channel meets API audit rules—verify your first test Short's visibility on YouTube Studio.

### C. Adding / Rotating Hugging Face Tokens
- Each free Hugging Face account provides ~60s of ZeroGPU per day (~1.5–2 Wan 2.2 clips).
- Tokens must come from **separate Hugging Face accounts** (creating multiple tokens on the same HF account shares the same daily ZeroGPU quota).
- To add more capacity, paste one or more comma-separated `hf_...` tokens into **Account Settings → Add Hugging Face Token(s)** and click **Save Account Credentials**. New tokens automatically append to the rotation pool without erasing existing tokens.

### D. Switching Instagram Accounts
1. Paste the new **Instagram Business Account ID** and **Long-Lived Graph API Access Token** into **Account Settings**.
2. Click **Save Account Credentials** — the validator immediately verifies `@username` against Meta Graph API and updates `_state/credentials.json` in Supabase for both Render and GitHub Actions.

---

## 5. Troubleshooting Runbook

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `Wan 2.2 ZeroGPU error: Gradio generation error: null` | Daily ZeroGPU seconds exhausted across active HF accounts or Space busy | Wait for daily reset, disable one daily slot (run 1 Reel/day), or add tokens from additional HF accounts |
| Scheduled 9 AM / 6 PM run missed in GitHub Actions | GitHub free-tier `schedule:` crons are best-effort and can be dropped | Ensure `cron-job.org` `POST` jobs to `/api/autopilot/run-now` are enabled (`Asia/Kolkata` timezone) |
| **Run 1 Video Now** doesn't trigger GitHub Actions | `GITHUB_TOKEN` missing or lacks `Actions: Read and write` permission | Generate a fine-grained PAT on `adsync_automation` with **Actions: Read and write** + **Contents: Read**, save in Account Settings |
| YouTube check says `Invalid` | Missing `youtube.readonly` scope or expired 7-day Testing refresh token | Re-authorize in OAuth Playground with both `youtube.upload` + `youtube.readonly` scopes (and Publish App on OAuth Consent Screen) |
| Save/UI takes 15–20s after inactivity | Render free tier cold-start wake-up | Normal on Render Free plan; external `cron-job.org` uses 30s timeout to accommodate wake-up |

---

## 6. Clean Repository Structure

```text
adsync_automation/
├── .github/workflows/daily-autopilot.yml   # 7GB RAM automated cloud runner
├── assets/branding/                        # AdSync logos & icons for video watermarks
├── dashboard/                              # FastAPI server, Autopilot, Wan 2.2, TTS, captions, UI
│   ├── autopilot.py
│   ├── branding.py
│   ├── captions.py
│   ├── cloud_tts.py
│   ├── credentials.py
│   ├── generator.py
│   ├── qc.py
│   ├── scheduler.py
│   ├── server.py
│   ├── supabase_db.py
│   ├── supabase_state.py
│   ├── wan_provider.py
│   ├── test_e2e.py / test_stage9.py / test_stage10.py
│   └── static/index.html                   # Swiss Editorial Studio web UI
├── publisher/                              # Instagram Graph API, YouTube Data API v3, Supabase uploader
│   ├── youtube/client.py
│   ├── config.py / client.py / manager.py / supabase_uploader.py / test_publisher.py
├── scripts/
│   ├── run_github_autopilot.py             # Entrypoint for GitHub Actions runner
│   ├── migrate_to_supabase.py / supabase_schema.sql
├── trend_engine/                           # Creative Director, trend scoring, competitor analysis & tests
├── worker/                                 # Optional standalone cloud render worker
├── Dockerfile                              # Production Render Docker image
├── render.yaml                             # Render blueprint
├── requirements.txt                        # Python dependencies
├── run_dashboard.py                        # Local dev server launcher
└── SOP.md                                  # This Standard Operating Procedure
```
