#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python3 -m uvicorn trustrelay.app:app --host 127.0.0.1 --port "${PORT:-8000}"
