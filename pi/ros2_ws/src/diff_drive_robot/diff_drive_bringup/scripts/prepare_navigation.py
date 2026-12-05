#!/usr/bin/env python3
"""Start localization first, wait for a valid pose/TF, then start Nav2.

Use with navigation.launch.py autostart:=false. Never restores an old pose,
rotates the robot, sends a goal, or reactivates faulted drive hardware.
"""
import argparse,math,time
import rclpy
from rclpy.node import Node
from rclpy.time import Time
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
from nav2_msgs.srv import ManageLifecycleNodes
from controller_manager_msgs.srv import ListControllers
from tf2_ros import Buffer,TransformListener,TransformException


def prepare(node, localization_timeout=120.):
    buffer=Buffer();listener=TransformListener(buffer,node)
    evidence={'pose':False,'odom':0.}
    def pose(msg):
        c=msg.pose.covariance
        age=(node.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        evidence['pose']=(-.1<=age<2. and all(math.isfinite(v) for v in (c[0],c[7],c[35]))
                          and 0<=c[0]<.04 and 0<=c[7]<.04 and 0<=c[35]<.09)
    def odom(msg):
        age=(node.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        if -.1<=age<.5:evidence['odom']=time.monotonic()
    subscriptions=[node.create_subscription(PoseWithCovarianceStamped,'/amcl_pose',pose,10),
                   node.create_subscription(Odometry,'/odom',odom,10)]
    def call(kind,path,request,timeout=30.):
        client=node.create_client(kind,path)
        if not client.wait_for_service(timeout_sec=10.):raise RuntimeError('Service unavailable: '+path)
        future=client.call_async(request);rclpy.spin_until_future_complete(node,future,timeout_sec=timeout)
        if not future.done() or future.exception():raise RuntimeError('Service failed/timed out: '+path)
        result=future.result();node.destroy_client(client);return result
    controllers=call(ListControllers,'/controller_manager/list_controllers',ListControllers.Request())
    states={c.name:c.state for c in controllers.controller}
    if any(states.get(name)!='active' for name in ('joint_state_broadcaster','diff_drive_controller')):
        raise RuntimeError('Drive is not active; inspect hardware fault and recover with no active goals: '+str(states))
    request=ManageLifecycleNodes.Request();request.command=request.STARTUP
    if not call(ManageLifecycleNodes,'/lifecycle_manager_localization/manage_nodes',request,60.).success:
        raise RuntimeError('Localization startup failed')
    node.get_logger().info('Localization started. Set the CURRENT robot pose in RViz; waiting for converged AMCL and fresh TF/odom. No motion commands are sent.')
    deadline=time.monotonic()+localization_timeout
    while time.monotonic()<deadline and node.context.ok():
        rclpy.spin_once(node,timeout_sec=.05)
        if not evidence['pose'] or time.monotonic()-evidence['odom']>.5:continue
        try:
            transform=buffer.lookup_transform('map','base_footprint',Time())
            age=(node.get_clock().now().nanoseconds-Time.from_msg(transform.header.stamp).nanoseconds)/1e9
            if not -.5<=age<1.:continue
        except TransformException:continue
        if not call(ManageLifecycleNodes,'/lifecycle_manager_navigation/manage_nodes',request,90.).success:
            raise RuntimeError('Navigation startup failed; inspect lifecycle logs')
        node.get_logger().info('Nav2 ready. No goals have been sent.')
        return
    raise RuntimeError('Localization not ready: Nav2 remains unstarted; do not send goals')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--localization-timeout',type=float,default=120.)
    args,ros_args=parser.parse_known_args();rclpy.init(args=ros_args);node=Node('prepare_navigation_session')
    try:prepare(node,args.localization_timeout)
    finally:
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
