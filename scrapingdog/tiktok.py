import os
import re
import json
import math
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from datetime import datetime, timezone

SCRAPE_URL = "https://api.scrapingdog.com/scrape"
DEFAULT_HANDLE = "kimkardashian"

def env_or_default(var, default=None):
    val = os.getenv(var)
    return val if val else default

def robust_get(url, params, headers=None, timeout=30):
    return requests.get(url, params=params, headers=headers or {}, timeout=timeout)

def extract_sigi_state_html(html: str):
    soup = BeautifulSoup(html, "html.parser")
    script_tag = soup.find("script", {"id": "SIGI_STATE"})
    if script_tag and script_tag.string:
        return json.loads(script_tag.string)
    m = re.search(r"window\['SIGI_STATE'\]\s*=\s*(\{.*?\})\s*;?\s*</", html, re.DOTALL)
    if m:
        raw = m.group(1)
        return json.loads(raw)
    sigi_persist = soup.find("script", {"id": "sigi-persisted-data"})
    if sigi_persist and sigi_persist.string:
        try:
            return json.loads(sigi_persist.string)
        except Exception:
            pass
    return None

def build_tiktok_url(handle: str, lang: str = "en"):
    handle = handle.lstrip("@")
    return f"https://www.tiktok.com/@{handle}?lang={lang}"

def _num_from_compact(v):
    """
    Convierte strings compactos de TikTok a int:
      "10.1M" -> 10100000, "2.3K" -> 2300, "15" -> 15, None -> None
    """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        try:
            return int(v)
        except Exception:
            return None
    s = str(v).strip().upper().replace(",", "")
    try:
        if s.endswith("M"):
            return int(float(s[:-1]) * 1_000_000)
        if s.endswith("K"):
            return int(float(s[:-1]) * 1_000)
        if s.endswith("B"):
            return int(float(s[:-1]) * 1_000_000_000)
        return int(float(s))
    except Exception:
        return None

def _domain_or_none(url):
    if not url:
        return None
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return None

def parse_from_sigi_state(state: dict, handle: str) -> dict:
    user_mod = (state or {}).get("UserModule", {})
    users = user_mod.get("users", {}) or {}
    stats = user_mod.get("stats", {}) or {}

    def find_case_insensitive(d, key):
        lower = key.lower()
        for k, v in d.items():
            if str(k).lower() == lower:
                return v
        return None

    user_info = find_case_insensitive(users, handle) or {}
    user_stats = find_case_insensitive(stats, handle) or {}

    unique_id   = user_info.get("uniqueId") or handle
    nickname    = user_info.get("nickname")
    avatar      = user_info.get("avatarLarger") or user_info.get("avatarThumb") or user_info.get("avatarMedium")
    verified    = bool(user_info.get("verified", False))
    signature   = user_info.get("signature") or ""  # bio
    region      = user_info.get("region")

    follower_count  = _num_from_compact(user_stats.get("followerCount"))
    following_count = _num_from_compact(user_stats.get("followingCount"))
    heart_count     = _num_from_compact(user_stats.get("heartCount"))   # likes totales
    video_count     = _num_from_compact(user_stats.get("videoCount"))

    bio_link = None
    bio_link_obj = user_info.get("bioLink") or {}
    if isinstance(bio_link_obj, dict):
        bio_link = bio_link_obj.get("link") or bio_link_obj.get("url")

    return {
        "platform": "tiktok",
        "handle": unique_id,
        "display_name": nickname,
        "verified": verified,
        "avatar_url": avatar,
        "region": region,
        "bio": signature,
        "website": bio_link,
        "followers": follower_count,
        "following": following_count,
        "likes_total": heart_count,
        "videos": video_count,
        "diggs": None,  # no siempre está en SIGI
        "source": "scrapingdog|html_sigi_state",
    }

def parse_fallback_soup(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    def safe_extract(fn, default=None):
        try:
            return fn()
        except Exception:
            return default

    username = safe_extract(lambda: soup.find("h1").get_text(strip=True))
    avatar   = safe_extract(lambda: soup.find("img", {"class": "css-1zpj2q-ImgAvatar"}).get("src"))
    following = _num_from_compact(safe_extract(lambda: soup.find("strong", {"title": "Following"}).get_text(strip=True)))
    followers = _num_from_compact(safe_extract(lambda: soup.find("strong", {"title": "Followers"}).get_text(strip=True)))
    bio       = safe_extract(lambda: soup.find("h2", {"data-e2e": "user-bio"}).get_text(strip=True)) or ""
    website   = safe_extract(lambda: soup.find("a", {"data-e2e": "user-link"}).get("href"))

    return {
        "platform": "tiktok",
        "handle": username,
        "display_name": username,
        "verified": None,
        "avatar_url": avatar,
        "region": None,
        "bio": bio,
        "website": website,
        "followers": followers,
        "following": following,
        "likes_total": None,
        "videos": None,
        "diggs": None,
        "source": "scrapingdog|html_fallback",
    }

def to_footprint(data: dict) -> dict:
    """
    Reduce a solo señales relevantes para huella digital + derivados normalizados.
    """
    followers = _num_from_compact(data.get("followers"))
    following = _num_from_compact(data.get("following"))
    ff_ratio = None
    if following and following > 0:
        ff_ratio = round(followers / following, 4) if followers is not None else None
    elif followers is not None and followers > 0:
        ff_ratio = math.inf

    website = data.get("website")
    website_domain = _domain_or_none(website)
    has_website = bool(website_domain)
    bio = data.get("bio") or ""
    avatar_url = data.get("avatar_url")

    minimal = {
        "platform": "tiktok",
        "handle": data.get("handle"),
        "verified": bool(data.get("verified")) if data.get("verified") is not None else None,
        "followers": followers,
        "following": following,
        "ff_ratio": ff_ratio,
        "posts_count": _num_from_compact(data.get("videos")),      # # de videos publicados
        "likes_total": _num_from_compact(data.get("likes_total")), # señal de engagement acumulado
        "bio_length": len(bio),
        "has_avatar": bool(avatar_url),
        "has_website": has_website,
        "website_domain": website_domain,
        "region": data.get("region"),   # útil si existe, si no queda None
        "source": data.get("source"),
        "last_updated_utc": datetime.now(timezone.utc).isoformat(),
    }
    return minimal

def fetch_tiktok_profile(handle: str, api_key: str, lang: str = "en") -> dict:
    url = build_tiktok_url(handle, lang=lang)
    params = {
        "api_key": api_key,
        "url": url,
        "dynamic": "true",
        "wait": "10000",
    }
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        )
    }
    resp = robust_get(SCRAPE_URL, params=params, headers=headers, timeout=35)
    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
    html = resp.text
    state = extract_sigi_state_html(html)
    if state:
        return parse_from_sigi_state(state, handle.lstrip("@"))
    return parse_fallback_soup(html)

if __name__ == "__main__":
    api_key = env_or_default("SCRAPINGDOG_API_KEY", "68a52eba6cd6f18dcca57bd2")
    handle = env_or_default("TIKTOK_HANDLE", DEFAULT_HANDLE)

    raw = fetch_tiktok_profile(handle, api_key, lang="en")
    footprint = to_footprint(raw)


    print(json.dumps(footprint, ensure_ascii=False, indent=2))
