#!/bin/sh
# /config/quality 프리셋을 감시하며 VAAPI H.264 + Opus RTSP 인코더(ffmpeg)를 관리
VIDEO_DEVICE=${VIDEO_DEVICE:-/dev/video0}
AUDIO_DEVICE=${AUDIO_DEVICE:-hw:CARD=S3,DEV=0}
VAAPI_DEVICE=${VAAPI_DEVICE:-/dev/dri/renderD128}
QUALITY_FILE=/config/quality
PID=

read_quality() {
  q=
  if [ -r "$QUALITY_FILE" ]; then
    q=$(tr -d ' \t\r\n' < "$QUALITY_FILE" 2>/dev/null)
  fi
  case "$q" in
    1080p60|1080p60-low|720p60|720p30) printf '%s\n' "$q" ;;
    *) printf '%s\n' "1080p60" ;;
  esac
}

is_alive() {
  [ -n "$1" ] && kill -0 "$1" 2>/dev/null || return 1
  # PID 1 환경에서 wait 전 좀비(Z)는 kill -0 이 성공하므로 /proc 상태로 거름
  if [ -r "/proc/$1/stat" ]; then
    stat=$(cat "/proc/$1/stat" 2>/dev/null) || return 1
    case "$stat" in
      *") Z "*|*") X "*) return 1 ;;
    esac
  fi
  return 0
}

start_ffmpeg() {
  preset=$1
  case "$preset" in
    1080p60-low) vf="format=nv12,hwupload";                          fps=60; gop=120; rate="6M" ;;
    720p60)      vf="format=nv12,hwupload,scale_vaapi=w=1280:h=720"; fps=60; gop=120; rate="5M" ;;
    720p30)      vf="format=nv12,hwupload,scale_vaapi=w=1280:h=720"; fps=30; gop=60;  rate="2.5M" ;;
    *)           vf="format=nv12,hwupload";                          fps=60; gop=120; rate="10M" ;;
  esac

  set -- \
    -hide_banner -loglevel warning \
    -fflags nobuffer -thread_queue_size 64 \
    -f v4l2 -input_format mjpeg -video_size 1920x1080 -framerate 60 -i "$VIDEO_DEVICE" \
    -thread_queue_size 64 -f alsa -ac 2 -ar 48000 -i "$AUDIO_DEVICE" \
    -vaapi_device "$VAAPI_DEVICE" -vf "$vf" \
    -c:v h264_vaapi -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"
  if [ "$fps" -eq 30 ]; then
    set -- "$@" -r 30
  fi
  set -- "$@" \
    -c:a libopus -b:a 128k -application lowdelay \
    -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/switch

  echo "encoder: $preset (${fps}fps, $rate)"
  ffmpeg "$@" &
  PID=$!
}

stop_ffmpeg() {
  if [ -n "$PID" ]; then
    kill "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
    PID=
  fi
}

cleanup() {
  stop_ffmpeg
  exit 0
}

trap cleanup TERM INT

CUR=$(read_quality)
start_ffmpeg "$CUR"

while true; do
  sleep 1
  NEXT=$(read_quality)
  if [ "$NEXT" != "$CUR" ]; then
    echo "encoder: quality $CUR -> $NEXT"
    stop_ffmpeg
    CUR=$NEXT
    start_ffmpeg "$CUR"
  elif ! is_alive "$PID"; then
    wait "$PID" 2>/dev/null || true
    PID=
    echo "encoder: ffmpeg exited, restarting in 2s"
    sleep 2
    CUR=$(read_quality)
    start_ffmpeg "$CUR"
  fi
done
