#!/bin/sh
# /config/quality · /config/lowlat 설정을 감시하며 H.264(VAAPI · NVENC · x264) + Opus RTSP 인코더(ffmpeg)를 관리
# 시험용: TEST_SOURCE=1 이면 캡처보드 대신 합성 영상 · 소리를 인코딩 (CAPTURE_FORMAT 을 정해 캡처 시험을 건너뜀)
# 테스트용: sh run.sh args <vaapi|nvenc|x264> <프리셋> <on|off> → 영상 인코더 인자를 한 줄에 하나씩 출력하고 끝
#          sh run.sh probe → 백엔드를 고른 결과만 출력하고 끝
#          sh run.sh outputs <백엔드> <on|off> <프리셋…> → 출력별 인자(-map … 주소)를 한 줄에 하나씩 출력하고 끝
set -f   # 파일 이름 확장 끔: ffmpeg 인자의 [이름표] 가 같은 이름의 파일로 바뀌지 않게
VIDEO_DEVICE=${VIDEO_DEVICE:-/dev/video0}
AUDIO_DEVICE=${AUDIO_DEVICE:-hw:CARD=S3,DEV=0}
VAAPI_DEVICE=${VAAPI_DEVICE:-/dev/dri/renderD128}
CAPTURE_FORMAT=${CAPTURE_FORMAT:-auto}
ENCODER=${ENCODER:-auto}
VA_DRIVERS=${LIBVA_DRIVER_NAME:-iHD radeonsi}   # 직접 정하지 않으면 Intel → AMD 순서로 시도
BACKEND=x264
BACKEND_LABEL=x264
ALL_PRESETS="1080p60 1080p60-low 720p60 720p30 540p30"
LADDER=${LADDER:-auto}   # auto: GPU 인코더면 모든 화질을 함께 내보냄(화질을 바꿔도 ffmpeg 를 다시 띄우지 않음) | on | off
LADDER_ON=0
QUALITY_FILE=/config/quality
LOWLAT_FILE=/config/lowlat
CAPTURE_CACHE_FILE=/config/capture_format_detected
PID=
CAPT_FMT=mjpeg
CAPT_CACHED=0
PROBE_FRAMES=0
LOWLAT_FALLBACK=0
LOWLAT_TRIED_FALLBACK=0
LOWLAT_FAILS=0
CAPT_FAILS=0
STALL_LIMIT=20   # 프레임이 이만큼(초) 늘지 않으면 다시 띄움 (정상일 때 첫 로그까지 약 6초)
STALL_SEC=0
STALLS=0
LAST_FRAME=0
LAST_LOWLAT=off
START_TS=0
FFMPEG_LOG=${TMPDIR:-/tmp}/ffmpeg.err

read_quality() {
  q=
  if [ -r "$QUALITY_FILE" ]; then
    q=$(tr -d ' \t\r\n' < "$QUALITY_FILE" 2>/dev/null)
  fi
  case "$q" in
    1080p60|1080p60-low|720p60|720p30|540p30) printf '%s\n' "$q" ;;
    *) printf '%s\n' "1080p60" ;;
  esac
}

read_lowlat() {
  ll=
  if [ -r "$LOWLAT_FILE" ]; then
    ll=$(tr -d ' \t\r\n' < "$LOWLAT_FILE" 2>/dev/null)
  fi
  case "$ll" in
    on|off) printf '%s\n' "$ll" ;;
    *) printf '%s\n' "on" ;;
  esac
}

effective_lowlat() {
  if [ "$LOWLAT_FALLBACK" -eq 1 ]; then
    printf '%s\n' "off"
  else
    printf '%s\n' "$1"
  fi
}

save_capture_cache() {
  tmp="${CAPTURE_CACHE_FILE}.tmp"
  if printf '%s\n' "$1" > "$tmp" 2>/dev/null; then
    mv -f "$tmp" "$CAPTURE_CACHE_FILE" 2>/dev/null || rm -f "$tmp" 2>/dev/null || true
  fi
}

