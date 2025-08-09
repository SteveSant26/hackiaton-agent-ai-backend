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
    # Conversación / memoria
    history_limit: int = 60  # máximo mensajes a recuperar de la BD (más nuevos)
    last_messages_for_context: int = (
        18  # últimos K mensajes crudos que se pasan al LLM además del resumen
    )
    summary_every: int = (
        20  # cada cuantos mensajes generar/actualizar resumen incremental
    )
    summary_max_chars: int = 4000  # recorte de resumen almacenado
    default_persona: str = (
        "Eres un asistente útil, conciso y proactivo que ayuda al usuario."
    )
    enable_vector_store: bool = False  # activación opcional futura
    embedding_model: str = "text-embedding-3-small"
