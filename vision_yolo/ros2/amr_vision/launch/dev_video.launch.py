"""Chay thu khong can camera: video -> /image_raw -> detector.

ros2 launch amr_vision dev_video.launch.py video:=/duong/dan/test.mp4 model:=/duong/dan/yolo11n.pt
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("video"),
        DeclareLaunchArgument("model"),
        DeclareLaunchArgument("continuous", default_value="true"),
        Node(package="amr_vision", executable="video_publisher", output="screen",
             parameters=[{"video_path": LaunchConfiguration("video")}]),
        Node(package="amr_vision", executable="detector_node", output="screen",
             parameters=[{"model_path": LaunchConfiguration("model"),
                          "continuous": LaunchConfiguration("continuous")}]),
    ])
