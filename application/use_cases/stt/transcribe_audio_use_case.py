import os
import asyncio
import tempfile
from contextlib import suppress
from typing import Optional

from application.use_cases.base_use_case import BaseUseCase
from domain.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    ServiceUnavailableError,
)


class TranscribeAudioUseCase(BaseUseCase):
    max_size_mb: int = 25

    async def execute(
        self, filename: str, content: bytes, language: Optional[str]
    ) -> str:
        self._ensure_available()
        if not content:
            raise BadRequestError("Audio vacío")
        if len(content) > self.max_size_mb * 1024 * 1024:
            raise PayloadTooLargeError(
                f"Archivo demasiado grande (> {self.max_size_mb}MB)",
                identifier="audio_too_large",
            )
        return await asyncio.to_thread(
            self._do_transcribe_sync, filename, content, language
        )

    def _ensure_available(self) -> None:
        if not os.environ.get("OPENAI_API_KEY"):
            raise ServiceUnavailableError(
                "Servicio STT no disponible: falta OPENAI_API_KEY"
            )

    def _do_transcribe_sync(
        self, filename: str, content: bytes, language: Optional[str]
    ) -> str:  # noqa: C901
        from openai import OpenAI  # local import

        with suppress(Exception):
            from pydub import AudioSegment  # type: ignore
        client = OpenAI()
        ext = os.path.splitext(filename)[1] or ".webm"
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
        converted_path = None
        try:
            tmp.write(content)
            tmp.flush()
            tmp.close()
            converted_path = self._maybe_convert_to_wav(tmp.name)
            _lang, kwargs = self._prepare_lang_kwargs(language)
            source_path = converted_path or tmp.name
            r = self._invoke_transcription(client, source_path, kwargs)
            text = getattr(r, "text", None)
            if not text:
                text = str(r)
            return text
        finally:
            with suppress(Exception):
                os.unlink(tmp.name)
            with suppress(Exception):
                if "converted_path" in locals() and converted_path:
                    os.unlink(converted_path)

    def _maybe_convert_to_wav(self, src_path: str) -> Optional[str]:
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

    def _prepare_lang_kwargs(self, language: Optional[str]):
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

    def _invoke_transcription(self, client, source_path: str, kwargs):  # type: ignore[no-untyped-def]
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
