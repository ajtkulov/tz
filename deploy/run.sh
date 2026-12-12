#!/bin/sh
cd /Users/pavel/code/tz
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
mkdir -p data
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 9999
