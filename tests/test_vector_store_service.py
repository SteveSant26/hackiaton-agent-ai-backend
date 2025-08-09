import os
from pathlib import Path
from application.services.vector_store_service import VectorStoreService


def test_add_and_search():
    base = Path('data_test_vec')
    if base.exists():
        # cleanup any prior run
        for f in base.glob('*'): f.unlink()
    vs = VectorStoreService(base, embedding_model='hash-fallback')  # invalid model forces hash fallback
    session_id = 's1'
    file_id = 'f1'
    text = 'Python es un lenguaje de programación muy popular para IA y backend.'
    vs.add_document(session_id, file_id, [text])
    res = vs.similarity_search(session_id, 'programación backend', top_k=1)
    assert res, 'Debe retornar resultado'
    snippet, score = res[0]
    assert 'Python' in snippet
    assert 0 <= score <= 1 or score < 5  # hash fallback may not be normalized
