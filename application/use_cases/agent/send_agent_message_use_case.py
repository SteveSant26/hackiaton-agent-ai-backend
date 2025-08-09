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
            # Validate ownership (if FileDocument has no user field yet this will just skip; extend when field exists)
            safe_ids = []
            for fid in file_ids:
                if await self._user_owns_file(user_id, fid):
                    safe_ids.append(fid)
            txt_blocks, img_parts = await self._collect_attachment_parts(safe_ids)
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
                # Vector retrieval (placeholder toggled by config)
                if agent_cfg.enable_vector_store:
                    vr_context = await self._vector_retrieve(content)
                    if vr_context:
                        content_parts.insert(1, {"type": "text", "text": "[Contexto recuperado]\n" + vr_context})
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
            # Cache texto PDF si no existe
            if file_doc and file_doc.extracted_text:
                return (f"PDF {filename} texto extraído (cache):\n" + self._truncate_snippet(file_doc.extracted_text, 5000), [])
            text_block, imgs = self._pdf_to_parts(filename, data)
            if file_doc and text_block.startswith("PDF"):
                # Extraer solo la parte de texto tras primera línea
                cached_txt = text_block.split("\n", 1)
                if len(cached_txt) == 2:
                    body = cached_txt[1]
                else:
                    body = text_block
                try:
                    file_doc.extracted_text = body[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return text_block, imgs
        # Office documents fallback extraction (docx) if not converted
        lower_name = filename.lower()
        if lower_name.endswith(".docx"):
            if file_doc and file_doc.extracted_text:
                return (f"DOCX {filename} texto extraído (cache):\n" + self._truncate_snippet(file_doc.extracted_text, 5000), [])
            result = self._process_docx(lower_name, filename, data)
            if file_doc and result[0].startswith("DOCX"):
                try:
                    body = result[0].split("\n", 1)[1]
                    file_doc.extracted_text = body[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return result
        if lower_name.endswith(".pptx"):
            if file_doc and file_doc.extracted_text:
                return (f"PPTX {filename} texto extraído (cache):\n" + self._truncate_snippet(file_doc.extracted_text, 5000), [])
            result = self._process_pptx(lower_name, filename, data)
            if file_doc and result[0].startswith("PPTX"):
                try:
                    body = result[0].split("\n", 1)[1]
                    file_doc.extracted_text = body[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return result
        if lower_name.endswith(".xlsx"):
            if file_doc and file_doc.extracted_text:
                return (f"XLSX {filename} resumen de celdas iniciales (cache):\n" + self._truncate_snippet(file_doc.extracted_text, 5000), [])
            result = self._process_xlsx(lower_name, filename, data)
            if file_doc and result[0].startswith("XLSX"):
                try:
                    body = result[0].split("\n", 1)[1]
                    file_doc.extracted_text = body[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return result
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
        try:
            import zipfile, xml.etree.ElementTree as ET
            from io import BytesIO
            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                slide_names = self._pptx_slide_names(z)[:25]
                texts = []
                for idx, name in enumerate(slide_names, start=1):
                    parts = self._pptx_slide_text_parts(z, name)
                    if parts:
                        texts.append(f"[Slide {idx}] " + " | ".join(parts[:12]))
                return "\n".join(texts)
        except Exception:
            return ""

    def _pptx_slide_names(self, z) -> List[str]:  # helper
        return sorted([n for n in z.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml')])

    def _pptx_slide_text_parts(self, z, name: str) -> List[str]:  # helper
        import xml.etree.ElementTree as ET
        try:
            xml_data = z.read(name)
            root = ET.fromstring(xml_data)
            out: List[str] = []
            for node in root.iter():
                if node.tag.endswith('}t') and node.text:
                    val = node.text.strip()
                    if val:
                        out.append(val)
            return out
        except Exception:
            return []

    def _extract_xlsx_text(self, data: bytes) -> str:
        try:
            from io import BytesIO
            import zipfile
            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                shared = self._xlsx_shared_strings(z)
                sheets = self._xlsx_sheet_names(z)[:3]
                out_parts = []
                for idx, sname in enumerate(sheets, start=1):
                    rows = self._xlsx_sheet_rows(z, sname, shared, row_limit=15)
                    if rows:
                        preview_lines = [", ".join(r[:12]) for r in rows]
                        out_parts.append(f"[Sheet {idx}]\n" + "\n".join(preview_lines))
                return "\n\n".join(out_parts)
        except Exception:
            return ""

    def _xlsx_sheet_names(self, z) -> List[str]:
        return sorted([n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')])

    def _xlsx_shared_strings(self, z) -> List[str]:
        import xml.etree.ElementTree as ET
        out: List[str] = []
        if 'xl/sharedStrings.xml' not in z.namelist():
            return out
        try:
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.iter():
                if si.tag.endswith('}t') and si.text:
                    out.append(si.text)
        except Exception:
            return out
        return out

    def _xlsx_sheet_rows(self, z, sname: str, shared: List[str], row_limit: int = 15) -> List[List[str]]:
        import xml.etree.ElementTree as ET
        rows: List[List[str]] = []
        try:
            root = ET.fromstring(z.read(sname))
        except Exception:
            return rows
        for row in root.iter():
            if not row.tag.endswith('}row'):
                continue
            cells: List[str] = []
            for c in row:
                if not getattr(c, 'tag', '').endswith('}c'):
                    continue
                t_attr = c.attrib.get('t')
                val_node = None
                for child in c:
                    if child.tag.endswith('}v'):
                        val_node = child
                        break
                if val_node is None or not val_node.text:
                    cells.append("")
                    continue
                raw = val_node.text
                if t_attr == 's':
                    try:
                        idx = int(raw)
                        cells.append(shared[idx] if idx < len(shared) else raw)
                    except Exception:
                        cells.append(raw)
                else:
                    cells.append(raw)
            if cells:
                rows.append(cells)
            if len(rows) >= row_limit:
                break
        return rows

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

    async def _user_owns_file(self, user_id: str, file_id: str) -> bool:
        try:
            doc = await FileDocument.get(file_id)
            if not doc:
                return False
            # If ownership attribute exists, enforce it; else allow for now
            owner = getattr(doc, 'user_id', None)
            return (owner is None) or (owner == user_id)
        except Exception:
            return False

    async def _vector_retrieve(self, query: str) -> str | None:
        # Placeholder for future vector store retrieval
        try:
            return None
        except Exception:
            return None
