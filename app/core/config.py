"""Параметры подключения задаются окружением контейнера."""

import os
from pathlib import Path

DATABASE_URL = os.environ["DATABASE_URL"]
REDIS_URL = os.environ["REDIS_URL"]
JWT_SECRET = os.getenv("JWT_SECRET") or Path("/keys/jwt").read_text().strip()
if len(JWT_SECRET) < 32:
    raise ValueError("JWT_SECRET должен содержать минимум 32 символа")
