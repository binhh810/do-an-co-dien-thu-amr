#!/usr/bin/env python3
"""Inspect only persistent lidar returns in free space of the saved baseline map."""
import hashlib
import json
import math
import time
import uuid
import signal
from collections import deque
from pathlib import Path
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from rclpy.signals import SignalHandlerOptions
from action_msgs.msg import GoalStatus, GoalStatusArray
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav_msgs.msg import OccupancyGrid, Odometry
from nav2_msgs.action import NavigateToPose, ComputePathToPose
from sensor_msgs.msg import LaserScan, CameraInfo
from std_msgs.msg import String
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformListener, TransformException
from inspection_core import Grid, Tracker, Track, transform_point, new_clusters, approach_goals, associate, goal_image_label


class Inspector(Node):
    def __init__(self):
        super().__init__('new_obstacle_inspector')
        for name, value in [('label_mode', 'goal_image'), ('dry_run', True), ('standoff', .7), ('robot_clearance', .24),
                            ('scan_range', 8.0), ('detection_timeout', 30.), ('result_file', str(Path.home()/'ros2_ws/inspection_results/objects.jsonl'))]:
            self.declare_parameter(name, value)
        for name in ('standoff','robot_clearance','scan_range','detection_timeout'):
            value = self.get_parameter(name).value
            if not math.isfinite(value) or value <= 0:
                raise ValueError('Invalid parameter: '+name)
        if self.get_parameter('standoff').value <= self.get_parameter('robot_clearance').value + .1:
            raise ValueError('standoff must exceed robot clearance by >0.1m')
        self.separate_labels = self.get_parameter('label_mode').value == 'goal_image'
        if self.get_parameter('label_mode').value not in ('goal_image','lidar_projection'):
            raise ValueError('Invalid label_mode')
        self.position_stamp = None
        self.scan_origin = None
        self.last_scan_stamp = None
        self.tf = Buffer(); self.listener = TransformListener(self.tf, self)
        self.baseline = self.local = self.global_grid = self.camera = self.pose = None
        self.baseline_hash = None; self.map_changed = False
        self.scan_time = self.local_time = self.global_time = self.pose_time = 0.
        self.stationary_since = None; self.odom_time = 0.
        self.tracker = Tracker(prefix="new-"+uuid.uuid4().hex[:8]); self.target_origin = None; self.target = None; self.goal_handle = None
        self.enabled = False; self.state = 'IDLE'; self.entered = time.monotonic(); self.revision = 0
        self.stationary_only = False
        self.localization_samples = deque()
        self.localization_origin = None
        self.arrival_tracker = Tracker(prefix='arrival')
        self.cancel_futures = []
        self.pending_nav_request = None
        self.nav_statuses = []
        self.expected_image_stamp = None
        self.capture_stamp = 0; self.capture_ok = False; self.detection = None; self.goals = []
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.alert = self.create_publisher(String, '/patrol/object_alert', latched)
        self.position_pub = self.create_publisher(String, '/inspection/lidar_target', latched)
        self.status = self.create_publisher(String, '/inspection/status', latched)
        self.create_subscription(OccupancyGrid, '/map', self.map_received, latched)
        self.create_subscription(OccupancyGrid, '/local_costmap/costmap', self.local_received, latched)
        self.create_subscription(OccupancyGrid, '/global_costmap/costmap', self.global_received, latched)
        self.create_subscription(LaserScan, '/scan', self.scan_received, qos_profile_sensor_data)
        self.create_subscription(Odometry, '/odom', self.odom_received, qos_profile_sensor_data)
        self.create_subscription(PoseWithCovarianceStamped, '/amcl_pose', self.pose_received, 10)
        self.create_subscription(CameraInfo, '/inspection/camera_info', self.camera_received, latched)
        self.create_subscription(String, '/inspection/detections', self.detection_received, 1)
        self.create_subscription(GoalStatusArray, '/navigate_to_pose/_action/status', self.nav_status_received, latched)
        self.nav = ActionClient(self, NavigateToPose, '/navigate_to_pose')
        self.planner = ActionClient(self, ComputePathToPose, '/compute_path_to_pose')
        self.camera_client = self.create_client(Trigger, '/inspection/capture')
        self.goal_camera_client = self.create_client(Trigger, '/inspection/capture_at_goal')
        self.create_service(Trigger, '/inspection/start', self.start)
        self.create_service(Trigger, '/inspection/stop', self.stop)
        self.create_service(Trigger, '/inspection/inspect_here', self.inspect_here)
        self.create_timer(.1, self.tick)
        self.emit('ready', dry_run=self.get_parameter('dry_run').value)

    def emit(self, event, **values):
        m = String(); m.data = json.dumps(dict(event=event, state=self.state, **values)); 
        if self.context.ok(): self.status.publish(m)
        self.get_logger().info(m.data)

    def transition(self, state):
        self.state, self.entered = state, time.monotonic()

    def nav_status_received(self, msg):
        self.nav_statuses = [list(s.goal_info.goal_id.uuid) for s in msg.status_list
                             if s.status in (GoalStatus.STATUS_ACCEPTED, GoalStatus.STATUS_EXECUTING,
                                             GoalStatus.STATUS_CANCELING)]
        if self.state == 'NAVIGATING' and self.goal_handle:
            own = list(self.goal_handle.goal_id.uuid)
            if any(goal != own for goal in self.nav_statuses):
                self.enabled = False
                self.cancel('another_navigation_goal_detected')

    def map_received(self, msg):
        if msg.header.frame_id != 'map': return
        geometry = {'resolution':msg.info.resolution,'width':msg.info.width,'height':msg.info.height,
                    'origin':str(msg.info.origin)}
        digest = hashlib.sha256(bytes(v+1 for v in msg.data)+json.dumps(geometry,sort_keys=True).encode()).hexdigest()
        # map_load_time may differ on a server restart; compare geometry/data, not its time.
        if self.baseline is None:
            self.baseline, self.baseline_hash = Grid(msg), digest
            self.restore_completed()
        elif (list(self.baseline.data) != list(msg.data) or self.baseline.info.resolution != msg.info.resolution
              or self.baseline.info.origin != msg.info.origin or self.baseline.info.width != msg.info.width
              or self.baseline.info.height != msg.info.height):
            self.map_changed = True
            self.cancel('baseline_map_changed')

    def restore_completed(self):
        path = Path(self.get_parameter('result_file').value)
        if not path.is_file(): return
        try:
            for line in path.read_text().splitlines():
                try:
                    item = json.loads(line)
                    if (item.get('baseline_sha256') != self.baseline_hash
                            or not (item.get('target_associated') or item.get('label_assignment') == 'goal_image_center')
                            or item.get('status') != 'labeled'):
                        continue
                    point = tuple(float(item['map_position'][axis]) for axis in ('x','y','z'))
                    if not all(math.isfinite(v) for v in point): continue
                    self.tracker.tracks.append(Track(item['obstacle_id'], point, [], 0., 0., anchor=point, done=True))
                except (KeyError, TypeError, ValueError):
                    continue
        except OSError as error:
            self.emit('result_restore_error', error=str(error))

    def local_received(self, msg):
        age = (self.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        if not -.1 <= age < 1.5: return
        if msg.header.frame_id != 'odom' and msg.header.frame_id != 'map': return
        self.local, self.local_frame, self.local_time = Grid(msg), msg.header.frame_id, time.monotonic()

    def global_received(self, msg):
        age = (self.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        if not -.1 <= age < 2.5 or msg.header.frame_id not in ('map','odom'): return
        self.global_grid, self.global_frame, self.global_time = Grid(msg), msg.header.frame_id, time.monotonic()

    def camera_received(self, msg):
        if msg.width > 0 and msg.height > 0 and msg.k[0] > 0 and msg.k[4] > 0 and msg.distortion_model in ('plumb_bob', ''):
            self.camera = msg

    def pose_received(self, msg):
        age = (self.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        c = msg.pose.covariance
        if -.1 <= age < 1. and 0 <= c[0] < .04 and 0 <= c[7] < .04 and 0 <= c[35] < .09:
            self.pose, self.pose_time = msg, time.monotonic()
        else:
            self.pose = None

    def odom_received(self, msg):
        now = time.monotonic(); v = msg.twist.twist
        age = (self.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        if (not all(math.isfinite(x) for x in (v.linear.x, v.linear.y, v.angular.z))
                or not -.1 <= age < .5 or abs(v.linear.x) > .15
                or abs(v.linear.y) > .01 or abs(v.angular.z) > 1.1):
            self.stationary_since = None
            return
        quiet = math.hypot(v.linear.x, v.linear.y) < .01 and abs(v.angular.z) < .02
        if not quiet or now-self.odom_time > .5: self.stationary_since = now if quiet else None
        elif self.stationary_since is None: self.stationary_since = now
        self.odom_time = now

    def scan_received(self, msg):
        if self.baseline is None or self.map_changed: return
        age = (self.get_clock().now().nanoseconds-Time.from_msg(msg.header.stamp).nanoseconds)/1e9
        if not -.1 <= age < .5: return
        try:
            t = self.tf.lookup_transform('map', msg.header.frame_id, Time.from_msg(msg.header.stamp)).transform
            correction = self.tf.lookup_transform('map', 'odom', Time.from_msg(msg.header.stamp)).transform
        except TransformException: return
        q = correction.rotation
        now = time.monotonic()
        correction_pose = (correction.translation.x, correction.translation.y,
            math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z)))
        self.localization_samples.append((now, correction_pose))
        while self.localization_samples and now-self.localization_samples[0][0] > 3.:
            self.localization_samples.popleft()
        points = []
        maximum = min(msg.range_max, self.get_parameter('scan_range').value)
        for i, distance in enumerate(msg.ranges):
            if not math.isfinite(distance) or not max(msg.range_min, .12) <= distance <= maximum:
                points.append(None); continue
            angle = msg.angle_min+i*msg.angle_increment
            points.append(transform_point((distance*math.cos(angle), distance*math.sin(angle), 0.), t))
        now = time.monotonic()
        groups = new_clusters(points, self.baseline)
        self.tracker.update(groups, now)
        self.scan_origin = (t.translation.x,t.translation.y,t.translation.z)
        self.last_scan_stamp = dict(sec=msg.header.stamp.sec,nanosec=msg.header.stamp.nanosec)
        for track in self.tracker.tracks:
            if track.last == now:
                track.scan_origin = self.scan_origin
                track.scan_stamp = dict(self.last_scan_stamp)
        if self.state in ('SETTLING', 'CAPTURING', 'WAIT_DETECTIONS'):
            self.arrival_tracker.update(groups, now)
        self.scan_time = now

    def freeze_target(self, target):
        # Navigation owns a snapshot, not a mutable entry in the scan tracker.
        self.target = Track(target.key, tuple(target.center), list(target.points),
                            target.first, target.last, anchor=tuple(target.center))
        if getattr(self, 'separate_labels', False):
            origin=getattr(target,'scan_origin',None)
            if origin is None or not target.points:raise ValueError('Target has no lidar acquisition geometry')
            self.target.center=tuple(min(target.points,key=lambda p:math.dist(p,origin)))
        self.position_stamp=getattr(target,'scan_stamp',None)
        self.target_origin = self.target.center
        self.original_target_points = list(self.target.points)

    def arrival_matches(self, now):
        return [t for t in self.arrival_tracker.candidates(now)
                if math.dist(t.center, self.target_origin) <= .30
                and any(math.dist(a,b) <= .20 for a in t.points
                        for b in self.original_target_points)]

    @staticmethod
    def correction_changed(a, b):
        return (math.dist(a[:2], b[:2]) > .025 or
                abs(math.atan2(math.sin(a[2]-b[2]), math.cos(a[2]-b[2]))) > .025)

    def localization_stable(self):
        samples = self.localization_samples
        return (bool(samples) and time.monotonic()-samples[-1][0] < .5
                and samples[-1][0]-samples[0][0] >= 2.
                and not any(self.correction_changed(samples[-1][1], pose) for _,pose in samples))

    def localization_jump(self):
        # Compare individual corrections, not accumulated refinement, for jumps.
        # Keep a separate cumulative bound so slow drift cannot grow unchecked.
        if self.localization_origin is None or not self.localization_samples:
            return False
        t = self.tf.lookup_transform('odom', 'base_footprint', Time()).transform
        x, y = t.translation.x, t.translation.y
        def delta(a, b):
            def at_robot(p):
                c,s = math.cos(p[2]),math.sin(p[2])
                return (p[0]+c*x-s*y, p[1]+s*x+c*y)
            return (math.dist(at_robot(a), at_robot(b)),
                    abs(math.atan2(math.sin(b[2]-a[2]),math.cos(b[2]-a[2]))))
        samples = list(self.localization_samples)
        accumulated = delta(self.localization_origin, samples[-1][1])
        recent = [delta(a[1], b[1]) for a,b in zip(samples,samples[1:])
                  if samples[-1][0]-b[0] <= .5]
        step_m = max((d[0] for d in recent), default=0.)
        step_rad = max((d[1] for d in recent), default=0.)
        self.localization_evidence = dict(robot_odom_xy=[x,y],
            step_m=step_m, step_rad=step_rad,
            cumulative_m=accumulated[0], cumulative_rad=accumulated[1])
        return (step_m > .05 or step_rad > .05 or
                accumulated[0] > .10 or accumulated[1] > .10)

    def ready(self, camera=True, require_stable=True):
        now = time.monotonic()
        if self.map_changed: return 'baseline changed; restart inspector with the selected saved map'
        if self.baseline is None: return 'no saved map'
        if now-self.scan_time > .5: return 'no fresh scan/TF'
        if self.local is None or now-self.local_time > 1.5: return 'no fresh local costmap'
        if now-self.odom_time > .5: return 'no fresh odometry'
        if self.global_grid is None or now-self.global_time > 2.5: return 'no fresh global costmap'
        # AMCL publishes only after motion; covariance may remain valid while parked.
        if self.pose is None: return 'AMCL not converged'
        if require_stable and not self.localization_stable(): return 'AMCL correction not stable for 2 seconds'
        if camera and not self.separate_labels and self.camera is None: return 'camera intrinsics missing; calibrate camera first'
        return ''

    def start(self, request, response):
        error = self.ready(camera=not self.get_parameter('dry_run').value)
        if error: response.message = error; return response
        if self.state == 'IDLE' and self.nav_statuses:
            response.message = 'another Nav2 goal is active'; return response
        self.enabled = True; response.success = True; response.message = 'Started; dry_run='+str(self.get_parameter('dry_run').value)
        return response

    def inspect_here(self, request, response):
        """Explicit one-shot capture of a nearby new obstacle; never sends a goal."""
        error = self.ready(camera=True)
        if error:
            response.message = error; return response
        if self.enabled or self.state != 'IDLE' or self.nav_statuses:
            response.message = 'Stop inspection and any navigation goal first'; return response
        now = time.monotonic()
        if self.stationary_since is None or now-self.stationary_since < 1.5:
            response.message = 'Robot must remain stationary for 1.5 seconds'; return response
        try:
            t = self.tf.lookup_transform('base_footprint', 'map', Time()).transform
            targets = []
            for target in self.tracker.candidates(now, include_cooldown=True):
                x,y,_ = transform_point(target.center, t)
                if .3 <= math.hypot(x,y) <= 1.2 and abs(math.atan2(y,x)) <= .45:
                    targets.append(target)
        except TransformException:
            response.message = 'No current robot transform'; return response
        if len(targets) != 1:
            response.message = f'Need exactly one stable new obstacle ahead; found {len(targets)}'; return response
        self.freeze_target(targets[0])
        self.arrival_tracker = Tracker(prefix='arrival')
        self.localization_origin = self.localization_samples[-1][1]
        self.stationary_only = True; self.enabled = True; self.revision += 1
        self.transition('SETTLING')
        response.success = True; response.message = 'One-shot stationary inspection; no navigation goal'
        return response

    def stop(self, request, response):
        self.enabled = False; self.cancel('operator_stop'); response.success = True; response.message = 'Stopped; current Nav2 goal cancellation requested'
        return response

    def cancel(self, reason):
        if reason.startswith(('target_revalidation_failed', 'target_changed_during_capture')):
            self.enabled = False
        if self.stationary_only:
            self.enabled = False; self.stationary_only = False
        self.revision += 1
        if self.goal_handle and self.context.ok():
            self.cancel_futures.append(self.goal_handle.cancel_goal_async())
        self.goal_handle = None
        if self.target:
            for track in self.tracker.tracks:
                if track.key == self.target.key: track.cooldown = time.monotonic()+20
        self.emit(reason, obstacle_id=self.target.key if self.target else None)
        self.target = None; self.transition('IDLE')

    def pose_goal(self, xyz):
        p = PoseStamped(); p.header.frame_id = 'map'; p.header.stamp = self.get_clock().now().to_msg()
        p.pose.position.x, p.pose.position.y = xyz[:2]
        p.pose.orientation.z, p.pose.orientation.w = math.sin(xyz[2]/2), math.cos(xyz[2]/2)
        return p

    def next_plan(self):
        if not self.goals: self.cancel('no_reachable_approach'); return
        goal = self.goals.pop(0); self.current_goal = self.pose_goal(goal)
        request = ComputePathToPose.Goal(); request.goal = self.current_goal; request.planner_id = 'GridBased'
        token = self.revision
        future = self.planner.send_goal_async(request)
        future.add_done_callback(lambda f: self.plan_accepted(f, token))

    def plan_accepted(self, future, token):
        try:
            handle = future.result()
            if token != self.revision:
                if handle.accepted: self.cancel_futures.append(handle.cancel_goal_async())
                return
            if not handle.accepted: self.next_plan(); return
            self.goal_handle = handle
            handle.get_result_async().add_done_callback(lambda f: self.plan_done(f, token))
        except Exception as error: self.cancel('planner_error: '+str(error))

    def plan_done(self, future, token):
        if token != self.revision: return
        try:
            result = future.result()
            if result.status != GoalStatus.STATUS_SUCCEEDED or not result.result.path.poses:
                self.next_plan(); return
            if self.get_parameter('dry_run').value:
                self.emit('dry_run_target', obstacle_id=self.target.key, map_position=self.target.center,
                          approach=[self.current_goal.pose.position.x, self.current_goal.pose.position.y])
                for track in self.tracker.tracks:
                    if track.key == self.target.key: track.cooldown = time.monotonic()+30
                self.target.cooldown = time.monotonic()+30; self.target = None; self.goal_handle = None; self.transition('IDLE'); return
            self.emit('approach_goal', obstacle_id=self.target.key,
                      map_position=self.target.center,
                      goal=[self.current_goal.pose.position.x, self.current_goal.pose.position.y])
            request = NavigateToPose.Goal(); request.pose = self.current_goal
            self.goal_handle = None
            self.transition('NAVIGATING')
            self.pending_nav_request = self.nav.send_goal_async(request)
            self.pending_nav_request.add_done_callback(lambda f: self.nav_accepted(f, token))
        except Exception as error: self.cancel('plan_result_error: '+str(error))

    def nav_accepted(self, future, token):
        self.pending_nav_request = None
        try:
            handle = future.result()
            if token != self.revision:
                if handle.accepted: self.cancel_futures.append(handle.cancel_goal_async())
                return
            if not handle.accepted: self.cancel('navigation_rejected'); return
            self.goal_handle = handle
            handle.get_result_async().add_done_callback(lambda f: self.nav_done(f, token))
        except Exception as error: self.cancel('navigation_error: '+str(error))

    def nav_done(self, future, token):
        if token != self.revision: return
        self.goal_handle = None
        try:
            if future.result().status != GoalStatus.STATUS_SUCCEEDED:
                self.cancel('navigation_failed'); return
        except Exception as error:
            self.cancel('navigation_result_error: '+str(error)); return
        if self.separate_labels:
            self.begin_goal_capture(); return
        self.arrival_tracker = Tracker(prefix='arrival')
        self.transition('SETTLING')

    def begin_goal_capture(self):
        self.capture_stamp = self.get_clock().now().nanoseconds/1e9
        self.capture_ok = False; self.detection = None; self.expected_image_stamp = None
        self.transition('CAPTURING'); token=self.revision
        self.emit('goal_reached_capture_requested', obstacle_id=self.target.key, map_position=self.target.center)
        self.goal_camera_client.call_async(Trigger.Request()).add_done_callback(lambda f:self.capture_done(f,token))

    def detection_received(self, msg):
        if self.state not in ('CAPTURING', 'WAIT_DETECTIONS'): return
        try:
            event = json.loads(msg.data); stamp = event['stamp']['sec']+event['stamp']['nanosec']/1e9
            now = self.get_clock().now().nanoseconds/1e9
            if self.capture_stamp <= stamp <= now+.1:
                if self.expected_image_stamp is None or event['stamp'] == self.expected_image_stamp:
                    self.detection = event
        except (ValueError, KeyError, TypeError): return

    def capture_done(self, future, token):
        if token != self.revision: return
        try:
            if not future.result().success: self.cancel('capture_failed: '+future.result().message); return
            metadata = json.loads(future.result().message)
            expected_guard = 'goal_result' if self.separate_labels and not self.stationary_only else 'stationary_odom'
            if metadata.get('guard') != expected_guard:
                self.cancel('unverified_camera_guard'); return
            self.expected_image_stamp = metadata['image_stamp']
            if self.detection and self.detection.get('stamp') != self.expected_image_stamp:
                self.detection = None
            self.capture_ok = True; self.transition('WAIT_DETECTIONS')
        except Exception as error: self.cancel('capture_error: '+str(error))

    def finish(self):
        matches = [] if self.separate_labels else self.arrival_matches(time.monotonic())
        if not self.separate_labels and len(matches) != 1:
            self.cancel('target_revalidation_failed_during_capture'); return
        if not self.separate_labels and math.dist(matches[0].center, self.target.center) > .10:
            self.cancel('target_changed_during_capture'); return
        event = self.detection
        if event.get('status') != 'ok': self.cancel('detector_failed'); return
        if event.get('stamp') != self.expected_image_stamp:
            self.cancel('capture_detection_mismatch'); return
        if event.get('frame_id') != (self.camera.header.frame_id if self.camera else 'camera_optical_frame'):
            self.cancel('camera_calibration_frame_mismatch'); return
        if self.camera and event.get('image_size') != [self.camera.width, self.camera.height]:
            self.cancel('camera_calibration_size_mismatch'); return
        if self.separate_labels:
            match,status=goal_image_label(event.get('objects'),event.get('image_size'))
        else:
            stamp = Time(seconds=event['stamp']['sec'], nanoseconds=event['stamp']['nanosec'])
            try:
                t = self.tf.lookup_transform(event['frame_id'], 'map', stamp).transform
                points = [transform_point(p, t) for p in self.target.points]
                match, status = associate(points, self.camera, event['objects'])
            except (TransformException, ValueError, KeyError, TypeError) as error:
                self.cancel('association_error: '+str(error)); return
        result = dict(schema_version=2 if self.separate_labels else 1, obstacle_id=self.target.key, frame_id='map',
            map_position=dict(zip(('x','y','z'), self.target.center)), position_valid=True,
            initial_map_position=dict(zip(('x','y','z'), self.target_origin)),
            target_revalidated=not self.separate_labels,
            position_stamp=self.position_stamp, position_reference='initial_lidar_observation',
            label_assignment='goal_image_center' if self.separate_labels else 'lidar_projection',
            position_method='nearest_lidar_surface_point' if self.separate_labels else 'lidar_surface_centroid', baseline_sha256=self.baseline_hash,
            image_stamp=event['stamp'], target_associated=match is not None and not self.separate_labels, status=status,
            label=match['label'] if match else 'unknown', confidence=match['confidence'] if match else 0.,
            association=match, source='new_static_obstacle',
            inspection_mode='stationary' if self.stationary_only else 'navigation')
        out = String(); out.data = json.dumps(result); self.alert.publish(out)
        try:
            path = Path(self.get_parameter('result_file').value); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('a') as f: f.write(out.data+'\n')
        except OSError as error:
            self.emit('result_persistence_error', error=str(error))
        self.emit('inspection_result', **result)
        if match:
            self.target.done = True
            self.tracker.tracks.append(self.target)
            for track in self.tracker.tracks:
                if math.dist(track.center,self.target.center) < .2: track.done = True
        else:
            for track in self.tracker.tracks:
                if math.dist(track.center,self.target.center) < .3:
                    track.cooldown = time.monotonic()+30
        if self.stationary_only:
            self.enabled = False; self.stationary_only = False
        self.target = None; self.transition('IDLE')

    def tick(self):
        if not self.enabled: return
        now = time.monotonic()
        if self.state != 'IDLE' and not (self.separate_labels and self.state in ('CAPTURING','WAIT_DETECTIONS')):
            try:
                jump = self.localization_jump()
            except TransformException:
                self.cancel('lost_robot_transform'); return
            if jump:
                self.enabled = False
                self.emit('localization_changed', previous=self.localization_origin,
                          current=self.localization_samples[-1][1],
                          correction=self.localization_evidence)
                self.cancel('localization_changed_stop'); return
            # The two-second quiet window gates starting and capturing, not normal
            # navigation corrections. localization_jump still stops >5cm/0.05rad.
            error = self.ready(camera=self.stationary_only or not self.get_parameter('dry_run').value,
                               require_stable=self.state in ('CAPTURING', 'WAIT_DETECTIONS'))
            if self.stationary_only and self.nav_statuses:
                self.cancel('another_navigation_goal_detected'); return
            if error:
                self.cancel('lost_target_or_sensor: '+error); return
            if self.target is None:
                self.cancel('target_reference_missing'); return
            limit = {'PLANNING':15, 'NAVIGATING':60, 'SETTLING':12, 'CAPTURING':30, 'WAIT_DETECTIONS':self.get_parameter('detection_timeout').value}[self.state]
            if now-self.entered > limit: self.cancel('timeout_'+self.state); return
        if self.separate_labels and self.state in ('CAPTURING','WAIT_DETECTIONS'):
            limit=30. if self.state=='CAPTURING' else self.get_parameter('detection_timeout').value
            if now-self.entered > limit:self.cancel('timeout_'+self.state);return
        if self.state == 'IDLE':
            if self.ready(camera=not self.get_parameter('dry_run').value) or self.nav_statuses: return
            targets = self.tracker.candidates(now)
            if not targets or not self.planner.server_is_ready() or not self.nav.server_is_ready(): return
            if self.separate_labels and not self.goal_camera_client.service_is_ready(): return
            try:
                robot_tf = self.tf.lookup_transform('map', 'base_footprint', Time()).transform
                robot = (robot_tf.translation.x, robot_tf.translation.y)
                # Goals are checked in the costmap's own frame, including its origin yaw.
                local_t = self.tf.lookup_transform(self.local_frame, 'map', Time()).transform
                global_t = self.tf.lookup_transform(self.global_frame, 'map', Time()).transform
            except TransformException: return
            self.freeze_target(min(targets, key=lambda t: math.dist(t.center[:2], robot)))
            class LocalInMap:
                def clear(_, x, y, radius):
                    global_point = transform_point((x,y,0.), global_t)
                    if not self.global_grid.costmap_clear(*global_point[:2], radius): return False
                    point = transform_point((x,y,0.), local_t)
                    i,j = self.local.cell(*point[:2])
                    if 0 <= i < self.local.info.width and 0 <= j < self.local.info.height:
                        return self.local.costmap_clear(*point[:2], radius)
                    # Distant endpoint: global costmap + computed Nav2 path cover it;
                    # local collision monitoring still protects every motion segment.
                    return True
            self.target_origin = self.target.center
            self.localization_origin = self.localization_samples[-1][1]
            position=String();position.data=json.dumps(dict(schema_version=2,obstacle_id=self.target.key,
                frame_id='map',map_position=dict(zip(('x','y','z'),self.target.center)),
                position_stamp=self.position_stamp,position_valid=True,baseline_sha256=self.baseline_hash,
                position_method='nearest_lidar_surface_point' if self.separate_labels else 'lidar_surface_centroid'))
            self.position_pub.publish(position)
            self.emit('selected_lidar_target', obstacle_id=self.target.key,
                      map_position=self.target.center, lidar_hits=len(self.target.points))
            self.goals = approach_goals(self.target.center, robot, self.baseline, LocalInMap(),
                self.get_parameter('standoff').value, self.get_parameter('robot_clearance').value)
            self.revision += 1; self.transition('PLANNING'); self.next_plan()
        elif self.state == 'SETTLING':
            if self.separate_labels:
                if self.stationary_only and self.stationary_since is not None and now-self.stationary_since >= 1.5:
                    self.capture_stamp=self.get_clock().now().nanoseconds/1e9;self.capture_ok=False;self.detection=None;self.expected_image_stamp=None
                    self.transition('CAPTURING');token=self.revision
                    self.camera_client.call_async(Trigger.Request()).add_done_callback(lambda f:self.capture_done(f,token))
                return
            if not self.localization_stable(): return
            if now-self.odom_time > .5 or self.stationary_since is None or now-self.stationary_since < 1.5: return
            matches = self.arrival_matches(now)
            if len(matches) != 1:
                if now-self.entered > 6.:
                    self.cancel('target_revalidation_failed: '+('ambiguous' if len(matches)>1 else 'missing'))
                return
            self.target.center = tuple(matches[0].center)
            self.target.points = list(matches[0].points)
            self.emit('target_revalidated', obstacle_id=self.target.key,
                      map_position=self.target.center, lidar_hits=len(self.target.points))
            if not self.camera_client.service_is_ready(): return
            self.capture_stamp = self.get_clock().now().nanoseconds/1e9; self.capture_ok = False; self.detection = None; self.expected_image_stamp = None
            self.transition('CAPTURING'); token = self.revision
            self.camera_client.call_async(Trigger.Request()).add_done_callback(lambda f: self.capture_done(f, token))
        elif self.state == 'WAIT_DETECTIONS' and self.capture_ok and self.detection:
            self.finish()


def main():
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    def terminate(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    node = Inspector()
    try: rclpy.spin(node)
    except KeyboardInterrupt:
        node.enabled = False
        node.cancel('shutdown')
        deadline = time.monotonic()+2.
        while node.context.ok() and time.monotonic() < deadline:
            if node.pending_nav_request is None and all(f.done() for f in node.cancel_futures): break
            rclpy.spin_once(node, timeout_sec=.05)
    finally:
        node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__ == '__main__': main()
