#!/usr/bin/env python3
"""Check actual ROS transport. Wheel messages alone do not validate encoders/PID."""
import argparse
import math
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState, LaserScan

parser=argparse.ArgumentParser()
parser.add_argument('--only',choices=['esp32','lidar','both'],default='both')
parser.add_argument('--seconds',type=float,default=8.)
args=parser.parse_args()
rclpy.init(); node=Node('check_live_pi_sensors'); samples={'esp32':[],'lidar':[]}

def receive(key,msg):
    samples[key].append((time.monotonic(),msg))

node.create_subscription(JointState,'/esp32/wheel_states',lambda m:receive('esp32',m),qos_profile_sensor_data)
node.create_subscription(LaserScan,'/scan',lambda m:receive('lidar',m),qos_profile_sensor_data)
try:
    end=time.monotonic()+args.seconds
    while time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.1)
    keys=['esp32','lidar'] if args.only=='both' else [args.only]
    for key in keys:
        rows=samples[key]
        assert len(rows)>5, f'{key}: no sustained data; check port, agent/driver and ROS domain'
        msg=rows[-1][1]
        rate=(len(rows)-1)/(rows[-1][0]-rows[0][0])
        stamp=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        age=node.get_clock().now().nanoseconds*1e-9-stamp
        assert -.1<age<1., f'{key}: clock/stale-data issue, age {age:.3f}s'
        print(f'{key}: messages={len(rows)}, rate={rate:.2f} Hz, latest age={age:.3f}s')
        if key=='esp32':
            assert msg.name==['left_wheel_joint','right_wheel_joint']
            assert len(msg.position)==len(msg.velocity)==2
            assert all(math.isfinite(x) for x in [*msg.position,*msg.velocity])
            print('  PASS micro-ROS serial/DDS transport and time sync; encoder accuracy not assessed')
        else:
            valid=[x for x in msg.ranges if math.isfinite(x) and msg.range_min<=x<=msg.range_max]
            assert msg.header.frame_id=='laser_frame' and len(valid)>10
            print(f'  PASS LaserScan: {len(msg.ranges)} points, {len(valid)} valid, distance {min(valid):.3f}..{max(valid):.3f} m')
finally:
    node.destroy_node()
    rclpy.shutdown()
