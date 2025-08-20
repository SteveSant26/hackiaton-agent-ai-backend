from __future__ import annotations

from typing import Any, Dict, List, Optional

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class LinkedInCompanyClient(ScrapingDogHTTPClient):
    platform = "linkedin"
    endpoint_path = "linkedin/"

    def _build_params(self, identifier: str) -> Dict[str, Any]:
        # LinkedIn endpoint espera type=company y linkId (universal_name_id)
        self.logger.debug(f"Building LinkedIn company params for identifier: {identifier}")
        return {"type": "company", "linkId": identifier}

    def _map_to_footprint(self, identifier: str, payload: List[Dict[str, Any]] | Dict[str, Any]) -> SocialFootprint:
        self.logger.info(f"Mapping LinkedIn company data for identifier: {identifier}")
        raw = payload[0] if isinstance(payload, list) and payload else (payload or {})
        item: Dict[str, Any] = raw if isinstance(raw, dict) else {}
        followers_val = item.get("follower_count")
        website_domain = self._website_domain(item.get("website"))
        updates = item.get("updates") or []
        
        self.logger.debug(f"LinkedIn company processing: followers={followers_val}, updates_count={len(updates)}")
        
        data = {
            "company_name": item.get("company_name") or item.get("title"),
            "linkedin_universal_name": item.get("universal_name_id"),
            "linkedin_internal_id": item.get("linkedin_internal_id"),
            "linkedin_url": self._company_url(item.get("universal_name_id")),
            "website_domain": website_domain,
            "industry": item.get("industry") or item.get("industries"),
            "company_size_employees": self._company_size_parse(item.get("company_size") or item.get("company_size_on_linkedin")),
            "followers": self._parse_followers(followers_val) if followers_val is not None else None,
            "tagline": item.get("tagline"),
            "about_length": len(item.get("about") or "") if isinstance(item.get("about"), str) else None,
            "hq": {"address_line_1": item.get("headquarters"), "address_line_2": None},
            "similar_companies_count": len(item.get("similar_companies") or []),
            "affiliated_companies_count": len(item.get("affiliated_companies") or []),
            "recent_updates_count": len(updates),
        }
        self.logger.debug(f"LinkedIn company footprint mapped successfully for {identifier}")
        return SocialFootprint(platform=self.platform, identifier=identifier, ok=True, error=None, data=data)

    def _parse_followers(self, val: Any) -> Optional[int]:
        import re
        self.logger.debug(f"Parsing LinkedIn followers value: {val}")
        if isinstance(val, (int, float)):
            return int(val)
        if not isinstance(val, str):
            self.logger.debug("Followers value is not string or number, returning None")
            return None
        txt = val.strip().lower().replace(",", "")
        m = re.search(r"([\d\.]+)\s*([mk])?", txt)
        if not m:
            digits = re.sub(r"[^\d]", "", txt)
            result = int(digits) if digits else None
            self.logger.debug(f"Extracted digits only: {result}")
            return result
        v = float(m.group(1))
        suf = m.group(2)
        if suf == "m":
            v *= 1_000_000
        elif suf == "k":
            v *= 1_000
        result = int(v)
        self.logger.debug(f"Parsed followers: {result} (from '{val}')")
        return result

    def _company_size_parse(self, s: Any) -> Dict[str, Optional[int]]:
        import re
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

    def _website_domain(self, website: Optional[str]) -> Optional[str]:
        if not website:
            return None
        import urllib.parse
        return urllib.parse.urlparse(website).netloc.lower()

    def _company_url(self, universal_name_id: Optional[str]) -> Optional[str]:
        if not universal_name_id:
            return None
        return f"https://www.linkedin.com/company/{universal_name_id}"


__all__ = ["LinkedInCompanyClient"]
