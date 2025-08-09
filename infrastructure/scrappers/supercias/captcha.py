from __future__ import annotations

import re
from pathlib import Path
from typing import Protocol

from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError


class LoggerLike(Protocol):
    def info(self, msg: str): ...
    def warning(self, msg: str): ...
    def error(self, msg: str): ...


class ConfigLike(Protocol):
    captcha_image_filename: str
    ocr_whitelist: str


class CaptchaSolver:
    def __init__(
        self,
        logger: LoggerLike,
        config: ConfigLike,
        save_dir: Path | None,
        image_selector: str,
        input_selector: str,
    ):
        self.logger = logger
        self.config = config
        self.save_dir = save_dir
        self.image_selector = image_selector
        self.input_selector = input_selector

    async def solve(self, page: Page) -> str:
        self.logger.info("Esperando imagen de captcha...")
        try:
            await page.wait_for_selector(self.image_selector, timeout=10000)
            el = await page.query_selector(self.image_selector)
        except PlaywrightTimeoutError:
            self.logger.warning("Captcha no apareció dentro del timeout.")
            return ""
        if not el:
            self.logger.warning("No se encontró el elemento de captcha.")
            return ""
        try:
            file_name = self.config.captcha_image_filename
            path = (self.save_dir / file_name) if self.save_dir else Path(file_name)
            await el.screenshot(path=str(path))
            self.logger.info(f"Captcha guardado como {path}")
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            cfg = f"--psm 7 -c tessedit_char_whitelist={self.config.ocr_whitelist}"
            raw = pytesseract.image_to_string(Image.open(path), config=cfg).strip()
            cleaned = re.sub(rf"[^{self.config.ocr_whitelist}]", "", raw)
            if cleaned != raw:
                self.logger.info(f"Captcha OCR limpiado: '{raw}' -> '{cleaned}'")
            self.logger.info(f"Captcha OCR (final): '{cleaned}'")
            return cleaned
        except Exception as e:  # pragma: no cover
            self.logger.error(f"Error procesando captcha: {e}")
            return ""

    async def fill(self, page: Page, text: str) -> None:
        try:
            await page.fill(self.input_selector, text)
            self.logger.info(
                f"Captcha rellenado: '{text}' == {await page.locator(self.input_selector).input_value()}"
            )
        except Exception as e:  # pragma: no cover
            self.logger.warning(f"No se pudo rellenar el captcha: {e}")

    async def dispatch_events(self, page: Page) -> None:
        for ev in ("input", "change", "blur"):
            try:
                await page.dispatch_event(self.input_selector, ev)
            except Exception:
                pass
