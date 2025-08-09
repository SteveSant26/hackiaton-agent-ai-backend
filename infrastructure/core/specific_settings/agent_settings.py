from pathlib import Path

from pydantic import SecretStr
from .base_settings_config import BaseSettingsConfig


class AgentSettings(BaseSettingsConfig):
    """Configuración para el agente"""

    # OpenAI API settings
    openai_api_key: SecretStr
    model_name: str = "gpt-3.5-turbo"
    temperature: float = 0.2
    chunk_size: int = 1000
    chunk_overlap: int = 30
    vectorstore_path: Path = Path("data") / "vector_store"
    embedding_model: str = "text-embedding-3-small"
    embedding_batch_size: int = 64
