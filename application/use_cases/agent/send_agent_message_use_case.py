from __future__ import annotations

import datetime
import uuid
from typing import List, Optional

from application.use_cases.base_use_case import BaseUseCase
import base64
import io
from bson import ObjectId
from typing import Tuple, Dict, Any
from infrastructure.core.settings_config import settings
from infrastructure.db.connection import _build_mongo_client
from infrastructure.db.beanie_models.file_document import FileDocument
import infrastructure.db.beanie_state as beanie_state
from motor.motor_asyncio import AsyncIOMotorGridFSBucket
from pypdf import PdfReader
from langchain_core.messages import HumanMessage

try:  # Optional dependency for PDF -> image fallback
    import fitz  # type: ignore  # PyMuPDF
except Exception:  # pragma: no cover - optional
    fitz = None  # type: ignore
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository
from domain.exceptions import DomainException

try:  # optional langchain import
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore


class SendAgentMessageUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository, openai_model: str = "gpt-4o-mini"):
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = openai_model

    async def execute(
        self,
        *,
        user_id: str,
        content: str,
        session_id: Optional[str] = None,
        file_ids: Optional[List[str]] = None,
    ) -> dict:
        if not content or not content.strip():
            raise DomainException("Mensaje vacío", 400, "empty_message")
        if session_id is None:
            session_id = uuid.uuid4().hex
        # Ensure session
        session: AgentSessionEntity = await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )
        # Build structured attachments (text fragments + image content parts)
        attachments_text_blocks: List[str] = []
        attachments_image_parts: List[Dict[str, Any]] = []
        if file_ids:
            txt_blocks, img_parts = await self._collect_attachment_parts(file_ids)
            attachments_text_blocks.extend(txt_blocks)
            attachments_image_parts.extend(img_parts)

        # Persist user message
        user_msg_entity = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role="user",
            content=content,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=file_ids or [],
        )
        user_msg_entity = await self.agent_repository.add_message(user_msg_entity)

        # Build simple chat history (last 15 messages)
        history = await self.agent_repository.list_messages(
            user_id=user_id, session_id=session.session_id, limit=30
        )
        # Convert to LangChain messages if available
        response_text = "(LLM no configurado)"
        if ChatOpenAI is not None:
            try:
                llm = ChatOpenAI(model=self.openai_model, temperature=0.2)
                # Build multimodal content list
                content_parts: List[Dict[str, Any]] = []
                # History (as one condensed text part)
                if history:
                    history_text = "\n".join(
                        [f"{m.role.upper()}: {m.content}" for m in history[-15:]]
                    )
                    content_parts.append(
                        {
                            "type": "text",
                            "text": "Historial reciente:\n" + history_text,
                        }
                    )
                # Attachment textual summaries
                if attachments_text_blocks:
                    content_parts.append(
                        {
                            "type": "text",
                            "text": "Contexto de archivos adjuntos:\n" + "\n\n".join(attachments_text_blocks),
                        }
                    )
                # User query text
                content_parts.append(
                    {
                        "type": "text",
                        "text": content,
                    }
                )
                # Image parts (each an image_url item)
                content_parts.extend(attachments_image_parts)
                message = HumanMessage(content=content_parts)
                response = llm.invoke([message])
                response_text = getattr(response, "content", str(response))
            except Exception as e:  # pragma: no cover - external service
                response_text = f"Error LLM: {e}"  # degrade gracefully
        else:
            response_text = "Agente no configurado (instala langchain-openai)"

        # Persist agent answer
        agent_msg_entity = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role="agent",
            content=response_text,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=[],
        )
        agent_msg_entity = await self.agent_repository.add_message(agent_msg_entity)

        return {
            "session_id": session.session_id,
            "user_message": {
                "id": user_msg_entity.message_id,
                "role": user_msg_entity.role,
                "content": user_msg_entity.content,
                "created_at": user_msg_entity.created_at.isoformat(),
                "file_ids": user_msg_entity.file_ids,
            },
            "agent_message": {
                "id": agent_msg_entity.message_id,
                "role": agent_msg_entity.role,
                "content": agent_msg_entity.content,
                "created_at": agent_msg_entity.created_at.isoformat(),
            },
        }

    # --------------------------- Attachment Helpers --------------------------- #
    async def _collect_attachment_parts(
        self, file_ids: List[str]
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        text_blocks: List[str] = []
        image_parts: List[Dict[str, Any]] = []
        for fid in file_ids:
            try:
                t_block, imgs = await self._process_file(fid)
                if t_block:
                    text_blocks.append(t_block)
                image_parts.extend(imgs)
            except Exception as e:  # pragma: no cover
                text_blocks.append(f"[Archivo {fid} no procesado: {e}]")
        return text_blocks, image_parts

    _gridfs_bucket: AsyncIOMotorGridFSBucket | None = None

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        if self._gridfs_bucket is None:
            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._gridfs_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
        return self._gridfs_bucket

    async def _fetch_file_bytes(self, fid: str) -> Tuple[bytes, dict]:
        oid = ObjectId(fid)
        bucket = await self._get_bucket()
        grid_out = await bucket.open_download_stream(oid)
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", fid))
        return data, metadata

    async def _process_file(self, fid: str) -> Tuple[str, List[Dict[str, Any]]]:
        # Try metadata from FileDocument if available
        file_doc = None
        if beanie_state.beanie_initialized:
            try:
                file_doc = await FileDocument.find_one({"file_id": ObjectId(fid)})
            except Exception:  # pragma: no cover
                file_doc = None
        data, meta = await self._fetch_file_bytes(fid)
        content_type = ""
        filename = meta.get("original_filename") or meta.get("filename") or fid
        if file_doc:
            content_type = file_doc.content_type
        else:
            content_type = meta.get("content_type", "application/octet-stream")

        if content_type.startswith("image/"):
            img_part = self._image_to_part(filename, content_type, data)
            return "", [img_part]
        if content_type == "application/pdf" or filename.lower().endswith(".pdf"):
            return self._pdf_to_parts(filename, data)
        # Generic binary -> base64 short
        b64 = base64.b64encode(data[:120000]).decode("utf-8")
        return (
            f"Archivo binario {filename} (primeros {len(data[:120000])} bytes base64): {b64[:200]}...",
            [],
        )

    def _image_to_part(
        self, filename: str, content_type: str, data: bytes
    ) -> Dict[str, Any]:
        MAX_BYTES = 400_000
        trimmed = data[:MAX_BYTES]
        b64 = base64.b64encode(trimmed).decode("utf-8")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{content_type};base64,{b64}"},
        }

    def _pdf_to_parts(
        self, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        text = self._extract_pdf_text(data, max_pages=20, max_chars=20000)
        if text:
            return (
                self._format_pdf_text(filename, text, display_cap=5000),
                [],
            )
        images_block = self._pdf_to_images_block(data, max_pages=4)
        if images_block:
            if fitz is not None:
                try:
                    doc = fitz.open(stream=data, filetype="pdf")  # type: ignore
                    parts: List[Dict[str, Any]] = []
                    for i, page in enumerate(doc.pages()):  # type: ignore[attr-defined]
                        if i >= 4:
                            break
                        pix = page.get_pixmap(matrix=fitz.Matrix(120 / 72, 120 / 72))
                        img_bytes = pix.tobytes("png")
                        b64 = base64.b64encode(img_bytes).decode("utf-8")
                        parts.append(
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{b64}"  # no truncation here
                                },
                            }
                        )
                    return (f"PDF {filename} convertido a imágenes (sin texto detectable)", parts)
                except Exception:  # pragma: no cover
                    pass
            return (f"PDF {filename} sin texto detectable (PyMuPDF no disponible)", [])
        return (f"PDF {filename} no se pudo procesar", [])

    def _extract_pdf_text(
        self, data: bytes, max_pages: int, max_chars: int
    ) -> str:
        try:
            reader = PdfReader(io.BytesIO(data))
            buf: List[str] = []
            total = 0
            for page in reader.pages[:max_pages]:
                page_text = (page.extract_text() or "").strip()
                if not page_text:
                    continue
                if total + len(page_text) > max_chars:
                    remaining = max_chars - total
                    if remaining > 0:
                        buf.append(page_text[:remaining])
                    break
                buf.append(page_text)
                total += len(page_text)
            return "\n".join(buf)
        except Exception:  # pragma: no cover
            return ""

    def _format_pdf_text(self, filename: str, text: str, display_cap: int) -> str:
        trimmed = text[:display_cap]
        if len(text) > display_cap:
            trimmed += "\n...[texto recortado]"
        return f"PDF {filename} texto extraído:\n{trimmed}"

    def _pdf_to_images_block(self, data: bytes, max_pages: int) -> str:
        if fitz is None:
            return ""
        try:
            doc = fitz.open(stream=data, filetype="pdf")  # type: ignore
            parts: List[str] = []
            for i, page in enumerate(doc.pages()):  # type: ignore[attr-defined]
                if i >= max_pages:
                    parts.append("[Más páginas omitidas]")
                    break
                pix = page.get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72))
                img_bytes = pix.tobytes("png")
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                parts.append(
                    f"Página {i+1} base64:data:image/png;base64,{b64[:120000]}..."
                )
            return "\n".join(parts)
        except Exception:  # pragma: no cover
            return ""
