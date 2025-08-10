from pathlib import Path
import os
import platform
import asyncio
import uvicorn
import logging

from app_setup import AppConfigurator

# --- Windows asyncio subprocess compatibility (Playwright) ---
# IMPORTANTE: Playwright necesita soporte de subprocess en el event loop.
# Forzar WindowsSelectorEventLoopPolicy DESHABILITA create_subprocess_exec (lanza
# NotImplementedError). El valor por defecto moderno es Proactor, que sí soporta
# subprocess. Si antes se forzó Selector, revertimos a Proactor.
if platform.system() == "Windows":  # pragma: no cover (solo ejecuta en Windows)
    try:  # Preferimos Proactor; si falla dejamos el policy existente.
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())  # type: ignore[attr-defined]
    except Exception:
        logging.getLogger("startup").warning(
            "[startup] No se pudo establecer WindowsProactorEventLoopPolicy; Playwright podría fallar si el loop no soporta subprocess"
        )

# Permite deshabilitar Playwright mediante variable de entorno
DISABLE_PLAYWRIGHT = os.getenv("DISABLE_PLAYWRIGHT", "").lower() in {"1", "true", "yes"}

configurator = AppConfigurator()
app = configurator.create_app()

if __name__ == "__main__":
    backend_dir = str(Path(__file__).resolve().parent)
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8080,
        reload=True,
        reload_dirs=[backend_dir],
        reload_excludes=[".venv/*"],
        workers=1,
        log_level="info",
    )
