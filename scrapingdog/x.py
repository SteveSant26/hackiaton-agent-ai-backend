#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import time
import math
import json
import urllib.parse
from datetime import datetime, timezone
import requests
from statistics import mean, median

API_URL = "https://api.scrapingdog.com/instagram/profile"  # Ajusta si usas otro endpoint




def get(d, path, default=None):
    """Acceso seguro a campos anidados: path como lista de claves/índices."""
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
    try:
        return urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return None


def epoch_to_iso(ts):
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except Exception:
        return None


def ratio(num, den):
    try:
        if den in (None, 0) or num is None:
            return None
        return float(num) / float(den)
    except Exception:
        return None


def clamp(v, lo, hi):
    if v is None:
        return None
    return max(lo, min(hi, v))


# =========================
# Lógica de features IG
# =========================

def extract_recent_posts(raw, max_posts=30):
    """Extrae una lista de posts (aquí videos) desde el JSON crudo."""
    vids = get(raw, ["video_timeline", "videos"], []) or []
    return vids[:max_posts]


def compute_posting_frequency(timestamps):
    """Calcula posts/semana y posts/mes a partir de timestamps UNIX."""
    if not timestamps:
        return {"posts_per_week": None, "posts_per_month": None}

    ts_sorted = sorted(timestamps)
    span_days = max(1, (ts_sorted[-1] - ts_sorted[0]) / 86400.0)
    n = len(ts_sorted)
    per_day = n / span_days
    return {
        "posts_per_week": per_day * 7.0,
        "posts_per_month": per_day * 30.0
    }


def compute_engagement_metrics(posts, followers):
    """Engagement proxy usando video_view_count y comment_count."""
    views, comments = [], []
    for p in posts:
        vv = p.get("video_view_count")
        cc = p.get("comment_count")
        if isinstance(vv, (int, float)):
            views.append(float(vv))
        if isinstance(cc, (int, float)):
            comments.append(float(cc))

    avg_views = mean(views) if views else None
    med_views = median(views) if views else None
    avg_comments = mean(comments) if comments else None

    vp_f = ratio(avg_views, followers)
    mvp_f = ratio(med_views, followers) if med_views is not None else None
    cp_f = ratio(avg_comments, followers)

    return {
        "avg_video_views": avg_views,
        "median_video_views": med_views,
        "avg_comments": avg_comments,
        "views_per_follower": vp_f,
        "median_views_per_follower": mvp_f,
        "comments_per_follower": cp_f,
    }


def compute_profile_completeness(raw):
    """Heurística 0–1 de completitud del perfil."""
    has_bio = bool(raw.get("bio"))
    has_links = bool(raw.get("bio_links")) and len(raw.get("bio_links") or []) > 0
    has_pic = bool(raw.get("profile_pic_url_hd") or raw.get("profile_pic_url"))
    is_prof = bool(raw.get("is_professional_account"))
    has_contact = bool(raw.get("business_email") or raw.get("business_phone_number"))
    points = sum([has_bio, has_links, has_pic, is_prof, has_contact])
    return {
        "profile_completeness_score": points / 5.0,
        "has_bio": has_bio,
        "has_links": has_links,
        "has_profile_pic": has_pic,
        "is_professional": is_prof,
        "has_contact_info": has_contact,
    }


def compute_recency(posts):
    """Días desde el último post."""
    if not posts:
        return {"days_since_last_post": None}
    newest = max((p.get("timestamp") for p in posts if p.get("timestamp") is not None), default=None)
    if newest is None:
        return {"days_since_last_post": None}
    now = datetime.now(tz=timezone.utc).timestamp()
    days = (now - float(newest)) / 86400.0
    return {"days_since_last_post": max(0.0, days)}


def scale_activity(days_since_last_post):
    """1.0 si publicó hoy; 0.0 si ≥180 días sin publicar (cap)."""
    if days_since_last_post is None:
        return None
    return clamp(1.0 - (days_since_last_post / 180.0), 0.0, 1.0)


def scale_frequency(posts_per_week):
    """0–1 donde 1 = 7 posts/semana (cap)."""
    if posts_per_week is None:
        return None
    return clamp(posts_per_week / 7.0, 0.0, 1.0)


def scale_views_pf(views_pf):
    """0–1 donde 1 = 1 vista/seguidor o más (cap)."""
    if views_pf is None:
        return None
    return clamp(views_pf / 1.0, 0.0, 1.0)


