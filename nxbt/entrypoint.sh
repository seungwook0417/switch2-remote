#!/bin/sh
set -e
mkdir -p /run/dbus
rm -f /run/dbus/pid
dbus-daemon --system --fork
rfkill unblock bluetooth || true
systemctl restart bluetooth   # 위 shim: nxbt와 같은 옵션으로 bluetoothd 기동

case "$1" in
  check) exec /app/check.sh ;;
  pair)  exec python -u /app/pair_test.py ;;
  serve) exec python -u /app/server.py ;;
  *)     exec "$@" ;;
esac
