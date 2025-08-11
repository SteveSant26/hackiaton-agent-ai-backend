from .specific_settings import (
    AgentSettings,
    AppSettings,
    DatabaseSettings,
    JWTSettings,
)


class Settings:
    def __init__(self):
        self.app_settings = AppSettings.load_from_env("app")
        self.database_settings = DatabaseSettings.load_from_env("db")
        self.jwt_settings = JWTSettings.load_from_env("jwt")
        self.agent_settings = AgentSettings.load_from_env("agent")


settings = Settings()
