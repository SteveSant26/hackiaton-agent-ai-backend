#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os, sys, time, math, json, urllib.parse
from datetime import datetime, timezone
from statistics import mean, median
import requests

API_URL = "https://api.scrapingdog.com/instagram/profile"  # IG PROFILE
REQ_TIMEOUT = 25

# ---------- Helpers ----------
def env_or_exit(var):
    val = os.getenv(var)
    if not val:
        print(f"Falta variable de entorno {var}", file=sys.stderr)
        sys.exit(1)
    return val

def get(d, path, default=None):
    cur = d
    try:
        for k in path:
            if isinstance(k, int):
                if isinstance(cur, list) and 0 <= k < len(cur):
                    cur = cur[k]
                else:
                    return default
            else:
                if isinstance(cur, dict) and k in cur:
                    cur = cur[k]
                else:
                    return default
        return cur
    except Exception:
        return default

def domain_from_url(url):
    try: return urllib.parse.urlparse(url).netloc.lower()
    except Exception: return None

def epoch_to_iso(ts):
    try: return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except Exception: return None

def ratio(num, den):
    try:
        if den in (None, 0) or num is None: return None
        return float(num) / float(den)
    except Exception: return None

def round_or_none(x, ndigits=3):
    return None if x is None else round(x, ndigits)

# ---------- Red de llamadas ----------
def robust_get(url, params, retries=2, timeout=REQ_TIMEOUT):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return requests.get(url, params=params, timeout=timeout)
        except requests.RequestException as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    if last_err: raise last_err
    raise RuntimeError("Unknown error in robust_get")

# ---------- IG features (recortadas a señales precisas) ----------
def extract_recent_posts(raw, max_posts=30):
    vids = get(raw, ["video_timeline", "videos"], []) or []
    return vids[:max_posts]

def compute_posting_frequency(timestamps):
    if not timestamps: return {"ppw": None}
    ts_sorted = sorted(timestamps)
    span_days = max(1.0, (ts_sorted[-1] - ts_sorted[0]) / 86400.0)
    per_day = len(ts_sorted) / span_days
    return {"ppw": per_day * 7.0}

def compute_recency(posts):
    if not posts: return {"days": None, "last_post_iso": None}
    newest = max((p.get("timestamp") for p in posts if p.get("timestamp") is not None), default=None)
    if newest is None: return {"days": None, "last_post_iso": None}
    now = datetime.now(tz=timezone.utc).timestamp()
    days = (now - float(newest)) / 86400.0
    return {"days": max(0.0, days), "last_post_iso": epoch_to_iso(newest)}

def compute_engagement_per_follower(posts, followers):
    views = [float(p.get("video_view_count")) for p in posts if isinstance(p.get("video_view_count"), (int, float))]
    comments = [float(p.get("comment_count")) for p in posts if isinstance(p.get("comment_count"), (int, float))]
    med_views = median(views) if views else None
    avg_comments = mean(comments) if comments else None
    return {
        "median_views_per_follower": ratio(med_views, followers),
        "comments_per_follower": ratio(avg_comments, followers),
    }

def compute_features(resp_json):
    username = resp_json.get("username")
    profile_id = resp_json.get("profile_id")
    full_name = resp_json.get("full_name")
    is_verified = bool(resp_json.get("is_verified"))
    is_private = bool(resp_json.get("is_private"))
    is_business = bool(resp_json.get("is_business_account"))
    is_professional = bool(resp_json.get("is_professional_account"))
    category = resp_json.get("category_name") or resp_json.get("business_category_name") or resp_json.get("overall_category_name")

    followers = int(resp_json.get("followers_count") or 0)
    following = int(resp_json.get("following_count") or 0)
    ff_ratio = (None if following == 0 and followers > 0 else (followers / following if following else None))

    bio_links = resp_json.get("bio_links") or []
    bio_link_domains = sorted({
        d for d in (domain_from_url((l.get("url") or l.get("lynx_url"))) for l in bio_links) if d
    })

    posts = extract_recent_posts(resp_json, max_posts=30)
    timestamps = [p.get("timestamp") for p in posts if p.get("timestamp") is not None]
    freq = compute_posting_frequency(timestamps)
    rec = compute_recency(posts)
    eng_pf = compute_engagement_per_follower(posts, followers)

    flags = {
        "high_influence": followers >= 100_000,
        "no_posts_sample": len(posts) == 0,
    }

    digital_footprint = {
        "username": username,
        "profile_id": profile_id,
        "full_name": full_name,
        "category": category,
        "is_verified": is_verified,
        "is_private": is_private,
        "is_business_account": is_business,
        "is_professional_account": is_professional,
        "followers": followers,
        "following": following,
        "followers_following_ratio": None if ff_ratio in (None, math.inf) else round_or_none(ff_ratio, 6),
        "bio_link_domains": bio_link_domains,
        "posts_per_week": round_or_none(freq.get("ppw"), 6),
        "days_since_last_post": None if rec.get("days") is None else round(rec.get("days"), 3),
        "last_post_datetime": rec.get("last_post_iso"),
        "median_views_per_follower": round_or_none(eng_pf.get("median_views_per_follower"), 6),
        "comments_per_follower": round_or_none(eng_pf.get("comments_per_follower"), 8),
    }

    return {"digital_footprint": digital_footprint, "flags": flags}

def fetch_profile_features(username, api_key):
    # Scrapingdog IG Profile expects: api_key + username (no profileId)
    r = robust_get(API_URL, params={"api_key": api_key, "username": username})
    if r.status_code == 401:
        raise RuntimeError("API key inválida para Scrapingdog (401).")
    if r.status_code == 404:
        # Scrapingdog devuelve 404 y a veces { "message": "user not found" }
        raise RuntimeError(f"Usuario IG '{username}' no encontrado en Scrapingdog (404).")
    if not r.ok:
        # Otros casos: 403 (límite), 429 (concurrency), etc.
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:400]}")
    return compute_features(r.json())

if __name__ == "__main__":
    # NO hardcodees la clave. Exporta antes:
    #   set SCRAPINGDOG_API_KEY=xxxxx  (Windows)
    #   export SCRAPINGDOG_API_KEY=xxxxx (Linux/Mac)
    api_key = "68a52eba6cd6f18dcca57bd2"
    username = "instagram"

    try:
        out = fetch_profile_features(username, api_key)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Error obteniendo/parseando perfil: {e}", file=sys.stderr)
        sys.exit(2)
