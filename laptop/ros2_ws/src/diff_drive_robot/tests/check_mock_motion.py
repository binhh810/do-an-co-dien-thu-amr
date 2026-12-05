#!/usr/bin/env python3
"""Run ONLY with robot.launch.py mock:=true, isolated from real/sim robot graphs."""
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from tf2_msgs.msg import TFMessage
rclpy.init()
n=Node('mock_controller_check'); data={}; edges=set()
n.create_subscription(Odometry,'/odom',lambda m:data.update(odom=m),10)
n.create_subscription(TFMessage,'/tf',lambda m:edges.update((t.header.frame_id,t.child_frame_id) for t in m.transforms),10)
p=n.create_publisher(Twist,'/cmd_vel',10)
def spin(seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        rclpy.spin_once(n,timeout_sec=0.02)
ready_deadline=time.monotonic()+30
while 'odom' not in data and time.monotonic()<ready_deadline:
    spin(.1)
assert 'odom' in data, 'No EKF odometry'
x=data['odom'].pose.pose.position.x
try:
    msg=Twist(); msg.linear.x=0.06
    for _ in range(30):
        p.publish(msg); spin(0.1)
    # Deliberately stop publishing: test controller cmd_vel timeout.
    spin(1.5)
    delta=data['odom'].pose.pose.position.x-x
    print('Forward displacement:',delta,'m')
    print('Final velocity:',data['odom'].twist.twist.linear.x)
    print('TF:',sorted(edges))
    assert delta>0.05, 'Controller did not integrate wheel feedback'
    assert abs(data['odom'].twist.twist.linear.x)<0.01, 'Timeout did not stop wheels'
    assert ('odom','base_footprint') in edges
    print('PASS: Twist -> controller -> wheels -> EKF/TF + command timeout')
finally:
    p.publish(Twist()); spin(.2)
    n.destroy_node(); rclpy.shutdown()
