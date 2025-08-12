from pathlib import Path
import os
import platform
import asyncio
import uvicorn
import logging

from app_setup import AppConfigurator

if platform.system() == "Windows":  # pragma: no cover
    try:  
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())  # type: ignore[attr-defined]
    except Exception:
        logging.getLogger("startup").warning(
            "[startup] No se pudo establecer WindowsProactorEventLoopPolicy; Playwright podría fallar si el loop no soporta subprocess"
        )

configurator = AppConfigurator()
app = configurator.create_app()

if __name__ == "__main__":
    backend_dir = str(Path(__file__).resolve().parent)
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8080,
    )
