"""Node nhan dien YOLO cho ROS 2 Humble.

Vao : sensor_msgs/Image (tham so image_topic, mac dinh /image_raw)
Ra  : ~/detections        vision_msgs/Detection2DArray (bbox theo pixel)
      ~/image_annotated   sensor_msgs/Image
      ~/observation       std_msgs/String (JSON ket qua mot lan quan sat)
Goi : ~/identify          std_srvs/Trigger - bat dau mot lan quan sat nhieu khung hinh

Mac dinh chi suy luan khi dang co lan quan sat (nhe cho Raspberry Pi).
Dat continuous:=true de suy luan moi khung hinh khi debug.

Giao dien tam thoi: Trigger khong mang obstacle_id. Khi nhom chot action voi
thanh vien 2 (docs/GIAO_TIEP_ROS2.md) thi thay service nay bang action do.
"""

import json
import time
from pathlib import Path

import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String
from std_srvs.srv import Trigger
from vision_msgs.msg import Detection2D, Detection2DArray, ObjectHypothesisWithPose

from amr_vision.voting import SENSOR_ERROR, TIMEOUT, Observation, VoteConfig


class DetectorNode(Node):
    def __init__(self):
        super().__init__("detector")
        self.declare_parameter("model_path", "")
        self.declare_parameter("image_topic", "/image_raw")
        self.declare_parameter("conf", 0.5)
        self.declare_parameter("imgsz", 416)
        self.declare_parameter("continuous", False)
        self.declare_parameter("vote_frames", 10)
        self.declare_parameter("vote_timeout_s", 5.0)
        self.declare_parameter("vote_min_frames", 5)
        self.declare_parameter("vote_min_ratio", 0.6)
        self.declare_parameter("vote_min_mean_conf", 0.5)
        self.declare_parameter("evidence_dir", "")

        model_path = self.get_parameter("model_path").value
        if not model_path or not Path(model_path).is_file():
            raise RuntimeError(f"Khong tim thay model: '{model_path}' (dat tham so model_path)")
        from ultralytics import YOLO  # import cham: mat vai giay
        self.model = YOLO(model_path)
        self.conf = float(self.get_parameter("conf").value)
        self.imgsz = int(self.get_parameter("imgsz").value)
        self.continuous = bool(self.get_parameter("continuous").value)
        self.vote_config = VoteConfig(
            frames=int(self.get_parameter("vote_frames").value),
            timeout_s=float(self.get_parameter("vote_timeout_s").value),
            min_frames=int(self.get_parameter("vote_min_frames").value),
            min_ratio=float(self.get_parameter("vote_min_ratio").value),
            min_mean_conf=float(self.get_parameter("vote_min_mean_conf").value),
        )
        self.vote_config.validate()
        self.evidence_dir = self.get_parameter("evidence_dir").value

        self.bridge = CvBridge()
        self.observation = None
        self.observation_id = ""
        self.images_in_observation = 0
        self.last_header = None
        self.last_annotated = None

        self.pub_detections = self.create_publisher(Detection2DArray, "~/detections", 10)
        self.pub_annotated = self.create_publisher(Image, "~/image_annotated", 1)
        self.pub_observation = self.create_publisher(String, "~/observation", 10)
        topic = self.get_parameter("image_topic").value
        self.create_subscription(Image, topic, self.on_image, qos_profile_sensor_data)
        self.create_service(Trigger, "~/identify", self.on_identify)
        self.create_timer(0.2, self.on_timer)
        self.get_logger().info(f"San sang. Anh: {topic}; model: {model_path}; continuous={self.continuous}")

    # --- service ---------------------------------------------------------
    def on_identify(self, request, response):
        if self.observation is not None:
            response.success = False
            response.message = f"dang ban voi lan quan sat {self.observation_id}"
            return response
        self.observation_id = time.strftime("%Y%m%d_%H%M%S")
        self.observation = Observation(self.vote_config, time.monotonic())
        self.images_in_observation = 0
        response.success = True
        response.message = self.observation_id
        self.get_logger().info(f"Bat dau quan sat {self.observation_id}")
        return response

    # --- anh -------------------------------------------------------------
    def on_image(self, msg):
        if self.observation is None and not self.continuous:
            return
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        result = self.model.predict(source=frame, conf=self.conf, imgsz=self.imgsz,
                                    device="cpu", verbose=False)[0]
        array = Detection2DArray()
        array.header = msg.header
        votes = []
        for box in result.boxes:
            label = result.names[int(box.cls.item())]
            score = float(box.conf.item())
            x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
            det = Detection2D()
            det.header = msg.header
            det.bbox.center.position.x = (x1 + x2) / 2
            det.bbox.center.position.y = (y1 + y2) / 2
            det.bbox.size_x = x2 - x1
            det.bbox.size_y = y2 - y1
            hyp = ObjectHypothesisWithPose()
            hyp.hypothesis.class_id = label
            hyp.hypothesis.score = score
            det.results.append(hyp)
            array.detections.append(det)
            votes.append((label, score))
        self.pub_detections.publish(array)

        annotated = result.plot()
        out = self.bridge.cv2_to_imgmsg(annotated, encoding="bgr8")
        out.header = msg.header
        self.pub_annotated.publish(out)

        if self.observation is not None:
            self.observation.add_frame(votes)
            self.images_in_observation += 1
            self.last_header = msg.header
            self.last_annotated = annotated
            self.finish_if_done()

    def on_timer(self):
        if self.observation is not None:
            self.finish_if_done()

    # --- ket thuc lan quan sat ------------------------------------------
    def finish_if_done(self):
        result = self.observation.poll(time.monotonic())
        if result is None:
            return
        payload = result.as_dict()
        if result.status == TIMEOUT and self.images_in_observation == 0:
            payload["status"] = SENSOR_ERROR
            payload["reason"] = "khong nhan duoc anh nao trong thoi gian cho"
        payload["observation_id"] = self.observation_id
        payload["position_valid"] = False  # chua ghep Lidar/TF
        payload["evidence_image"] = ""
        if self.last_header is not None and self.images_in_observation:
            payload["frame_id"] = self.last_header.frame_id
            payload["stamp"] = {"sec": self.last_header.stamp.sec,
                                "nanosec": self.last_header.stamp.nanosec}
            payload["evidence_image"] = self.save_evidence(payload)
        self.pub_observation.publish(String(data=json.dumps(payload, ensure_ascii=False)))
        self.get_logger().info(f"Ket qua {self.observation_id}: {payload['status']} "
                               f"{payload['label']} {payload['votes']}")
        self.observation = None
        self.last_header = None
        self.last_annotated = None

    def save_evidence(self, payload):
        if not self.evidence_dir or self.last_annotated is None:
            return ""
        import cv2
        directory = Path(self.evidence_dir)
        directory.mkdir(parents=True, exist_ok=True)
        image_path = directory / f"{self.observation_id}.jpg"
        cv2.imwrite(str(image_path), self.last_annotated)
        payload["evidence_image"] = str(image_path)
        (directory / f"{self.observation_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(image_path)


def main():
    rclpy.init()
    node = None
    try:
        node = DetectorNode()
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
