"""One-off migration script to remove legacy 'persona' field from agent_sessions documents.

Usage (PowerShell):
  python -m scripts.migrate_remove_persona

Behavior:
- Connects using existing settings (same client factory as app).
- Scans collection 'agent_sessions' for documents containing the field 'persona'.
- Copies its content into 'summary' ONLY IF summary is empty/absent (best effort preservation).
- Unsets the 'persona' field.
- Reports counts and dry-run option.

Idempotent: subsequent executions will find 0 documents with 'persona'.
"""
from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import UpdateOne

from infrastructure.core import settings
from infrastructure.db.connection import _build_mongo_client

COLLECTION_NAME = "agent_sessions"
BATCH_SIZE = 500


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


async def migrate(*, dry_run: bool = False) -> dict[str, Any]:
    client: AsyncIOMotorClient = _build_mongo_client()
    db = client[settings.database_settings.mongo_db_name]
    coll = db[COLLECTION_NAME]

    # Query: documents that still have 'persona'
    cursor = coll.find({"persona": {"$exists": True}})

    to_update: list[UpdateOne] = []
    scanned = 0
    preserved_persona_into_summary = 0

    async for doc in cursor:
        scanned += 1
        doc_id = doc.get("_id")
        persona_val = doc.get("persona")
        summary_val = doc.get("summary")

        update: dict[str, Any] = {"$unset": {"persona": ""}}
        # If summary missing/empty and persona has text, preserve it into summary (truncated)
        if (not summary_val) and isinstance(persona_val, str) and persona_val.strip():
            truncated = persona_val.strip()[:4000]
            update["$set"] = {"summary": truncated}
            preserved_persona_into_summary += 1

        to_update.append(UpdateOne({"_id": doc_id}, update))

        # Execute in batches
        if len(to_update) >= BATCH_SIZE:
            if not dry_run:
                await coll.bulk_write(to_update, ordered=False)
            to_update.clear()

    # Flush remaining
    if to_update and not dry_run:
        await coll.bulk_write(to_update, ordered=False)

    result = {
        "scanned_with_persona": scanned,
        "updated": scanned if not dry_run else 0,
        "preserved_persona_into_summary": preserved_persona_into_summary,
        "dry_run": dry_run,
        "timestamp": _now_iso(),
    }
    client.close()
    return result


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Remove legacy persona field from agent_sessions")
    parser.add_argument("--dry-run", action="store_true", help="Scan only; do not modify data")
    args = parser.parse_args()

    stats = await migrate(dry_run=args.dry_run)
    print("Migration summary:")
    for k, v in stats.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":  # pragma: no cover
    asyncio.run(main())