probe_capture_format() {
  fmt=$1
  PROBE_FRAMES=0
  if command -v timeout >/dev/null 2>&1; then
    out=$(timeout 6 ffmpeg -hide_banner -loglevel error -nostats -progress pipe:1 \
      -f v4l2 -input_format "$fmt" -video_size 1920x1080 -framerate 60 \
      -i "$VIDEO_DEVICE" -t 2 -an -f null - 2>/dev/null) || return 1
  else
    out=$(ffmpeg -hide_banner -loglevel error -nostats -progress pipe:1 \
      -f v4l2 -input_format "$fmt" -video_size 1920x1080 -framerate 60 \
      -i "$VIDEO_DEVICE" -t 2 -an -f null - 2>/dev/null) || return 1
  fi
  frames=0
  old_ifs=$IFS
  IFS='
'
  for line in $out; do
    case "$line" in
      frame=*)
        val=$(printf '%s' "${line#frame=}" | tr -d ' \t\r')
        case "$val" in
          ''|*[!0-9]*) ;;
          *) frames=$val ;;
        esac
        ;;
    esac
  done
  IFS=$old_ifs
  PROBE_FRAMES=$frames
  # 2초 캡처에서 60fps 근처(90프레임 이상, ~45fps+)가 나와야 채택 (30fps=60프레임과 구분)
  [ "$frames" -ge 90 ] 2>/dev/null
}

resolve_capture_format() {
  req=$(printf '%s' "$CAPTURE_FORMAT" | tr -d ' \t\r\n')
  case "$req" in
    yuyv) req=yuyv422 ;;
  esac
  case "$req" in
    nv12|yuyv422|mjpeg)
      CAPT_FMT=$req
      CAPT_CACHED=0
      echo "encoder: capture format $CAPT_FMT (configured)"
      return 0
      ;;
  esac
  if [ -r "$CAPTURE_CACHE_FILE" ]; then
    cached=$(tr -d ' \t\r\n' < "$CAPTURE_CACHE_FILE" 2>/dev/null)
    case "$cached" in
      nv12|yuyv422|mjpeg)
        CAPT_FMT=$cached
        CAPT_CACHED=1
        echo "encoder: capture format $CAPT_FMT (cached)"
        return 0
        ;;
    esac
  fi
  CAPT_CACHED=0
  for fmt in nv12 yuyv422 mjpeg; do
    if probe_capture_format "$fmt"; then
      CAPT_FMT=$fmt
      save_capture_cache "$fmt"
      echo "encoder: capture format $CAPT_FMT (auto-detected, ${PROBE_FRAMES} frames/2s)"
      return 0
    fi
    echo "encoder: capture probe $fmt skipped (${PROBE_FRAMES} frames/2s)"
  done
  CAPT_FMT=mjpeg
  echo "encoder: capture format mjpeg (fallback)"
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

flush_ffmpeg_log() {
  if [ -s "$FFMPEG_LOG" ]; then
    # -stats 줄(frame=…)은 프레임 감시용이라 로그에 남기지 않음
    tr '\r' '\n' < "$FFMPEG_LOG" 2>/dev/null | grep -v '^frame=' >&2 || true
    : > "$FFMPEG_LOG" 2>/dev/null || true
  fi
}

last_frame() {  # 로그에 남은 마지막 -stats 줄의 인코딩된 프레임 수 (첫 프레임 전에는 줄이 없음)
  tr '\r' '\n' < "$FFMPEG_LOG" 2>/dev/null | sed -n 's/^frame= *\([0-9][0-9]*\).*/\1/p' | tail -n 1
}

is_lowlat_option_error() {
  [ -r "$1" ] || return 1
  grep -Eiq 'Unrecognized option|Option .*(async_depth|rc_mode|bufsize).* not found|Error setting option (async_depth|rc_mode|bufsize)|Unable to parse option value.*CBR|(Invalid|unsupported|does not support|not supported|failed to).*(async_depth|rc_mode|rate control|RC mode|CBR|bufsize)|(async_depth|rc_mode|rate control|RC mode|CBR|bufsize).*(invalid|unsupported|not supported|failed)' "$1" 2>/dev/null
}

