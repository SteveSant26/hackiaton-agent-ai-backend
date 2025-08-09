from __future__ import annotations

import asyncio
import os
import tempfile
from contextlib import suppress
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies.use_cases.auth_use_cases import \
    get_current_user_from_request_use_case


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
        # Basic validation: content and size (relaxed type validation)
        max_size_mb = 25
        content = await audio.read()
        if not content:
            raise HTTPException(status_code=400, detail="Audio vacío")
        if len(content) > max_size_mb * 1024 * 1024:
            raise HTTPException(
                status_code=413, detail=f"Archivo demasiado grande (> {max_size_mb}MB)"
            )

        # Validar API key de OpenAI disponible
        if not os.environ.get("OPENAI_API_KEY"):
            raise HTTPException(
                status_code=503,
                detail="Servicio STT no disponible: falta OPENAI_API_KEY",
            )

        # Ejecutar cliente OpenAI en hilo para no bloquear el event loop
        def _do_transcribe() -> str:
            from openai import \
                OpenAI  # import local para inicialización perezosa

            # Lazy import pydub for optional conversion
            with suppress(Exception):
                from pydub import AudioSegment  # type: ignore

            client = OpenAI()
            # Escribir a un archivo temporal con extensión adecuada para máxima compatibilidad
            filename = audio.filename or "audio.webm"
            ext = os.path.splitext(filename)[1] or ".webm"
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
            try:
                tmp.write(content)
                tmp.flush()
                tmp.close()

                # Try to convert to 16kHz mono WAV for best accuracy (requires ffmpeg via pydub)
                converted_path = None
                try:
                    from pydub import AudioSegment  # type: ignore

                    seg = AudioSegment.from_file(tmp.name)
                    seg = seg.set_frame_rate(16000).set_channels(1).set_sample_width(2)
                    converted = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
                    seg.export(converted.name, format="wav")
                    converted.flush()
                    converted.close()
                    converted_path = converted.name
                except Exception:
                    converted_path = None

                # Normalizar idioma: es-ES -> es (ISO-639-1)
                lang = None
                if language:
                    try:
                        lang = language.split("-")[0].lower()
                    except Exception:
                        lang = language

                # Prefer modern OpenAI transcription models; avoid deprecated whisper-1
                kwargs = {}
                if lang:
                    kwargs["language"] = lang
                # Optional: Provide a light prompt to bias decoding slightly when Spanish
                if lang == "es":
                    kwargs["prompt"] = (
                        "Transcribe en español con buena puntuación y claridad."
                    )
                source_path = converted_path or tmp.name
                try:
                    with open(source_path, "rb") as f:
                        r = client.audio.transcriptions.create(
                            model="gpt-4o-transcribe",  # prefer higher quality if available
                            file=f,
                            **kwargs,
                        )
                except Exception:
                    with open(source_path, "rb") as f:
                        r = client.audio.transcriptions.create(
                            model="gpt-4o-mini-transcribe",
                            file=f,
                            **kwargs,
                        )

                text = getattr(r, "text", None)
                if not text:
                    # Algunas respuestas pueden tener otros atributos; por compatibilidad
                    text = str(r)
                return text
            finally:
                with suppress(Exception):
                    os.unlink(tmp.name)
                with suppress(Exception):
                    (
                        os.unlink(converted_path)
                        if "converted_path" in locals() and converted_path
                        else None
                    )

        transcript = await asyncio.to_thread(_do_transcribe)
        return TranscriptionResponse(transcript=transcript)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al transcribir: {e}")
