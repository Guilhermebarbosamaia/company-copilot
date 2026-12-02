# Imagem Python compartilhada: serve o agente e roda os testes de agente, conectores e evals.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY agente/requirements.txt agente/requirements.txt
COPY conectores/requirements.txt conectores/requirements.txt
COPY requirements-dev.txt requirements-dev.txt
RUN pip install --no-cache-dir \
    -r agente/requirements.txt \
    -r conectores/requirements.txt \
    -r requirements-dev.txt

COPY pyproject.toml .
COPY agente agente
COPY conectores conectores
COPY evals evals

CMD ["uvicorn", "agente.main:app", "--host", "0.0.0.0", "--port", "8001"]
