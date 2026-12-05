from glob import glob

from setuptools import setup

package_name = "amr_vision"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Thanh vien 3",
    maintainer_email="todo@example.com",
    description="Nhan dien vat can bang camera 2D cho AMR.",
    license="MIT",
    entry_points={
        "console_scripts": [
            "detector_node = amr_vision.detector_node:main",
            "video_publisher = amr_vision.video_publisher:main",
        ],
    },
)
