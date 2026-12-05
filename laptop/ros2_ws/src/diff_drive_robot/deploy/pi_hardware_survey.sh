#!/usr/bin/env bash
# Read-only device survey; never opens a serial port or starts a motor.
set -eo pipefail
export LC_ALL=C.UTF-8
printf 'Host and time\n'
hostname
uptime
date -Is
printf '\nUSB devices\n'
lsusb
lsusb -t
printf '\nStable serial names\n'
ls -l /dev/serial/by-id/ /dev/serial/by-path/ 2>/dev/null || true
printf '\nSerial port identification\n'
for dev in /dev/ttyUSB* /dev/ttyACM*; do
  [ -e "$dev" ] || continue
  printf '\n%s\n' "$dev"
  udevadm info --query=property --name="$dev" | \
    grep -E '^(ID_VENDOR_ID|ID_MODEL_ID|ID_SERIAL|ID_MODEL|ID_PATH|DEVLINKS)=' || true
done
printf '\nTemperature (milli-Celsius)\n'
cat /sys/class/thermal/thermal_zone0/temp
printf '\nCurrent groups\n'
id
