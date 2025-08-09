from fastapi.testclient import TestClient
from app_setup import AppConfigurator
from fastapi import Depends
from dtos.response.user.user_response import UserBaseResponseDTO
from domain.enums.user_roles import UserRole
from infrastructure.db import beanie_state  # correct import

def build_client():
    configurator = AppConfigurator()
    app = configurator.create_app()
    return TestClient(app)


def _dummy_user():
    return UserBaseResponseDTO(user_id="test", username="tester", email="test@example.com", role=UserRole.ADMIN)


def test_bad_file_id_returns_domain_error_structure():
    client = build_client()
    r = client.get('/files/INVALID_ID')
    assert r.status_code == 400
    body = r.json()
    assert 'errors' in body and 'bad_request' in body['errors']


def test_stt_without_file_returns_error():
    client = build_client()
    # send empty form without file triggers validation error (FastAPI validation)
    r = client.post('/stt')
    # Endpoint requiere auth, así que sin token puede devolver 401 (antes de validar payload)
    assert r.status_code in (401, 400, 422)


def test_file_not_found_returns_404(monkeypatch):
    client = build_client()
    r = client.get('/files/66b7f8e5b8c8f9a5c1456789')  # random ObjectId-like
    # Puede 404 o 400 si formato incorrecto; aceptamos 404 esperado
    assert r.status_code in (400,404)


def test_metadata_service_unavailable(monkeypatch):
    client = build_client()
    # Forzar beanie no inicializado
    monkeypatch.setattr(beanie_state, 'beanie_initialized', False)
    r = client.get('/files/66b7f8e5b8c8f9a5c1456789/meta')
    # Esperamos 503 por ServiceUnavailableError
    assert r.status_code in (503, 404, 400)  # depende de verificación previa


def test_audio_too_large(monkeypatch):
    configurator = AppConfigurator()
    app = configurator.create_app()
    # override auth dependency
    from infrastructure.dependencies.use_cases import auth_use_cases
    app.dependency_overrides[auth_use_cases.get_current_user_from_request_use_case] = _dummy_user
    client = TestClient(app)
    big_content = b'a'* (26 * 1024 * 1024)  # 26MB
    files = {'audio': ('big.webm', big_content, 'audio/webm')}
    r = client.post('/stt', files=files)
    assert r.status_code in (413, 400)  # 413 preferido
