from .base_settings_config import BaseSettingsConfig


class DatabaseSettings(BaseSettingsConfig):
    # PostgreSQL (legacy) - kept for backward compatibility

    # MongoDB (current)
    mongo_uri: str = "mongourlsuperseguro"

    mongo_db_name: str = "hackiaton_db"

    # TLS options (dev-friendly)
    # If provided, use a custom CA bundle path for TLS verification.
    mongo_tls_ca_file: str | None = None
    # When true, use certifi's CA bundle by default (can be disabled in corp networks with custom CAs)
    mongo_use_certifi: bool = True
    # When true (DEV ONLY), allow invalid/unknown certificates to bypass TLS validation
    mongo_tls_allow_invalid_certificates: bool = False
    # Force TLS 1.2 (workaround for some corporate proxies that break TLS 1.3)
    mongo_force_tls12: bool = True

    # Dev fallback options
    mongo_force_local: bool = False
    mongo_fallback_local: bool = True
    mongo_fallback_uri: str = "mongodb://127.0.0.1:27017"
