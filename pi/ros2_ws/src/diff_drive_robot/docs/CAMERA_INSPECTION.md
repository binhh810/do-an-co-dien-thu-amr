# Camera inspection prototype — 2026-10-21

**Current implementation (2026-12-05):** see [NEW_OBSTACLE_INSPECTION.txt](NEW_OBSTACLE_INSPECTION.txt) for the custom `best.pt` YOLO node, new-obstacle coordinator, current domain1 setup and calibration requirements. The MobileNet results/commands below are historical prototype evidence; they do not describe the current autonomous pipeline.

Hardware detected on Pi 4: CSI sensor `ov5647 10-0036`, `unicam-image` at
`/dev/video0`. Ubuntu 24.04.4 / ROS 2 Jazzy. Sensor enumeration alone is not a
successful image-capture test. See the measured results at the end of this file.

## Data path

Pi captures a short burst only when asked, allowing exposure to settle. The
last 640×480 JPEG is published as `/inspection/image/compressed`. No continuous
camera stream is required for parked inspection. Pi uses OpenCV DNN with
MobileNet-SSD VOC20, publishes an annotated JPEG and a JSON `std_msgs/String`
on `/patrol/object_alert`. Images/JSON from this prototype are saved on Pi
under `~/ros2_ws/inspection_results` for validation; they are not maps.

The model knows 20 VOC categories such as bottle/chair/person, **not every
object**. In particular, a generic box is not a trained class. No detection above
threshold means `unknown`. Scores are model confidences, not measured accuracy.
Model source: https://github.com/chuanqi305/MobileNet-SSD ; download hashes are
verified by `deploy/download_inspection_model.py`. This is a baseline test model,
not the final project's selected/trained detector.

Every prototype event has `position_valid=false`, `map_position=null` and
`target_associated=false`. It does not yet associate an image detection with a
lidar cluster. Camera intrinsics/extrinsics and lidar/TF association must be
calibrated before reporting obstacle coordinates.

## Start on Pi

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_inspection_camera.sh
```

Normal mode rejects capture unless `/odom` is fresh, linear speed <0.01 m/s and
yaw rate <0.02 rad/s for at least one second. Odometry continues to be checked
during the burst; motion/stale data causes the image to be discarded. Thresholds
are initial software settings, not measured stopping tolerances.

For the current **stationary bench test without encoder wiring**, explicitly use:

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_inspection_camera.sh \
  --ros-args -p allow_bench_capture:=true -p image_rotation:=180
```

Bench mode bypasses odometry verification; it must not be used as an automatic
motion-safety condition. The operator must keep camera still and aimed at the
test object. Automatic camera alignment is the future mission manager's job.
The current module was upside down in its mounting, so this example rotates
the image 180 degrees. Use `image_rotation:=0` when the module is upright.

## Start the detector on Pi

```bash
python3 ~/ros2_ws/src/diff_drive_robot/deploy/download_inspection_model.py
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_inspection_detector.sh
```

The detector can also run on laptop instead; do not start both copies together.
Ask for one capture from another laptop terminal:

```bash
source /opt/ros/jazzy/setup.bash
unset ROS_LOCALHOST_ONLY
export ROS_DOMAIN_ID=0 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
RMW_IMPLEMENTATION=rmw_fastrtps_cpp ros2 service call \
  /inspection/capture std_srvs/srv/Trigger '{}'
```

The explicit client RMW matches Pi's service middleware; a mixed-vendor service
test encountered a Fast DDS payload-size error on this installed software set.
Inspect results with:

```bash
ros2 topic echo /patrol/object_alert
```

For the latest cached event, the subscriber must request transient-local
durability; default volatile echo receives future events:

```bash
ros2 topic echo /patrol/object_alert --qos-durability transient_local --once
```

Stop both nodes with Ctrl+C. No motor commands are sent by these nodes.

## Limits before autonomous deployment

- `camera_optical_frame` is a declared image frame name, not calibrated TF.
- Image stamps are capture completion/receipt time, not hardware exposure time.
- Guard is based on odom; no automatic verification that camera points at target.
- No tracking, target selection, alert deduplication, Nav2 approach/resume or map
  localization is implemented in these test nodes.
- Images may contain background objects: all detections are returned, without
  claiming they are the lidar obstacle being inspected.

## Camera stack and reproducibility

Ubuntu libcamera 0.2 enumerated the sensor but both GStreamer and `cam` could
abort with `ipa_base.cpp:396 ... prepareIsp()`. This matches the upstream
uninitialized embedded-buffer issue:
https://patchwork.libcamera.org/patch/19420/ . An older continuous capture had
run successfully, which does not establish reliable startup for repeated shots.

The selected private stack is Raspberry Pi libcamera `v0.3.2+rpt20241119`,
commit `1230f78d2f6d38d812568fd27f7b985b9ff19e39`, installed in
`~/robot_deps/libcamera-install`. `deploy/build_pi_libcamera.sh` builds VC4 and
the CLI, without replacing system libcamera. Source/build caches can live in
RAM; installed files are persistent. The launcher selects the private CLI/IPA.

OpenCV 4.10.0 headless is installed privately under
`~/robot_deps/inspection-python`; Ubuntu NumPy 1.26.4 is used. Run
`python3 deploy/install_pi_inspection_python.py` on Pi to reproduce the pinned,
SHA-256-verified ARM64 wheel installation. No torch or global pip install is
needed. The launcher adds this private directory to PYTHONPATH.

The CLI captures RGB888 to a temporary RAM directory for 45 frames, then the
last frame is JPEG-encoded. This avoids continuous SD writes. Final validation
images/JSON are saved separately as described above.

## Measured results

The private libcamera build completed and the installed CLI reported v0.3.2.
Captured 45 real RGB888 frames at 640×480, 921,600 bytes/frame, about 30.02 fps.
The original upside-down view was corrected using `image_rotation:=180`.

Three subsequent on-demand captures, JPEG encoding, native Pi DNN inference
and `/patrol/object_alert` delivery to the laptop all passed:

| Capture | JPEG bytes | Pi inference | Request to alert received |
|---|---:|---:|---:|
| 1 | 45,282 | 393.7 ms (first inference) | 2.669 s |
| 2 | 49,328 | 180.4 ms | 2.541 s |
| 3 | 49,291 | 180.7 ms | 2.554 s |

The current scene contained a person. The detector returned `person` in all
three images. The first image additionally returned an overlapping low-score
`dog` hypothesis (0.5307); that was a false positive in this scene. Later two
images returned only `person`. This is a functional smoke test, not a measured
dataset accuracy result or proof of recognizing the intended lidar obstacle.

After restoring normal guard mode temporarily, a capture without fresh /odom
was rejected and no image was captured. Bench mode was then restored for manual
testing. Guard thresholds have not yet been validated with real moving wheels.
Pending: a known stationary chair/bottle target test after the operator places
it, camera intrinsics/extrinsics, lidar association and real map coordinates.

Pi artifacts: `~/ros2_ws/inspection_results/1792598520-200995754.*`,
`1792598522-961382178.*`, `1792598525-499930043.*` (images use `-camera.jpg` and
`-annotated.jpg` suffixes). The latest annotated image and JSON copies are also
on the laptop under `~/ros2_ws/inspection_results`.

No camera CLI runs while waiting between requests. The capture and detector
nodes were left idle, awaiting explicit capture requests; no motor commands
were sent. After a reboot, start both scripts again. Installed camera libraries,
OpenCV and model files persist on SD; /dev/shm build caches are disposable.
