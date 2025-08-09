"""Script utilitario para ingestar datos de Supercias al vector store.
Supone que ya tienes almacenamiento estructurado (ej. JSON/CSV) de empresas.
"""

from __future__ import annotations
from pathlib import Path
import json
from typing import Iterable
from langchain.schema import Document
from infrastructure.vectorstore.vector_store_service import VectorStoreService


def _iter_company_docs(path: Path) -> Iterable[Document]:
    if path.is_file():
        files = [path]
    else:
        files = list(path.glob("*.json"))
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, list):
                items = data
            else:
                items = [data]
            for item in items:
                ruc = item.get("tax_id") or item.get("ruc") or ""
                name = item.get("business_name") or item.get("razon_social") or ""
                body_parts = []
                for k, v in item.items():
                    if not v or len(str(v)) > 400:  # skip huge or empty
                        continue
                    body_parts.append(f"{k}: {v}")
                content = f"Empresa: {name}\nRUC: {ruc}\n" + "\n".join(body_parts)
                yield Document(
                    page_content=content, metadata={"ruc": ruc, "name": name}
                )
        except Exception as e:
            print(f"Error leyendo {f}: {e}")


def ingest(path: str):
    svc = VectorStoreService()
    docs = list(_iter_company_docs(Path(path)))
    if not docs:
        print("No se encontraron documentos para ingestar.")
        return
    svc.add_documents(docs)
    print(f"Ingestados {len(docs)} documentos en el vector store.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--path",
        required=True,
        help="Ruta a archivo o carpeta JSON con datos Supercias",
    )
    args = parser.parse_args()
    ingest(args.path)
