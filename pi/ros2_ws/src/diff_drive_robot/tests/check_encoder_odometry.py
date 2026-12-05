#!/usr/bin/env python3
"""Isolated regression: measured pose preserved, no extrapolation after loss."""
import sys,time,os
from pathlib import Path
assert os.environ.get('ROS_DOMAIN_ID')=='78'
sys.path.insert(0,str(Path(__file__).parents[1]/'diff_drive_bringup/scripts'))
import rclpy
from nav_msgs.msg import Odometry
from tf2_msgs.msg import TFMessage
from rclpy.node import Node
from encoder_odometry import EncoderOdometry
rclpy.init();relay=EncoderOdometry();peer=Node('encoder_odometry_test');got=[];transforms=[]
peer.create_subscription(Odometry,'/odom',got.append,10);peer.create_subscription(TFMessage,'/tf',lambda m:transforms.extend(m.transforms),10);pub=peer.create_publisher(Odometry,'/diff_drive_controller/odom',10)
def spin(seconds):
 end=time.monotonic()+seconds
 while time.monotonic()<end:rclpy.spin_once(relay,timeout_sec=.005);rclpy.spin_once(peer,timeout_sec=.005)
def sample(age=0.,speed=.08):
 m=Odometry();m.header.frame_id='odom';m.child_frame_id='base_footprint';m.header.stamp=(peer.get_clock().now()-rclpy.duration.Duration(seconds=age)).to_msg();m.pose.pose.position.x=1.23;m.pose.pose.orientation.w=1.;m.twist.twist.linear.x=speed;return m
try:
 spin(1);m=sample();pub.publish(m);spin(.3);assert len(got)==1 and len(transforms)==1
 assert got[0].header.stamp==m.header.stamp and got[0].pose.pose.position.x==1.23
 pub.publish(m);pub.publish(sample(age=1));pub.publish(sample(age=-1));pub.publish(sample(speed=.57));bad=sample();bad.pose.pose.position.x=float('nan');pub.publish(bad);spin(.3);assert len(got)==1 and len(transforms)==1
 spin(.6);assert len(got)==1 and len(transforms)==1,'stale motion must not be predicted'
 pub.publish(sample(speed=0.));spin(.2);assert len(got)==2 and got[-1].twist.twist.linear.x==0.
 print('PASS measured pose/stamp preserved; duplicate/stale/future/impossible/NaN rejected; no prediction after loss; recovery accepted')
finally:
 relay.destroy_node();peer.destroy_node();rclpy.shutdown()
