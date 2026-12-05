#!/usr/bin/env python3
"""Forward measured encoder odometry and TF; never predict or refresh stale data."""
import copy
import math
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from nav_msgs.msg import Odometry
from geometry_msgs.msg import TransformStamped
from tf2_ros import TransformBroadcaster


def valid_measurement(msg, now, previous_stamp=None):
    stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
    p, q, v = msg.pose.pose.position, msg.pose.pose.orientation, msg.twist.twist
    values = (p.x,p.y,p.z,q.x,q.y,q.z,q.w,v.linear.x,v.linear.y,v.angular.z)
    return (all(math.isfinite(x) for x in values)
            and -.1 <= now-stamp < .3
            and (previous_stamp is None or stamp > previous_stamp)
            and msg.header.frame_id == 'odom' and msg.child_frame_id == 'base_footprint'
            and abs(v.linear.x) <= .15 and abs(v.linear.y) <= .01 and abs(v.angular.z) <= 1.1
            and abs(sum(x*x for x in (q.x,q.y,q.z,q.w))-1.) < .01)


class EncoderOdometry(Node):
    def __init__(self):
        super().__init__('encoder_odometry')
        self.previous_stamp = None
        self.publisher = self.create_publisher(Odometry, '/odom', 10)
        self.broadcaster = TransformBroadcaster(self)
        self.create_subscription(Odometry, '/diff_drive_controller/odom', self.receive,
                                 qos_profile_sensor_data)

    def receive(self, msg):
        now = self.get_clock().now().nanoseconds / 1e9
        if not valid_measurement(msg, now, self.previous_stamp):
            return
        self.previous_stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
        out = copy.deepcopy(msg)
        self.publisher.publish(out)
        t = TransformStamped(); t.header = out.header; t.child_frame_id = out.child_frame_id
        p = out.pose.pose.position
        t.transform.translation.x = p.x; t.transform.translation.y = p.y; t.transform.translation.z = p.z
        t.transform.rotation = out.pose.pose.orientation
        self.broadcaster.sendTransform(t)


def main():
    rclpy.init(); node = EncoderOdometry()
    try: rclpy.spin(node)
    except KeyboardInterrupt: pass
    finally:
        node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__ == '__main__': main()
