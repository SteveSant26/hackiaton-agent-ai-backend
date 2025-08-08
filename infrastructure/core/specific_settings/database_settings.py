from .base_settings_config import BaseSettingsConfig


class DatabaseSettings(BaseSettingsConfig):
    # PostgreSQL (legacy) - kept for backward compatibility

    # MongoDB (current)
    mongo_uri: str = "mongourlsuperseguro"

    mongo_db_name: str = "hackiaton_db"
