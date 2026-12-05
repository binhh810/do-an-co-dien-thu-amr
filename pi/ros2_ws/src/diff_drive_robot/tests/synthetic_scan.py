#!/usr/bin/env python3
"""Synthetic square room for launch/lifecycle smoke tests ONLY; not a sensor driver."""
import math
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
rclpy.init(); n=Node('synthetic_scan_test'); p=n.create_publisher(LaserScan,'/scan',qos_profile_sensor_data)
def publish():
    m=LaserScan(); m.header.stamp=n.get_clock().now().to_msg(); m.header.frame_id='laser_frame'
    m.angle_min=-math.pi; m.angle_max=math.pi; m.angle_increment=2*math.pi/360
    m.range_min=.12;m.range_max=8.;m.scan_time=.1
    m.ranges=[2.0/max(abs(math.cos(-math.pi+i*m.angle_increment)),abs(math.sin(-math.pi+i*m.angle_increment))) for i in range(361)]
    p.publish(m)
n.create_timer(.1,publish)
try:rclpy.spin(n)
except KeyboardInterrupt:pass
finally:
    n.destroy_node()
    if rclpy.ok():rclpy.shutdown()
