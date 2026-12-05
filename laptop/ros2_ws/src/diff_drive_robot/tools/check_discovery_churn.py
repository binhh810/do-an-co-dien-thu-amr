#!/usr/bin/env python3
"""Exercise DDS endpoint creation/removal without publishing any commands."""
import time
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from geometry_msgs.msg import Vector3Stamped
rclpy.init()
try:
    for i in range(30):
        n=rclpy.create_node('passive_discovery_churn_'+str(i))
        subscriptions=[n.create_subscription(t,topic,lambda m:None,qos_profile_sensor_data)
                       for t,topic in [(JointState,'/esp32/wheel_states'),
                                       (Vector3Stamped,'/esp32/wheel_command')]]
        end=time.monotonic()+2
        while time.monotonic()<end:
            rclpy.spin_once(n,timeout_sec=.01)
        n.destroy_node()
        print('completed_cycle',i,flush=True)
finally:
    rclpy.shutdown()
