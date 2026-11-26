ARG BUILD_FROM
FROM ${BUILD_FROM}

RUN pip install --no-cache-dir pillow==11.* feedparser==6.* requests==2.* tzdata

WORKDIR /app
COPY app/ /app/

ENV PYTHONUNBUFFERED=1
CMD ["python3", "/app/main.py"]
