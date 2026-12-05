import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch.substitutions import Command


def generate_launch_description():
    pkg_name = 'my_robot_description'
    pkg_share = get_package_share_directory(pkg_name)

    # 1. Đọc file Xacro (URDF)
    xacro_file_path = os.path.join(pkg_share, 'urdf', 'robot_diff.urdf.xacro')
    robot_description_content = ParameterValue(Command(['xacro ', xacro_file_path]), value_type=str)

    robot_state_publisher_node = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        parameters=[{'robot_description': robot_description_content, 'use_sim_time': True}]
    )

    # 2. Khởi động Gazebo Harmonic
    ros_gz_sim = get_package_share_directory('ros_gz_sim')
    gazebo_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': 'empty.sdf -r'}.items()
    )

    # 3. Spawn robot vào Gazebo
    spawn_entity = Node(
        package='ros_gz_sim',
        executable='create',
        arguments=['-topic', 'robot_description',
                   '-name', 'my_diff_bot',
                   '-z', '0.1'],
        output='screen'
    )

    # 4. CẦU NỐI (BRIDGE) - Đã cập nhật lại đường dẫn TF
    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        arguments=[
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
            '/model/my_diff_bot/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',  # <-- Bắt đích danh TF của xe
            '/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model'
        ],
        remappings=[
            ('/model/my_diff_bot/tf', '/tf')  # <-- Ép đổi tên lại thành /tf để RViz hiểu được
        ],
        output='screen'
    )

    # 5. Mở RViz2
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        parameters=[{'use_sim_time': True}],
        arguments=['-d', os.path.join(pkg_share, 'config', 'simulation.rviz')],
        output='screen'
    )

    return LaunchDescription([
        robot_state_publisher_node,
        gazebo_launch,
        spawn_entity,
        bridge,
        rviz_node
    ])
