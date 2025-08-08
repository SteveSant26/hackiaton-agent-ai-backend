from __future__ import annotations


from beanie import Document


class AppInfoDocument(Document):
    site_name: str
    site_icon: str
    site_logo: str

    class Settings:
        name = "app_info"
