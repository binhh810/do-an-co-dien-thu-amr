#!/usr/bin/env python3
"""Collect project source/data from laptop, Pi and ESP32, without build caches."""
import argparse, hashlib, json, shlex, shutil, subprocess, tarfile, time
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--pi',default='pi-wifi')
p.add_argument('--output',default=str(Path.home()/'ros2_ws/exports/diff_drive_robot_release_20261205'))
a=p.parse_args();out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
ws=Path(__file__).resolve().parents[3];project=ws/'src/diff_drive_robot'
excludes=['.git','.vscode','.pio','__pycache__','.pytest_cache','build','install','log','*.pyc','*.egg-info']

def copy(source,destination,remote=False):
    destination=out/destination;destination.mkdir(parents=True,exist_ok=True)
    cmd=['rsync','-aL']
    for pattern in excludes:cmd+=['--exclude='+pattern]
    cmd += [str(source).rstrip('/')+'/',str(destination)+'/']
    subprocess.run(cmd,check=True)

def inventory(name,cmd,remote=False):
    command=['ssh',a.pi,cmd] if remote else ['bash','-lc',cmd]
    r=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
    (out/'inventory'/name).write_bytes(r.stdout)
    if r.returncode:raise RuntimeError('Inventory failed: '+name)

(out/'inventory').mkdir(exist_ok=True)
copy(project,'laptop/ros2_ws/src/diff_drive_robot')
for folder in ['maps','camera_calibration','inspection_results']:
    if (ws/folder).exists():copy(ws/folder,'laptop/ros2_ws/'+folder)
for folder in ['YDLidar-SDK','ydlidar_ws/src']:
    if (Path.home()/folder).exists():copy(Path.home()/folder,'laptop/'+folder)
copy(ws/'robot_backups/release_20261205_separate_logic','validation')
copy(a.pi+':/home/binhh/ros2_ws/src','pi/ros2_ws/src',True)
for folder in ['maps','camera_calibration','inspection_results']:
    exists=subprocess.run(['ssh',a.pi,'test -d '+shlex.quote('/home/binhh/ros2_ws/'+folder)]).returncode==0
    if exists:copy(a.pi+':/home/binhh/ros2_ws/'+folder,'pi/ros2_ws/'+folder,True)
for folder in ['robot_deps/YDLidar-SDK','robot_deps/ydlidar-driver-test','camera-test/source']:
    copy(a.pi+':/home/binhh/'+folder,'pi/'+folder,True)
copy(project/'firmware','esp32/source')
bin_dir=out/'esp32/flashed_esp32_navigation';bin_dir.mkdir(parents=True,exist_ok=True)
for name in ['firmware.bin','bootloader.bin','partitions.bin']:
    shutil.copy2(project/'firmware/esp32_micro_ros/.pio/build/esp32_navigation'/name,bin_dir/name)
shutil.copy2(project/'firmware/esp32_micro_ros/artifacts/boot_app0.bin',bin_dir/'boot_app0.bin')
shutil.copy2(ws/'camera_calibration/retest_navigation_uncapped.json',bin_dir/'flash_session_record.json')
(bin_dir/'README.txt').write_text('Profile: esp32_navigation in esp32/source/esp32_micro_ros/platformio.ini.\nFirmware at 0x10000; ESP32 bootloader 0x1000, partitions 0x8000, boot_app0 0xe000.\nThese are laptop build outputs associated with the flash session record; not a readback of flash.\nMotor supply must be off before flashing/reset. Watchdog 250ms retained, 18s trial cap removed.\n')
inventory('laptop.txt','uname -a; cat /etc/os-release; python3 --version; dpkg-query -W "ros-jazzy-*" 2>/dev/null')
inventory('pi.txt','uname -a; cat /etc/os-release; python3 --version; dpkg-query -W "ros-jazzy-*" 2>/dev/null',True)
inventory('yolo_pip_freeze.txt',shlex.quote(str(ws/'robot_deps/yolo-venv/bin/python'))+' -m pip freeze')
inventory('pi_camera_pip_freeze.txt','python3 -m pip freeze; cat ~/robot_deps/libcamera-install/source-revision.txt',True)
inventory('pi_source_revisions.txt','for d in ~/ros2_ws/src/* ~/robot_deps/YDLidar-SDK ~/camera-test/source; do echo "$d"; git -C "$d" rev-parse HEAD 2>/dev/null || true; done',True)
inventory('platformio_packages.txt',shlex.quote(str(ws/'robot_deps/platformio-venv/bin/pio'))+' pkg list -d '+shlex.quote(str(project/'firmware/esp32_micro_ros'))+' -e esp32_navigation')
shutil.copy2(project/'docs/LAUNCH_AND_RESTORE_VI.md',out/'README_VI.md')
(out/'COLCON_IGNORE').touch()
(out/'manifest.json').write_text(json.dumps({'created_local':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'pi_host':a.pi,'source_only':True,'firmware_profile':'esp32_navigation','excluded':excludes,'note':'Not an OS image; dependencies need installation. File hashes in SHA256SUMS.'},indent=2)+'\n')
with (out/'SHA256SUMS').open('w') as f:
    for file in sorted(out.rglob('*')):
        if file.is_file() and file.name!='SHA256SUMS':
            f.write(hashlib.sha256(file.read_bytes()).hexdigest()+'  '+str(file.relative_to(out))+'\n')
archive=out.with_suffix('.tar.gz')
with tarfile.open(archive,'w:gz') as tar:tar.add(out,arcname=out.name)
digest=hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(archive.suffix+'.sha256').write_text(digest+'  '+archive.name+'\n')
print(json.dumps({'directory':str(out),'archive':str(archive),'bytes':archive.stat().st_size,'sha256':digest},indent=2))