def compute_features(resp_json):
    """
    Extrae señales de 'huella digital' desde la respuesta cruda de Instagram.
    Asume estructura similar a la que pegaste (followers_count, video_timeline, etc.).
    """
    # Campos base del perfil
    username = resp_json.get("username")
    profile_id = resp_json.get("profile_id")
    full_name = resp_json.get("full_name")
    bio = resp_json.get("bio") or ""
    profile_pic = resp_json.get("profile_pic_url_hd") or resp_json.get("profile_pic_url")
    is_verified = bool(resp_json.get("is_verified"))
    is_private = bool(resp_json.get("is_private"))
    is_business = bool(resp_json.get("is_business_account"))
    is_professional = bool(resp_json.get("is_professional_account"))
    category = (
        resp_json.get("category_name")
        or resp_json.get("business_category_name")
        or resp_json.get("overall_category_name")
    )
    followers = int(resp_json.get("followers_count") or 0)
    following = int(resp_json.get("following_count") or 0)
    ff_ratio = math.inf if following == 0 and followers > 0 else ratio(followers, following)

    bio_links = resp_json.get("bio_links") or []
    bio_link_urls = []
    bio_link_domains = set()
    for l in bio_links:
        u = l.get("url") or l.get("lynx_url")
        if u:
            bio_link_urls.append(u)
            dom = domain_from_url(u)
            if dom:
                bio_link_domains.add(dom)

    # Posts recientes
    posts = extract_recent_posts(resp_json, max_posts=30)
    post_timestamps = [p.get("timestamp") for p in posts if p.get("timestamp") is not None]
    posting_freq = compute_posting_frequency(post_timestamps)
    engagement = compute_engagement_metrics(posts, followers)
    recency = compute_recency(posts)
    completeness = compute_profile_completeness(resp_json)

    # Métricas escaladas (0–1) útiles para dashboard/radar
    scaled_activity = scale_activity(recency.get("days_since_last_post"))
    scaled_frequency = scale_frequency(posting_freq.get("posts_per_week"))
    scaled_views_pf = scale_views_pf(engagement.get("median_views_per_follower") or engagement.get("views_per_follower"))

    # Señales extra
    highlights = resp_json.get("highlight_reel_count")
    pinned_channels = resp_json.get("pinned_channels_list_count")
    description_len = len(bio)
    has_external_url = bool(bio_link_urls)

    # Bandera simple de salud de audiencia
    flags = {
        "suspicious_ratio": ff_ratio is not None and ff_ratio < 0.2,      # sigue a muchos vs. pocos le siguen
        "high_influence": followers >= 100_000,
        "low_activity": (posting_freq.get("posts_per_week") or 0) < 0.25, # < 1 post/mes aprox
        "no_posts_sample": len(posts) == 0,
    }

    # Muestra mínima de posts para trazabilidad
    sample = []
    for p in posts[:min(5, len(posts))]:
        sample.append({
            "video_id": p.get("video_id"),
            "timestamp": epoch_to_iso(p.get("timestamp")),
            "video_view_count": p.get("video_view_count"),
            "comment_count": p.get("comment_count"),
            "caption_len": len(p.get("caption") or ""),
            "is_video": bool(p.get("is_video", True)),
        })

    digital_footprint = {
        "username": username,
        "profile_id": profile_id,
        "full_name": full_name,
        "is_verified": is_verified,
        "is_private": is_private,
        "is_business_account": is_business,
        "is_professional_account": is_professional,
        "category": category,
        "profile_image_url": profile_pic,
        "bio": bio,
        "bio_links_count": len(bio_link_urls),
        "bio_link_domains": sorted(bio_link_domains),
        "followers": followers,
        "following": following,
        "followers_following_ratio": ff_ratio,
        "description_length": description_len,
        "highlight_reel_count": highlights,
        "pinned_channels_list_count": pinned_channels,
        # Actividad/recencia
        "posts_per_week": posting_freq.get("posts_per_week"),
        "posts_per_month": posting_freq.get("posts_per_month"),
        "days_since_last_post": recency.get("days_since_last_post"),
        # Engagement (proxy)
        "avg_video_views": engagement.get("avg_video_views"),
        "median_video_views": engagement.get("median_video_views"),
        "avg_comments": engagement.get("avg_comments"),
        "views_per_follower": engagement.get("views_per_follower"),
        "median_views_per_follower": engagement.get("median_views_per_follower"),
        "comments_per_follower": engagement.get("comments_per_follower"),
        # Escalas 0–1
        "scaled_activity": scaled_activity,
        "scaled_frequency": scaled_frequency,
        "scaled_views_per_follower": scaled_views_pf,
        # Trazabilidad
        "sample_posts": sample,
    }

    quality_flags = {
        "has_followers": followers is not None,
        "has_following": following is not None,
        "has_posts": len(posts) > 0,
        "has_engagement_fields": any(v is not None for v in [
            engagement.get("avg_video_views"),
            engagement.get("avg_comments"),
        ]),
    }

    return {"digital_footprint": digital_footprint, "flags": flags, "quality_flags": quality_flags}


# =========================
# Networking
# =========================

def robust_get(url, params, retries=2, timeout=25):
    last_err = None
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            return r
        except requests.RequestException as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    if last_err is not None:
        raise last_err
    raise RuntimeError("Unknown error occurred in robust_get")


def fetch_profile_features(username, api_key):
    params = {"api_key": api_key, "username": username}
    resp = robust_get(API_URL, params=params)
    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    return compute_features(data)


# =========================
# Main
# =========================

if __name__ == "__main__":
    # Variables de entorno:
    #   SCRAPINGDOG_API_KEY  -> tu API key
    #   IG_USERNAME          -> usuario IG sin @ (p.ej., "instagram")
    api_key = "68a52eba6cd6f18dcca57bd2"
    username = os.getenv("IG_USERNAME", "instagram")

    try:
        result = fetch_profile_features(username, api_key)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Error obteniendo/parseando perfil: {e}", file=sys.stderr)
        sys.exit(2)
