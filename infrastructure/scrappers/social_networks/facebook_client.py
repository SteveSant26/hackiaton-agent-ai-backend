from __future__ import annotations

from typing import Any, Dict

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class FacebookClient(ScrapingDogHTTPClient):
    platform = "facebook"
    endpoint_path = "facebook/profile"

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        print(payload)
        print()
        print()

        self.logger.info(f"Mapping Facebook page data for identifier: {identifier}")
        info = payload.get("info", []) or []
        talking_about, were_here, slogan = self._extract_info_metrics(info)

        likes = self._parse_number(payload.get("likes"))
        followers = self._parse_number(payload.get("followers"))
        self.logger.debug(
            f"Facebook page processed: likes={likes}, followers={followers}, talking_about={talking_about}"
        )

        data = {
            "page_title": payload.get("title"),
            "page_id": payload.get("id"),
            "page_url": payload.get("pageUrl"),
            "likes": likes,
            "followers": followers,
            "talking_about": talking_about,
            "were_here": were_here,
            "slogan_or_bio": slogan,
        }
        self.logger.debug(
            f"Facebook page footprint mapped successfully for {identifier}"
        )
        return SocialFootprint(
            platform=self.platform,
            identifier=identifier,
            ok=True,
            error=None,
            data=data,
        )

    def _parse_number(self, s):
        if isinstance(s, (int, float)):
            return int(s)
        if not isinstance(s, str):
            self.logger.debug(
                f"Facebook number value is not string or number: {type(s)}"
            )
            return None
        s2 = s.strip().upper().replace(",", "")
        try:
            if s2.endswith("M"):
                result = int(float(s2[:-1]) * 1_000_000)
            elif s2.endswith("K"):
                result = int(float(s2[:-1]) * 1_000)
            else:
                result = int(float(s2))
            self.logger.debug(f"Parsed Facebook number '{s}' -> {result}")
            return result
        except Exception as e:
            self.logger.warning(f"Could not parse Facebook number '{s}': {e}")
            return None

    def _extract_info_metrics(self, info_list):
        self.logger.debug(
            f"Extracting Facebook page metrics from {len(info_list)} info items"
        )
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
            self.logger.debug(
                f"Extracted Facebook metrics: talking_about={talking_about}, were_here={were_here}"
            )
        except Exception as e:
            self.logger.warning(f"Error extracting Facebook page metrics: {e}")
        return talking_about, were_here, slogan


__all__ = ["FacebookClient"]
