"""Laptop: AMCL + Nav2 on a saved map. Do not run mapping SLAM simultaneously."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def start(context):
    map_path = LaunchConfiguration('map').perform(context)
    composition = LaunchConfiguration('use_composition').perform(context).lower()
    if composition not in ('true', 'false'):
        raise RuntimeError('use_composition must be true or false')
    if not os.path.isfile(map_path):
        raise RuntimeError('Provide map:=/absolute/path/map.yaml generated from SLAM')
    return [IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(get_package_share_directory('nav2_bringup'), 'launch', 'bringup_launch.py')),
        launch_arguments={'map': map_path, 'slam': 'False', 'use_sim_time': 'false', 'autostart': LaunchConfiguration('autostart').perform(context), 'use_composition': str(composition == 'true'),
            'params_file': LaunchConfiguration('params_file').perform(context)}.items())]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument('map'),
        DeclareLaunchArgument('use_composition', default_value='True'),
        DeclareLaunchArgument('autostart', default_value='true'),
        DeclareLaunchArgument('params_file', default_value=os.path.join(get_package_share_directory('diff_drive_bringup'), 'config', 'nav2.yaml')),
        OpaqueFunction(function=start)])
