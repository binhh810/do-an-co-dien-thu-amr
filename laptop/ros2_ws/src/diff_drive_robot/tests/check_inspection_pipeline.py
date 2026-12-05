#!/usr/bin/env python3
"""Synthetic failure/success contracts. Never run against the real robot domains."""
import argparse,json,math,os,signal,subprocess,sys,tempfile,threading,time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer,CancelResponse,GoalResponse
from rclpy.executors import MultiThreadedExecutor
from rclpy.qos import QoSProfile,DurabilityPolicy
from geometry_msgs.msg import TransformStamped,PoseStamped,PoseWithCovarianceStamped
from sensor_msgs.msg import LaserScan,CameraInfo
from nav_msgs.msg import OccupancyGrid,Odometry
from nav2_msgs.action import NavigateToPose,ComputePathToPose
from std_msgs.msg import String
from std_srvs.srv import Trigger
from action_msgs.msg import GoalStatusArray,GoalStatus
from tf2_ros import StaticTransformBroadcaster

parser=argparse.ArgumentParser();parser.add_argument('--case',default='success',choices=[
 'success','goal_image_success','goal_image_sensor_loss','goal_image_ambiguous','amcl_cancel_then_inspect','gradual_localization_correction','inflated_costmap','small_localization_correction','navigation_occlusion','arrival_missing','arrival_ambiguous','stationary_here','localization_jump','unstable_localization','dry_run','unknown','ambiguous','old_obstacle','moving','blocked','planner_failure',
 'navigation_failure','capture_failure','bench_capture','stale_detection','missing_calibration',
 'lost_scan','map_change','malformed_detection','low_confidence','future_detection',
 'wrong_frame','wrong_size','operator_stop','restart_dedup','target_moved','localization_failure','distant_obstacle','global_blocked','missing_global','external_goal','stop_pending_goal'])
case=parser.parse_args().case
assert os.environ.get('ROS_DOMAIN_ID')=='77','Isolated domain77 required'
rclpy.init();node=Node('fake_inspection_world');q=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
pubs={}
for topic,kind in [('/map',OccupancyGrid),('/local_costmap/costmap',OccupancyGrid),('/global_costmap/costmap',OccupancyGrid),('/inspection/camera_info',CameraInfo),('/scan',LaserScan),('/odom',Odometry),('/amcl_pose',PoseWithCovarianceStamped),('/inspection/detections',String)]:
 pubs[topic]=node.create_publisher(kind,topic,q if topic in ['/map','/local_costmap/costmap','/global_costmap/costmap','/inspection/camera_info'] else 10)
transforms=[]
def tf(parent,child,xyz,quat):
 t=TransformStamped();t.header.frame_id=parent;t.child_frame_id=child
 t.transform.translation.x,t.transform.translation.y,t.transform.translation.z=xyz
 t.transform.rotation.x,t.transform.rotation.y,t.transform.rotation.z,t.transform.rotation.w=quat;transforms.append(t)
tf('map','odom',(0.,0.,0.),(0.,0.,0.,1.));tf('odom','base_footprint',(0.,0.,0.),(0.,0.,0.,1.));tf('base_footprint','laser_frame',(0.,0.,.13),(0.,0.,0.,1.));tf('base_footprint','camera_optical_frame',(.05,0.,.09),(-.5,.5,-.5,.5))
broadcaster=StaticTransformBroadcaster(node);broadcaster.sendTransform(transforms)
alerts=[];events=[];goals=[];captures=[];requests=[];started=time.monotonic();cancelled=[]
node.create_subscription(String,'/patrol/object_alert',lambda m:alerts.append(json.loads(m.data)),q)
node.create_subscription(String,'/inspection/status',lambda m:events.append(json.loads(m.data)),q)
def plan(handle):
 result=ComputePathToPose.Result();result.path.header.frame_id='map'
 if case=='planner_failure':handle.abort()
 else:result.path.poses=[PoseStamped(),handle.request.goal];handle.succeed()
 return result
nav_finished=False
def navigate(handle):
 global nav_finished
 goals.append(handle.request.pose)
 if case in ('gradual_localization_correction','small_localization_correction','navigation_occlusion','arrival_missing','target_moved'):
  time.sleep(3.);handle.succeed();nav_finished=True
 elif case in ('lost_scan','map_change','operator_stop','localization_failure','localization_jump','amcl_cancel_then_inspect','external_goal','stop_pending_goal'):
  end=time.monotonic()+8
  while not handle.is_cancel_requested and time.monotonic()<end:time.sleep(.02)
  if handle.is_cancel_requested:cancelled.append(True);handle.canceled()
  else:handle.abort()
 elif case=='navigation_failure':handle.abort()
 else:handle.succeed()
 return NavigateToPose.Result()
