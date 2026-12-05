#!/usr/bin/env python3
"""Private ARM64 OpenCV wheel install; leaves Ubuntu/ROS Python untouched."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import tempfile
import time
import urllib.request
import zipfile

EXPECTED = '46071015ff9ab40fccd8a163da0ee14ce9846349f06c6c8c0f2870856ffa45db'
parser = argparse.ArgumentParser()
parser.add_argument('--wheel', type=Path)
args = parser.parse_args()
if platform.machine() not in ('aarch64', 'arm64'):
    raise SystemExit('Run this installer on ARM64 Pi, not x86 laptop')
root = Path.home() / 'robot_deps'
root.mkdir(parents=True, exist_ok=True)
target = root / 'inspection-python'
marker = target / '.inspection-opencv-sha256'
if marker.exists() and marker.read_text().strip() == EXPECTED:
    print('Verified private OpenCV 4.10.0 install already present')
    raise SystemExit(0)
wheel = args.wheel
if wheel is None:
    with urllib.request.urlopen('https://pypi.org/pypi/opencv-python-headless/4.10.0.84/json', timeout=60) as response:
        metadata = json.load(response)
    record = next(f for f in metadata['urls'] if f['digests']['sha256'] == EXPECTED)
    wheel = root / record['filename']
    if not wheel.exists() or hashlib.sha256(wheel.read_bytes()).hexdigest() != EXPECTED:
        with urllib.request.urlopen(record['url'], timeout=60) as response, wheel.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
if hashlib.sha256(wheel.read_bytes()).hexdigest() != EXPECTED:
    raise SystemExit('ARM64 wheel hash mismatch')
with tempfile.TemporaryDirectory(prefix='inspection-opencv-', dir=root) as temporary:
    staged = Path(temporary) / 'package'
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(staged)
    (staged / '.inspection-opencv-sha256').write_text(EXPECTED + '\n')
    if target.exists():
        target.rename(root / f'inspection-python.backup-{time.time_ns()}')
    staged.rename(target)
print('Installed private OpenCV 4.10.0 at', target)
