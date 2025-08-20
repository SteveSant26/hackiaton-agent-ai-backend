import requests
import json

API_URL = "https://api.scrapingdog.com/facebook/profile"
API_KEY = "68a52eba6cd6f18dcca57bd2"


def fetch_facebook_profile(username, api_key):
    params = {"api_key": api_key, "username": username}
    resp = requests.get(API_URL, params=params, timeout=20)

    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    return compute_fb_features(data)


def parse_number(s):
    """Convierte strings con 'M', 'K' en enteros aproximados"""
    if isinstance(s, (int, float)):
        return int(s)
    if not isinstance(s, str):
        return None
    s = s.strip().upper().replace(",", "")
    try:
        if s.endswith("M"):
            return int(float(s[:-1]) * 1_000_000)
        if s.endswith("K"):
            return int(float(s[:-1]) * 1_000)
        return int(s)
    except Exception:
        return None


def compute_fb_features(raw):
    title = raw.get("title")
    page_id = raw.get("id")
    url = raw.get("pageUrl")
    likes = raw.get("likes")
    followers = parse_number(raw.get("followers"))
    info = raw.get("info", [])

    # extraer algunos insights desde "info"
    talking_about = None
    were_here = None
    for item in info:
        if "talking about this" in item:
            talking_about = parse_number(item.split()[0].replace(",", ""))
        if "were here" in item:
            were_here = parse_number(item.split()[0].replace(",", ""))

    return {
        "facebook_digital_footprint": {
            "page_title": title,
            "page_id": page_id,
            "page_url": url,
            "likes": likes,
            "followers": followers,
            "talking_about": talking_about,
            "were_here": were_here,
            "slogan_or_bio": info[-1] if info else None,
        }
    }


if __name__ == "__main__":
    try:
        result = fetch_facebook_profile("nike", API_KEY)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Error: {e}")
