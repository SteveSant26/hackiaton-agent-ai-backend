from __future__ import annotations

from typing import Any, Dict

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class FacebookClient(ScrapingDogHTTPClient):
    platform = "facebook"
    endpoint_path = "facebook/profile"

    def _map_to_footprint(self, identifier: str, payload: Dict[str, Any]) -> SocialFootprint:
        info = payload.get("info", []) or []
        talking_about, were_here, slogan = self._extract_info_metrics(info)
        data = {
            "page_title": payload.get("title"),
            "page_id": payload.get("id"),
            "page_url": payload.get("pageUrl"),
            "likes": self._parse_number(payload.get("likes")),
            "followers": self._parse_number(payload.get("followers")),
            "talking_about": talking_about,
            "were_here": were_here,
            "slogan_or_bio": slogan,
        }
        return SocialFootprint(platform=self.platform, identifier=identifier, ok=True, error=None, data=data)

    def _parse_number(self, s):
        if isinstance(s, (int, float)):
            return int(s)
        if not isinstance(s, str):
            return None
        s2 = s.strip().upper().replace(",", "")
        try:
            if s2.endswith("M"):
                return int(float(s2[:-1]) * 1_000_000)
            if s2.endswith("K"):
                return int(float(s2[:-1]) * 1_000)
            return int(float(s2))
        except Exception:
            return None

    def _extract_info_metrics(self, info_list):
        talking_about = None
        were_here = None
        slogan = info_list[-1] if info_list else None
        try:
            for item in info_list:
                txt = str(item)
                if "talking about this" in txt:
                    talking_about = self._parse_number(txt.split()[0].replace(",", ""))
                if "were here" in txt:
                    were_here = self._parse_number(txt.split()[0].replace(",", ""))
        except Exception:
            pass
        return talking_about, were_here, slogan


__all__ = ["FacebookClient"]
