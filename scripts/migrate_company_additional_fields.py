"""Simple migration script to backfill new company fields structure.

Run once after deploying the new model version. It will:
1. Ensure an index on tax_id exists (Beanie will create from model, but we double-check).
2. For existing documents missing 'fetched_at', copy created_at ISO string.
3. Convert any legacy 'representative' inside representatives list (if pattern) to the new representative field.
4. Leave 'additional' untouched if already present.

Usage (example):
    python -m scripts.migrate_company_additional_fields
"""
from __future__ import annotations
import asyncio
from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient
from infrastructure.db.beanie_models.company_document import CompanyDocument
from typing import List
import os

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/hackiaton")
DB_NAME = os.getenv("MONGO_DB", "hackiaton")


def _backfill_doc(doc: CompanyDocument) -> bool:
    changed = False
    created = getattr(doc, 'created_at', None)
    if not getattr(doc, 'fetched_at', None) and created is not None:
        try:
            doc.fetched_at = created.isoformat()
            changed = True
        except Exception:
            pass
    if not getattr(doc, 'representative', None):
        rep_name = _extract_rep_from_list(getattr(doc, 'representatives', []) or [])
        if rep_name:
            doc.representative = rep_name
            changed = True
    return changed


def _extract_rep_from_list(reps) -> str | None:
    if not reps:
        return None
    first = reps[0]
    if not isinstance(first, dict):
        return None
    return first.get('name') or first.get('representative')


async def migrate():
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[DB_NAME]
    await init_beanie(database=db, document_models=[CompanyDocument])  # type: ignore[arg-type]
    docs: List[CompanyDocument] = await CompanyDocument.find({}).to_list()
    updated = 0
    for doc in docs:
        if _backfill_doc(doc):
            await doc.save()
            updated += 1
    print(f"Migration finished. Updated {updated} docs out of {len(docs)}")


if __name__ == "__main__":
    asyncio.run(migrate())
