#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# Current detector is the user-provided YOLO model on the laptop.
# The historical prototype remains available explicitly for reproducibility.
if [ "${1:-}" != "--legacy-mobilenet" ]; then
  exec bash "$here/start_inspection_yolo.sh" "$@"
fi
shift
source "$here/robot_env.sh"
export PYTHONPATH="$HOME/robot_deps/inspection-python:${PYTHONPATH:-}"
printf 'Historical MobileNet prototype: no obstacle/map association.\n' >&2
exec python3 "$here/../tests/camera_detect_node.py" "$@"
