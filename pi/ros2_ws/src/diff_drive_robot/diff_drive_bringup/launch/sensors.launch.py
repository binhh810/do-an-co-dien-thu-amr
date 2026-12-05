"""Lidar on Pi; run the micro-ROS agent in a separate terminal for diagnostics."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('diff_drive_bringup')
    return LaunchDescription([
        DeclareLaunchArgument('lidar_params', default_value=os.path.join(share, 'config', 'lidar.yaml')),
        DeclareLaunchArgument('lidar_port', default_value='/dev/ydlidar'),
        Node(package='ydlidar_ros2_driver', executable='ydlidar_ros2_driver_node', name='ydlidar_ros2_driver_node',
             parameters=[LaunchConfiguration('lidar_params'), {'port': LaunchConfiguration('lidar_port')}], output='screen')])
