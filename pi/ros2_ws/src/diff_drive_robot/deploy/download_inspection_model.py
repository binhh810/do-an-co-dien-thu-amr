#!/usr/bin/env python3
"""Fetch and verify the original MobileNet-SSD VOC20 test model (no torch)."""
import hashlib
from pathlib import Path
import urllib.request

directory = Path.home() / 'ros2_ws/robot_deps/mobilenet_ssd'
directory.mkdir(parents=True, exist_ok=True)
files = {
    'deploy.prototxt': '2d180f723b3109e21f8287f6b3c691390d07b60eed998327cd3259ffa0e50608',
    'mobilenet_iter_73000.caffemodel': '52eed8be80522c152a17fb56740de705b79881bde1a167e0e747310523685fc7',
}
for name, expected in files.items():
    target = directory / name
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        print('Verified cached', name)
        continue
    partial = target.with_suffix(target.suffix + '.partial')
    try:
        url = 'https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master/' + name
        with urllib.request.urlopen(url, timeout=60) as response, partial.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if hashlib.sha256(partial.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Model hash changed; inspect upstream before accepting: ' + name)
        partial.replace(target)
        print('Downloaded and verified', name)
    finally:
        partial.unlink(missing_ok=True)
