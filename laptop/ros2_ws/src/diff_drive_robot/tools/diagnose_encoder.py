#!/usr/bin/env python3
"""Passive encoder/transport recorder. Never creates a command publisher."""
import argparse
import json
import time
from pathlib import Path
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState, Imu
from geometry_msgs.msg import Vector3Stamped
from std_msgs.msg import UInt32

p = argparse.ArgumentParser()
p.add_argument('--seconds', type=float, default=600)
p.add_argument('--output', required=True)
a = p.parse_args()
out = Path(a.output).expanduser()
out.parent.mkdir(parents=True, exist_ok=True)
f = out.open('w', buffering=1)
rclpy.init()
n = rclpy.create_node('encoder_diagnostic_recorder')
start = time.monotonic()
last, counts, max_gap, max_age, latest = {}, {}, {}, {}, {}
last_stamp = {}
max_loop_gap = 0.0

def record(data):
    data.update(elapsed=round(time.monotonic()-start, 6), wall_ns=time.time_ns())
    f.write(json.dumps(data, allow_nan=False)+'\n')

def receive(key, msg):
    now = time.monotonic()
    gap = now-last.get(key, now)
    last[key] = now
    counts[key] = counts.get(key, 0)+1
    max_gap[key] = max(max_gap.get(key, 0), gap)
    entry = {'gap': gap}
    if hasattr(msg, 'header'):
        stamp = msg.header.stamp.sec+msg.header.stamp.nanosec/1e9
        age = n.get_clock().now().nanoseconds/1e9-stamp
        entry.update(age=age, stamp_step=stamp-last_stamp.get(key, stamp))
        max_age[key] = max(max_age.get(key, age), age)
        last_stamp[key] = stamp
    if key == 'status':
        entry.update(raw=msg.data, pwm=[(msg.data>>16)&255, (msg.data>>24)&255], disconnect_reason=(msg.data>>12)&7)
    if key == 'wheels':
        entry.update(position=list(msg.position), velocity=list(msg.velocity))
    if key in ('timing', 'transport'):
        entry.update(x=msg.vector.x, y=msg.vector.y, z=msg.vector.z)
    if key == 'command':
        entry.update(command=[msg.vector.x, msg.vector.y])
    latest[key] = entry
    if gap > .08 or abs(entry.get('age', 0)) > .15:
        record({'event': 'gap_or_age', 'topic': key, **entry})

subs = []
for key, typ, topic in [('wheels', JointState, '/esp32/wheel_states'),
                        ('imu', Imu, '/imu/data_raw'), ('status', UInt32, '/esp32/status'),
                        ('command', Vector3Stamped, '/esp32/wheel_command'),
                        ('timing', Vector3Stamped, '/esp32/transport_timing'),
                        ('transport', Vector3Stamped, '/esp32/transport_state')]:
    subs.append(n.create_subscription(typ, topic, lambda m, k=key: receive(k, m), qos_profile_sensor_data))
record({'event': 'start', 'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip()})
next_report = start+1
last_loop = start
try:
    while time.monotonic()-start < a.seconds:
        now = time.monotonic()
        max_loop_gap = max(max_loop_gap, now-last_loop)
        last_loop = now
        rclpy.spin_once(n, timeout_sec=.01)
        now = time.monotonic()
        if now >= next_report:
            record({'event': 'summary', 'counts': counts, 'max_gap': max_gap,
                    'max_age': max_age, 'latest': latest, 'max_loop_gap': max_loop_gap,
                    'last_age': {k: now-v for k,v in last.items()},
                    'load': Path('/proc/loadavg').read_text().strip()})
            next_report = now+1
finally:
    record({'event': 'finish', 'counts': counts, 'max_gap': max_gap, 'max_age': max_age,
            'latest': latest, 'max_loop_gap': max_loop_gap})
    n.destroy_node()
    rclpy.shutdown()
    f.close()
