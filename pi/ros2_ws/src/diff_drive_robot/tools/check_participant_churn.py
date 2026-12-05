#!/usr/bin/env python3
"""Exercise whole DDS participant joins/leaves; passive subscribers only."""
import time
import rclpy
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from geometry_msgs.msg import Vector3Stamped
for i in range(20):
    ctx=Context()
    rclpy.init(context=ctx)
    n=rclpy.create_node('passive_participant_churn_'+str(i),context=ctx)
    ex=SingleThreadedExecutor(context=ctx)
    ex.add_node(n)
    subscriptions=[n.create_subscription(t,topic,lambda m:None,qos_profile_sensor_data)
                   for t,topic in [(JointState,'/esp32/wheel_states'),
                                   (Vector3Stamped,'/esp32/wheel_command')]]
    end=time.monotonic()+2
    while time.monotonic()<end:
        ex.spin_once(timeout_sec=.01)
    ex.remove_node(n)
    n.destroy_node()
    ex.shutdown()
    rclpy.shutdown(context=ctx)
    print('completed_participant',i,flush=True)
