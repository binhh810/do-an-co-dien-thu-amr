"""Laptop-only temporary mapping view. Do not combine with real odom/TF bringup."""
from pathlib import Path
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    tests = Path(__file__).resolve().parent.parent / 'tests'
    return LaunchDescription([
        # This fixed reference permits lidar-only scan matching; it is not wheel odom.
        Node(package='tf2_ros', executable='static_transform_publisher',
             name='lidar_test_fixed_odom', arguments=[
                 '--x', '0', '--y', '0', '--z', '0',
                 '--yaw', '0', '--pitch', '0', '--roll', '0',
                 '--frame-id', 'odom', '--child-frame-id', 'laser_frame']),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory('slam_toolbox'), 'launch', 'online_async_launch.py')),
            launch_arguments={'use_sim_time': 'false',
                              'slam_params_file': str(tests / 'lidar_map_test.yaml')}.items()),
        Node(package='rviz2', executable='rviz2',
             arguments=['-d', str(tests / 'lidar_map_test.rviz')]),
    ])
