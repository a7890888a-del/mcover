FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai \
    FONT_DIR=/app/fonts

RUN apk add --no-cache ffmpeg tzdata \
 && cp /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
 && echo "Asia/Shanghai" > /etc/timezone

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mcover ./mcover
COPY fonts ./fonts
COPY static ./static

EXPOSE 8031
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8031/api/health',timeout=4)"

CMD ["uvicorn", "mcover.web:app", "--host", "0.0.0.0", "--port", "8031", "--workers", "1", "--no-access-log"]
