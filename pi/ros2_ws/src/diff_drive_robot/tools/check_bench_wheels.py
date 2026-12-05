#!/usr/bin/env python3
"""One bounded cmd_vel pulse on securely raised wheels. Explicit setup required."""
import argparse,json,math,os,signal,subprocess,time
from pathlib import Path
import rclpy
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import Twist,Vector3Stamped
from sensor_msgs.msg import JointState
from std_msgs.msg import UInt32
p=argparse.ArgumentParser()
p.add_argument('--wheels-raised',action='store_true')
p.add_argument('--motor-powered',action='store_true')
p.add_argument('--direction',choices=['forward','reverse'],required=True)
p.add_argument('--fault-agent-pid',type=int)
p.add_argument('--output',required=True)
a=p.parse_args()
if not (a.wheels_raised and a.motor_powered):p.error('Operator must confirm raised wheels and motor supply before running')
if a.fault_agent_pid:
    cmd=Path('/proc',str(a.fault_agent_pid),'cmdline').read_bytes().split(b'\0')
    if not cmd[0].endswith(b'/micro_ros_agent'):p.error('Fault target must be the native micro_ros_agent process')
rclpy.init();n=rclpy.create_node('bounded_bench_wheel_test')
pub=n.create_publisher(Twist,'/cmd_vel',1)
latest,received,trace={},{},[]
report={'direction':a.direction,'speed_m_s':.0325,'max_nonzero_duration_s':1.,'expected_agent_pause':bool(a.fault_agent_pid),
        'boot_before':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
start_pos=None;resumer=None;injected=False
sign=1 if a.direction=='forward' else -1

def cb(key,msg):latest[key]=msg;received[key]=time.monotonic()
subs=[]
for key,typ,topic in [('wheels',JointState,'/esp32/wheel_states'),('status',UInt32,'/esp32/status'),('command',Vector3Stamped,'/esp32/wheel_command')]:
    subs.append(n.create_subscription(typ,topic,lambda m,k=key:cb(k,m),qos_profile_sensor_data))
def send(v=0.):
    m=Twist();m.linear.x=v;pub.publish(m)
def spin(s):
    end=time.monotonic()+s
    while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.005)
def healthy():
    now=time.monotonic()
    for key in ('wheels','status','command'):
        if now-received.get(key,0)>.3:raise RuntimeError('Stale '+key)
    m=latest['wheels'];age=n.get_clock().now().nanoseconds/1e9-m.header.stamp.sec-m.header.stamp.nanosec/1e9
    if not -.1<=age<.3:raise RuntimeError('Stale encoder timestamp')
    if list(m.name)!=['left_wheel_joint','right_wheel_joint'] or len(m.position)!=2 or len(m.velocity)!=2:raise RuntimeError('Invalid encoder layout')
    if (latest['status'].data&47)!=47:raise RuntimeError('ESP32 not ready')
    if not all(math.isfinite(x) and abs(x)<2 for x in m.velocity):raise RuntimeError('Invalid speed or overspeed')
def power():
    value=subprocess.check_output(['vcgencmd','get_throttled'],text=True,timeout=2).strip()
    if int(value.split('=')[1],16):raise RuntimeError('Pi power flags '+value)
    return value
try:
    report['power_before']=power()
    end=time.monotonic()+25;stable=None
    while time.monotonic()<end:
        send();spin(.03)
        try:healthy()
        except RuntimeError:stable=None;continue
        if stable is None:stable=time.monotonic()
        if time.monotonic()-stable>=2:break
    else:raise RuntimeError('Preflight data never stable')
    if len(n.get_publishers_info_by_topic('/cmd_vel'))!=1:raise RuntimeError('Competing cmd_vel publisher')
    if len(n.get_publishers_info_by_topic('/esp32/wheel_command'))!=1:raise RuntimeError('Unexpected wheel command publishers')
    if not pub.get_subscription_count():raise RuntimeError('No cmd_vel subscriber')
    healthy();start_pos=list(latest['wheels'].position);begin=time.monotonic()
    print('BOUNDED BENCH PULSE START',a.direction,flush=True)
    while time.monotonic()-begin<1:
        elapsed=time.monotonic()-begin
        if not injected:healthy()
        s=latest['status'].data
        d=[(x-y)*.03397332 for x,y in zip(latest['wheels'].position,start_pos)]
        trace.append({'elapsed':elapsed,'distance_m':d,'velocity_rad_s':list(latest['wheels'].velocity),
                      'pwm':[(s>>16)&255,(s>>24)&255],'command':[latest['command'].vector.x,latest['command'].vector.y]})
        if any(not math.isfinite(x) or abs(x)>.05 or sign*x<-.003 for x in d):raise RuntimeError('Unexpected travel/direction')
        if not injected and elapsed>.6 and min(sign*x for x in d)<.001:raise RuntimeError('At least one wheel failed to start')
        if a.fault_agent_pid and not injected and elapsed>=.4:
            # Independent helper guarantees CONT even if ROS callback stalls.
            resumer=subprocess.Popen(['python3','-c','import os,signal,time;time.sleep(.8);os.kill('+str(a.fault_agent_pid)+',signal.SIGCONT)'])
            os.kill(a.fault_agent_pid,signal.SIGSTOP);injected=True
            report['fault_wall_ns']=time.time_ns()
        if not injected:send(sign*.0325)
        else:send()
        spin(.02)
    report['result']='completed'
except Exception as e:
    report.update(result='aborted',error=str(e))
finally:
    if resumer:
        try:resumer.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.kill(a.fault_agent_pid,signal.SIGCONT);resumer.wait(timeout=3)
    for _ in range(50):send();spin(.02)
    if 'status' in latest:
        s=latest['status'].data;report['final_pwm']=[(s>>16)&255,(s>>24)&255]
        report['status_last_age_s']=time.monotonic()-received['status']
    if start_pos is not None:
        report['encoder_delta_counts']=[round((x-y)*c/(2*math.pi)) for x,y,c in zip(latest['wheels'].position,start_pos,[10862,10899])]
        report['final_velocity_rad_s']=list(latest['wheels'].velocity)
        stamp=latest['wheels'].header.stamp
        report['final_encoder_age_s']=n.get_clock().now().nanoseconds/1e9-stamp.sec-stamp.nanosec/1e9
    try:report['power_after']=power()
    except Exception as e:report['power_after_error']=str(e)
    report['boot_after']=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if report.get('result')=='completed' and (report.get('final_pwm')!=[0,0] or report.get('status_last_age_s',99)>.3 or report.get('final_encoder_age_s',99)>.3):
        report.update(result='aborted',error='Fresh zero PWM not confirmed at end')
    if a.fault_agent_pid and not injected:
        report.update(result='aborted',error='Requested fault was not injected')
    report['trace']=trace
    out=Path(a.output).expanduser();out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='trace'},indent=2),flush=True)
    n.destroy_node();rclpy.shutdown()
raise SystemExit(0 if report.get('result')=='completed' else 1)
