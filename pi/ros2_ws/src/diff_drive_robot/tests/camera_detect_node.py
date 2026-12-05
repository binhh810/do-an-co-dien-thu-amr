#!/usr/bin/env python3
"""Laptop CPU image-processing prototype; no map coordinates are fabricated."""
import json
from pathlib import Path
import time

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String

LABELS = ['background', 'aeroplane', 'bicycle', 'bird', 'boat', 'bottle', 'bus',
          'car', 'cat', 'chair', 'cow', 'diningtable', 'dog', 'horse', 'motorbike',
          'person', 'pottedplant', 'sheep', 'sofa', 'train', 'tvmonitor']


class Detect(Node):
    def __init__(self):
        super().__init__('inspection_detector')
        default = str(Path.home() / 'ros2_ws/robot_deps/mobilenet_ssd')
        self.declare_parameter('model_dir', default)
        self.declare_parameter('confidence_threshold', 0.5)
        self.declare_parameter('output_dir', str(Path.home() / 'ros2_ws/inspection_results'))
        model = Path(self.get_parameter('model_dir').value)
        self.net = cv2.dnn.readNetFromCaffe(str(model / 'deploy.prototxt'),
                                         str(model / 'mobilenet_iter_73000.caffemodel'))
        cv2.setNumThreads(2)
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.pub = self.create_publisher(String, '/patrol/object_alert', qos)
        self.preview = self.create_publisher(CompressedImage, '/inspection/annotated/compressed', qos)
        self.create_subscription(CompressedImage, '/inspection/image/compressed', self.image, qos)
        self.get_logger().info('Waiting for an on-demand image; VOC 20 classes, no box class; position_valid=false')

    def image(self, msg):
        image = cv2.imdecode(np.frombuffer(bytes(msg.data), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            self.get_logger().error('Invalid compressed image')
            return
        started = time.monotonic()
        height, width = image.shape[:2]
        blob = cv2.dnn.blobFromImage(image, 0.007843, (300, 300), 127.5)
        self.net.setInput(blob)
        detections = self.net.forward()[0, 0]
        objects = []
        threshold = float(self.get_parameter('confidence_threshold').value)
        for row in detections:
            score, index = float(row[2]), int(row[1])
            if score < threshold or not 0 < index < len(LABELS):
                continue
            x1, y1, x2, y2 = (row[3:7] * [width, height, width, height]).astype(int)
            x1, x2 = max(0, min(width - 1, x1)), max(0, min(width - 1, x2))
            y1, y2 = max(0, min(height - 1, y1)), max(0, min(height - 1, y2))
            if x2 <= x1 or y2 <= y1:
                continue
            objects.append({'label': LABELS[index], 'confidence': round(score, 4),
                            'bbox_xyxy': [int(x1), int(y1), int(x2), int(y2)]})
        elapsed = time.monotonic() - started
        sharpness = float(cv2.Laplacian(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
        event = {'stamp': {'sec': msg.header.stamp.sec, 'nanosec': msg.header.stamp.nanosec},
                 'image_frame': msg.header.frame_id, 'status': 'detected' if objects else 'unknown',
                 'model': 'MobileNet-SSD VOC20', 'objects': objects,
                 'target_associated': False,
                 'position_valid': False, 'map_position': None,
                 'image_size': [width, height], 'laplacian_variance': round(sharpness, 2),
                 'inference_ms': round(elapsed * 1000, 1)}
        annotated = image.copy()
        for obj in objects:
            x1, y1, x2, y2 = obj['bbox_xyxy']
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 0), 2)
            cv2.putText(annotated, f"{obj['label']} {obj['confidence']:.2f}", (x1, max(18, y1 - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 0), 2)
        output = Path(self.get_parameter('output_dir').value)
        output.mkdir(parents=True, exist_ok=True)
        token = f'{msg.header.stamp.sec}-{msg.header.stamp.nanosec:09d}'
        cv2.imwrite(str(output / f'{token}-camera.jpg'), image)
        cv2.imwrite(str(output / f'{token}-annotated.jpg'), annotated)
        (output / f'{token}.json').write_text(json.dumps(event, indent=2) + '\n')
        data = String()
        data.data = json.dumps(event)
        self.pub.publish(data)
        ok, encoded = cv2.imencode('.jpg', annotated)
        if ok:
            preview = CompressedImage()
            preview.header = msg.header
            preview.format = 'jpeg'
            preview.data = encoded.tobytes()
            self.preview.publish(preview)
        self.get_logger().info(data.data)


def main():
    rclpy.init()
    node = Detect()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
