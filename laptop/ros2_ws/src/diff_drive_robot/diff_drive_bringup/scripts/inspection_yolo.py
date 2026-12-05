#!/usr/bin/env python3
"""On-demand YOLO on the laptop. Raw boxes never claim map association."""
import json
import threading
from pathlib import Path
import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory

class Detector(Node):
    def __init__(self):
        super().__init__('inspection_yolo')
        self.declare_parameter('model', str(Path(get_package_share_directory('diff_drive_bringup'))/'models/best.pt'))
        self.declare_parameter('confidence', .5)
        self.declare_parameter('image_size', 960)
        from ultralytics import YOLO
        import torch
        torch.set_num_threads(2)
        self.model = YOLO(self.get_parameter('model').value)
        self.lock = threading.Lock()
        self.worker = None
        self.qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.pub = self.create_publisher(String, '/inspection/detections', self.qos)
        self.preview = self.create_publisher(CompressedImage, '/inspection/annotated/compressed', self.qos)
        # Volatile input: never process a cached pre-start capture.
        self.create_subscription(CompressedImage, '/inspection/image/compressed', self.receive, 1)
        self.get_logger().info(f'YOLO ready: {self.model.names}')

    def receive(self, msg):
        if not self.lock.acquire(blocking=False):
            self.get_logger().warning('Busy; discarding overlapping capture')
            return
        self.worker = threading.Thread(target=self.infer, args=(msg,), daemon=True)
        self.worker.start()

    def infer(self, msg):
        event = {'stamp': {'sec': msg.header.stamp.sec, 'nanosec': msg.header.stamp.nanosec},
                 'frame_id': msg.header.frame_id, 'objects': [], 'target_associated': False}
        try:
            image = cv2.imdecode(np.frombuffer(bytes(msg.data), np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError('Invalid JPEG')
            result = self.model.predict(image, conf=float(self.get_parameter('confidence').value),
                imgsz=int(self.get_parameter('image_size').value), device='cpu', verbose=False)[0]
            event.update(status='ok', image_size=[image.shape[1], image.shape[0]], inference_ms=result.speed['inference'])
            for box in result.boxes:
                event['objects'].append({'label': result.names[int(box.cls.item())],
                    'confidence': float(box.conf.item()), 'bbox_xyxy': box.xyxy[0].tolist()})
            ok, data = cv2.imencode('.jpg', result.plot())
            if ok:
                out = CompressedImage(); out.header = msg.header; out.format = 'jpeg'; out.data = data.tobytes()
                self.preview.publish(out)
        except Exception as error:
            event.update(status='error', error=str(error))
            self.get_logger().error(str(error))
        finally:
            out = String(); out.data = json.dumps(event); self.pub.publish(out)
            self.lock.release()

def main():
    rclpy.init(); node = Detector()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node.worker:
            node.worker.join(timeout=30)
        node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__ == '__main__': main()