enc_args() {  # <백엔드> <프리셋> <저지연> → 영상 인코더 인자 (한 줄에 하나)
  # 프리셋의 해상도 · fps · 비트레이트 · VBV 버퍼는 모든 백엔드가 같은 값을 씀
  case "$2" in
    1080p60-low) h=1080; fps=60; rate="6M";   buf="1500k" ;;
    720p60)      h=720;  fps=60; rate="5M";   buf="1250k" ;;
    720p30)      h=720;  fps=30; rate="2.5M"; buf="625k" ;;
    540p30)      h=540;  fps=30; rate="1.2M"; buf="300k" ;;
    *)           h=1080; fps=60; rate="10M";  buf="2500k" ;;
  esac
  w=$((h * 16 / 9))
  sw=  # CPU 필터(NVENC · x264): 줄이기 전에 프레임부터 버려 CPU 를 아낌
  if [ "$fps" -eq 30 ]; then sw="fps=30,"; fi
  if [ "$h" -ne 1080 ]; then sw="${sw}scale=$w:$h,"; fi
  case "$1" in
    vaapi)
      # nv12 입력은 format=nv12 가 변환 없이 통과, yuyv422/mjpeg 는 NV12 로 변환 후 VAAPI 업로드
      vf="format=nv12,hwupload"
      if [ "$h" -ne 1080 ]; then vf="$vf,scale_vaapi=w=$w:h=$h"; fi
      printf '%s\n' -vf "$vf" -c:v h264_vaapi
      if [ "$3" = "on" ]; then printf '%s\n' -async_depth 1 -rc_mode CBR -bufsize "$buf"; fi
      ;;
    nvenc)
      printf '%s\n' -vf "${sw}format=nv12" -c:v h264_nvenc -preset p3
      if [ "$3" = "on" ]; then
        printf '%s\n' -tune ull -zerolatency 1 -rc cbr -bufsize "$buf"
      else
        printf '%s\n' -tune ll
      fi
      ;;
    *)
      # x264 는 -bufsize 가 없으면 -maxrate 를 무시함: 저지연이 꺼져 있어도 1초 버퍼를 줌
      printf '%s\n' -vf "${sw}format=yuv420p" -c:v libx264 -preset veryfast -tune zerolatency
      if [ "$3" = "on" ]; then printf '%s\n' -bufsize "$buf"; else printf '%s\n' -bufsize "$rate"; fi
      ;;
  esac
  printf '%s\n' -bf 0 -g $((fps * 2)) -b:v "$rate" -maxrate "$rate"
  if [ "$fps" -eq 30 ]; then printf '%s\n' -r 30; fi
}

if [ "$1" = "args" ]; then
  enc_args "$2" "$3" "$4"
  exit 0
fi

