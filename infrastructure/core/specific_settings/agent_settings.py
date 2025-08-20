from pathlib import Path

from pydantic import SecretStr

from .base_settings_config import BaseSettingsConfig


class AgentSettings(BaseSettingsConfig):
    """Configuración para el agente"""

    # OpenAI API settings
    ai_provider: str
    agent_ai_api_key: SecretStr
    model_name: str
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
    # Títulos automáticos de sesión (similar a nombres de chats)
    title_after_messages: int = 2  # generar título tras al menos N mensajes
    title_max_chars: int = 60  # longitud máxima del título almacenado
    # Prompt/persona por defecto del agente. Se puede sobreescribir por sesión vía PATCH /agent/sessions/{session_id}
    # Mantener este texto claro y estructurado porque se envía en cada invocación al LLM.
    enable_vector_store: bool = True  # activado por defecto
    embedding_model: str = "text-embedding-3-large"
