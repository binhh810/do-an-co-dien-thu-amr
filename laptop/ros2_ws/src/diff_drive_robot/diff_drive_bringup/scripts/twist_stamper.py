#!/usr/bin/env python3
"""Stamp each received Twist once. Never refresh/replay stale commands."""
import math
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist, TwistStamped

class Stamper(Node):
    def __init__(self):
        super().__init__('twist_stamper')
        self.pub = self.create_publisher(TwistStamped, '/diff_drive_controller/cmd_vel', 1)
        self.sub = self.create_subscription(Twist, '/cmd_vel', self.callback, 1)

    def callback(self, msg):
        if not all(math.isfinite(v) for v in (msg.linear.x, msg.angular.z)):
            return
        out = TwistStamped()
        out.header.stamp = self.get_clock().now().to_msg()
        out.header.frame_id = 'base_footprint'
        out.twist = msg
        self.pub.publish(out)

if __name__ == '__main__':
    rclpy.init()
    node = Stamper()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
