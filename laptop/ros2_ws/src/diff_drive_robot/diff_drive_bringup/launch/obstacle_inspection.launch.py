"""Laptop: AMCL/Nav2 + independent lidar position and goal-arrival YOLO.

Camera service and hardware run on Pi. /inspection/start explicitly arms the
coordinator after localization. No motor commands are sent at launch.
"""
import os
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def detector(context):
    python = LaunchConfiguration('yolo_python').perform(context)
    if not os.path.isfile(python) or not os.access(python, os.X_OK):
        raise RuntimeError('YOLO interpreter unavailable: '+python+'; install deploy/requirements-yolo.txt')
    share = get_package_share_directory('diff_drive_bringup')
    return [Node(package='diff_drive_bringup', executable='inspection_yolo.py', prefix=python,
                 parameters=[os.path.join(share, 'config', 'inspection.yaml')], output='screen')]


def generate_launch_description():
    share = get_package_share_directory('diff_drive_bringup')
    return LaunchDescription([
        DeclareLaunchArgument('map', default_value=str(Path.home()/'ros2_ws/maps/room_20261205.yaml')),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('dry_run', default_value='true'),
        DeclareLaunchArgument('result_file', default_value=str(Path.home()/'ros2_ws/inspection_results/objects.jsonl')),
        DeclareLaunchArgument('yolo_python', default_value=str(Path.home()/'ros2_ws/robot_deps/yolo-venv/bin/python')),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(share, 'launch', 'nav2_only.launch.py')),
            launch_arguments={'map': LaunchConfiguration('map'), 'rviz': LaunchConfiguration('rviz')}.items()),
        OpaqueFunction(function=detector),
        Node(package='diff_drive_bringup', executable='inspection_manager.py', output='screen',
             parameters=[os.path.join(share, 'config', 'inspection.yaml'),
                         {'label_mode': 'goal_image',
                          'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
                          'result_file': LaunchConfiguration('result_file')}]),
    ])
