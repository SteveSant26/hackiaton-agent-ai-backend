from __future__ import annotations


from fastapi import APIRouter, Depends, File, UploadFile

from dtos.response.user.user_response import UserBaseResponseDTO
from dtos.response.stt.transcription_response import TranscriptionResponseDTO
from dtos.request.stt.transcription_request import TranscriptionRequestDTO
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from infrastructure.logging import get_logger
from application.use_cases.stt.transcribe_audio_use_case import TranscribeAudioUseCase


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
    content = await audio.read()
    uc = TranscribeAudioUseCase()
    effective_language = params.language
    transcript = await uc.execute(
        audio.filename or "audio.webm", content, effective_language
    )
    logger.debug(
        "[POST /stt] transcript_length=%s language=%s",
        len(transcript) if transcript else 0,
        effective_language,
    )
    return TranscriptionResponseDTO(transcript=transcript)