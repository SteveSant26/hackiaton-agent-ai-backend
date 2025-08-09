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


TRUNCATION_SUFFIX = "\n...[texto recortado]"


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
        session: AgentSessionEntity = await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )
        attachments_text_blocks: List[str] = []
        attachments_image_parts: List[Dict[str, Any]] = []
        if file_ids:
            txt_blocks, img_parts = await self._collect_attachment_parts(file_ids)
            attachments_text_blocks.extend(txt_blocks)
            attachments_image_parts.extend(img_parts)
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
        agent_cfg = settings.agent_settings
        history = await self.agent_repository.list_messages(
            user_id=user_id, session_id=session.session_id, limit=agent_cfg.history_limit
        )
        persona = session.persona or agent_cfg.default_persona
        summary_text = session.summary or ""
        total_msgs = len(history)
        need_summary_update = total_msgs >= agent_cfg.summary_every and total_msgs % agent_cfg.summary_every == 0
        response_text = "(LLM no configurado)"
        if ChatOpenAI is not None:
            try:
                llm = ChatOpenAI(model=self.openai_model, temperature=0.2)
                content_parts = self._build_llm_parts(
                    persona=persona,
                    summary_text=summary_text,
                    history=history,
                    agent_cfg=agent_cfg,
                    attachments_text_blocks=attachments_text_blocks,
                    attachments_image_parts=attachments_image_parts,
                    user_content=content,
                )
                response = llm.invoke([HumanMessage(content=content_parts)])
                response_text = getattr(response, "content", str(response))
                if need_summary_update:
                    await self._update_summary_async(
                        llm=llm,
                        summary_text=summary_text,
                        history=history,
                        agent_cfg=agent_cfg,
                        user_id=user_id,
                        session=session,
                        persona=persona,
                    )
            except Exception as e:  # pragma: no cover
                response_text = f"Error LLM: {e}"
        else:
            response_text = "Agente no configurado (instala langchain-openai)"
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

    def _format_history_line(self, m: AgentMessageEntity) -> str:
        prefix = "USUARIO" if m.role == "user" else "AGENTE"
        return f"{prefix}: {m.content}"[:1200]

    def _build_llm_parts(
        self,
        *,
        persona: str,
        summary_text: str,
        history: List[AgentMessageEntity],
        agent_cfg,
        attachments_text_blocks: List[str],
        attachments_image_parts: List[Dict[str, Any]],
        user_content: str,
    ) -> List[Dict[str, Any]]:
        parts: List[Dict[str, Any]] = []
        parts.append({"type": "text", "text": f"[Persona]\n{persona}"})
        if summary_text:
            parts.append({"type": "text", "text": f"[Resumen previo]\n{summary_text}"})
        last_k = agent_cfg.last_messages_for_context
        structured_history = [self._format_history_line(m) for m in history[-last_k:]]
        if structured_history:
            parts.append({"type": "text", "text": "[Historial reciente]\n" + "\n".join(structured_history)})
        if attachments_text_blocks:
            parts.append({"type": "text", "text": "Contexto de archivos adjuntos:\n" + "\n\n".join(attachments_text_blocks)})
        parts.append({"type": "text", "text": user_content})
        parts.extend(attachments_image_parts)
        return parts

    async def _update_summary_async(
        self,
        *,
        llm,
        summary_text: str,
        history: List[AgentMessageEntity],
        agent_cfg,
        user_id: str,
        session: AgentSessionEntity,
        persona: str,
    ) -> None:
        try:
            summary_prompt = (
                "Resume de forma concisa (<= "
                f"{agent_cfg.summary_max_chars} chars) los puntos clave y acuerdos de la conversación hasta ahora."
            )
            summary_parts: List[str] = []
            if summary_text:
                summary_parts.append(f"Resumen previo:\n{summary_text}")
            hist_for_summary = history[-120:]
            convo_lines = [f"{m.role}:{m.content}" for m in hist_for_summary]
            summary_parts.append("Conversación:\n" + "\n".join(convo_lines))
            summary_message = HumanMessage(content=[{"type": "text", "text": f"{summary_prompt}\n\n" + "\n\n".join(summary_parts)}])
            summary_resp = llm.invoke([summary_message])
            new_summary = getattr(summary_resp, "content", "")[: agent_cfg.summary_max_chars]
            try:
                from infrastructure.db.beanie_models.agent_session_document import AgentSessionDocument
                session_doc = await AgentSessionDocument.find_one({"user_id": user_id, "session_id": session.session_id})
                if session_doc:
                    session_doc.summary = new_summary
                    if not session_doc.persona:
                        session_doc.persona = persona
                    await session_doc.save()
            except Exception:
                pass
        except Exception:  # pragma: no cover
            pass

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
        # Office documents fallback extraction (docx) if not converted
        lower_name = filename.lower()
        if lower_name.endswith(".docx"):
            return self._process_docx(lower_name, filename, data)
        if lower_name.endswith(".pptx"):
            return self._process_pptx(lower_name, filename, data)
        if lower_name.endswith(".xlsx"):
            return self._process_xlsx(lower_name, filename, data)
        # Generic binary -> base64 short
        b64 = base64.b64encode(data[:120000]).decode("utf-8")
        return (
            f"Archivo binario {filename} (primeros {len(data[:120000])} bytes base64): {b64[:200]}...",
            [],
        )

    def _extract_docx_text(self, data: bytes) -> str:
        try:
            import zipfile, xml.etree.ElementTree as ET  # stdlib
            from io import BytesIO
            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                if 'word/document.xml' not in z.namelist():
                    return ""
                xml_data = z.read('word/document.xml')
            # rudimentary XML text extraction
            try:
                root = ET.fromstring(xml_data)
                texts = []
                for node in root.iter():
                    if node.tag.endswith('}t') and node.text:
                        texts.append(node.text)
                return " ".join(texts)
            except Exception:
                return ""
        except Exception:
            return ""

    def _extract_pptx_text(self, data: bytes) -> str:
        """Extract titles and bullet points from PPTX (best-effort)."""
        try:
            import zipfile, xml.etree.ElementTree as ET
            from io import BytesIO
            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                slide_names = [n for n in z.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml')]
                texts = []
                for name in sorted(slide_names)[:25]:  # cap slides
                    xml_data = z.read(name)
                    try:
                        root = ET.fromstring(xml_data)
                        # a:t nodes carry text runs
                        slide_text_parts = []
                        for node in root.iter():
                            if node.tag.endswith('}t') and node.text:
                                val = node.text.strip()
                                if val:
                                    slide_text_parts.append(val)
                        if slide_text_parts:
                            texts.append(f"[Slide {len(texts)+1}] " + " | ".join(slide_text_parts[:12]))
                    except Exception:
                        continue
                return "\n".join(texts)
        except Exception:
            return ""

    def _extract_xlsx_text(self, data: bytes) -> str:
        """Extract header rows and first data rows from XLSX (limited)."""
        try:
            from io import BytesIO
            import zipfile, xml.etree.ElementTree as ET
            # We'll parse sharedStrings.xml and sheet1.. for a lightweight approach (avoid full openpyxl dependency here)
            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                shared_strings = []
                if 'xl/sharedStrings.xml' in z.namelist():
                    try:
                        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
                        for si in root.iter():
                            if si.tag.endswith('}t') and si.text:
                                shared_strings.append(si.text)
                    except Exception:
                        pass
                sheet_names = [n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]
                out_parts = []
                for sname in sorted(sheet_names)[:3]:  # first 3 sheets
                    try:
                        root = ET.fromstring(z.read(sname))
                        rows = []
                        for row in root.iter():
                            if row.tag.endswith('}row'):
                                cells = []
                                for c in row:
                                    if not hasattr(c, 'tag'): continue
                                    if not c.tag.endswith('}c'): continue
                                    v = ""
                                    t_attr = c.attrib.get('t')
                                    val_node = None
                                    for child in c:
                                        if child.tag.endswith('}v'):
                                            val_node = child
                                            break
                                    if val_node is not None and val_node.text:
                                        if t_attr == 's':
                                            # shared string index
                                            try:
                                                idx = int(val_node.text)
                                                v = shared_strings[idx] if idx < len(shared_strings) else ""
                                            except Exception:
                                                v = val_node.text
                                        else:
                                            v = val_node.text
                                    cells.append(v)
                                if cells:
                                    rows.append(cells)
                                if len(rows) >= 15:
                                    break
                        if rows:
                            preview_lines = [", ".join(r[:12]) for r in rows[:15]]
                            out_parts.append(f"[Sheet {len(out_parts)+1}]\n" + "\n".join(preview_lines))
                    except Exception:
                        continue
                return "\n\n".join(out_parts)
        except Exception:
            return ""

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
            trimmed += TRUNCATION_SUFFIX
        return f"PDF {filename} texto extraído:\n{trimmed}"

    # -------------------- Specific file processors (reduced complexity) -------------------- #
    def _process_docx(self, lower_name: str, filename: str, data: bytes) -> Tuple[str, List[Dict[str, Any]]]:
        docx_text = self._extract_docx_text(data)
        if docx_text:
            snippet = self._truncate_snippet(docx_text, 5000)
            return (f"DOCX {filename} texto extraído:\n{snippet}", [])
        return ("", [])

    def _process_pptx(self, lower_name: str, filename: str, data: bytes) -> Tuple[str, List[Dict[str, Any]]]:
        pptx_text = self._extract_pptx_text(data)
        if pptx_text:
            snippet = self._truncate_snippet(pptx_text, 5000)
            return (f"PPTX {filename} texto extraído (titulos y bullets):\n{snippet}", [])
        return ("", [])

    def _process_xlsx(self, lower_name: str, filename: str, data: bytes) -> Tuple[str, List[Dict[str, Any]]]:
        xlsx_text = self._extract_xlsx_text(data)
        if xlsx_text:
            snippet = self._truncate_snippet(xlsx_text, 5000)
            return (f"XLSX {filename} resumen de celdas iniciales:\n{snippet}", [])
        return ("", [])

    def _truncate_snippet(self, text: str, limit: int) -> str:
        if len(text) <= limit:
            return text
        return text[:limit] + TRUNCATION_SUFFIX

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
