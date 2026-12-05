#!/usr/bin/env python3
"""On-demand CSI snapshots on Pi. Caller must aim camera before requesting.

/capture requires fresh stationary /odom. /capture_at_goal is called on Nav2
success and records goal_result without claiming odometry verification.
Bench mode is explicit and must
never be interpreted as verified motion state or camera/laser calibration.
"""
import math
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from sensor_msgs.msg import CompressedImage, CameraInfo
import yaml
from nav_msgs.msg import Odometry
from std_srvs.srv import Trigger


class Capture(Node):
    def __init__(self):
        super().__init__('inspection_camera')
        self.declare_parameter('allow_bench_capture', False)
        self.declare_parameter('image_rotation', 0)
        self.declare_parameter('calibration_file', '')
        self.camera_info = None
        self.info_pub = self.create_publisher(CameraInfo, '/inspection/camera_info',
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        calibration = self.get_parameter('calibration_file').value
        if calibration:
            data = yaml.safe_load(Path(calibration).expanduser().read_text())
            info = CameraInfo(); info.width = int(data['image_width']); info.height = int(data['image_height'])
            info.distortion_model = data['distortion_model']; info.k = data['camera_matrix']['data']
            info.d = data['distortion_coefficients']['data']; info.r = data['rectification_matrix']['data']
            info.p = data['projection_matrix']['data']; info.header.frame_id = 'camera_optical_frame'
            if info.width != 640 or info.height != 480 or info.k[0] <= 0 or info.k[4] <= 0:
                raise RuntimeError('Camera calibration must match the actual 640x480 image')
            self.camera_info = info; self.info_pub.publish(info)
        else:
            self.get_logger().warning('No camera calibration file: image classification works; lidar projection unavailable')
        self.last_twist = None
        self.last_header_age = None
        self.last_odom = None
        self.stationary_since = None
        self.last_receive = None
        self.lock = threading.Lock()
        self.create_subscription(Odometry, '/odom', self.odom, 10)
        self.pub = self.create_publisher(CompressedImage, '/inspection/image/compressed',
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.capture_group = MutuallyExclusiveCallbackGroup()
        self.create_service(Trigger, '/inspection/capture', self.capture,
                            callback_group=self.capture_group)
        self.create_service(Trigger, '/inspection/capture_at_goal',
            lambda req,res:self.capture(req,res,goal_arrival=True),callback_group=self.capture_group)
        self.get_logger().info('Ready: /inspection/capture (stationary odom), /inspection/capture_at_goal (Nav2 success)')

    def odom(self, msg):
        now = time.monotonic()
        v = msg.twist.twist
        values = (v.linear.x, v.linear.y, v.angular.z)
        age = self.get_clock().now().nanoseconds / 1e9 - (
            msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9)
        good = all(math.isfinite(x) for x in values) and -0.1 <= age < 0.5
        quiet = good and math.hypot(v.linear.x, v.linear.y) < 0.01 and abs(v.angular.z) < 0.02
        with self.lock:
            if not quiet or self.last_receive is None or now - self.last_receive > 0.5:
                self.stationary_since = now if quiet else None
            elif self.stationary_since is None:
                self.stationary_since = now
            self.last_twist = values
            self.last_header_age = age
            self.last_receive = now
            self.last_odom = now if good else None

    def stationary(self, before=None):
        now = time.monotonic()
        with self.lock:
            return (self.last_odom is not None and now - self.last_odom < 0.5
                    and self.stationary_since is not None and now - self.stationary_since >= 1.0
                    and (before is None or self.stationary_since <= before))

    def capture(self, request, response, goal_arrival=False):
        verified = self.stationary()
        bench = self.get_parameter('allow_bench_capture').value
        if not verified and not bench and not goal_arrival:
            with self.lock:
                quiet_s = None if self.stationary_since is None else time.monotonic()-self.stationary_since
                receive_age = None if self.last_receive is None else time.monotonic()-self.last_receive
                response.message = f'Rejected: need fresh /odom and 1 second stationary; receive_age={receive_age}, quiet_s={quiet_s}, header_age={self.last_header_age}, twist={self.last_twist}'
            return response
        if bench:
            self.get_logger().warning('BENCH capture: motion and camera aim are manually confirmed, not measured')
        capture_started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix='inspection-', dir='/dev/shm') as directory:
                # Use the private Raspberry Pi libcamera with initialized buffer
                # IDs; Ubuntu 0.2 hit an IPA assertion in both CLI/GStreamer.
                command = ['cam', '-c', '1', '-s', 'width=640,height=480,pixelformat=RGB888',
                    '--capture=45', f'--file={directory}/frame-#.bin']
                result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=25, check=False)
                images = sorted(Path(directory).glob('frame-*.bin'), key=lambda p: p.stat().st_mtime_ns)
                if result.returncode or not images:
                    raise RuntimeError(result.stdout.decode(errors='replace')[-1800:])
                if not bench and not goal_arrival and not self.stationary(before=capture_started):
                    raise RuntimeError('Motion or stale odometry during capture; image discarded')
                raw = images[-1].read_bytes()
                if len(raw) != 640 * 480 * 3:
                    raise RuntimeError(f'Unexpected RGB888 size/stride: {len(raw)} bytes')
                # libcamera RGB888 uses BGR byte order on this little-endian Pi.
                pixels = np.frombuffer(raw, dtype=np.uint8).reshape(480, 640, 3)
                rotation = self.get_parameter('image_rotation').value
                if rotation == 180:
                    pixels = cv2.rotate(pixels, cv2.ROTATE_180)
                elif rotation != 0:
                    raise RuntimeError('image_rotation must be 0 or 180')
                ok, encoded = cv2.imencode('.jpg', pixels, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if not ok:
                    raise RuntimeError('JPEG encoding failed')
                data = encoded.tobytes()
                if not (data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')):
                    raise RuntimeError('Camera returned an incomplete JPEG')
                msg = CompressedImage()
                # Receipt/completion timestamp, not a hardware exposure timestamp.
                msg.header.stamp = self.get_clock().now().to_msg()
                msg.header.frame_id = 'camera_optical_frame'
                msg.format = 'jpeg'
                msg.data = data
                if self.camera_info is not None:
                    self.camera_info.header = msg.header
                    self.info_pub.publish(self.camera_info)
                self.pub.publish(msg)
                response.success = True
                response.message = json.dumps({'image_stamp': {'sec': msg.header.stamp.sec, 'nanosec': msg.header.stamp.nanosec}, 'frame_id': msg.header.frame_id, 'jpeg_bytes': len(data), 'guard': 'goal_result' if goal_arrival else ('bench_manual' if bench else 'stationary_odom')})
        except (OSError, RuntimeError, subprocess.TimeoutExpired, cv2.error) as error:
            response.message = str(error)
            self.get_logger().error(response.message)
        return response


def main():
    rclpy.init()
    node = Capture()
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
