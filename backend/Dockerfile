FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/banksaathi.sqlite3

WORKDIR /srv/banksaathi
COPY app/requirements.txt app/constraints.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt -c constraints.txt
RUN groupadd --gid 10001 banksaathi \
    && useradd --uid 10001 --gid 10001 --no-create-home banksaathi \
    && install -d -m 0750 -o banksaathi -g banksaathi /data \
    && touch /data/.keep \
    && chown banksaathi:banksaathi /data/.keep

COPY app/ ./app/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "64"]
