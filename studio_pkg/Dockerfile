FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /studio
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY studio/ /studio/
ENV BW_FONT_DIR=/studio/fonts \
    BW_KOKORO_PY=/usr/local/bin/python \
    BW_KOKORO_MODEL=/models \
    PYTHONUNBUFFERED=1
CMD ["python", "studio_worker.py"]