out_args() {  # <백엔드> <저지연> <null|rtsp> <프리셋…> → 프리셋마다 출력 하나 (한 줄에 하나)
  ob=$1; oll=$2; osink=$3
  shift 3
  # VAAPI 장치는 출력마다가 아니라 한 번만 (같은 이름으로 두 번 만들면 ffmpeg 가 거부)
  if [ "$ob" = "vaapi" ]; then printf '%s\n' -vaapi_device "$VAAPI_DEVICE"; fi
  up=   # VAAPI 로 여러 화질: 같은 화면을 화질마다 올리지 않고 GPU 로 한 번만 올려 나눠 씀 (CPU 를 가장 많이 쓰던 일)
  if [ "$ob" = "vaapi" ] && [ "$#" -gt 1 ]; then
    up="format=nv12,hwupload"
    printf '%s\n' -filter_complex "[0:v]$up,split=$#$(printf '[%s-in]' "$@")"
  fi
  for op in "$@"; do
    if [ -n "$up" ]; then
      # 나머지 필터(크기 조절)는 화질마다 따로 둠: 한 그래프에 모으면 프레임이 끊긴 뒤 화질이 하나씩 차례로 돌아옴
      vf=$(enc_args "$ob" "$op" "$oll" | sed -n "2s/^$up,*//p")
      printf '%s\n' -filter_complex "[$op-in]${vf:-null}[$op]" -map "[$op]"
      enc_args "$ob" "$op" "$oll" | sed 1,2d   # 첫 두 줄(-vf 와 값)은 위에서 씀
    else
      printf '%s\n' -map 0:v
      enc_args "$ob" "$op" "$oll"
    fi
    if [ "$osink" = "null" ]; then
      printf '%s\n' -f null -
    else
      # 1080p60 은 늘 switch (Moonlight 가 읽는 주소). 함께 내보내는 나머지 화질은 switch-<프리셋>
      opath=switch
      if [ "$#" -gt 1 ] && [ "$op" != "1080p60" ]; then opath="switch-$op"; fi
      printf '%s\n' -map 1:a -c:a libopus -b:a 128k -application lowdelay -frame_duration 10 \
        -flush_packets 1 -max_delay 0 -f rtsp -rtsp_transport tcp "rtsp://127.0.0.1:8554/$opath"
    fi
  done
}

if [ "$1" = "outputs" ]; then
  shift
  ob=$1; oll=$2
  shift 2
  out_args "$ob" "$oll" rtsp "$@"
  exit 0
fi

probe_backend() {  # <백엔드> <프리셋…>: 합성 영상 0.2초(12프레임)를 실제로 인코딩해 봄 (캡처 장치 · mediamtx 와 무관)
  tmo=
  if command -v timeout >/dev/null 2>&1; then tmo="timeout 20"; fi
  pb=$1
  shift
  old_ifs=$IFS
  IFS='
'
  set -- $(out_args "$pb" off null "$@")
  IFS=$old_ifs
  $tmo ffmpeg -hide_banner -loglevel error -nostats \
    -t 0.2 -f lavfi -i testsrc=size=1920x1080:rate=60 "$@" >/dev/null 2>&1
}

resolve_ladder() {  # GPU 인코더가 모든 화질을 한꺼번에 인코딩할 수 있으면 켬 (CPU 인코딩은 감당 못 하므로 늘 하나만)
  LADDER_ON=0
  case "$(printf '%s' "$LADDER" | tr -d ' \t\r\n' | tr 'A-Z' 'a-z'):$BACKEND" in
    on:*|auto:vaapi|auto:nvenc) ;;   # on: CPU(x264)에서도 시도
    *) return 0 ;;                   # off 와 모르는 값
  esac
  if probe_backend "$BACKEND" $ALL_PRESETS; then
    LADDER_ON=1
    echo "encoder: all presets at once ($ALL_PRESETS): quality changes without a restart"
  else
    echo "encoder: $BACKEND_LABEL cannot encode all presets at once, quality changes restart ffmpeg"
  fi
}

