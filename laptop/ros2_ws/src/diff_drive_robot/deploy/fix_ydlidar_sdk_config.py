#!/usr/bin/env python3
"""Repair SDK 1.2.20's empty library-directory export for a private prefix."""
from pathlib import Path
import re
p=Path.home()/'robot_deps/ydlidar-install/lib/cmake/ydlidar_sdk/ydlidar_sdkConfig.cmake'
s=p.read_text()
fixed=re.sub(r'SET\(\s*YDLIDAR_SDK_LIBRARY_DIRS\s+CACHE',
             'SET( YDLIDAR_SDK_LIBRARY_DIRS "${CMAKE_CURRENT_LIST_DIR}/../.." CACHE',s)
if fixed!=s:
    p.write_text(fixed)
    print('Fixed YDLidar SDK private library-directory export')
else:
    print('YDLidar SDK export already defines a library directory')
