from __future__ import annotations

import base64
import datetime
import io
import uuid
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket
from pypdf import PdfReader

import infrastructure.db.beanie_state as beanie_state
from application.use_cases.base_use_case import BaseUseCase
from infrastructure.core.settings_config import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client

try:
    import pytesseract  # type: ignore
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    pytesseract = None  # type: ignore
    Image = None  # type: ignore
from langchain_core.messages import HumanMessage

try:  # Optional dependency for PDF -> image fallback
    import fitz  # type: ignore  # PyMuPDF
except Exception:  # pragma: no cover - optional
    fitz = None  # type: ignore
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.exceptions import DomainException
from domain.repositories.agent_repository import IAgentRepository
from infrastructure.vectorstore.vector_store_service import VectorStoreService

try:  # optional langchain import
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore


TRUNCATION_SUFFIX = "\n...[texto recortado]"


class SendAgentMessageUseCase(BaseUseCase):
    def __init__(
        self, agent_repository: IAgentRepository, openai_model: str = "gpt-4o-mini"
    ):
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = openai_model
        # Lazy vector store (simple in-memory / disk pickle) initialized on demand
        self._vector_store = None

    # --------------------------- Public API --------------------------- #

    async def execute(
        self,
        *,
        user_id: str,
        content: str,
        session_id: Optional[str] = None,
        file_ids: Optional[List[str]] = None,
    ) -> dict:
        # Clean refactored pipeline
        self._validate_message(content)
        session = await self._get_session(user_id, session_id)
        # Set current session context for vector operations
        self._current_session_id = session.session_id  # type: ignore[attr-defined]
        txt_blocks, img_parts = await self._gather_attachments(user_id, file_ids or [])
        user_msg = await self._persist_user_message(
            session.session_id, user_id, content, file_ids or []
        )
        agent_cfg = settings.agent_settings
        history = await self.agent_repository.list_messages(
            user_id=user_id,
            session_id=session.session_id,
            limit=agent_cfg.history_limit,
        )
        persona, summary_text = self._resolve_persona_summary(session, agent_cfg)
        response_text = await self._generate_response(
            agent_cfg,
            persona,
            summary_text,
            history,
            txt_blocks,
            img_parts,
            content,
            user_id,
            session,
        )
        agent_msg = await self._persist_agent_message(
            session.session_id, user_id, response_text
        )
        return self._format_result(session.session_id, user_msg, agent_msg)

    # --------------------------- Execute Helpers (extracted) --------------------------- #
    def _validate_message(self, content: str) -> None:
        if not content or not content.strip():
            raise DomainException("Mensaje vacío", 400, "empty_message")

    async def _get_session(
        self, user_id: str, session_id: Optional[str]
    ) -> AgentSessionEntity:
        if session_id is None:
            session_id = uuid.uuid4().hex
        return await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )

    async def _gather_attachments(
        self, user_id: str, file_ids: List[str]
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        if not file_ids:
            return [], []
        safe_ids = [fid for fid in file_ids if await self._user_owns_file(user_id, fid)]
        return await self._collect_attachment_parts(safe_ids)

    async def _persist_user_message(
        self, session_id: str, user_id: str, content: str, file_ids: List[str]
    ) -> AgentMessageEntity:
        entity = AgentMessageEntity(
            message_id=None,
            session_id=session_id,
            user_id=user_id,
            role="user",
            content=content,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=file_ids,
        )
        return await self.agent_repository.add_message(entity)

    async def _persist_agent_message(
        self, session_id: str, user_id: str, content: str
    ) -> AgentMessageEntity:
        entity = AgentMessageEntity(
            message_id=None,
            session_id=session_id,
            user_id=user_id,
            role="agent",
            content=content,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=[],
        )
        return await self.agent_repository.add_message(entity)

    def _resolve_persona_summary(
        self, session: AgentSessionEntity, agent_cfg
    ) -> Tuple[str, str]:
        # Siempre usamos la persona por defecto para evitar divergencias entre sesiones.
        # Ignoramos cualquier persona almacenada previamente en la sesión.
        return agent_cfg.default_persona, session.summary or ""

    async def _generate_response(
        self,
        agent_cfg,
        persona: str,
        summary_text: str,
        history: List[AgentMessageEntity],
        attachments_text_blocks: List[str],
        attachments_image_parts: List[Dict[str, Any]],
        user_content: str,
        user_id: str,
        session: AgentSessionEntity,
    ) -> str:
        total_msgs = len(history)
        need_summary_update = (
            total_msgs >= agent_cfg.summary_every
            and total_msgs % agent_cfg.summary_every == 0
        )
        if ChatOpenAI is None:
            return "Modelo LLM no disponible"
        try:
            llm = ChatOpenAI(model=self.openai_model, temperature=agent_cfg.temperature)
            parts = self._build_llm_parts(
                persona=persona,
                summary_text=summary_text,
                history=history,
                agent_cfg=agent_cfg,
                attachments_text_blocks=attachments_text_blocks,
                attachments_image_parts=attachments_image_parts,
                user_content=user_content,
            )
            if agent_cfg.enable_vector_store:
                vr = await self._vector_retrieve(user_content)
                if vr:
                    parts.insert(
                        1, {"type": "text", "text": "[Contexto recuperado]\n" + vr}
                    )
            resp = llm.invoke([HumanMessage(content=parts)])
            text = getattr(resp, "content", str(resp))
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
            return text
        except Exception as e:  # pragma: no cover
            return f"Error LLM: {e}"

    def _format_result(
        self,
        session_id: str,
        user_msg: AgentMessageEntity,
        agent_msg: AgentMessageEntity,
    ) -> dict:
        return {
            "session_id": session_id,
            "user_message": {
                "id": user_msg.message_id,
                "role": user_msg.role,
                "content": user_msg.content,
                "created_at": user_msg.created_at.isoformat(),
                "file_ids": user_msg.file_ids,
            },
            "agent_message": {
                "id": agent_msg.message_id,
                "role": agent_msg.role,
                "content": agent_msg.content,
                "created_at": agent_msg.created_at.isoformat(),
            },
        }

    # History line helper (missing after refactor)
    def _format_history_line(self, m: AgentMessageEntity, max_chars: int = 300) -> str:
        content = (m.content or "").replace("\n", " ").strip()
        if len(content) > max_chars:
            content = content[: max_chars - 15] + "... (recortado)"
        return f"{m.role}: {content}"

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
        # Reforzar que el modelo ya dispone del texto extraído
        instructions = (
            "[Instrucciones]\nTienes fragmentos de documentos ya extraídos como texto plano. "
            "No respondas que no puedes ver/abrir archivos. Usa el texto dado para responder o resumir. "
            "Si falta información específica, pide clarificación concreta."
        )
        parts.append({"type": "text", "text": instructions})
        parts.append({"type": "text", "text": f"[Persona]\n{persona}"})
        if summary_text:
            parts.append({"type": "text", "text": f"[Resumen previo]\n{summary_text}"})
        last_k = agent_cfg.last_messages_for_context
        structured_history = [self._format_history_line(m) for m in history[-last_k:]]
        if structured_history:
            parts.append(
                {
                    "type": "text",
                    "text": "[Historial reciente]\n" + "\n".join(structured_history),
                }
            )
        if attachments_text_blocks:
            parts.append(
                {
                    "type": "text",
                    "text": "Contexto de archivos adjuntos:\n"
                    + "\n\n".join(attachments_text_blocks),
                }
            )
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
            summary_message = HumanMessage(
                content=[
                    {
                        "type": "text",
                        "text": f"{summary_prompt}\n\n" + "\n\n".join(summary_parts),
                    }
                ]
            )
            summary_resp = llm.invoke([summary_message])
            new_summary = getattr(summary_resp, "content", "")[
                : agent_cfg.summary_max_chars
            ]
            try:
                from infrastructure.db.beanie_models.agent_session_document import \
                    AgentSessionDocument

                session_doc = await AgentSessionDocument.find_one(
                    {"user_id": user_id, "session_id": session.session_id}
                )
                if session_doc:
                    session_doc.summary = new_summary
                    session_doc.persona = persona
                    session_doc.updated_at = datetime.datetime.now(
                        datetime.timezone.utc
                    )
                    await session_doc.save()  # type: ignore
                else:
                    session_doc = AgentSessionDocument(
                        user_id=user_id,
                        session_id=session.session_id,
                        summary=new_summary,
                        persona=persona,
                        created_at=datetime.datetime.now(datetime.timezone.utc),
                        updated_at=datetime.datetime.now(datetime.timezone.utc),
                    )
                    await session_doc.insert()  # type: ignore
                session.summary = new_summary
            except Exception:
                pass
        except Exception:
            return None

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
                    # Index chunks if vector store enabled
                    await self._maybe_index_text(
                        session_id=None, file_id=fid, text=t_block
                    )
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
        file_doc = await self._maybe_file_doc(fid)
        data, meta = await self._fetch_file_bytes(fid)
        filename = meta.get("original_filename") or meta.get("filename") or fid
        content_type = (
            file_doc.content_type
            if file_doc
            else meta.get("content_type", "application/octet-stream")
        )
        lower_name = filename.lower()
        if content_type.startswith("image/"):
            return await self._handle_image(file_doc, filename, content_type, data)
        if content_type == "application/pdf" or lower_name.endswith(".pdf"):
            return await self._handle_pdf(file_doc, filename, data)
        if lower_name.endswith(".docx"):
            return await self._handle_docx(file_doc, filename, data)
        if lower_name.endswith(".pptx"):
            return await self._process_pptx_wrapper(
                file_doc, lower_name, filename, data
            )
        if lower_name.endswith(".xlsx"):
            return await self._process_xlsx_wrapper(
                file_doc, lower_name, filename, data
            )
        return self._handle_binary(filename, data)

    async def _maybe_file_doc(self, fid: str) -> FileDocument | None:
        if not beanie_state.beanie_initialized:
            return None
        try:
            return await FileDocument.find_one({"file_id": ObjectId(fid)})
        except Exception:
            return None

    async def _handle_image(
        self,
        file_doc: FileDocument | None,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        img_part = self._image_to_part(filename, content_type, data)
        ocr_text = await self._maybe_ocr_image(file_doc, filename, data)
        text_label = f"[IMAGEN {filename}]" + (f"\n{ocr_text}" if ocr_text else "")
        return text_label, [img_part]

    async def _handle_pdf(
        self, file_doc: FileDocument | None, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        if file_doc and file_doc.extracted_text:
            return (
                f"[PDF {filename} cache]\n"
                + self._truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        text_block, imgs = self._pdf_to_parts(filename, data)
        if file_doc and text_block.startswith("PDF"):
            body = text_block.split("\n", 1)[1] if "\n" in text_block else text_block
            try:
                file_doc.extracted_text = body[:20000]
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:
                pass
        return text_block, imgs

    async def _handle_docx(
        self, file_doc: FileDocument | None, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        if file_doc and file_doc.extracted_text:
            return (
                f"DOCX {filename} texto extraído (cache):\n"
                + self._truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        result = self._process_docx(filename.lower(), filename, data)
        if file_doc and result[0].startswith("DOCX"):
            try:
                body = result[0].split("\n", 1)[1]
                file_doc.extracted_text = body[:20000]
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:
                pass
        return result

    def _handle_binary(
        self, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        b64 = base64.b64encode(data[:120000]).decode("utf-8")
        return (
            f"[BIN {filename}] primeros {len(data[:120000])} bytes base64: {b64[:200]}...",
            [],
        )

    def _extract_docx_text(self, data: bytes) -> str:
        try:
            import xml.etree.ElementTree as ET  # stdlib
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                if "word/document.xml" not in z.namelist():
                    return ""
                xml_data = z.read("word/document.xml")
            # rudimentary XML text extraction
            try:
                root = ET.fromstring(xml_data)
                texts = []
                for node in root.iter():
                    if node.tag.endswith("}t") and node.text:
                        texts.append(node.text)
                return " ".join(texts)
            except Exception:
                return ""
        except Exception:
            return ""

    def _extract_pptx_text(self, data: bytes) -> str:
        try:
            import zipfile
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
        return sorted(
            [
                n
                for n in z.namelist()
                if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            ]
        )

    def _pptx_slide_text_parts(self, z, name: str) -> List[str]:  # helper
        import xml.etree.ElementTree as ET

        try:
            xml_data = z.read(name)
            root = ET.fromstring(xml_data)
            out: List[str] = []
            for node in root.iter():
                if node.tag.endswith("}t") and node.text:
                    val = node.text.strip()
                    if val:
                        out.append(val)
            return out
        except Exception:
            return []

    def _extract_xlsx_text(self, data: bytes) -> str:
        try:
            import zipfile
            from io import BytesIO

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
        return sorted(
            [
                n
                for n in z.namelist()
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            ]
        )

    def _xlsx_shared_strings(self, z) -> List[str]:
        import xml.etree.ElementTree as ET

        out: List[str] = []
        if "xl/sharedStrings.xml" not in z.namelist():
            return out
        try:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.iter():
                if si.tag.endswith("}t") and si.text:
                    out.append(si.text)
        except Exception:
            return out
        return out

    async def _maybe_ocr_image(
        self, file_doc: FileDocument | None, filename: str, data: bytes
    ) -> str | None:
        if pytesseract is None or Image is None:
            return None
        if file_doc and file_doc.extracted_text:
            return None  # already cached from earlier (avoid mixing OCR)
        try:
            from io import BytesIO

            img = Image.open(BytesIO(data))
            text = pytesseract.image_to_string(img)
            clean = text.strip()
            if clean and file_doc:
                try:
                    file_doc.extracted_text = clean[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return clean if clean else None
        except Exception:
            return None

    def _process_pptx_structured(
        self, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        try:
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                slide_names = self._pptx_slide_names(z)[:25]
                out_lines: List[str] = []
                for idx, sname in enumerate(slide_names, start=1):
                    parts = self._pptx_slide_text_parts(z, sname)[:20]
                    if not parts:
                        continue
                    joined = " | ".join(parts)
                    out_lines.append(f"[Slide {idx}] {joined}")
                notes = self._pptx_collect_notes(z)
                if notes:
                    out_lines.append("[Notas] " + notes[:1000])
                text = "\n".join(out_lines)
                return (f"PPTX {filename}\n" + text[:20000], [])
        except Exception:
            return (f"PPTX {filename} (sin texto extraído)", [])

    def _pptx_collect_notes(self, z) -> str:
        # Collect speaker notes if present
        names = [
            n
            for n in z.namelist()
            if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")
        ]
        import xml.etree.ElementTree as ET

        collected: List[str] = []
        for name in names[:10]:
            try:
                root = ET.fromstring(z.read(name))
                for node in root.iter():
                    if node.tag.endswith("}t") and node.text:
                        val = node.text.strip()
                        if val:
                            collected.append(val)
            except Exception:
                continue
        return " | ".join(collected[:40])

    def _process_xlsx_structured(
        self, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        try:
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                shared = self._xlsx_shared_strings(z)
                sheets = self._xlsx_sheet_names(z)[:3]
                out: List[str] = []
                for idx, s in enumerate(sheets, start=1):
                    rows = self._xlsx_sheet_rows(z, s, shared, row_limit=20)
                    if not rows:
                        continue
                    header = rows[0]
                    sample = rows[1:6]
                    header_line = ", ".join(header[:12])
                    sample_lines = [", ".join(r[:12]) for r in sample]
                    out.append(
                        f"[Hoja {idx}] Encabezados: {header_line}\n"
                        + "\n".join(sample_lines)
                    )
                if not out:
                    # Fallback a openpyxl si la extracción basada en XML no dio filas
                    try:
                        from openpyxl import load_workbook  # type: ignore

                        bio2 = BytesIO(data)
                        wb = load_workbook(
                            filename=bio2, read_only=True, data_only=True
                        )
                        sheet_names = wb.sheetnames[:3]
                        fb_out: List[str] = []
                        for idx, sname in enumerate(sheet_names, start=1):
                            ws = wb[sname]
                            rows_iter = ws.iter_rows(values_only=True)
                            collected: List[List[str]] = []
                            for r_i, row in enumerate(rows_iter):
                                if r_i >= 20:
                                    break
                                if row is None:
                                    continue
                                vals = ["" if v is None else str(v) for v in row]
                                if any(v.strip() for v in vals):
                                    collected.append(vals)
                            if not collected:
                                continue
                            header = collected[0]
                            sample = collected[1:6]
                            header_line = ", ".join(header[:12])
                            sample_lines = [", ".join(r[:12]) for r in sample]
                            fb_out.append(
                                f"[Hoja {idx}] Encabezados: {header_line}\n"
                                + "\n".join(sample_lines)
                            )
                        if fb_out:
                            joined = "\n\n".join(fb_out)[:20000]
                            return (f"XLSX {filename}\n" + joined, [])
                    except Exception:
                        pass
                    return (
                        f"XLSX {filename} sin filas legibles (vacío o celdas no soportadas)",
                        [],
                    )
                return (f"XLSX {filename}\n" + "\n\n".join(out)[:20000], [])
        except Exception:
            return (f"XLSX {filename} (sin texto extraído)", [])

    async def _process_pptx_wrapper(
        self, file_doc, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        if file_doc and file_doc.extracted_text:
            return (
                f"[PPTX {filename} cache]\n"
                + self._truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        result = self._process_pptx_structured(lower_name, filename, data)
        if file_doc and result[0].startswith("PPTX"):
            try:
                body = result[0].split("\n", 1)[1]
                file_doc.extracted_text = body[:20000]
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:
                pass
        return result

    async def _process_xlsx_wrapper(
        self, file_doc, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        if file_doc and file_doc.extracted_text:
            return (
                f"[XLSX {filename} cache]\n"
                + self._truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        result = self._process_xlsx_structured(lower_name, filename, data)
        if file_doc and result[0].startswith("XLSX"):
            try:
                body = result[0].split("\n", 1)[1]
                file_doc.extracted_text = body[:20000]
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:
                pass
        return result

    def _xlsx_sheet_rows(
        self, z, sname: str, shared: List[str], row_limit: int = 15
    ) -> List[List[str]]:
        root = self._xlsx_parse_root(z, sname)
        if root is None:
            return []
        rows: List[List[str]] = []
        for r in self._xlsx_iter_rows(root):
            row_vals = [v for v in (self._xlsx_cell_value(c, shared) for c in r) if v]
            if row_vals:
                rows.append(row_vals)
                if len(rows) >= row_limit:
                    break
        return rows

    # ---- XLSX helper extraction to reduce complexity ---- #
    def _xlsx_parse_root(self, z, sname: str):
        import xml.etree.ElementTree as ET

        try:
            return ET.fromstring(z.read(sname))
        except Exception:
            return None

    def _xlsx_iter_rows(self, root):
        return [r for r in root.iter() if getattr(r, "tag", "").endswith("}row")]

    def _xlsx_cell_value(self, c, shared: List[str]) -> str:
        tag = getattr(c, "tag", "")
        if not tag.endswith("}c"):
            return ""
        t_attr = c.attrib.get("t")
        # First handle shared string / numeric path
        for child in c:
            ctag = getattr(child, "tag", "")
            if ctag.endswith("}v") and child.text:
                raw = child.text
                if t_attr == "s":
                    try:
                        idx = int(raw)
                        if idx < len(shared):
                            return shared[idx]
                    except Exception:
                        return raw
                return raw
            # inline string
            if ctag.endswith("}is"):
                texts: List[str] = []
                for sub in child.iter():
                    if getattr(sub, "tag", "").endswith("}t") and sub.text:
                        val = sub.text.strip()
                        if val:
                            texts.append(val)
                if texts:
                    return " ".join(texts)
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
            return (self._format_pdf_text(filename, text, display_cap=5000), [])
        # fallback to images if no text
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
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        }
                    )
                if parts:
                    return (
                        f"PDF {filename} convertido a imágenes (sin texto detectable)",
                        parts,
                    )
            except Exception:  # pragma: no cover
                pass
        return (f"PDF {filename} sin texto detectable", [])

    def _extract_pdf_text(self, data: bytes, max_pages: int, max_chars: int) -> str:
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
    def _process_docx(
        self, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        docx_text = self._extract_docx_text(data)
        if docx_text:
            snippet = self._truncate_snippet(docx_text, 5000)
            return (f"DOCX {filename} texto extraído:\n{snippet}", [])
        return ("", [])

    def _process_pptx(
        self, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
        pptx_text = self._extract_pptx_text(data)
        if pptx_text:
            snippet = self._truncate_snippet(pptx_text, 5000)
            return (
                f"PPTX {filename} texto extraído (titulos y bullets):\n{snippet}",
                [],
            )
        return ("", [])

    def _process_xlsx(
        self, lower_name: str, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]]]:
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
            owner = getattr(doc, "user_id", None)
            return (owner is None) or (owner == user_id)
        except Exception:
            return False

    async def _vector_retrieve(self, query: str) -> str | None:
        try:
            agent_cfg = settings.agent_settings
            if not agent_cfg.enable_vector_store:
                return None
            store = self._ensure_vector_store()
            # Use current session id context if available (not passed directly here; could be stored in instance)
            # For simplicity we skip session scoping retrieval unless set on instance
            session_id = getattr(self, "_current_session_id", None)
            if not session_id:
                return None
            results = store.similarity_search_session(session_id, query, top_k=4)
            if not results:
                return None
            formatted = []
            for snippet, score in results:
                formatted.append(f"(score {score:.3f}) {snippet}")
            return "\n".join(formatted)
        except Exception:
            return None

    def _ensure_vector_store(self) -> VectorStoreService:
        if self._vector_store is None:
            cfg = settings.agent_settings
            self._vector_store = VectorStoreService(
                cfg.vectorstore_path, cfg.embedding_model
            )
        return self._vector_store

    async def _maybe_index_text(
        self, session_id: str | None, file_id: str, text: str
    ) -> None:
        try:
            cfg = settings.agent_settings
            if not cfg.enable_vector_store:
                return
            if not session_id:
                session_id = getattr(self, "_current_session_id", None)
            if not session_id:
                return
            store = self._ensure_vector_store()
            # Simple chunking
            chunk_size = cfg.chunk_size
            overlap = cfg.chunk_overlap
            chunks: List[str] = []
            i = 0
            while i < len(text) and len(chunks) < 80:
                chunk = text[i : i + chunk_size]
                chunks.append(chunk)
                i += chunk_size - overlap
            store.add_document(session_id, file_id, chunks)
        except Exception:
            pass
