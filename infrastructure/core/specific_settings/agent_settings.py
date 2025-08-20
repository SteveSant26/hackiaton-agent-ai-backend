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
    
    title_after_messages: int = 2  # generar título tras al menos N mensajes
    title_max_chars: int = 60  # longitud máxima del título almacenado


    enable_vector_store: bool = True  # activado por defecto
    embedding_model: str = "text-embedding-3-large"
    # Agentic RAG / Reflection knobs
    rag_query_rewrite: bool = True
    enable_judge_verify: bool = True
    enable_self_refine: bool = True
    judge_model: str | None = None
    task_hint: str | None = None
