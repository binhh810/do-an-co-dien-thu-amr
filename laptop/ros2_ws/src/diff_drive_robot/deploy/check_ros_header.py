#!/usr/bin/env python3
"""Detect the two corrupted ROS headers observed on this Pi before compiling."""
from pathlib import Path
import hashlib
checks={
 'ros-jazzy-rcl-interfaces':'opt/ros/jazzy/include/rcl_interfaces/rcl_interfaces/srv/detail/get_parameters__traits.hpp',
 'ros-jazzy-fastrtps':'opt/ros/jazzy/include/fastrtps/fastrtps/types/TypeIdentifier.h',
}
for package,rel in checks.items():
    meta=Path('/var/lib/dpkg/info')/(package+'.md5sums')
    expected=next((x.split()[0] for x in meta.read_text().splitlines() if x.endswith(' '+rel)),None)
    actual=hashlib.md5((Path('/')/rel).read_bytes()).hexdigest()
    if expected!=actual:
        raise SystemExit('ROS header checksum mismatch. Reinstall '+package+', then rerun build_pi.sh.')
print('ROS header checksums OK')
