# Raspberry Pi Pico로 USB 자리 추가 (실험 기능)

[← README](../README.ko.md) · [English](pico-usb.md) · **한국어**

> [!WARNING]
> **아직 실제 Switch 2에서 확인하지 않았습니다.** 코드는 가짜 직렬 포트와 펌웨어의 패킷 해석 코드로만 시험했고, 아래 부품으로는 시험하지 못했습니다. 기본은 꺼짐이며, `PICO_SERIAL`을 정하기 전에는 아무것도 바뀌지 않습니다.

원래는 자리마다 블루투스 어댑터가 하나씩 필요합니다. 이 기능을 켜면 1P는 블루투스 그대로 두고, 독에 꽂은 Raspberry Pi Pico 2 W 하나가 그 뒤 자리들을 USB 유선 패드로 더합니다.

```mermaid
flowchart LR
    BROWSER["브라우저 / Moonlight"] --> NXBT["nxbt"]
    NXBT -->|"블루투스: 1P"| SW["Switch 2 (독)"]
    NXBT -->|USB| UART["USB-UART 어댑터"]
    UART -->|"직렬, 전선 3개"| PICO["Pico 2 W"]
    PICO -->|"USB: 2P, 3P, 4P ..."| SW
```

## 부품

| 부품 | 설명 |
|---|---|
| 핀 헤더가 달린 Raspberry Pi **Pico 2 W** | 반드시 2 W여야 합니다. 공개된 펌웨어 파일이 이 보드용으로만 빌드돼 있습니다. 첫 세대 Pico · Pico W에서는 돌지 않고, W가 없는 Pico 2용으로 빌드된 것도 아닙니다 |
| 신호가 **3.3V**인 USB-UART 어댑터 | 예: CP2102 보드, 점퍼는 3.3V 쪽. 921600bps를 지원해야 합니다 |
| 점퍼선 3개 | 대부분의 보드는 암-암 |
| 마이크로 USB **데이터** 케이블 | Pico에서 독의 USB-A 포트로. 펌웨어를 구울 때도 한 번 씁니다 |

## 펌웨어 굽기

Pico에는 [s2pipe](https://github.com/8borane8/s2pipe)(MIT, Borane 제작)의 펌웨어를 고치지 않고 씁니다. 이 저장소와 이미지에는 들어 있지 않습니다.

1. [s2pipe v0.1.6 릴리스](https://github.com/8borane8/s2pipe/releases/tag/v0.1.6)에서 `s2pipe-pico-v0.1.6.uf2`를 받습니다. 다른 버전은 패킷 형식이 다를 수 있으니 이 버전을 씁니다.

   SHA-256: `4b86f47128017327fb4b4274e267ca1a2bbe4e3f2ee99ae2d9c7ba1cb6d96123`
2. Pico의 **BOOTSEL** 버튼을 누른 채 PC에 꽂습니다. USB 드라이브가 나타납니다.
3. 그 드라이브에 `.uf2` 파일을 복사합니다. 끝나면 드라이브가 사라집니다.
4. Pico를 PC에서 뽑습니다.

## 배선

Pico와 어댑터를 전선 세 개로 잇습니다. TX와 RX는 서로 엇갈립니다.

| Pico 2 W | USB-UART 어댑터 |
|---|---|
| GP5 (7번 핀) | TX |
| GP4 (6번 핀) | RX |
| GND (8번 핀) | GND |

> [!CAUTION]
> 어댑터의 VCC(5V / 3V3) 핀은 연결하지 않습니다. Pico의 전원은 독이 줍니다. 3.3V보다 높은 신호는 Pico를 망가뜨릴 수 있으니 어댑터의 점퍼부터 확인하세요.

그다음 어댑터는 서버에, Pico는 독에 꽂습니다.

## 켜기

1. 서버에서 어댑터를 찾습니다. `by-id` 이름을 씁니다. `/dev/ttyUSB0`과 달리 다시 꽂아도 이름이 그대로입니다.

   ```sh
   ls /dev/serial/by-id/
   ```

2. compose 파일 옆의 `.env`에 넣습니다.

   ```sh
   PICO_SERIAL=/dev/serial/by-id/usb-Silicon_Labs_CP2102_...-if00-port0
   PICO_SLOTS=3
   ```

   `PICO_SLOTS`는 USB 자리 수입니다(기본 3). 블루투스 자리 뒤에 붙고, 합쳐서 8자리까지입니다. `SLOTS`는 지금처럼 블루투스 자리만 제한하므로, 남는 어댑터를 쓰지 않으려면 `SLOTS=1`로 둡니다.
3. `docker compose up -d`를 실행합니다. compose 파일은 `PICO_SERIAL`이 적혀 있는 릴리스의 것이어야 합니다.
4. **설정 → 진단**의 **USB 자리 (Pico)** 줄에 **USB 포트 열림**이 나오고, 자리에는 **USB · 진동과 모션 없음**이 보입니다.
5. Switch에서 **컨트롤러 잡는 방법/순서 변경**을 열고, 웹에서 USB 자리를 고른 뒤 **L+R**을 누릅니다. Switch가 반응하지 않으면 **시스템 설정**의 컨트롤러 항목에서 [Pro 컨트롤러 유선 통신](https://en-americas-support.nintendo.com/app/answers/detail/a_id/26315/)(영어 안내)을 켜고 다시 해 봅니다.

어댑터는 돌아가는 중에 뽑았다 다시 꽂아도 됩니다. 몇 초 안에 서버가 다시 열며, 재시작할 필요가 없습니다.

## 한계

- USB 자리에는 **진동과 모션이 없습니다**. **차례 따라가기**는 진동을 보고 움직이므로 USB 자리로는 넘어가지 않습니다.
- **"USB 포트 열림"은 Switch가 패드를 인식했다는 뜻이 아닙니다.** 펌웨어가 아무 답도 보내지 않아서, 서버는 직렬 포트가 되는지만 압니다.
- USB 자리에는 다시 페어링, 다시 연결, 컨트롤러 종류가 없습니다. 항상 유선 패드입니다.
- 1P용 블루투스 어댑터는 여전히 하나 이상 필요합니다.
- Pico는 `PICO_SLOTS`와 상관없이 Switch에 늘 패드 여덟 개로 보입니다. 자리가 없는 패드는 중립으로 있습니다.
- Pico는 본체를 깨우지 않습니다. [스위치 깨우기](../README.ko.md#switch-2-깨우기)는 지금처럼 블루투스로 됩니다.
- 본체를 독에서 뺐거나 전원을 완전히 껐을 때는 독의 USB 포트에 전원이 없어 Pico도 꺼집니다.

버튼이 눌린 채 남지 않습니다. 조작하던 기기가 자리를 떠나면 바로 놓고, 프레임이 끊기면(서버가 멈추거나 전선 · 어댑터가 빠짐) 펌웨어가 0.25초 뒤 모든 버튼을 놓습니다.

[자리 링크](configuration.ko.md#친구에게-줄-링크-관전--자리)는 USB 자리에도 똑같이 쓸 수 있고, HOME · 캡처 버튼은 막힙니다.
