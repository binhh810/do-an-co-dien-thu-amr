#!/usr/bin/env python3
"""Isolated domain 77/78 test. Refuses to touch the robot's 0/1 domains."""
import os,sys,subprocess,time,signal
from pathlib import Path
import rclpy
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as qos
from sensor_msgs.msg import JointState
from geometry_msgs.msg import Vector3Stamped
assert os.environ.get('ROS_DOMAIN_ID')=='77'
path=Path(__file__).parents[1]/'diff_drive_bringup/scripts/mcu_telemetry_bridge.py'
p=subprocess.Popen([sys.executable,str(path),'--mcu-domain','78'])
private,public=Context(),Context();rclpy.init(context=private,domain_id=78);rclpy.init(context=public,domain_id=77)
a=Node('fake_mcu',context=private);b=Node('fake_observer',context=public)
ea=SingleThreadedExecutor(context=private);eb=SingleThreadedExecutor(context=public);ea.add_node(a);eb.add_node(b)
seen=[];commands=[]
pub=a.create_publisher(JointState,'/esp32/wheel_states',qos)
command=b.create_publisher(Vector3Stamped,'/esp32/wheel_command',qos)
a.create_subscription(Vector3Stamped,'/esp32/wheel_command',lambda m:commands.append(m),qos)
b.create_subscription(JointState,'/esp32/wheel_states',lambda m:seen.append(m),qos)
try:
 end=time.monotonic()+5
 while time.monotonic()<end:
  m=JointState();m.header.stamp=a.get_clock().now().to_msg();m.name=['left_wheel_joint','right_wheel_joint'];m.position=[1.,2.];m.velocity=[.3,.4];pub.publish(m)
  c=Vector3Stamped();c.vector.x=9.;command.publish(c)
  ea.spin_once(timeout_sec=.01);eb.spin_once(timeout_sec=.01)
 assert seen and list(seen[-1].position)==[1.,2.], 'telemetry not delivered'
 assert seen[-1].header.stamp.sec>0, 'stamp lost'
 assert not commands,'public motor command entered private bus!'
 print('PASS one-way telemetry, original stamp, public commands isolated',flush=True)
finally:
 p.send_signal(signal.SIGINT);p.wait(timeout=5)
 ea.shutdown();eb.shutdown();a.destroy_node();b.destroy_node();private.shutdown();public.shutdown()
