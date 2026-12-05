"""Laptop: saved-map AMCL + Nav2. No inspector, YOLO or goals are started."""
import os
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('diff_drive_bringup')
    return LaunchDescription([
        DeclareLaunchArgument('map', default_value=str(Path.home()/'ros2_ws/maps/room_20261205.yaml')),
        DeclareLaunchArgument('rviz', default_value='true'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(share, 'launch', 'navigation.launch.py')),
            launch_arguments={'map': LaunchConfiguration('map'), 'autostart': 'false',
                              'params_file': os.path.join(share, 'config', 'nav2_rpp_speed.yaml')}.items()),
        Node(package='diff_drive_bringup', executable='prepare_navigation.py', output='screen',
             arguments=['--localization-timeout', '600']),
        Node(package='rviz2', executable='rviz2', arguments=['-d', os.path.join(share, 'rviz', 'navigation.rviz')],
             condition=IfCondition(LaunchConfiguration('rviz')), output='screen'),
    ])
