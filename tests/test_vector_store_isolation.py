import shutil
from pathlib import Path

from infrastructure.vectorstore.vector_store_service import VectorStoreService


def test_session_isolation_local(tmp_path: Path):
    # Crear store forzando modo local para prueba determinista
    vs = VectorStoreService(persist_path=tmp_path, force_local=True)
    vs.add_texts(
        ["ventas crecieron 10% trimestre", "flujo de caja positivo sostenido"],
        metadatas=[
            {"session_id": "s1", "file_id": "f1"},
            {"session_id": "s1", "file_id": "f2"},
        ],
    )
    vs.add_texts(
        ["liquidez deteriorada en el último año", "endeudamiento elevado"],
        metadatas=[
            {"session_id": "s2", "file_id": "f3"},
            {"session_id": "s2", "file_id": "f4"},
        ],
    )

    # Consulta relacionada a liquidez debería traer resultados de s2 y no de s1
    docs_s2 = vs.similarity_search_by_session("s2", "liquidez")
    assert docs_s2, "Debe recuperar documentos de la sesión s2"
    joined = " ".join(d.page_content for d in docs_s2)
    assert "liquidez" in joined.lower() or "endeudamiento" in joined.lower()

    # La misma query sobre s1 no debe traer texto de s2
    docs_s1 = vs.similarity_search_by_session("s1", "liquidez")
    joined_s1 = " ".join(d.page_content for d in docs_s1).lower()
    assert "liquidez" not in joined_s1 and "endeudamiento" not in joined_s1
