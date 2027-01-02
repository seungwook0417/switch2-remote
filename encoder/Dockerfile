# 이 이미지는 배포하지 않음: 바탕의 ffmpeg 가 --enable-nonfree(FDK-AAC)로 빌드돼 재배포할 수 없음. 쓰는 사람의 호스트에서 빌드됨 (compose.image.yml)
# version- 태그도 다시 빌드되면 바뀌므로 digest 까지 고정. Dependabot 이 새 버전을 올리면 docker.yml 이 캡처 인자를 확인함 (9.1 은 거부해 영상이 안 나옴)
FROM lscr.io/linuxserver/ffmpeg:version-9.1-cli@sha256:d5c3ca661ad11b511a344bfcb6e2b6c090387f88fc6f0b6008c6f8d15a0aa0f2
# 화질 프리셋을 감시하며 ffmpeg 를 다시 띄우는 래퍼 (원격 Docker 컨텍스트에서도 동작하게 이미지에 포함)
COPY run.sh /encoder/run.sh
ENTRYPOINT ["/bin/sh", "/encoder/run.sh"]
