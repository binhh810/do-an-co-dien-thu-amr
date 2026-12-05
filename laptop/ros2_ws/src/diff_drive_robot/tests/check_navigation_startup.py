#!/usr/bin/env python3
"""Startup sequencing regression in isolated domain79; never sends motion."""
import os,sys,time,threading
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from geometry_msgs.msg import PoseWithCovarianceStamped,TransformStamped
from nav_msgs.msg import Odometry
from controller_manager_msgs.srv import ListControllers
from controller_manager_msgs.msg import ControllerState
from nav2_msgs.srv import ManageLifecycleNodes
from tf2_ros import TransformBroadcaster
sys.path.insert(0,str(Path(__file__).parents[1]/'diff_drive_bringup/scripts'))
from prepare_navigation import prepare
assert os.environ.get('ROS_DOMAIN_ID')=='79'
rclpy.init();world=Node('fake_startup_world');state={'case':'success','calls':[]}
def controllers(req,res):
 res.controller=[ControllerState(name=name,state='inactive' if state['case']=='inactive_drive' else 'active') for name in ('joint_state_broadcaster','diff_drive_controller')];return res
def lifecycle(name):
 def cb(req,res):state['calls'].append(name);res.success=True;return res
 return cb
world.create_service(ListControllers,'/controller_manager/list_controllers',controllers)
for name in ['localization','navigation']:world.create_service(ManageLifecycleNodes,f'/lifecycle_manager_{name}/manage_nodes',lifecycle(name))
p=world.create_publisher(PoseWithCovarianceStamped,'/amcl_pose',10);o=world.create_publisher(Odometry,'/odom',10);tf=TransformBroadcaster(world)
def publish():
 now=world.get_clock().now().to_msg();pose=PoseWithCovarianceStamped();pose.header.stamp=now
 pose.pose.covariance[0]=pose.pose.covariance[7]=pose.pose.covariance[35]=(.5 if state['case']=='bad_pose' else .001);p.publish(pose)
 odom=Odometry();odom.header.stamp=now;o.publish(odom)
 t=TransformStamped();t.header.stamp=now;t.header.frame_id='map';t.child_frame_id='base_footprint';t.transform.rotation.w=1.;tf.sendTransform(t)
world.create_timer(.05,publish);ex=MultiThreadedExecutor(num_threads=3);ex.add_node(world);thread=threading.Thread(target=ex.spin,daemon=True);thread.start()
try:
 for case in ['success','bad_pose','inactive_drive']:
  state.update(case=case,calls=[]);client=Node('startup_client_'+case)
  try:
   if case=='success':prepare(client,2.);assert state['calls']==['localization','navigation']
   else:
    try:prepare(client,.6)
    except RuntimeError:pass
    else:raise AssertionError('unsafe startup accepted')
    assert 'navigation' not in state['calls']
    if case=='inactive_drive':assert not state['calls']
   print('PASS',case,flush=True)
  finally:client.destroy_node()
finally:
 ex.shutdown(timeout_sec=3);thread.join(timeout=2);world.destroy_node();rclpy.shutdown()
