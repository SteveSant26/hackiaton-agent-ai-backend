from __future__ import annotations

import asyncio
import os
import tempfile
from contextlib import suppress
from typing import Optional

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field

from dtos.response.user.user_response import UserBaseResponseDTO
from dtos.response.stt.transcription_response import TranscriptionResponseDTO
from dtos.request.stt.transcription_request import TranscriptionRequestDTO
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from domain.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    ServiceUnavailableError,
)
from infrastructure.logging import get_logger


# Eliminada clase interna TranscriptionResponse (sustituida por TranscriptionResponseDTO)


logger = get_logger("routes.stt")
stt_router = APIRouter(prefix="/stt", tags=["STT"])


@stt_router.post(
    "",
    summary="Transcribir audio a texto (OpenAI)",
    response_model=TranscriptionResponseDTO,
    responses={
        200: {"description": "Transcripción completada"},
        400: {"description": "Error en la transcripción"},
        401: {"description": "No autenticado"},
    },
)
async def transcribe_audio(
    audio: UploadFile = File(..., description="Archivo de audio (webm/mp3/wav/etc.)"),
    params: TranscriptionRequestDTO = Depends(),
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    """Transcribe un archivo de audio usando el API de OpenAI.

    Requiere que la variable de entorno OPENAI_API_KEY esté configurada.
    """
    logger.info(
        "[POST /stt] user_id=%s filename=%s content_type=%s",
        getattr(current_user, "id", None),
        audio.filename,
        audio.content_type,
    )
    content = await _read_and_validate_audio(audio)
    _ensure_stt_service_available()
    # Idioma solicitado (un solo origen: DTO -> query param 'language')
    effective_language = params.language
    transcript = await asyncio.to_thread(
        _do_transcribe_sync,
        audio.filename or "audio.webm",
        content,
        effective_language,
    )
    logger.debug(
        "[POST /stt] transcript_length=%s language=%s",
        len(transcript) if transcript else 0,
        effective_language,
    )
    return TranscriptionResponseDTO(transcript=transcript)


def _ensure_stt_service_available() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        logger.error("[STT] OPENAI_API_KEY missing")
        raise ServiceUnavailableError(
            "Servicio STT no disponible: falta OPENAI_API_KEY",
        )


async def _read_and_validate_audio(audio: UploadFile) -> bytes:
    max_size_mb = 25
    content = await audio.read()
    if not content:
        raise BadRequestError("Audio vacío")
    size_limit = max_size_mb * 1024 * 1024
    if len(content) > size_limit:
        raise PayloadTooLargeError(
            f"Archivo demasiado grande (> {max_size_mb}MB)",
            identifier="audio_too_large",
        )
    return content


def _do_transcribe_sync(filename: str, content: bytes, language: Optional[str]) -> str:
    from openai import OpenAI  # local import

    with suppress(Exception):
        from pydub import AudioSegment  # type: ignore

    client = OpenAI()
    ext = os.path.splitext(filename)[1] or ".webm"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    converted_path = None  # predeclare to avoid unbound warnings
    try:
        tmp.write(content)
        tmp.flush()
        tmp.close()
        converted_path = _maybe_convert_to_wav(tmp.name)
        _lang, kwargs = _prepare_lang_kwargs(language)
        source_path = converted_path or tmp.name
        r = _invoke_transcription(client, source_path, kwargs)
        text = getattr(r, "text", None)
        if not text:
            text = str(r)
        return text
    finally:
        with suppress(Exception):
            os.unlink(tmp.name)
        with suppress(Exception):
            if 'converted_path' in locals() and converted_path:
                os.unlink(converted_path)


def _maybe_convert_to_wav(src_path: str) -> Optional[str]:
    try:
        from pydub import AudioSegment  # type: ignore
        seg = AudioSegment.from_file(src_path)
        seg = seg.set_frame_rate(16000).set_channels(1).set_sample_width(2)
        converted = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        seg.export(converted.name, format="wav")
        converted.flush()
        converted.close()
        return converted.name
    except Exception:
        return None


def _prepare_lang_kwargs(language: Optional[str]):
    lang = None
    if language:
        try:
            lang = language.split("-")[0].lower()
        except Exception:
            lang = language
    kwargs = {}
    if lang:
        kwargs["language"] = lang
    if lang == "es":
        kwargs["prompt"] = "Transcribe en español con buena puntuación y claridad."
    return lang, kwargs


def _invoke_transcription(client, source_path: str, kwargs):  # type: ignore[no-untyped-def]
    try:
        with open(source_path, "rb") as f:
            return client.audio.transcriptions.create(
                model="gpt-4o-transcribe",
                file=f,
                **kwargs,
            )
    except Exception:
        with open(source_path, "rb") as f:
            return client.audio.transcriptions.create(
                model="gpt-4o-mini-transcribe",
                file=f,
                **kwargs,
            )
