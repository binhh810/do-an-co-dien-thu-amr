#!/usr/bin/env bash
set -eo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
if [ "$(id -u)" -ne 0 ]; then
  echo 'Run: sudo bash install_pi_camera_dependencies.sh' >&2
  exit 1
fi
# Let a running dpkg finish. If unattended-upgrade is still only resolving
# packages, request a graceful exit so this explicit installation can proceed.
if ! pgrep -x dpkg >/dev/null; then
  while read -r updater; do
    [ -z "$updater" ] || kill -TERM "$updater"
  done < <(pgrep -f '^/usr/bin/python3 /usr/bin/unattended-upgrade$' || true)
fi
# Package indexes were refreshed by the initial run in this session.
apt-get -o DPkg::Lock::Timeout=600 -o Acquire::Retries=2 \
  -o Acquire::http::Timeout=30 -o Acquire::ForceIPv4=true \
  install -y --no-install-recommends \
  libcamera-tools libcamera-ipa gstreamer1.0-libcamera \
  gstreamer1.0-tools gstreamer1.0-plugins-good v4l-utils python3-numpy \
  meson ninja-build pkg-config libyaml-dev libgnutls28-dev libudev-dev \
  libevent-dev libjpeg-dev python3-jinja2 python3-yaml \
  libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev
echo 'Camera dependencies installed.'
