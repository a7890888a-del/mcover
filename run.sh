#!/bin/sh
# 本地直接跑（需要 python3 + pillow + numpy + ffmpeg）
cd "$(dirname "$0")"
exec python3 -m uvicorn mcover.web:app --host 0.0.0.0 --port "${PORT:-8031}"
