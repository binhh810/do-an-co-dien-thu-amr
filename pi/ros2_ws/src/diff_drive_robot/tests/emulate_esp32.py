#!/usr/bin/env python3
"""Test-only ROS peer. Never run on a real robot's ROS domain."""
import math
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from geometry_msgs.msg import Vector3Stamped
rclpy.init(); n=Node('test_esp32_peer'); position=[0.0,0.0]; speed=[0.0,0.0]; last_command=time.monotonic()
def command(m):
    global last_command
    speed[:]=[m.vector.x,m.vector.y]; last_command=time.monotonic()
n.create_subscription(Vector3Stamped,'/esp32/wheel_command',command,qos_profile_sensor_data)
p=n.create_publisher(JointState,'/esp32/wheel_states',qos_profile_sensor_data)
def tick():
    if time.monotonic()-last_command>0.25: speed[:]=[0.,0.]
    for i in range(2): position[i]+=speed[i]*0.02
    m=JointState();m.header.stamp=n.get_clock().now().to_msg()
    m.name=['left_wheel_joint','right_wheel_joint'];m.position=position[:];m.velocity=speed[:];p.publish(m)
n.create_timer(.02,tick)
try:rclpy.spin(n)
except KeyboardInterrupt:pass
finally:
    n.destroy_node()
    if rclpy.ok():rclpy.shutdown()
