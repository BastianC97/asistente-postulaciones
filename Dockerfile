# Imagen para Render (plan free) o cualquier servicio de contenedores. Render define PORT.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY data ./data
ENV PORT=8080
# --no-access-log: no se registran las peticiones (pueden contener datos de CVs)
CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
