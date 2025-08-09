from application.use_cases.base_use_case import BaseUseCase
import infrastructure.db.beanie_state as beanie_state
from infrastructure.db.beanie_models.file_document import FileDocument


class ListFilesUseCase(BaseUseCase):
    async def execute(
        self, type_file: str | None, subfolder: str | None, limit: int, offset: int
    ) -> dict:
        if not beanie_state.beanie_initialized:
            return {
                "total": 0,
                "items": [],
                "note": "metadata unavailable (DB not initialized)",
            }
        query: dict = {}
        if type_file in {"image", "pdf", "document"}:
            query["type_file"] = type_file
        if subfolder:
            query["subfolder"] = subfolder
        items = await FileDocument.find(query).skip(offset).limit(limit).to_list()
        total = await FileDocument.find(query).count()
        return {
            "total": total,
            "items": [
                {
                    "id": str(i.file_id),
                    "url": i.url,
                    "filename": i.original_filename or i.filename,
                    "content_type": i.content_type,
                    "type_file": i.type_file,
                    "converted": getattr(i, "converted", False),
                    "source_extension": getattr(i, "source_extension", None),
                    "extracted_available": bool(getattr(i, "extracted_text", None)),
                }
                for i in items
            ],
        }