def goal_request(request):
 requests.append(True)
 if case=='stop_pending_goal':time.sleep(.3)
 return GoalResponse.ACCEPT
foreign=node.create_publisher(GoalStatusArray,'/navigate_to_pose/_action/status',q)
servers=[ActionServer(node,ComputePathToPose,'/compute_path_to_pose',plan),
 ActionServer(node,NavigateToPose,'/navigate_to_pose',navigate,goal_callback=goal_request,cancel_callback=lambda _:CancelResponse.ACCEPT)]
def capture(req,res):
 captures.append(True)
 if case=='goal_image_sensor_loss':time.sleep(.8)
 if case=='capture_failure':res.message='simulated camera failure';return res
 stamp=node.get_clock().now().to_msg();current={'sec':stamp.sec,'nanosec':stamp.nanosec}
 image_stamp=dict(current)
 if case=='stale_detection':image_stamp['sec']-=10
 if case=='future_detection':image_stamp['sec']+=100
 boxes=[{'label':'box','confidence':.93,'bbox_xyxy':[270,180,370,280]}]
 if case=='unknown':boxes=[]
 if case=='low_confidence':boxes[0]['confidence']=.3
 if case in ('ambiguous','goal_image_ambiguous'):boxes.append(dict(boxes[0],label='helmet'))
 if case=='malformed_detection':boxes=[{'label':'box','confidence':.9,'bbox_xyxy':[float('nan'),0,4,5]}]
 m=String();m.data=json.dumps({'stamp':image_stamp,'frame_id':'wrong_frame' if case=='wrong_frame' else 'camera_optical_frame','status':'ok','image_size':[320,240] if case=='wrong_size' else [640,480],'objects':boxes})
 pubs['/inspection/detections'].publish(m)
 res.success=True;res.message=json.dumps({'image_stamp':current,'frame_id':'camera_optical_frame','guard':'goal_result' if case.startswith('goal_image_') else ('bench_manual' if case=='bench_capture' else 'stationary_odom')})
 return res
node.create_service(Trigger,'/inspection/capture',capture)
node.create_service(Trigger,'/inspection/capture_at_goal',capture)
correction_started=None
def publish():
 global correction_started
 now=node.get_clock().now().to_msg()
 if case=='gradual_localization_correction' and goals:
  if correction_started is None:correction_started=time.monotonic()
  transforms[0].transform.translation.x=min(.06,(time.monotonic()-correction_started)*.02)
  broadcaster.sendTransform(transforms)
 if case=='small_localization_correction' and goals:
  transforms[0].transform.translation.x=.03
  broadcaster.sendTransform(transforms)
 if case in ('localization_jump','amcl_cancel_then_inspect','unstable_localization'):
  transforms[0].transform.translation.x=(.15 if goals else 0.) if case in ('localization_jump','amcl_cancel_then_inspect') else .1*math.sin((time.monotonic()-started)*3)
  broadcaster.sendTransform(transforms)
 if case=='external_goal' and goals:
  status=GoalStatusArray();item=GoalStatus();item.status=GoalStatus.STATUS_EXECUTING;item.goal_info.goal_id.uuid=[123]*16;status.status_list=[item];foreign.publish(status)
 grid=OccupancyGrid();grid.header.frame_id='map';grid.header.stamp=now
 grid.info.width=100;grid.info.height=100;grid.info.resolution=.05
 grid.info.origin.position.x=-2.5;grid.info.origin.position.y=-2.5;grid.info.origin.orientation.w=1.;grid.data=[0]*10000
 if case=='old_obstacle':
  for i in range(68,73):
   for j in range(47,53):grid.data[j*100+i]=100
 if case=='map_change' and goals:grid.data[0]=100
 pubs['/map'].publish(grid)
 if case=='inflated_costmap':grid.data=[70]*10000
 if case=='global_blocked':grid.data=[100]*10000
 if case!='missing_global':pubs['/global_costmap/costmap'].publish(grid)
 if case=='global_blocked':grid.data=[0]*10000
 if case=='blocked':grid.data=[100]*10000
 if case=='distant_obstacle':
  grid.info.width=40;grid.info.height=40;grid.info.origin.position.x=-1.;grid.info.origin.position.y=-1.;grid.data=[0]*1600
 pubs['/local_costmap/costmap'].publish(grid)
 if case!='missing_calibration':
  cam=CameraInfo();cam.header.frame_id='camera_optical_frame';cam.width=640;cam.height=480
  cam.k=[500.,0.,320.,0.,500.,240.,0.,0.,1.];cam.d=[0.]*5;cam.distortion_model='plumb_bob';pubs['/inspection/camera_info'].publish(cam)
 if (case!='lost_scan' or not goals) and not (case=='goal_image_sensor_loss' and captures):
  distance=1. if case!='moving' else 1.+.22*math.sin((time.monotonic()-started)*2)
  if case=='target_moved' and goals:distance=1.5
  if case=='distant_obstacle':distance=2.
  scan=LaserScan();scan.header.stamp=now;scan.header.frame_id='laser_frame'
  scan.angle_min=-math.pi;scan.angle_increment=math.pi/180;scan.range_min=.12;scan.range_max=8.
  scan.ranges=[distance/math.cos(-math.pi+i*math.pi/180) if abs(-math.pi+i*math.pi/180)<.055 else float('inf') for i in range(361)]
  if goals and ((case=='navigation_occlusion' and not nav_finished) or case=='arrival_missing'):
   scan.ranges=[float('inf')]*361
  if case=='arrival_ambiguous' and goals:
   scan.ranges=[1./math.cos(-math.pi+i*math.pi/180) if abs(abs(-math.pi+i*math.pi/180)-.15)<.035 else float('inf') for i in range(361)]
  pubs['/scan'].publish(scan)
 odom=Odometry();odom.header.stamp=now
 if not (case=='goal_image_sensor_loss' and captures):pubs['/odom'].publish(odom)
 pose=PoseWithCovarianceStamped();pose.header.frame_id='map';pose.header.stamp=now;pose.pose.pose.orientation.w=1.
 pose.pose.covariance[0]=pose.pose.covariance[7]=pose.pose.covariance[35]=(.5 if case=='localization_failure' and goals else .001);pubs['/amcl_pose'].publish(pose)
