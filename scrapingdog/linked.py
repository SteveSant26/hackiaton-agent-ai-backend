#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import time
import json
import re
import urllib.parse
import requests

API_URL = "https://api.scrapingdog.com/linkedin/"

# =============== Helpers ===============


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
    try:
        return urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return None


def robust_get(url, params, retries=2, timeout=25):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return requests.get(url, params=params, timeout=timeout)
        except requests.RequestException as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    if last_err:
        raise last_err
    raise RuntimeError("Unknown error occurred in robust_get")


# =============== Parsers ===============


def parse_int_from_any(s):
    """Convierte '35,006,972', '1,862' o números ya enteros."""
    if isinstance(s, (int, float)):
        return int(s)
    if not isinstance(s, str):
        return None
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else None


def parse_followers(s):
    """'35,006,972 followers' -> 35006972 ; '39M followers' -> 39000000."""
    if isinstance(s, (int, float)):
        return int(s)
    if not isinstance(s, str):
        return None
    txt = s.strip().lower().replace(",", "")
    m = re.search(r"([\d\.]+)\s*([mk])?", txt)
    if not m:
        return parse_int_from_any(s)
    val = float(m.group(1))
    suf = m.group(2)
    if suf == "m":
        val *= 1_000_000
    elif suf == "k":
        val *= 1_000
    return int(val)


def parse_company_size(s):
    """
    '10,001+ employees' -> {'min': 10001, 'max': None}
    '51-200 employees' -> {'min': 51, 'max': 200}
    """
    if not isinstance(s, str):
        return {"min": None, "max": None}
    txt = s.lower().replace(",", "")
    m_range = re.search(r"(\d+)\s*-\s*(\d+)", txt)
    if m_range:
        return {"min": int(m_range.group(1)), "max": int(m_range.group(2))}
    m_plus = re.search(r"(\d+)\s*\+\s*employees?", txt)
    if m_plus:
        return {"min": int(m_plus.group(1)), "max": None}
    m_single = re.search(r"(\d+)", txt)
    if m_single:
        return {"min": int(m_single.group(1)), "max": int(m_single.group(1))}
    return {"min": None, "max": None}


def normalize_hq(locations, headquarters_field):
    """
    Devuelve un dict compacto con el HQ si existe, usando locations[is_hq=True]
    o, si no, el campo 'headquarters' crudo.
    """
    if isinstance(locations, list):
        for loc in locations:
            if loc.get("is_hq"):
                line1 = loc.get("office_address_line_1")
                line2 = loc.get("office_address_line_2")
                return {"address_line_1": line1, "address_line_2": line2}
    if isinstance(headquarters_field, str) and headquarters_field.strip():
        return {"address_line_1": headquarters_field, "address_line_2": None}
    return {"address_line_1": None, "address_line_2": None}


def summarize_updates(updates, limit=3):
    """Extrae una muestra pequeña, con edad y likes normalizados."""
    out = []
    for u in (updates or [])[:limit]:
        age = (
            u.get("article_posted_date")
            or u.get("article_pposted_date")
            or u.get("article_posteed_date")
        )
        likes = parse_int_from_any(u.get("total_likes"))
        out.append(
            {
                "age_raw": age,  # p.ej. '12h', '4d'
                "total_likes": likes,
                "link": u.get("article_link"),
            }
        )
    return out


# =============== Feature builder ===============


def compute_features(raw_list):
    """
    Scrapingdog devuelve una lista con un (1) objeto de compañía.
    Extraemos solo señales precisas y comparables.
    """
    if isinstance(raw_list, list) and raw_list:
        raw = raw_list[0]
    else:
        raw = raw_list or {}

    company_name = raw.get("company_name") or raw.get("title")
    universal = raw.get("universal_name_id")
    internal_id = raw.get("linkedin_internal_id")

    industry = raw.get("industry") or raw.get("industries")
    tagline = raw.get("tagline") or None
    about = raw.get("about") or ""
    about_len = len(about) if isinstance(about, str) else None

    website = raw.get("website")
    website_domain = domain_from_url(website) if website else None

    size_raw = raw.get("company_size") or raw.get("company_size_on_linkedin")
    company_size = (
        parse_company_size(size_raw) if size_raw else {"min": None, "max": None}
    )

    followers_raw = raw.get("follower_count")
    followers = parse_followers(followers_raw) if followers_raw else None

    # HQ normalizado
    hq = normalize_hq(raw.get("locations"), raw.get("headquarters"))

    # URL canónica de LinkedIn si tenemos universal_name_id
    linkedin_url = (
        f"https://www.linkedin.com/company/{universal}" if universal else None
    )

    # Actualizaciones
    updates = raw.get("updates") or []
    updates_count = len(updates)
    updates_sample = summarize_updates(updates, limit=3)

    # Conteos simples
    similar_count = len(raw.get("similar_companies") or [])
    affiliated_count = len(raw.get("affiliated_companies") or [])

    # Flags
    flags = {
        "high_influence": (followers or 0) >= 1_000_000,
        "has_hq": bool(hq.get("address_line_1")),
        "has_website": bool(website_domain),
        "has_recent_updates": updates_count > 0,
    }

    # ——— sin URLs de imágenes ———
    digital_footprint = {
        "company_name": company_name,
        "linkedin_universal_name": universal,
        "linkedin_internal_id": internal_id,
        "linkedin_url": linkedin_url,
        "website_domain": website_domain,
        "industry": industry,
        "company_size_employees": company_size,  # {'min': int|None, 'max': int|None}
        "followers": followers,  # int o None
        "tagline": tagline,
        "about_length": about_len,
        "hq": hq,  # {'address_line_1', 'address_line_2'}
        "similar_companies_count": similar_count,
        "affiliated_companies_count": affiliated_count,
        "recent_updates_count": updates_count,
        "recent_updates_sample": updates_sample,  # hasta 3 items
    }

    return {"digital_footprint": digital_footprint, "flags": flags}


# =============== Fetcher ===============


def fetch_linkedin_company_features(link_id, api_key):
    params = {"api_key": api_key, "type": "company", "linkId": link_id}
    resp = robust_get(API_URL, params=params)
    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
    raw = resp.json()
    return compute_features(raw)


# =============== Main ===============

if __name__ == "__main__":
    # Recomendado: exporta SCRAPINGDOG_API_KEY y LINKEDIN_LINKID
    api_key = os.getenv("SCRAPINGDOG_API_KEY", "68a52eba6cd6f18dcca57bd2")
    link_id = os.getenv("LINKEDIN_LINKID", "amazon")  # universal_name_id

    try:
        res = fetch_linkedin_company_features(link_id, api_key)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Error obteniendo/parseando LinkedIn: {e}", file=sys.stderr)
        sys.exit(2)