resolve_encoder() {
  req=$(printf '%s' "$ENCODER" | tr -d ' \t\r\n' | tr 'A-Z' 'a-z')
  case "$req" in
    vaapi|nvenc|x264) cands=$req ;;
    auto) cands="vaapi nvenc x264" ;;
    *) echo "encoder: unknown ENCODER=$ENCODER, using auto"; req=auto; cands="vaapi nvenc x264" ;;
  esac
  for b in $cands; do
    drivers=-
    if [ "$b" = "vaapi" ]; then drivers=$VA_DRIVERS; fi
    for d in $drivers; do
      label=$b
      if [ "$b" = "vaapi" ]; then
        export LIBVA_DRIVER_NAME="$d"
        label="vaapi($d)"
      fi
      if probe_backend "$b" 1080p60; then
        BACKEND=$b
        BACKEND_LABEL=$label
        echo "encoder: backend $label (ENCODER=$req)"
        resolve_ladder
        return 0
      fi
      echo "encoder: backend $label not usable"
    done
  done
  # 모두 실패: 마지막 후보로 계속 (직접 고른 백엔드 또는 장치가 필요 없는 x264). ffmpeg 오류가 로그에 남음
  BACKEND=$b
  if [ "$b" = "vaapi" ]; then  # 드라이버를 못 골랐으면 첫 후보로 (마지막에 시험한 것이 남지 않게)
    export LIBVA_DRIVER_NAME="${VA_DRIVERS%% *}"
    label="vaapi($LIBVA_DRIVER_NAME)"
  fi
  BACKEND_LABEL=$label
  LADDER_ON=0
  echo "encoder: no backend passed the test encode, using $label anyway"
}

if [ "$1" = "probe" ]; then  # 테스트용: 백엔드만 고르고 끝
  resolve_encoder
  exit 0
fi

write_state() {  # 진단 화면 · 영상 주소 선택용: "프리셋 캡처포맷 저지연 백엔드 ladder|single"
  mode=single
  if [ "$LADDER_ON" -eq 1 ]; then mode=ladder; fi
  # 임시 파일에 쓰고 바꿔치기: 서버가 쓰는 도중의 빈 파일을 읽지 않게
  if echo "$1 $CAPT_FMT $2 $BACKEND_LABEL $mode" > /config/encoder_state.tmp 2>/dev/null; then
    mv -f /config/encoder_state.tmp /config/encoder_state 2>/dev/null || true
  fi
}

start_ffmpeg() {
  preset=$1
  lowlat=$2

  # 진행 정보(frame=…)는 nxbt 브리지의 진단 화면이 받음. 받는 쪽이 없어도 UDP 라 영향 없음
  set -- -hide_banner -loglevel warning -progress udp://127.0.0.1:8990
  if [ -n "$TEST_SOURCE" ]; then
    # 시험용: 캡처보드 없이 합성 영상(프레임 번호가 보이는 testsrc) · 소리를 실시간 속도로
    set -- "$@" -re -f lavfi -i testsrc=size=1920x1080:rate=60 -re -f lavfi -i sine=frequency=440:sample_rate=48000
  else
    set -- "$@" -fflags nobuffer -thread_queue_size 64
    if [ "$CAPT_FMT" = "mjpeg" ]; then
      set -- "$@" -flags low_delay
    fi
    set -- "$@" \
      -f v4l2 -input_format "$CAPT_FMT" -video_size 1920x1080 -framerate 60 -i "$VIDEO_DEVICE" \
      -fflags nobuffer -thread_queue_size 64 -f alsa -ac 2 -ar 48000 -i "$AUDIO_DEVICE"
  fi
  presets=$preset
  if [ "$LADDER_ON" -eq 1 ]; then presets=$ALL_PRESETS; fi
  old_ifs=$IFS
  IFS='
'
  set -- "$@" $(IFS=$old_ifs; out_args "$BACKEND" "$lowlat" rtsp $presets)
  IFS=$old_ifs

  LAST_LOWLAT=$lowlat
  START_TS=$(date +%s)
  STALL_SEC=0
  LAST_FRAME=0
  echo "encoder: $presets ($BACKEND_LABEL, fmt=$CAPT_FMT, lowlat=$lowlat)"
  write_state "$preset" "$lowlat"
  : > "$FFMPEG_LOG" 2>/dev/null || true
  if [ -w "$FFMPEG_LOG" ]; then
    ffmpeg -stats "$@" 2>>"$FFMPEG_LOG" &   # -stats: loglevel warning 에서도 프레임 수를 stderr 에 씀
  else
    ffmpeg "$@" &
  fi
  PID=$!
}

