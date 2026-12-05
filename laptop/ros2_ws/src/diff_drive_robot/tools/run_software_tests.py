#!/usr/bin/env python3
"""Reproducible software-only checks. All ROS test peers use localhost domains77-79.

Source deploy/robot_env.sh first. This runner never contacts domain0/1 and never
starts real robot launch files, a serial agent, camera hardware or motors.
"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--output',default=str(Path.home()/'ros2_ws/robot_backups'/('software_'+time.strftime('%Y%m%d_%H%M%S'))));args=p.parse_args()
out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,ROS_DOMAIN_ID='77',ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST',RMW_IMPLEMENTATION='rmw_cyclonedds_cpp')
env.pop('ROS_STATIC_PEERS',None);env.pop('ROS_DISCOVERY_SERVER',None)
results=[]
def run(name,command,domain='77',timeout=45):
 test_env=dict(env,ROS_DOMAIN_ID=domain)
 with (out/(name+'.log')).open('w') as log:
  try:r=subprocess.run(command,cwd=root,env=test_env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout);passed=r.returncode==0
  except subprocess.TimeoutExpired:passed=False
 results.append({'test':name,'passed':passed});(out/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
 print(('PASS ' if passed else 'FAIL ')+name,flush=True)
run('mode_launches',[sys.executable,'tests/check_mode_launches.py'])
run('camera_calibration',[sys.executable,'tests/check_camera_calibration.py'])
run('geometry',[sys.executable,'-m','pytest','-q','tests/test_inspection_core.py'])
run('inspection_snapshot',[sys.executable,'tests/check_inspection_snapshot.py'])
run('encoder_odometry',[sys.executable,'tests/check_encoder_odometry.py'],domain='78')
run('camera_guard',[sys.executable,'tests/check_camera_guard.py'])
run('telemetry_bridge',[sys.executable,'tests/check_telemetry_bridge.py'])
run('navigation_startup',[sys.executable,'tests/check_navigation_startup.py'],domain='79')
for case in ['goal_image_success','goal_image_sensor_loss','goal_image_ambiguous','success','amcl_cancel_then_inspect','gradual_localization_correction','inflated_costmap','small_localization_correction','navigation_occlusion','arrival_missing','arrival_ambiguous','stationary_here','localization_jump','unstable_localization','dry_run','unknown','ambiguous','old_obstacle','moving','blocked','planner_failure','navigation_failure','capture_failure','bench_capture','stale_detection','missing_calibration','lost_scan','map_change','malformed_detection','low_confidence','future_detection','wrong_frame','wrong_size','operator_stop','restart_dedup','target_moved','localization_failure','distant_obstacle','global_blocked','missing_global','external_goal','stop_pending_goal']:
 run('inspection_'+case,[sys.executable,'tests/check_inspection_pipeline.py','--case',case])
print(f'{sum(r["passed"] for r in results)}/{len(results)} checks passed; artifacts: {out}',flush=True)
sys.exit(0 if all(r['passed'] for r in results) else 1)
