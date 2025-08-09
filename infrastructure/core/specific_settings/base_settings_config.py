from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings


class BaseSettingsConfig(BaseSettings):
    @classmethod
    def load_from_env(cls, prefix: str):
        env_file_name = Path(f"./infrastructure/core/envs/.{prefix}.env")

        print(f"Loading environment variables from {env_file_name}")

        if env_file_name.exists():
            load_dotenv(dotenv_path=env_file_name, override=True)
        else:
            print(
                f"⚠️ No .env file found for {prefix}, relying on OS environment variables"
            )

        return cls()