stop_ffmpeg() {
  if [ -n "$PID" ]; then
    kill -TERM "$PID" 2>/dev/null || true
    i=0
    while [ "$i" -lt 30 ] && is_alive "$PID"; do
      sleep 0.1
      i=$((i + 1))
    done
    if is_alive "$PID"; then
      echo "encoder: ffmpeg did not exit in 3s, sending SIGKILL"
      kill -9 "$PID" 2>/dev/null || true
    fi
    wait "$PID" 2>/dev/null || true
    PID=
  fi
  flush_ffmpeg_log
}

cleanup() {
  stop_ffmpeg
  rm -f "$FFMPEG_LOG" 2>/dev/null || true
  exit 0
}

reprobe_capture_format() {  # <이유>: 캐시에서 읽은 포맷이 계속 실패하면 캐시를 지우고 다시 탐색
  if [ "$CAPTURE_FORMAT" = "auto" ] && [ "$CAPT_CACHED" -eq 1 ]; then
    echo "encoder: cached capture format $CAPT_FMT $1 3 times, re-probing"
    rm -f "$CAPTURE_CACHE_FILE" 2>/dev/null || true
    resolve_capture_format
  fi
}

trap cleanup TERM INT

resolve_encoder
resolve_capture_format
CUR_Q=$(read_quality)
CUR_LL=$(read_lowlat)
start_ffmpeg "$CUR_Q" "$(effective_lowlat "$CUR_LL")"

