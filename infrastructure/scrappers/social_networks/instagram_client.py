from __future__ import annotations

from typing import Any, Dict, List, Optional

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class InstagramClient(ScrapingDogHTTPClient):
    platform = "instagram"
    endpoint_path = "instagram/profile"

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        # Señales inspiradas en scrapingdog/instagram.py
        self.logger.info(f"Mapping Instagram data for identifier: {identifier}")
        followers = int(payload.get("followers_count") or 0)
        following = int(payload.get("following_count") or 0)
        domains = self._bio_link_domains(payload.get("bio_links"))

        posts = self._extract_posts(payload)
        # timestamps with safe typing
        timestamps: List[float] = []
        for p in posts:
            val = p.get("timestamp")
            if isinstance(val, (int, float)):
                timestamps.append(float(val))
        ppw = self._calc_ppw(timestamps)
        days_last = self._calc_days_since_last_post(timestamps)

        views: List[float] = []
        comments: List[float] = []
        for p in posts:
            v = p.get("video_view_count")
            if isinstance(v, (int, float)):
                views.append(float(v))
            c = p.get("comment_count")
            if isinstance(c, (int, float)):
                comments.append(float(c))
        med_views = self._median(views)
        avg_comments = (sum(comments) / len(comments)) if comments else None

        data = {
            "username": payload.get("username"),
            "profile_id": payload.get("profile_id"),
            "full_name": payload.get("full_name"),
            "is_verified": bool(payload.get("is_verified")),
            "is_private": bool(payload.get("is_private")),
            "followers": followers,
            "following": following,
            "followers_following_ratio": self._safe_ratio(followers, following),
            "bio_link_domains": domains,
            "posts_per_week": ppw,
            "days_since_last_post": days_last,
            "median_views_per_follower": (
                self._safe_ratio(med_views, followers)
                if med_views is not None
                else None
            ),
            "comments_per_follower": self._safe_ratio(avg_comments, followers),
        }
        self.logger.debug(
            f"Instagram footprint data mapped successfully for {identifier}: {len(data)} fields"
        )
        return SocialFootprint(
            platform=self.platform,
            identifier=identifier,
            ok=True,
            error=None,
            data=data,
        )

    def _bio_link_domains(self, bio_links: Any) -> List[str]:
        items = bio_links or []
        self.logger.debug(
            f"Extracting bio link domains from {len(items) if isinstance(items, list) else 0} bio links"
        )
        try:
            import urllib.parse

            domains = {
                urllib.parse.urlparse(
                    (l.get("url") or l.get("lynx_url") or "")
                ).netloc.lower()
                for l in items
                if isinstance(l, dict) and (l.get("url") or l.get("lynx_url"))
            }
            result = sorted(d for d in domains if d)
            self.logger.debug(f"Extracted {len(result)} unique domains from bio links")
            return result
        except Exception as e:
            self.logger.warning(f"Error extracting bio link domains: {e}")
            return []

    def _extract_posts(self, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        vids = (payload.get("video_timeline") or {}).get("videos") or []
        posts = vids[:30] if isinstance(vids, list) else []
        self.logger.debug(f"Extracted {len(posts)} posts from Instagram payload")
        return posts

    def _calc_ppw(self, ts: List[float]) -> Optional[float]:
        if not ts:
            self.logger.debug("No timestamps provided for posts per week calculation")
            return None
        ts_sorted = sorted(ts)
        span_days = max(1.0, (ts_sorted[-1] - ts_sorted[0]) / 86400.0)
        ppw = (len(ts_sorted) / span_days) * 7.0
        self.logger.debug(
            f"Calculated posts per week: {ppw:.2f} from {len(ts_sorted)} posts over {span_days:.1f} days"
        )
        return ppw

    def _calc_days_since_last_post(self, ts: List[float]) -> Optional[float]:
        if not ts:
            return None
        newest = max(ts)
        import time

        now = time.time()
        return max(0.0, (now - float(newest)) / 86400.0)

    def _median(self, values: List[float]) -> Optional[float]:
        if not values:
            return None
        try:
            from statistics import median

            return float(median(values))
        except Exception:
            return None

    def _safe_ratio(
        self, a: Optional[float | int], b: Optional[float | int]
    ) -> Optional[float]:
        try:
            if a is None or b is None or float(b) == 0:
                return None
            return float(a) / float(b)
        except Exception:
            return None


__all__ = ["InstagramClient"]
