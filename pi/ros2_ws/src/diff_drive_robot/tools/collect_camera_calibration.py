#!/usr/bin/env python3
"""Operator-triggered calibration snapshots through the guarded camera service.

No wheel commands or Nav2 goals. Stop automatic inspection first. Move only the
checkerboard between captures; keep the robot stationary. Press Enter for each
view or q to finish. Uses the exact returned image stamp, never a cached image.
"""
import argparse,json,time
from pathlib import Path
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage
from std_srvs.srv import Trigger
p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--count',type=int,default=16);a=p.parse_args()
root=Path(a.output).expanduser();root.mkdir(parents=True,exist_ok=True)
rclpy.init();node=Node('collect_camera_calibration');images={}
def receive(msg):
 key=(msg.header.stamp.sec,msg.header.stamp.nanosec);images[key]=bytes(msg.data)
 while len(images)>3:images.pop(next(iter(images)))
node.create_subscription(CompressedImage,'/inspection/image/compressed',receive,1)
client=node.create_client(Trigger,'/inspection/capture')
try:
 if not client.wait_for_service(timeout_sec=10):raise RuntimeError('Camera service unavailable')
 print('Robot must stay stationary. Use varied board tilts/positions covering image corners; 640x480, rotation0.')
 for index in range(a.count):
  if input(f'View {index+1}/{a.count}: Enter to capture; q to stop: ').strip().lower()=='q':break
  # Allow discovery before the first service reply/image.
  until=time.monotonic()+.5
  while time.monotonic()<until:rclpy.spin_once(node,timeout_sec=.05)
  future=client.call_async(Trigger.Request());rclpy.spin_until_future_complete(node,future,timeout_sec=30)
  if not future.done() or not future.result().success:
   print('Rejected/failed:',future.result().message if future.done() else 'timeout');continue
  result=json.loads(future.result().message)
  if result.get('guard')!='stationary_odom':raise RuntimeError('Bench capture is not accepted here')
  stamp=result['image_stamp'];key=(stamp['sec'],stamp['nanosec']);end=time.monotonic()+5
  while key not in images and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
  if key not in images:print('Image delivery timed out; no stale image saved');continue
  path=root/f'{key[0]}-{key[1]:09d}.jpg';path.write_bytes(images.pop(key));print('Saved',path)
finally:
 node.destroy_node()
 if rclpy.ok():rclpy.shutdown()
