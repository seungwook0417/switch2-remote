# 문제 해결

[← README](../README.ko.md) · [English](troubleshooting.md) · **한국어**

먼저 웹 UI의 **설정 → 진단**을 엽니다. 실행 중인 서비스의 상태를 읽기만 하며(아무것도 멈추지 않음) 캡처 장치, 블루투스 어댑터, Switch 연결, 인코더, 영상 송출, 입력 경로, 접속 방식을 정상 · 주의 · 문제로 표시합니다. **진단 내용 복사**로 [버그 신고](https://github.com/seungwook0417/switch2-remote/issues/new/choose)에 붙일 글을 얻습니다. 주소 · IP · 토큰은 들어가지 않습니다.

| 증상 | 원인 | 해결 |
|---|---|---|
| 캡처보드 영상이 나오지 않음 | USB 2 포트 연결 또는 장치 경로 불일치 | **USB 3 포트**에 연결. `v4l2-ctl --list-devices`와 `arecord -l`로 확인 후 `VIDEO_DEVICE`·`AUDIO_DEVICE` 지정 |
| 게임패드 미인식 또는 화면이 꺼짐 | 일반 `http://` 접속 또는 패드 절전 상태 | HTTPS로 접속([HTTPS](configuration.ko.md#https-선택) 참고) 후 패드 버튼을 눌러 깨움. 왼쪽 위 상태 줄의 `보안`·`API`·`이벤트` 진단 값 확인 |
| 입력이 `UDP` 대신 `WS`로 표시됨 | 호스트 방화벽/NAT가 인바운드 임시 UDP 포트를 차단했거나 `aiortc` 초기화 실패 | LAN/Tailscale에서 클라이언트–호스트 간 UDP를 허용하고 `nxbt` 컨테이너 로그의 `aiortc` 메시지를 확인. 입력 자체는 WebSocket(`WS`) 폴백으로 계속 동작 |
| 화면과 소리가 약간 어긋남 | **소리 동기화 끄기 (지연 우선)**가 기본 켜짐 | 지연보다 립싱크를 우선하려면 **설정 → 지연 · 끊김 → 소리 동기화 끄기 (지연 우선)**를 끔 |
| 기기 기울여 조작 토글이 비활성화되거나 동작하지 않음 | 일반 `http://` 접속, 브라우저 `DeviceMotionEvent` 미지원, 또는 iOS 모션 권한 거부 | HTTPS로 접속하고 권한 요청 시 허용. iOS에서는 제어 센터의 화면 회전 잠금을 켜고 사용 |
| Switch가 컨트롤러를 못 찾거나 등록이 풀림 | 최초 연결, 종류 변경, `−`/`+` 길게 누름(컨트롤러 찾기), 거리 초과 | 블루투스 어댑터를 Switch 몇 m 이내에 유지. Switch에서 **컨트롤러 잡는 방법/순서 변경**을 열고 **설정 → 컨트롤러 → 다시 페어링**(또는 `PAIR=1 docker compose up -d`) 후 **L+R**(조이콘은 **SL+SR**) 입력 |
| "컨트롤러 업데이트"가 0%에서 멈춤 | 에뮬레이션 컨트롤러는 Nintendo 펌웨어를 받을 수 없음 | Switch에서 **"컨트롤러 업데이트"를 실행하지 말 것**. 실행했다면 `docker compose stop nxbt`로 브리지를 멈춰 중단 |
| 스위치 깨우기를 눌러도 반응이 없거나 등록에서 신호를 못 받음 | 어댑터가 확장 광고를 지원하지 않음, 등록할 때 스위치가 절전이 아니었음, 또는 스위치 전원이 꺼졌거나 거리가 멂 | [Switch 2 깨우기](../README.ko.md#switch-2-깨우기) 참고. 스위치를 절전으로 둔 상태에서, 그 본체에 등록된 Switch 2 컨트롤러의 HOME 버튼으로 다시 등록 |
| 화질이나 저지연 인코딩 변경 후 영상이 1~3초 끊김 | 인코더 설정 변경 시 `ffmpeg`가 재시작되고 WebRTC가 재연결됨 | 정상 동작. 평소에도 3초 넘게 프레임이 멈추면 플레이어가 WebRTC를 자동 재연결 |
| iPad에서 진동이 오지 않음 | WebKit이 iOS/iPadOS에서 `vibrationActuator` 미구현 | 하드웨어 진동 불가 기기에서는 **진동 시각 피드백**이 자동 켜짐. 꺼져 있다면 설정 → 화면 · 언어에서 확인 |
| 진단에 "영상 송출: 알 수 없음" 표시 | `mediamtx` API가 꺼져 있음(진단 화면이 생기기 전의 compose 파일) | `compose.yml`을 최신으로 맞추고(`MTX_API: "yes"`, `MTX_APIADDRESS: 127.0.0.1:9997`) `docker compose up -d` 실행 |
| 서비스 실행 중 `nxbt check` 실패 | 블루투스 어댑터와 캡처 장치를 독점 사용함 | `docker compose down`으로 중지한 뒤 `docker compose run --rm nxbt check` 실행 |
| 리눅스 PC의 다른 블루투스 기기가 끊김 | `nxbt`가 자체 `bluetoothd`를 띄워 `hci0`을 독점함 | 정상 동작. 전용 호스트나 별도 블루투스 어댑터 사용 권장 |
| Moonlight가 연결은 되는데 화면이 검고, 브라우저에서는 게임이 보임 | 호스트의 HEVC(H.265) 인코더가 실패함: 0.5.0의 기본 설정이 일부 Intel GPU(UHD 630)에서 동작하지 않음. `docker compose logs wolf`에 `Failed to encode the frame`이 보임 | compose 파일을 새 버전으로 바꾸고 `docker compose up -d` 실행. 다음 시작 때 설정이 고쳐짐. 또는 Moonlight 앱에서 **비디오 코덱**을 **H.264**로 바꿈 |
| Moonlight는 붙는데 패드가 안 먹음 | `moonlight-bridge`가 안 떠 있거나, `nxbt`에 못 붙었거나, `TOKEN`이 다름 | `docker compose logs moonlight-bridge`에 `nxbt 연결됨`과, 버튼을 누른 뒤 패드 줄이 나와야 함. `TOKEN`·`HOST`·`PORT`는 `nxbt`와 `moonlight-bridge`가 같아야 함(같은 `.env`) |
| 페어링할 때 Moonlight에 오류 400이 나옴 | 바로 앞의 시도가 끝나지 않았음: Moonlight가 이미 기다리지 않는 요청에 PIN을 넣었거나 PIN이 틀렸음. 호스트(Wolf)가 다음 시도를 한 번 거절함 | Moonlight에서 페어링을 한 번 더 시작하고, PIN이 떠 있는 동안 새 PIN을 **설정 → Moonlight 페어링**에 넣음. 폰에서 Moonlight를 벗어나면 PIN 창이 닫힌다면 웹 앱은 다른 기기에서 엶 |
| Moonlight 페어링이 끝나지 않음 | PIN이 틀렸거나 오래됐거나, 클라이언트가 4096비트 인증서를 씀(moonlight-embedded) | Moonlight에서 페어링을 다시 시작해 새 PIN을 **설정 → Moonlight 페어링**에 넣음. moonlight-embedded는 2048비트 클라이언트 인증서를 먼저 만듦 |

주의 사항:

- Switch에서 **"컨트롤러 업데이트"**를 실행하지 마세요.
- **`−` 또는 `+` 길게 누르기(컨트롤러 찾기)**를 누르면 Switch가 컨트롤러 등록을 지울 수 있습니다(**설정 → 컨트롤러 → 다시 페어링** 또는 `PAIR=1`로 복구).
- 게임 중 HDCP가 걸리는 화면은 검증하지 않았으며, 모션 축 방향과 세기는 실기에서 튜닝 중입니다.
