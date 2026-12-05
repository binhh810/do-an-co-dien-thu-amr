#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
export PYTHONPATH="$HOME/robot_deps/inspection-python:${PYTHONPATH:-}"
ulimit -c 0
# If a private Raspberry Pi libcamera build was required, select that stack.
camera_prefix="$HOME/robot_deps/libcamera-install"
if [ -x "$camera_prefix/bin/cam" ]; then
  export PATH="$camera_prefix/bin:$PATH"
  export LD_LIBRARY_PATH="$camera_prefix/lib:${LD_LIBRARY_PATH:-}"
  export GST_PLUGIN_PATH="$camera_prefix/lib/gstreamer-1.0:${GST_PLUGIN_PATH:-}"
  export LIBCAMERA_IPA_MODULE_PATH="$camera_prefix/lib/libcamera"
  export LIBCAMERA_IPA_CONFIG_PATH="$camera_prefix/share/libcamera/ipa"
  export LIBCAMERA_IPA_PROXY_PATH="$camera_prefix/libexec/libcamera"
fi
exec python3 "$here/../tests/camera_capture_node.py" "$@"
