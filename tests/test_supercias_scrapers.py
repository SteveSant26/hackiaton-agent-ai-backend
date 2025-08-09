import asyncio
import types
import pytest

from infrastructure.scrappers.supercias_scraper import SuperciasHttpScraper


class DummyResponse:
    def __init__(self, status_code: int, text: str, url: str = "https://example.test"):
        self.status_code = status_code
        self.text = text
        self.url = url


class DummyAsyncClient:
    """Minimal stand‑in for httpx.AsyncClient used in the scraper."""

    def __init__(self, *, html_sequence):
        self._html_iter = iter(html_sequence)

    async def __aenter__(self):  # pragma: no cover - trivial
        return self

    async def __aexit__(self, exc_type, exc, tb):  # pragma: no cover - trivial
        return False

    async def get(self, url, headers=None):  # pylint: disable=unused-argument
        # yield control to satisfy async usage (simulates network latency)
        import asyncio

        await asyncio.sleep(0)
        try:
            html = next(self._html_iter)
        except StopIteration:
            html = ""  # no more pages
        return DummyResponse(200, html, url)


@pytest.mark.asyncio
async def test_http_scraper_parses_basic_fields(monkeypatch):
    sample_html = """
    <html><body>
      <div id='razonSocial'>MI EMPRESA S.A.</div>
      <div id='estado'>ACTIVA</div>
      <div id='ciiu'>C1234</div>
      <div id='tipoCompania'>SOCIEDAD ANONIMA</div>
      <div id='fechaConstitucion'>2020-05-10</div>
      <div id='direccion'>Quito - Centro</div>
      <div id='representanteLegal'>Juan Perez</div>
    </body></html>
    """

    # Monkeypatch httpx.AsyncClient constructor to return our dummy client
    monkeypatch.setattr(
        "infrastructure.scrappers.supercias_scraper.httpx.AsyncClient",
        lambda *a, **k: DummyAsyncClient(html_sequence=[sample_html]),
    )

    scraper = SuperciasHttpScraper()
    data = await scraper.get_company_info_by_ruc("1790012345001")
    assert data["business_name"] == "MI EMPRESA S.A."
    assert data["legal_status"] == "ACTIVA"
    assert data["representative"] == "Juan Perez"
    assert data["tax_id"] == "1790012345001"
    assert "_fetched_at" in data


@pytest.mark.asyncio
async def test_http_scraper_fallback_when_captcha(monkeypatch):
    captcha_html = "<html><body><div>PrimeFaces loading captcha...</div></body></html>"
    monkeypatch.setattr(
        "infrastructure.scrappers.supercias_scraper.httpx.AsyncClient",
        lambda *a, **k: DummyAsyncClient(html_sequence=[captcha_html, captcha_html]),
    )
    scraper = SuperciasHttpScraper()
    data = await scraper.get_company_info_by_ruc("1790012345001")
    # Fallback returns minimal structure with business_name None and _http_only flag
    assert data.get("business_name") is None
    assert data.get("_http_only") is True
    assert data["tax_id"] == "1790012345001"


@pytest.mark.asyncio
async def test_http_scraper_invalid_ruc():
    scraper = SuperciasHttpScraper()
    data = await scraper.get_company_info_by_ruc("123")  # inválido
    assert data.get("error") == "invalid_ruc_format"
