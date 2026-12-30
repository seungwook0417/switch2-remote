# Wolf 가상 패드(evdev) ↔ nxbt 브리지. evdev·aiohttp 는 배포판 패키지로(컴파일러 없이, 버전은 bookworm 이 고정)
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-evdev python3-aiohttp \
 && rm -rf /var/lib/apt/lists/*
COPY bridge.py THIRD_PARTY_NOTICES.md /app/
CMD ["python3", "-u", "/app/bridge.py"]
