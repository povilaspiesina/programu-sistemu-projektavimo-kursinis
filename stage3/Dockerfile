FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY gym_sync ./gym_sync
COPY config ./config
COPY samples ./samples
COPY scripts ./scripts
COPY seed ./seed
COPY tests ./tests

RUN useradd --create-home app && mkdir -p data && chown app data
USER app

EXPOSE 8000
# Paleidžiant sukuriama schema, demonstraciniai naudotojai ir pradiniai atsiliepimai (tik į tuščią DB), tada API. Visa konfigūracija iš aplinkos kintamųjų.
CMD ["sh", "-c", "python -m gym_sync.seed && exec uvicorn --factory gym_sync.server:build_app --host 0.0.0.0 --port ${PORT}"]
