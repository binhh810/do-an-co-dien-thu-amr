"""Run on Pi. mock:=true is a controller integration test, not a physics simulator."""
import os
import tempfile
import yaml
import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction, RegisterEventHandler, LogInfo, SetEnvironmentVariable
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def start(context):
    share = get_package_share_directory('diff_drive_bringup')
    mock = LaunchConfiguration('mock').perform(context).lower() == 'true'
    config_path = LaunchConfiguration('robot_config').perform(context)
    with open(config_path) as f:
        cfg = yaml.safe_load(f)
    if not mock and cfg.get('hardware_confirmed') is not True:
        raise RuntimeError('Real hardware is unconfirmed. Measure geometry, verify encoders/wiring and set hardware_confirmed in robot.yaml. Use mock:=true for tests.')
    for key in ('wheel_radius', 'wheel_separation', 'max_wheel_speed', 'max_linear_speed', 'max_angular_speed'):
        if not isinstance(cfg[key], (int, float)) or not 0 < cfg[key] < 100:
            raise RuntimeError('Invalid robot parameter: ' + key)
    mcu_domain = int(cfg.get('mcu_domain_id', os.environ.get('ROS_DOMAIN_ID', '0')))
    if not 0 <= mcu_domain <= 232:
        raise RuntimeError('Invalid mcu_domain_id')
    description = xacro.process_file(os.path.join(share, 'urdf', 'real_robot.urdf.xacro'), mappings={'mock': str(mock).lower(), 'robot_config': config_path, 'mcu_domain_id': str(mcu_domain)}).toxml()
    controller = {
        'controller_manager': {'ros__parameters': {'update_rate': 50, 'use_sim_time': False,
            'joint_state_broadcaster': {'type': 'joint_state_broadcaster/JointStateBroadcaster'},
            'diff_drive_controller': {'type': 'diff_drive_controller/DiffDriveController'}}},
        'diff_drive_controller': {'ros__parameters': {
            'left_wheel_names': ['left_wheel_joint'], 'right_wheel_names': ['right_wheel_joint'],
            'wheel_radius': cfg['wheel_radius'], 'wheel_separation': cfg['wheel_separation'],
            'odom_frame_id': 'odom', 'base_frame_id': 'base_footprint', 'enable_odom_tf': False,
            'position_feedback': True, 'open_loop': False, 'publish_rate': 30.0, 'cmd_vel_timeout': 0.3,
            'publish_limited_velocity': True,
            'pose_covariance_diagonal': [0.01, 0.01, 1.0, 1.0, 1.0, 0.05],
            'twist_covariance_diagonal': [0.02, 0.02, 1.0, 1.0, 1.0, 0.05],
            'linear.x.max_velocity': cfg['max_linear_speed'], 'linear.x.min_velocity': -cfg['max_linear_speed'],
            'linear.x.max_acceleration': 0.15, 'linear.x.max_deceleration': -0.15,
            'angular.z.max_velocity': cfg['max_angular_speed'], 'angular.z.min_velocity': -cfg['max_angular_speed'],
            'angular.z.max_acceleration': 0.4, 'angular.z.max_deceleration': -0.4}}}
    with tempfile.NamedTemporaryFile(mode='w', prefix='diff_drive_controllers_', suffix='.yaml', delete=False) as f:
        yaml.safe_dump(controller, f); controller_path = f.name
    # ROS log publication can block controller update during DDS discovery.
    # Keep errors visible; idle cmd_vel timeouts need not log every second.
    manager = Node(package='controller_manager', executable='ros2_control_node', parameters=[controller_path],
        ros_arguments=['--disable-rosout-logs', '--log-level', 'diff_drive_controller:=error'], output='screen')
    jsb = Node(package='controller_manager', executable='spawner', arguments=['joint_state_broadcaster', '--controller-manager-timeout', '30'], output='screen')
    drive = Node(package='controller_manager', executable='spawner', arguments=['diff_drive_controller', '--controller-manager-timeout', '30'], output='screen')
    def after_jsb(event, _):
        return [drive] if event.returncode == 0 else [LogInfo(msg='Joint state broadcaster failed. Drive controller will not start.')]
    actions = [Node(package='robot_state_publisher', executable='robot_state_publisher',
        parameters=[{'robot_description': description}],
        remappings=[] if mock else [('joint_states', '/esp32/wheel_states')], output='screen'),
        manager, RegisterEventHandler(OnProcessExit(target_action=jsb, on_exit=after_jsb)), jsb,
        Node(package='diff_drive_bringup', executable='twist_stamper.py'),
        Node(package='diff_drive_bringup', executable='encoder_odometry.py', output='screen')]
    if not mock and mcu_domain != int(os.environ.get('ROS_DOMAIN_ID', '0')):
        actions.append(Node(package='diff_drive_bringup', executable='mcu_telemetry_bridge.py',
            arguments=['--mcu-domain', str(mcu_domain)], output='screen'))
    if LaunchConfiguration('rviz').perform(context).lower() == 'true':
        actions.append(Node(package='rviz2', executable='rviz2', arguments=['-d', os.path.join(share, 'rviz', 'robot.rviz')]))
    return actions


def generate_launch_description():
    share = get_package_share_directory('diff_drive_bringup')
    return LaunchDescription([DeclareLaunchArgument('mock', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='false'),
        DeclareLaunchArgument('robot_config', default_value=os.path.join(share, 'config', 'robot.yaml')),
        # UDP avoided the observed encoder feedback timeouts during DDS
        # discovery on the Pi. Apply this profile on every launch.
        SetEnvironmentVariable('FASTRTPS_DEFAULT_PROFILES_FILE', os.path.join(share, 'config', 'dds_udp.xml')),
        OpaqueFunction(function=start)])
