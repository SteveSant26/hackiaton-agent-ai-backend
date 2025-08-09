import uvicorn
from pathlib import Path

from app_setup import AppConfigurator

configurator = AppConfigurator()
app = configurator.create_app()

if __name__ == "__main__":
    backend_dir = str(Path(__file__).resolve().parent)
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8080,
        # reload=True,
        # reload_dirs=[backend_dir],
        # reload_excludes=[".venv/*"],  # <-- Aquí excluyes el virtualenv
        workers=1,
        log_level="info",
    )
