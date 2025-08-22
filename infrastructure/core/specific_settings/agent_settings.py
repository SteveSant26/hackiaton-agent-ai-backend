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
    history_limit: int = 40  # máximo mensajes a recuperar de la BD (más nuevos)
    last_messages_for_context: int = (
        12  # últimos K mensajes crudos que se pasan al LLM además del resumen
    )
    summary_every: int = (
        30  # cada cuantos mensajes generar/actualizar resumen incremental
    )
    summary_max_chars: int = 4000  # recorte de resumen almacenado
    
    title_after_messages: int = 2  # generar título tras al menos N mensajes
    title_max_chars: int = 60  # longitud máxima del título almacenado


    enable_vector_store: bool = True  # activado por defecto
    # Usar embeddings más ligeros por defecto para reducir latencia/costo
    embedding_model: str = "text-embedding-3-small"
    # Límite de tokens de respuesta del modelo (None para dejar por defecto del proveedor)
    response_max_tokens: int | None = 800
    # OpenAI Chat extras
    stream_include_usage: bool = True
    use_responses_api: bool | None = None
    logprobs: bool | None = None
