FROM lscr.io/linuxserver/ffmpeg:latest
# 화질 프리셋을 감시하며 ffmpeg 를 다시 띄우는 래퍼 (원격 Docker 컨텍스트에서도 동작하게 이미지에 포함)
COPY run.sh /encoder/run.sh
ENTRYPOINT ["/bin/sh", "/encoder/run.sh"]
