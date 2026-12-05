"""Phat file video thanh topic anh, de phat trien khi chua co camera (vd. trong WSL2)."""

import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image


class VideoPublisher(Node):
    def __init__(self):
        super().__init__("video_publisher")
        self.declare_parameter("video_path", "")
        self.declare_parameter("image_topic", "/image_raw")
        self.declare_parameter("frame_id", "camera_optical_frame")
        self.declare_parameter("fps", 10.0)
        self.declare_parameter("loop", True)
        import cv2
        path = self.get_parameter("video_path").value
        self.capture = cv2.VideoCapture(path)
        if not path or not self.capture.isOpened():
            raise RuntimeError(f"Khong mo duoc video: '{path}' (dat tham so video_path)")
        self.loop = bool(self.get_parameter("loop").value)
        self.frame_id = self.get_parameter("frame_id").value
        self.bridge = CvBridge()
        self.publisher = self.create_publisher(Image, self.get_parameter("image_topic").value, 10)
        self.timer = self.create_timer(1.0 / float(self.get_parameter("fps").value), self.tick)
        self.get_logger().info(f"Dang phat {path}")

    def tick(self):
        import cv2
        ok, frame = self.capture.read()
        if not ok and self.loop:
            self.capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.capture.read()
        if not ok:
            self.get_logger().info("Het video.")
            self.timer.cancel()
            return
        msg = self.bridge.cv2_to_imgmsg(frame, encoding="bgr8")
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.frame_id
        self.publisher.publish(msg)


def main():
    rclpy.init()
    node = None
    try:
        node = VideoPublisher()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
