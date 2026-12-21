"""Modular publisher adapters & token-health inspection for Sudip Ki Raat.

Adapters:
- InstagramReelsPublisher (Graph API v25.0 + comment A/B voting + token expiry check)
- FacebookPagePublisher (Meta Graph API for "Sudip Ki Raat" page Reels/Videos)
- YouTubeShortsPublisher (YouTube Data API v3 OAuth refresh-token adapter)

All publishing actions are triggered explicitly from manual review buttons in index.html.
No tokens are ever logged or echoed into output JSON.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import time
from typing import Any

import requests

IG_GRAPH = "https://graph.instagram.com/v25.0"
FB_GRAPH = "https://graph.facebook.com/v22.0"
YT_TOKEN_URL = "https://oauth2.googleapis.com/token"
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"

DEFAULT_FB_PAGE_NAME = os.environ.get("FB_PAGE_NAME") or "Sudip Ki Raat"


def _iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _parse_meta_token_health(token: str | None, label: str, app_id: str | None = None, app_secret: str | None = None) -> dict[str, Any]:
    if not token:
        return {
            "platform": label,
            "configured": False,
            "status": "missing",
            "days_left": None,
            "expires_at": None,
            "message": f"{label} token configured nahi hai (GitHub Secrets mein add karo).",
        }

    # Prefer Meta debug_token when app credentials exist
    if app_id and app_secret:
        try:
            r = requests.get(
                f"{FB_GRAPH}/debug_token",
                params={"input_token": token, "access_token": f"{app_id}|{app_secret}"},
                timeout=20,
            )
            j = r.json()
            data = j.get("data") or {}
            if r.ok and data:
                is_valid = bool(data.get("is_valid", False))
                exp_ts = int(data.get("expires_at") or data.get("data_access_expires_at") or 0)
                if not is_valid:
                    return {
                        "platform": label,
                        "configured": True,
                        "status": "expired",
                        "days_left": 0,
                        "expires_at": None,
                        "message": f"{label} token invalid ya expire ho chuka hai! Turant renew karo.",
                    }
                if exp_ts > 0:
                    exp_dt = dt.datetime.fromtimestamp(exp_ts, tz=dt.timezone.utc)
                    days = (exp_dt - dt.datetime.now(dt.timezone.utc)).total_seconds() / 86400.0
                    days_int = max(0, int(days))
                    status = "expired" if days <= 0 else ("expiring_soon" if days <= 7 else "ok")
                    msg = (
                        f"{label} token {days_int} din mein expire hoga!"
                        if status == "expiring_soon"
                        else (f"{label} token expire ho gaya!" if status == "expired" else f"{label} token healthy ({days_int} din bache).")
                    )
                    return {
                        "platform": label,
                        "configured": True,
                        "status": status,
                        "days_left": days_int,
                        "expires_at": exp_dt.isoformat(),
                        "message": msg,
                    }
                return {
                    "platform": label,
                    "configured": True,
                    "status": "ok",
                    "days_left": None,
                    "expires_at": None,
                    "message": f"{label} token valid (never-expiring / long-lived).",
                }
        except requests.RequestException:
            pass

    # Fallback lightweight probe against /me (works without app secret)
    endpoint = f"{IG_GRAPH}/me" if label == "instagram" else f"{FB_GRAPH}/me"
    try:
        r = requests.get(endpoint, params={"fields": "id,name", "access_token": token}, timeout=20)
        if r.ok:
            name = (r.json() or {}).get("name") or label
            return {
                "platform": label,
                "configured": True,
                "status": "ok",
                "days_left": None,
                "expires_at": None,
                "message": f"{label} token active ({name}). Expiry din dekhne ke liye META_APP_ID/SECRET optional hai.",
            }
        err = (r.json() or {}).get("error") or {}
        code = err.get("code")
        msg = err.get("message") or f"HTTP {r.status_code}"
        if code == 190 or r.status_code in (401, 403):
            return {
                "platform": label,
                "configured": True,
                "status": "expired",
                "days_left": 0,
                "expires_at": None,
                "message": f"{label} token EXPIRED/INVALID ({msg}). Naya long-lived token save karo.",
            }
        return {
            "platform": label,
            "configured": True,
            "status": "warning",
            "days_left": None,
            "expires_at": None,
            "message": f"{label} probe warning: {msg}",
        }
    except requests.RequestException as exc:
        return {
            "platform": label,
            "configured": True,
            "status": "warning",
            "days_left": None,
            "expires_at": None,
            "message": f"{label} network check fail: {type(exc).__name__}",
        }


def inspect_token_health() -> dict[str, Any]:
    """Return safe, secret-free health report for Instagram, Facebook, and YouTube adapters."""
    app_id = os.environ.get("META_APP_ID")
    app_secret = os.environ.get("META_APP_SECRET")

    ig = _parse_meta_token_health(os.environ.get("IG_TOKEN"), "instagram", app_id, app_secret)
    if ig["configured"] and not os.environ.get("IG_USER_ID"):
        ig["status"] = "warning"
        ig["message"] = "IG_TOKEN set hai par IG_USER_ID missing hai."

    fb = _parse_meta_token_health(os.environ.get("FB_PAGE_TOKEN"), "facebook", app_id, app_secret)
    if fb["configured"] and not os.environ.get("FB_PAGE_ID"):
        fb["status"] = "warning"
        fb["message"] = "FB_PAGE_TOKEN set hai par FB_PAGE_ID missing hai."
    fb["page_name"] = DEFAULT_FB_PAGE_NAME

    yt_ready = all(
        os.environ.get(k)
        for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    )
    if yt_ready:
        yt = {
            "platform": "youtube",
            "configured": True,
            "status": "ok",
            "days_left": None,
            "expires_at": None,
            "message": "YouTube Shorts OAuth credentials configured.",
        }
        try:
            r = requests.post(
                YT_TOKEN_URL,
                data={
                    "client_id": os.environ["YT_CLIENT_ID"],
                    "client_secret": os.environ["YT_CLIENT_SECRET"],
                    "refresh_token": os.environ["YT_REFRESH_TOKEN"],
                    "grant_type": "refresh_token",
                },
                timeout=20,
            )
            if not r.ok:
                yt["status"] = "expired"
                yt["message"] = f"YouTube refresh token invalid/expired (HTTP {r.status_code})."
        except requests.RequestException:
            yt["status"] = "warning"
            yt["message"] = "YouTube OAuth check network issue."
    else:
        yt = {
            "platform": "youtube",
            "configured": False,
            "status": "missing",
            "days_left": None,
            "expires_at": None,
            "message": "YouTube Shorts adapter ready (YT_CLIENT_ID/SECRET/REFRESH_TOKEN add karo).",
        }

    warnings = [
        item["message"]
        for item in (ig, fb, yt)
        if item["status"] in ("expired", "expiring_soon", "warning")
    ]
    return {
        "checked_at": _iso_now(),
        "has_warning": bool(warnings),
        "warnings": warnings,
        "platforms": {
            "instagram": ig,
            "facebook": fb,
            "youtube": yt,
        },
    }


class InstagramReelsPublisher:
    def __init__(self, user_id: str | None = None, token: str | None = None):
        self.user_id = user_id or os.environ.get("IG_USER_ID", "")
        self.token = token or os.environ.get("IG_TOKEN", "")

    def is_ready(self) -> bool:
        return bool(self.user_id and self.token)

    def fetch_votes(self, media_id: str | None) -> dict[str, Any]:
        """Count A/B comments on the previous reel. Tie or 0 votes -> A."""
        count = {"A": 0, "B": 0}
        if not self.token or not media_id:
            return {"winner": "A", "total": 0, "A": 0, "B": 0}

        url = f"{IG_GRAPH}/{media_id}/comments"
        params: dict[str, Any] | None = {"access_token": self.token, "fields": "text", "limit": 100}
        try:
            while url:
                r = requests.get(url, params=params, timeout=60)
                j = r.json()
                if "error" in j:
                    print("Comments nahi mile:", j["error"].get("message"))
                    break
                for c in j.get("data", []):
                    txt = (c.get("text") or "").strip()
                    m = re.match(r"\W*(?:option\s*)?(a|b|ए|बी)(?![\w\u0900-\u097F])", txt, re.I)
                    if m:
                        key = "A" if m[1].lower() in ("a", "ए") else "B"
                        count[key] += 1
                url = (j.get("paging") or {}).get("next")
                params = None
        except requests.RequestException as exc:
            print("Vote fetch network issue:", type(exc).__name__)

        winner = "B" if count["B"] > count["A"] else "A"
        return {"winner": winner, "total": count["A"] + count["B"], "A": count["A"], "B": count["B"]}

    def publish_reel(self, video_url: str, caption: str, cover_url: str | None = None) -> str:
        if not self.is_ready():
            raise SystemExit("Instagram credentials missing: IG_USER_ID aur IG_TOKEN GitHub Secrets mein set karo.")

        def call(path: str, **data: Any) -> str:
            r = requests.post(
                f"{IG_GRAPH}/{path}",
                data={**data, "access_token": self.token},
                timeout=120,
            )
            if not r.ok:
                err_txt = r.text[:500]
                if "OAuthException" in err_txt or '"code":190' in err_txt or r.status_code in (401, 403):
                    raise SystemExit("Instagram token EXPIRED/INVALID hai. Naya long-lived IG_TOKEN update karo.")
                raise SystemExit(f"Instagram error ({r.status_code}): {err_txt}")
            return str(r.json()["id"])

        payload: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
        }
        if cover_url:
            payload["cover_url"] = cover_url

        cid = call(f"{self.user_id}/media", **payload)
        last_state: dict[str, Any] = {}
        for _ in range(40):
            time.sleep(15)
            st = requests.get(
                f"{IG_GRAPH}/{cid}",
                params={"fields": "status_code,status", "access_token": self.token},
                timeout=60,
            ).json()
            last_state = st
            code = st.get("status_code")
            if code == "FINISHED":
                return call(f"{self.user_id}/media_publish", creation_id=cid)
            if code == "ERROR":
                break
        raise SystemExit(f"Instagram processing fail: {last_state}")


class FacebookPagePublisher:
    """Adapter for publishing Reels/Videos to Facebook Page ('Sudip Ki Raat')."""

    def __init__(self, page_id: str | None = None, page_token: str | None = None, page_name: str | None = None):
        self.page_id = page_id or os.environ.get("FB_PAGE_ID", "")
        self.page_token = page_token or os.environ.get("FB_PAGE_TOKEN", "")
        self.page_name = page_name or DEFAULT_FB_PAGE_NAME

    def is_ready(self) -> bool:
        return bool(self.page_id and self.page_token)

    def publish_video(self, video_url: str, caption: str, title: str = "") -> str:
        if not self.is_ready():
            raise SystemExit(
                f"Facebook Page ({self.page_name}) credentials missing: FB_PAGE_ID aur FB_PAGE_TOKEN GitHub Secrets mein add karo."
            )
        r = requests.post(
            f"{FB_GRAPH}/{self.page_id}/videos",
            data={
                "file_url": video_url,
                "title": title or self.page_name,
                "description": caption,
                "access_token": self.page_token,
            },
            timeout=180,
        )
        if not r.ok:
            raise SystemExit(f"Facebook Page ({self.page_name}) error ({r.status_code}): {r.text[:400]}")
        return str(r.json()["id"])


class YouTubeShortsPublisher:
    """Adapter for publishing vertical Reels/MP4s as YouTube Shorts via Data API v3."""

    def __init__(self):
        self.client_id = os.environ.get("YT_CLIENT_ID", "")
        self.client_secret = os.environ.get("YT_CLIENT_SECRET", "")
        self.refresh_token = os.environ.get("YT_REFRESH_TOKEN", "")

    def is_ready(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)

    def _access_token(self) -> str:
        r = requests.post(
            YT_TOKEN_URL,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=30,
        )
        if not r.ok:
            raise SystemExit(f"YouTube OAuth token refresh fail ({r.status_code}): {r.text[:300]}")
        return str(r.json()["access_token"])

    def publish_short(self, local_video_path: str, title: str, description: str, tags: list[str] | None = None) -> str:
        if not self.is_ready():
            raise SystemExit(
                "YouTube Shorts credentials missing: YT_CLIENT_ID, YT_CLIENT_SECRET, aur YT_REFRESH_TOKEN add karo."
            )
        if not os.path.exists(local_video_path):
            raise SystemExit(f"Local video file nahi mili YouTube upload ke liye: {local_video_path}")

        access_token = self._access_token()
        short_title = title.strip()[:90]
        if "#shorts" not in short_title.lower():
            short_title = f"{short_title} #Shorts"[:100]

        meta = {
            "snippet": {
                "title": short_title,
                "description": description,
                "tags": tags or ["SudipKiRaat", "HindiHorror", "Shorts", "RealHorror"],
                "categoryId": "24",
            },
            "status": {
                "privacyStatus": os.environ.get("YT_PRIVACY_STATUS", "public"),
                "selfDeclaredMadeForKids": False,
            },
        }
        init_res = requests.post(
            f"{YT_UPLOAD_URL}?uploadType=resumable&part=snippet,status",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/mp4",
            },
            json=meta,
            timeout=60,
        )
        if not init_res.ok:
            raise SystemExit(f"YouTube upload init fail ({init_res.status_code}): {init_res.text[:400]}")
        upload_url = init_res.headers.get("Location")
        if not upload_url:
            raise SystemExit("YouTube upload URL missing in response headers.")

        with open(local_video_path, "rb") as fh:
            up_res = requests.put(
                upload_url,
                headers={"Content-Type": "video/mp4"},
                data=fh,
                timeout=300,
            )
        if not up_res.ok:
            raise SystemExit(f"YouTube upload fail ({up_res.status_code}): {up_res.text[:400]}")
        return str(up_res.json()["id"])
