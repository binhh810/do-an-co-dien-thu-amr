#!/usr/bin/env python3
"""One-way, latest-only telemetry. Public ROS commands never enter the MCU bus.

The real hardware plugin alone sends wheel commands in the private domain.
Original stamps are preserved. An overloaded public DDS publisher may drop
telemetry, but cannot block hardware feedback or queue stale motor commands.
"""
import argparse
import fcntl
import signal
import os
import threading
import time
import rclpy
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState, Imu
from geometry_msgs.msg import Vector3Stamped
from std_msgs.msg import UInt32

TOPICS = [(JointState, '/esp32/wheel_states'), (Imu, '/imu/data_raw'),
          (UInt32, '/esp32/status'), (Vector3Stamped, '/esp32/transport_timing'),
          (Vector3Stamped, '/esp32/transport_state'),
          (Vector3Stamped, '/esp32/wheel_command')]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mcu-domain', type=int, default=0)
    args, ros_args = parser.parse_known_args()
    public_domain = int(os.environ.get('ROS_DOMAIN_ID', '1'))
    if public_domain == args.mcu_domain:
        raise RuntimeError('Telemetry bridge requires different MCU/public domains')
    bridge_lock = open(f'/tmp/diff_drive_telemetry_{args.mcu_domain}_{public_domain}.lock', 'w')
    try:
        fcntl.flock(bridge_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError('A telemetry bridge for these domains is already running')
    private, public = Context(), Context()
    rclpy.init(context=private, domain_id=args.mcu_domain, args=[])
    rclpy.init(context=public, domain_id=public_domain, args=ros_args)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    receiver = Node('mcu_telemetry_receiver', context=private, enable_rosout=False)
    sender = Node('mcu_telemetry_bridge', context=public)
    pending, lock, subscriptions, publishers = {}, threading.Lock(), [], {}

    def receive(topic, msg):
        with lock:
            pending[topic] = (time.monotonic(), msg)

    for kind, topic in TOPICS:
        publishers[topic] = sender.create_publisher(kind, topic, qos_profile_sensor_data)
        subscriptions.append(receiver.create_subscription(
            kind, topic, lambda msg, topic=topic: receive(topic, msg), qos_profile_sensor_data))

    def drain():
        with lock:
            batch = pending.copy()
            pending.clear()
        for topic, (received, msg) in batch.items():
            if time.monotonic() - received < .3:
                publishers[topic].publish(msg)

    sender.create_timer(.02, drain)
    executor = SingleThreadedExecutor(context=private)
    executor.add_node(receiver)
    thread = threading.Thread(target=executor.spin, daemon=True)
    thread.start()
    sender.get_logger().info(f'One-way telemetry: MCU domain {args.mcu_domain} -> ROS domain {public_domain}; no public command forwarding')
    try:
        public_executor = SingleThreadedExecutor(context=public)
        rclpy.spin(sender, executor=public_executor)
    except KeyboardInterrupt:
        pass
    finally:
        public_executor.shutdown(timeout_sec=2)
        executor.shutdown(timeout_sec=2)
        thread.join(timeout=2)
        receiver.destroy_node()
        sender.destroy_node()
        for context in (private, public):
            if context.ok():
                context.shutdown()

if __name__ == '__main__':
    main()
