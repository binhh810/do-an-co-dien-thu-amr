#!/usr/bin/env python3
"""Reproduce keyboard publication load using zero Twist only."""
import time
import argparse
import rclpy
from geometry_msgs.msg import Twist
p=argparse.ArgumentParser()
p.add_argument("--seconds",type=float,default=300)
a=p.parse_args()
rclpy.init()
n=rclpy.create_node('zero_command_load_test')
pub=n.create_publisher(Twist,'/cmd_vel',1)
end=time.monotonic()+a.seconds
try:
    while time.monotonic()<end:
        pub.publish(Twist())
        rclpy.spin_once(n,timeout_sec=.1)
finally:
    pub.publish(Twist())
    n.destroy_node()
    rclpy.shutdown()
