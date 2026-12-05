#!/usr/bin/env python3
"""Regression: normal stationary capture must recover after motion/stale odom."""
import os,time
import rclpy
from camera_capture_node import Capture
from nav_msgs.msg import Odometry
assert os.environ.get('ROS_DOMAIN_ID')=='77'
rclpy.init();n=Capture()
def odom(speed=0.,age=0.):
 m=Odometry();m.header.stamp=(n.get_clock().now()-rclpy.duration.Duration(seconds=age)).to_msg();m.twist.twist.linear.x=speed;n.odom(m)
try:
 odom(.1);assert n.stationary_since is None
 odom();assert n.stationary_since is not None
 n.stationary_since=time.monotonic()-1.1;assert n.stationary()
 odom(age=1.);assert not n.stationary()
 odom();assert n.stationary_since is not None
 n.stationary_since=time.monotonic()-1.1;assert n.stationary()
 n.last_odom=time.monotonic()-1.;assert not n.stationary()
 from unittest.mock import patch
 from pathlib import Path
 from types import SimpleNamespace as S
 from std_srvs.srv import Trigger
 import json
 def fake_camera(command, **kwargs):
  pattern=next(arg.split('=',1)[1] for arg in command if arg.startswith('--file='))
  Path(pattern.replace('#','1')).write_bytes(bytes(640*480*3))
  return S(returncode=0,stdout=b'')
 n.last_odom=None
 assert not n.capture(Trigger.Request(),Trigger.Response()).success
 with patch('camera_capture_node.subprocess.run',fake_camera):
  result=n.capture(Trigger.Request(),Trigger.Response(),goal_arrival=True)
 assert result.success and json.loads(result.message)['guard']=='goal_result',result.message
 assert not n.get_parameter('allow_bench_capture').value
 print('PASS normal stationary guard and independent goal capture without odom')
finally:n.destroy_node();rclpy.shutdown()