node.create_timer(.1,publish)
executor=MultiThreadedExecutor(num_threads=4);executor.add_node(node)
thread=threading.Thread(target=executor.spin,daemon=True);thread.start()
root=Path(__file__).parents[1];failure=None
try:
 with tempfile.TemporaryDirectory() as directory:
  with open(Path(directory)/'manager.log','w+') as log:
   p=subprocess.Popen([sys.executable,str(root/'diff_drive_bringup/scripts/inspection_manager.py'),'--ros-args','-p',f'label_mode:={"goal_image" if case.startswith("goal_image_") else "lidar_projection"}','-p',f'dry_run:={str(case=="dry_run").lower()}','-p','detection_timeout:=1.5','-p',f'result_file:={directory}/results.jsonl'],stdout=log,stderr=subprocess.STDOUT)
   try:
    client=node.create_client(Trigger,'/inspection/inspect_here' if case=='stationary_here' else '/inspection/start');assert client.wait_for_service(timeout_sec=8),'no inspector service'
    ready=False
    for i in range(45):
     future=client.call_async(Trigger.Request());end=time.monotonic()+1
     while not future.done() and time.monotonic()<end:time.sleep(.01)
     if future.done() and future.result().success:ready=True;break
     if case=='missing_calibration' and future.done() and 'intrinsics' in future.result().message:break
     if case=='missing_global' and future.done() and 'global costmap' in future.result().message:break
     time.sleep(.1)
    if case in ('missing_calibration','missing_global','unstable_localization'):
     assert not ready and not goals and not captures;print('PASS '+case+' blocks start')
    else:
     assert ready,'inspector never ready'
     expect={'dry_run':'dry_run_target','global_blocked':'no_reachable_approach','blocked':'no_reachable_approach','planner_failure':'no_reachable_approach',
       'navigation_failure':'navigation_failed','capture_failure':'capture_failed','bench_capture':'unverified_camera_guard',
       'stale_detection':'timeout_WAIT_DETECTIONS','future_detection':'timeout_WAIT_DETECTIONS',
       'wrong_frame':'camera_calibration_frame_mismatch','wrong_size':'camera_calibration_size_mismatch',
       'operator_stop':'operator_stop','stop_pending_goal':'operator_stop','external_goal':'another_navigation_goal_detected','target_moved':'target_revalidation_failed','arrival_missing':'target_revalidation_failed','arrival_ambiguous':'target_revalidation_failed: ambiguous','localization_jump':'localization_changed','localization_failure':'lost_target_or_sensor','lost_scan':'lost_target_or_sensor','map_change':'baseline_map_changed'}
     end=time.monotonic()+(4.5 if case in ('old_obstacle','moving') else 15)
     stopped=False;fallback_sent=False;fallback_retry=0.
     while time.monotonic()<end:
      if ((case=='operator_stop' and goals) or (case=='stop_pending_goal' and requests)) and not stopped:
       stop=node.create_client(Trigger,'/inspection/stop');stop.call_async(Trigger.Request());stopped=True
      if case=='amcl_cancel_then_inspect' and not fallback_sent and any(e['event']=='localization_changed_stop' for e in events) and time.monotonic()>fallback_retry:
       fallback=node.create_client(Trigger,'/inspection/inspect_here');f=fallback.call_async(Trigger.Request());limit=time.monotonic()+1
       while not f.done() and time.monotonic()<limit:time.sleep(.01)
       fallback_sent=bool(f.done() and f.result().success);fallback_retry=time.monotonic()+.5
      if alerts:break
      if case in expect and any(e['event'].startswith(expect[case]) for e in events):break
      time.sleep(.03)
     if case in ('success','goal_image_success','goal_image_sensor_loss','goal_image_ambiguous','amcl_cancel_then_inspect','gradual_localization_correction','inflated_costmap','small_localization_correction','navigation_occlusion','stationary_here','distant_obstacle','restart_dedup','unknown','ambiguous','malformed_detection','low_confidence'):
      assert len(alerts)==1,('expected one alert',alerts,events)
      result=alerts[0];assert result['frame_id']=='map' and result['position_valid'] and abs(result['map_position']['x']-(2. if case=='distant_obstacle' else (1.15 if case=='amcl_cancel_then_inspect' else (1.06 if case=='gradual_localization_correction' else (1.03 if case=='small_localization_correction' else 1.)))))<.01
      if case in ('success','goal_image_success','goal_image_sensor_loss','amcl_cancel_then_inspect','gradual_localization_correction','inflated_costmap','small_localization_correction','navigation_occlusion','stationary_here','distant_obstacle','restart_dedup'):assert result['label']=='box' and result['target_associated']==(not case.startswith('goal_image_'))
      else:assert result['label']=='unknown' and not result['target_associated']
      if case.startswith('goal_image_'):
       assert result['position_method']=='nearest_lidar_surface_point' and result['position_stamp']
       assert not result['target_revalidated'] and result['label_assignment']=='goal_image_center'
       assert not any(e['event']=='target_revalidated' for e in events)
      if case=='stationary_here':
       time.sleep(1)
       assert not goals and not requests and len(captures)==1 and len(alerts)==1, 'one-shot must never navigate or repeat capture'
      else:assert len(goals)==1 and len(captures)==1 and abs(goals[0].pose.position.x-(1.3 if case=='distant_obstacle' else .3))<.05
     elif case in ('old_obstacle','moving'):assert not alerts and not goals and not captures
     else:
      assert any(e['event'].startswith(expect[case]) for e in events),(case,events)
      if case in ('arrival_missing','arrival_ambiguous','target_moved'):
       assert not captures and not alerts, 'arrival mismatch must never capture/label'
      assert not alerts and not captures if case in ('dry_run','global_blocked','blocked','planner_failure','navigation_failure','lost_scan','map_change','operator_stop','target_moved','localization_jump','localization_failure','external_goal','stop_pending_goal') else not alerts
      if case in ('lost_scan','map_change','operator_stop','localization_jump','localization_failure','external_goal','stop_pending_goal'):
       end=time.monotonic()+2
       while not cancelled and time.monotonic()<end:time.sleep(.02)
       assert cancelled,'running Nav2 goal was not cancelled'
     if case=='amcl_cancel_then_inspect':assert cancelled and fallback_sent and len(goals)==1
     if case=='restart_dedup':
      p.send_signal(signal.SIGINT);p.wait(timeout=5)
      p=subprocess.Popen([sys.executable,str(root/'diff_drive_bringup/scripts/inspection_manager.py'),'--ros-args','-p','label_mode:=lidar_projection','-p','dry_run:=false','-p',f'result_file:={directory}/results.jsonl'],stdout=log,stderr=subprocess.STDOUT)
      time.sleep(1.5)
      ready=False
      for i in range(20):
       f=client.call_async(Trigger.Request());deadline=time.monotonic()+1
       while not f.done() and time.monotonic()<deadline:time.sleep(.01)
       if f.done() and f.result().success:ready=True;break
       time.sleep(.1)
      assert ready,'restart not ready'
      time.sleep(3)
      assert len(goals)==1 and len(captures)==1 and len(alerts)==1,'labeled obstacle re-inspected after restart'
     print(f'PASS {case}: goals={len(goals)} captures={len(captures)} alerts={len(alerts)}',flush=True)
   finally:
    p.send_signal(signal.SIGINT)
    try:p.wait(timeout=5)
    except subprocess.TimeoutExpired:p.kill();p.wait()
    log.flush();log.seek(0)
    if sys.exc_info()[0]:print(log.read(),flush=True)
except Exception as error:failure=error
finally:
 executor.shutdown(timeout_sec=10);thread.join(timeout=2)
 for server in servers:server.destroy()
 node.destroy_node();rclpy.shutdown()
if failure:raise failure