while true; do
  sleep 1
  NEXT_Q=$(read_quality)
  NEXT_LL=$(read_lowlat)
  if [ "$LADDER_ON" -eq 1 ] && [ "$NEXT_LL" = "$CUR_LL" ] && [ "$NEXT_Q" != "$CUR_Q" ]; then
    # 모든 화질을 이미 내보내는 중: 다시 띄우지 않고 고른 화질만 알림 (브라우저가 새 주소로 옮겨 감)
    CUR_Q=$NEXT_Q
    write_state "$CUR_Q" "$LAST_LOWLAT"
  elif [ "$NEXT_Q" != "$CUR_Q" ] || [ "$NEXT_LL" != "$CUR_LL" ]; then
    echo "encoder: config $CUR_Q/$CUR_LL -> $NEXT_Q/$NEXT_LL"
    LOWLAT_FALLBACK=0
    LOWLAT_TRIED_FALLBACK=0
    LOWLAT_FAILS=0
    CAPT_FAILS=0
    stop_ffmpeg
    CUR_Q=$NEXT_Q
    CUR_LL=$NEXT_LL
    start_ffmpeg "$CUR_Q" "$(effective_lowlat "$CUR_LL")"
  elif ! is_alive "$PID"; then
    wait "$PID" 2>/dev/null || true
    PID=
    elapsed=$(( $(date +%s) - START_TS ))
    lowlat_opt_err=0
    if is_lowlat_option_error "$FFMPEG_LOG"; then
      lowlat_opt_err=1
    fi
    flush_ffmpeg_log
    if [ "$elapsed" -le 5 ]; then
      CAPT_FAILS=$((CAPT_FAILS + 1))
    else
      CAPT_FAILS=0
      LOWLAT_FAILS=0
    fi
    if [ "$LAST_LOWLAT" = "on" ] && [ "$elapsed" -le 5 ] && [ "$LOWLAT_FALLBACK" -eq 0 ]; then
      if [ "$lowlat_opt_err" -eq 1 ]; then
        echo "encoder: lowlat options rejected by ffmpeg, retrying without lowlat options"
        LOWLAT_FALLBACK=1
        LOWLAT_TRIED_FALLBACK=1
        LOWLAT_FAILS=0
        start_ffmpeg "$CUR_Q" "off"
        continue
      fi
      LOWLAT_FAILS=$((LOWLAT_FAILS + 1))
      if [ "$LOWLAT_FAILS" -ge 2 ]; then
        echo "encoder: lowlat failed ${LOWLAT_FAILS} times immediately, retrying without lowlat options"
        LOWLAT_FALLBACK=1
        LOWLAT_TRIED_FALLBACK=1
        LOWLAT_FAILS=0
        start_ffmpeg "$CUR_Q" "off"
        continue
      fi
    fi
    if [ "$LOWLAT_TRIED_FALLBACK" -eq 1 ] && [ "$elapsed" -le 5 ]; then
      # 저지연 옵션을 빼도 즉시 죽으면 옵션 문제가 아님(mediamtx 대기·캡처 포맷 등) → 폴백 해제
      LOWLAT_FALLBACK=0
      LOWLAT_TRIED_FALLBACK=0
      LOWLAT_FAILS=0
    else
      LOWLAT_TRIED_FALLBACK=0
    fi
    if [ "$CAPT_FAILS" -ge 3 ]; then
      CAPT_FAILS=0
      reprobe_capture_format failed
      prev_backend=$BACKEND
      resolve_encoder  # GPU 가 사라졌거나 실제 입력에서만 실패하는 경우: 후보를 다시 시험
      if [ "$BACKEND" != "$prev_backend" ]; then  # 저지연 옵션을 뺀 것은 예전 백엔드 사정
        LOWLAT_FALLBACK=0
        LOWLAT_TRIED_FALLBACK=0
        LOWLAT_FAILS=0
      fi
    fi
    echo "encoder: ffmpeg exited, restarting in 2s"
    sleep 2
    NEXT_Q=$(read_quality)
    NEXT_LL=$(read_lowlat)
    if [ "$NEXT_Q" != "$CUR_Q" ] || [ "$NEXT_LL" != "$CUR_LL" ]; then
      LOWLAT_FALLBACK=0
      LOWLAT_TRIED_FALLBACK=0
      LOWLAT_FAILS=0
      CAPT_FAILS=0
    fi
    CUR_Q=$NEXT_Q
    CUR_LL=$NEXT_LL
    start_ffmpeg "$CUR_Q" "$(effective_lowlat "$CUR_LL")"
  else
    frame=$(last_frame)
    if [ "${frame:-0}" -gt "$LAST_FRAME" ]; then
      LAST_FRAME=$frame
      STALL_SEC=0
      STALLS=0
    else
      STALL_SEC=$((STALL_SEC + 1))   # 시각 차이가 아니라 횟수로 셈: 부팅 직후 시계가 맞춰져도 오탐 없음
    fi
    if [ $(( $(date +%s) - START_TS )) -gt 5 ]; then
      LOWLAT_FAILS=0
      CAPT_FAILS=0
      LOWLAT_TRIED_FALLBACK=0
      flush_ffmpeg_log
    fi
    # 로그 파일에 쓸 수 없으면(디스크 가득 참 등) 프레임 수도 알 수 없으므로 다시 띄우지 않음
    if [ "$STALL_SEC" -ge "$STALL_LIMIT" ] && echo "encoder: ffmpeg is running but sent no new video frame for ${STALL_LIMIT}s (fmt=$CAPT_FMT, frames=$LAST_FRAME), restarting" 2>/dev/null >> "$FFMPEG_LOG"; then
      STALLS=$((STALLS + 1))
      stop_ffmpeg
      if [ "$STALLS" -ge 3 ]; then
        STALLS=0
        prev_fmt=$CAPT_FMT
        prev_cached=$CAPT_CACHED
        reprobe_capture_format "gave no frames"
        if [ "$prev_cached" -eq 1 ] && [ "$PROBE_FRAMES" -eq 0 ]; then
          # 어느 포맷도 한 장도 못 받음(절전 중이라 신호가 없는 보드 등): mjpeg 로 굳지 않게 원래 포맷 유지
          echo "encoder: no format gave frames, keeping $prev_fmt"
          CAPT_FMT=$prev_fmt
          CAPT_CACHED=1
          save_capture_cache "$prev_fmt"
        fi
      fi
      start_ffmpeg "$CUR_Q" "$(effective_lowlat "$CUR_LL")"
    fi
  fi
done
