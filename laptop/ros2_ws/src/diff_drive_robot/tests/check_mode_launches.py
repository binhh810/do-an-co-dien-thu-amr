#!/usr/bin/env python3
"""Inspect entry launches without starting hardware, Nav2 or camera processes."""
import importlib.util
from pathlib import Path
from launch import LaunchContext
from launch.actions import IncludeLaunchDescription
root=Path(__file__).resolve().parents[1]/'diff_drive_bringup/launch'
for name in ('slam_mapping','nav2_only','obstacle_inspection'):
    spec=importlib.util.spec_from_file_location(name,root/(name+'.launch.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    description=module.generate_launch_description()
    if name=='nav2_only':
        include=next(x for x in description.entities if isinstance(x,IncludeLaunchDescription))
        arguments=dict(include.launch_arguments)
        assert arguments['autostart']=='false'
        assert arguments['params_file'].endswith('/config/nav2_rpp_speed.yaml')
    if name=='obstacle_inspection':
        context=LaunchContext()
        context.launch_configurations['yolo_python']=str(Path.home()/'ros2_ws/robot_deps/yolo-venv/bin/python')
        assert len(module.detector(context))==1
    print('PASS '+name+' launch description')
