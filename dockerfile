FROM python:3.11.8-slim

<<<<<<< HEAD
RUN apt-get update && apt-get install -y tesseract-ocr libtesseract-dev ffmpeg && rm -rf /var/lib/apt/lists/*
=======
# Instalar dependencias del sistema necesarias para Tesseract
RUN apt-get update && \
    apt-get install -y tesseract-ocr libtesseract-dev && \
    rm -rf /var/lib/apt/lists/*
>>>>>>> 1a5c5e9f141ad389d45fc7b1619d909a5be92af2

# Establecer directorio de trabajo
WORKDIR /app

# Copiar dependencias primero para aprovechar la cache
COPY requirements.txt .

# Instalar dependencias de Python
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto del código
COPY . .

# Comando de inicio con Gunicorn y Uvicorn
CMD ["sh", "-c", "gunicorn -k uvicorn.workers.UvicornWorker main:app --bind 0.0.0.0:${PORT}"]
