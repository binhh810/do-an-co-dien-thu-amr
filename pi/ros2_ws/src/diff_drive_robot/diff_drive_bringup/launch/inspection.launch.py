"""Laptop coordinator. YOLO has a separate venv launcher; camera runs on Pi."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

def generate_launch_description():
    share = get_package_share_directory('diff_drive_bringup')
    return LaunchDescription([
        DeclareLaunchArgument('dry_run', default_value='true'),
        Node(package='diff_drive_bringup', executable='inspection_manager.py', output='screen',
             parameters=[os.path.join(share,'config','inspection.yaml'),
                         {'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool)}])])
