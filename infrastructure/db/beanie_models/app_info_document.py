from __future__ import annotations


from .time_stamp_mixin import TimeStampMixin


class AppInfoDocument(TimeStampMixin):
    site_name: str
    site_icon: str
    site_logo: str

    class Settings:
        name = "app_info"
