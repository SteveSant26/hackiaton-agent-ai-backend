from __future__ import annotations

import re
from typing import Any, Dict, Optional

from domain.entities.social_footprint import SocialFootprint
from domain.exceptions.social import SocialUpstreamError

from .base import ScrapingDogHTTPClient


class TikTokClient(ScrapingDogHTTPClient):
    platform = "tiktok"
    # Usamos endpoint genérico de scrape dinámico
    endpoint_path = "scrape"

    def _build_params(self, identifier: str) -> Dict[str, Any]:
        handle = identifier.lstrip("@")
        url = f"https://www.tiktok.com/@{handle}?lang=en"
        self.logger.debug(f"Building TikTok scraping params for handle: @{handle}")
        return {"url": url, "dynamic": "true", "wait": "10000"}

    async def fetch(self, identifier: str) -> SocialFootprint:
        ident = (identifier or "").lstrip("@").strip()
        if not ident:
            raise ValueError("identifier requerido")
        
        self.logger.info(f"Fetching TikTok data for user: @{ident}")
        params = {"api_key": self._require_api_key(), **self._build_params(ident)}
        url = self.BASE_URL + self.endpoint_path
        import httpx

        try:
            self.logger.debug(f"Making HTTP request to ScrapingDog for TikTok user: @{ident}")
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, params=params)
        except httpx.ReadTimeout:
            self.logger.error(f"Timeout occurred while fetching TikTok data for @{ident}")
            from domain.exceptions.social import SocialTimeoutError
            raise SocialTimeoutError()
        except Exception as e:  # pragma: no cover
            self.logger.error(f"HTTP error while fetching TikTok data for @{ident}: {e}")
            raise SocialUpstreamError(str(e))
            
        if resp.status_code == 401:
            self.logger.error(f"Authentication error for TikTok user @{ident}")
            from domain.exceptions.social import SocialAuthError
            raise SocialAuthError()
        if resp.status_code == 404:
            self.logger.warning(f"TikTok user @{ident} not found")
            from domain.exceptions.social import SocialNotFoundError
            raise SocialNotFoundError()
        if resp.status_code >= 400:
            self.logger.error(f"HTTP {resp.status_code} error for TikTok user @{ident}")
            raise SocialUpstreamError(f"http_{resp.status_code}")
            
        html = resp.text
        self.logger.debug(f"Successfully retrieved HTML content for TikTok user @{ident} ({len(html)} chars)")
        data = self._parse_tiktok_from_html(html, ident)
        return SocialFootprint(platform=self.platform, identifier=ident, ok=True, error=None, data=data)

    def _parse_tiktok_from_html(self, html: str, handle: str) -> Dict[str, Any]:
        self.logger.debug(f"Parsing TikTok HTML data for handle: @{handle}")
        raw = self._load_sigi_state(html)
        if not raw:
            self.logger.warning(f"Could not extract SIGI_STATE from TikTok HTML for @{handle}")
            return {"handle": handle}
            
        user_mod = raw.get("UserModule", {}) if isinstance(raw, dict) else {}
        users = user_mod.get("users", {}) or {}
        stats = user_mod.get("stats", {}) or {}

        info = self._find_case_insensitive(users, handle) or {}
        st = self._find_case_insensitive(stats, handle) or {}
        
        followers = st.get("followerCount")
        following = st.get("followingCount")
        likes_total = st.get("heartCount")
        videos = st.get("videoCount")
        
        self.logger.debug(f"TikTok stats extracted for @{handle}: followers={followers}, following={following}, likes={likes_total}, videos={videos}")
        
        ff_ratio = self._ff_ratio(followers, following)
        bio_link = None
        bio_link_obj = info.get("bioLink") or {}
        if isinstance(bio_link_obj, dict):
            bio_link = bio_link_obj.get("link") or bio_link_obj.get("url")
            
        result = {
            "platform": "tiktok",
            "handle": info.get("uniqueId") or handle,
            "display_name": info.get("nickname"),
            "verified": bool(info.get("verified", False)),
            "avatar_url": info.get("avatarLarger") or info.get("avatarThumb") or info.get("avatarMedium"),
            "region": info.get("region"),
            "bio": info.get("signature") or "",
            "website": bio_link,
            "website_domain": self._domain(bio_link),
            "followers": followers,
            "following": following,
            "likes_total": likes_total,
            "videos": videos,
            "ff_ratio": ff_ratio,
            "source": "scrapingdog|html_sigi_state",
        }
        
        self.logger.info(f"TikTok data successfully parsed for @{handle}: {len([k for k, v in result.items() if v is not None])} non-null fields")
        return result

    def _load_sigi_state(self, html: str) -> Optional[Dict[str, Any]]:
        m = re.search(r"<script[^>]*id=\"SIGI_STATE\"[^>]*>\s*(\{[^}]*\})\s*</script>", html, re.DOTALL)
        if not m:
            self.logger.debug("No SIGI_STATE script found in TikTok HTML")
            return None
        import json
        try:
            result = json.loads(m.group(1))
            self.logger.debug("Successfully parsed SIGI_STATE JSON")
            return result
        except Exception as e:
            self.logger.warning(f"Failed to parse SIGI_STATE JSON: {e}")
            return None

    def _find_case_insensitive(self, d: Dict[str, Any], key: str):
        lower = key.lower()
        for k, v in d.items():
            if str(k).lower() == lower:
                return v
        return None

    def _ff_ratio(self, followers: Optional[Any], following: Optional[Any]) -> Optional[float]:
        try:
            if following and float(following) > 0 and followers is not None:
                return round(float(followers) / float(following), 4)
            if followers is not None and float(followers) > 0:
                import math
                return math.inf
            return None
        except Exception:
            return None

    def _domain(self, url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc.lower()
        except Exception:
            return None


__all__ = ["TikTokClient"]
