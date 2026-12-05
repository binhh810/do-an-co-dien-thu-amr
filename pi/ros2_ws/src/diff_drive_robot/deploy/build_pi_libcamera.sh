#!/usr/bin/env bash
# Native Pi 4 build, pinned to Raspberry Pi's VC4 release with the buffer fix.
set -eo pipefail
export LC_ALL=C.UTF-8
deps="$HOME/robot_deps"
source_dir="$deps/libcamera-rpi"
mkdir -p "$deps"
if [ ! -d "$source_dir/.git" ]; then
  git clone --depth 1 --branch v0.3.2+rpt20241119 \
    https://github.com/raspberrypi/libcamera.git "$source_dir"
fi
revision=$(git -C "$source_dir" rev-parse HEAD)
if [ "$revision" != 1230f78d2f6d38d812568fd27f7b985b9ff19e39 ]; then
  echo 'Unexpected libcamera revision; inspect source before building.' >&2
  exit 1
fi
# Meson's generator environment overrides PYTHONPATH. A private venv keeps PLY
# importable by the code generators without changing system Python packages.
venv="$deps/libcamera-build-venv"
if [ ! -x "$venv/bin/python3" ]; then
  python3 -m venv --system-site-packages --without-pip "$venv"
fi
if ! "$venv/bin/python3" -c 'import ply' 2>/dev/null; then
  ply_dir="$deps/libcamera-ply"
  mkdir -p "$ply_dir"
  (cd "$ply_dir"; apt-get download python3-ply; for f in *.deb; do dpkg-deb -x "$f" root; done)
  site_dir=$("$venv/bin/python3" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
  cp -a "$ply_dir/root/usr/lib/python3/dist-packages/ply" "$site_dir/"
fi
export PATH="$venv/bin:$PATH"
build_dir=/dev/shm/diff_drive_libcamera_rpi_build
meson setup "$build_dir" "$source_dir" \
  --prefix="$deps/libcamera-install" --libdir=lib --buildtype=release \
  -Dpipelines=rpi/vc4 -Dipas=rpi/vc4 -Dcam=enabled -Dgstreamer=disabled \
  -Dqcam=disabled -Dlc-compliance=disabled -Dpycamera=disabled \
  -Ddocumentation=disabled -Dtest=false -Dwerror=false
ninja -C "$build_dir" -j2
meson install -C "$build_dir"
printf '%s\n' "$revision" > "$deps/libcamera-install/source-revision.txt"
