from typing import List, Optional
from datetime import datetime
from .time_stamp_entity_mixin import TimeStampEntityMixin


class AppInfoEntity(TimeStampEntityMixin):
    def __init__(
        self,
        app_info_id: str,
        site_name: str,
        site_icon: str,
        site_logo: str,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        super().__init__(created_at, updated_at)
        self.app_info_id = app_info_id
        self.site_name = site_name
        self.site_icon = site_icon
        self.site_logo = site_logo
