from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Query
from pydantic import BaseModel, Field
from typing import Optional
from io import BytesIO
import os
import asyncio

from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from dtos.response.user.user_response import UserBaseResponseDTO


class TranscriptionResponse(BaseModel):
    transcript: str = Field(..., description="Texto transcrito del audio")


stt_router = APIRouter(prefix="/stt", tags=["stt"])


@stt_router.post(
    "",
    summary="Transcribir audio a texto (OpenAI)",
    response_model=TranscriptionResponse,
    responses={
        200: {"description": "Transcripción completada"},
        400: {"description": "Error en la transcripción"},
        401: {"description": "No autenticado"},
    },
)
async def transcribe_audio(
    audio: UploadFile = File(..., description="Archivo de audio (webm/mp3/wav/etc.)"),
    language: Optional[str] = Query(default=None),
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    """Transcribe un archivo de audio usando el API de OpenAI.

    Requiere que la variable de entorno OPENAI_API_KEY esté configurada.
    """
    try:
        # Basic validation: type and size
        allowed_types = {
            "audio/webm",
            "audio/webm;codecs=opus",
            "audio/ogg",
            "audio/mpeg",
            "audio/wav",
            "audio/x-wav",
            "audio/mp4",
        }
        max_size_mb = 25
        content = await audio.read()
        if not content:
            raise HTTPException(status_code=400, detail="Audio vacío")
        ctype = (audio.content_type or "").lower().strip()
        norm = ctype.replace(" ", "")
        if ctype and not (
            ctype.startswith("audio/") or norm in allowed_types or ctype == "application/octet-stream"
        ):
            raise HTTPException(status_code=400, detail=f"Tipo de audio no permitido: {audio.content_type}")
        # Si no hay content-type válido, permitimos por extensión del nombre
        if (not ctype or ctype == "application/octet-stream") and audio.filename:
            name = (audio.filename or "").lower()
            if not (name.endswith(".webm") or name.endswith(".wav") or name.endswith(".mp3") or name.endswith(".ogg") or name.endswith(".m4a")):
                raise HTTPException(status_code=400, detail=f"Tipo de audio/extension no permitidos para archivo: {audio.filename}")
        if len(content) > max_size_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"Archivo demasiado grande (> {max_size_mb}MB)")

        # Validar API key de OpenAI disponible
        if not os.environ.get("OPENAI_API_KEY"):
            raise HTTPException(status_code=503, detail="Servicio STT no disponible: falta OPENAI_API_KEY")

        # Ejecutar cliente OpenAI en hilo para no bloquear el event loop
        def _do_transcribe() -> str:
            from openai import OpenAI  # import local para inicialización perezosa

            client = OpenAI()
            buf = BytesIO(content)
            # Algunos SDKs leen .name para inferir el tipo de archivo
            setattr(buf, "name", audio.filename or "audio.webm")  # type: ignore[attr-defined]

            # Modelos posibles: "gpt-4o-mini-transcribe" o "whisper-1"
            # Usamos primero uno actual y si falla, retrocedemos a whisper-1.
            try:
                r = client.audio.transcriptions.create(
                    model="gpt-4o-mini-transcribe",
                    file=buf,
                    language=language,
                )
            except Exception:
                r = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=buf,
                    language=language,
                )
            text = getattr(r, "text", None)
            if not text:
                # Algunas respuestas pueden tener otros atributos; por compatibilidad
                text = str(r)
            return text

        transcript = await asyncio.to_thread(_do_transcribe)
        return TranscriptionResponse(transcript=transcript)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al transcribir: {e}")
