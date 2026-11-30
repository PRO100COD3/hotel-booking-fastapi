#!/bin/sh
set -eu
# Один ключ на все перезапуски локального API. Каталог хранится в томе.
umask 077
if [ -z "${JWT_SECRET:-}" ]; then
    if [ ! -s /keys/jwt ]; then
        python -c 'import secrets; print(secrets.token_urlsafe(48))' > /keys/jwt.tmp
        mv /keys/jwt.tmp /keys/jwt
    fi
    export JWT_SECRET="$(cat /keys/jwt)"
fi
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
