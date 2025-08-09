from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings


class BaseSettingsConfig(BaseSettings):
    @classmethod
    def load_from_env(cls, prefix: str):
        # Resolve absolute path to envs directory regardless of current working directory
        core_dir = Path(__file__).resolve().parents[1]
        abs_env_file = core_dir / "envs" / f".{prefix}.env"
        rel_env_file = Path(f"./infrastructure/core/envs/.{prefix}.env")

        # Prefer absolute path; fallback to relative for compatibility
        chosen = abs_env_file if abs_env_file.exists() else rel_env_file
        print(f"Loading environment variables from {chosen}")

        if chosen.exists():
            load_dotenv(dotenv_path=chosen, override=True)
        else:
            print(
                f"⚠️ No .env file found for {prefix}, relying on OS environment variables"
            )

        return cls()
