"""BGR uint8 frames -> detections. No camera, ROS, GUI, pacing or report writes."""

from collections import deque
from dataclasses import dataclass
import math
import os
import time

import cv2
import numpy as np

from .vision_config import ROOT, VisionConfig


@dataclass
class FrameResult:
    annotated_frame: np.ndarray
    detections: list
    timestamp_s: float
    dt_s: float | None
    observed_fps: float | None
    processing_ms: float
    target_budget_ms: float
    roi_xywh: tuple

    @property
    def within_budget(self):
        return self.processing_ms <= self.target_budget_ms

    def metadata(self):
        return {
            "detections": self.detections, "timestamp_s": self.timestamp_s,
            "timestamp_clock": "monotonic_seconds", "dt_s": self.dt_s,
            "observed_fps": self.observed_fps, "processing_ms": self.processing_ms,
            "target_budget_ms": self.target_budget_ms, "within_budget": self.within_budget,
            "roi_xywh": list(self.roi_xywh), "position_valid": False,
            "motion_status": "not_estimated",
        }


class YoloBackend:
    def __init__(self, config):
        os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".config"))
        os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
        if not config.model_path.is_file():
            raise FileNotFoundError(f"Model not found: {config.model_path}")
        import torch
        from ultralytics import YOLO
        torch.set_num_threads(config.cpu_threads)
        self.config = config
        self.model = YOLO(str(config.model_path))

    def predict(self, bgr):
        result = self.model.predict(
            source=bgr, conf=self.config.conf, iou=self.config.iou,
            imgsz=self.config.imgsz, max_det=self.config.max_detections,
            device="cpu", verbose=False, save=False,
        )[0]
        # One CPU conversion for all detections, not one transfer per scalar.
        return [{"class_id": int(row[5]), "label": result.names[int(row[5])],
                 "confidence": float(row[4]), "bbox_xyxy_pixels": row[:4].tolist()}
                for row in result.boxes.data.cpu().numpy()]


class FrameProcessor:
    """One instance per image stream; call sequentially, with increasing timestamps."""

    def __init__(self, config=None, *, backend=None, clock=None):
        self.config = config if config is not None else VisionConfig.load()
        self.backend = backend if backend is not None else YoloBackend(self.config)
        self.clock = clock if clock is not None else time.monotonic
        self.timestamps = deque(maxlen=self.config.fps_window)
        cv2.setNumThreads(self.config.cpu_threads)

    def warmup(self):
        """Separate cold-start work from measured processing; never updates frame timing."""
        _, _, width, height = self.config.roi_xywh
        dummy = np.zeros((height, width, 3), dtype=np.uint8)
        for _ in range(self.config.warmup_frames):
            self.backend.predict(dummy)

    def reset_timing(self):
        self.timestamps.clear()

    def process_frame(self, frame, *, timestamp_s=None):
        """Accept only HxWx3 BGR uint8; return full-image pixel boxes and a new image.

        timestamp_s: optional acquisition/receipt timestamp from one monotonic clock.
        Without it, measures actual arrival time of this call. Never substitutes 1/15.
        """
        started = time.perf_counter()
        cfg = self.config
        if not isinstance(frame, np.ndarray):
            raise TypeError("frame must be a numpy.ndarray in BGR order")
        if frame.dtype != np.uint8:
            raise TypeError("frame.dtype must be uint8; convert at the source adapter")
        if frame.shape != (cfg.height, cfg.width, 3):
            raise ValueError(f"Expected BGR shape {(cfg.height, cfg.width, 3)}, received {frame.shape}")
        stamp = self.clock() if timestamp_s is None else timestamp_s
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not math.isfinite(stamp):
            raise ValueError("timestamp_s must be finite monotonic seconds")
        if self.timestamps and stamp <= self.timestamps[-1]:
            raise ValueError("Frame timestamps must strictly increase; reset_timing for a new stream")
        dt = stamp - self.timestamps[-1] if self.timestamps else None
        x, y, width, height = cfg.roi_xywh
        crop = frame[y:y + height, x:x + width].copy()
        detections = []
        for item in self.backend.predict(crop):
            score = float(item["confidence"])
            coords = np.asarray(item["bbox_xyxy_pixels"], dtype=float)
            if coords.shape != (4,) or not np.all(np.isfinite(coords)) or not math.isfinite(score):
                continue
            if score < cfg.conf or score > 1:
                continue
            x1, y1, x2, y2 = coords
            x1, x2 = np.clip([x1, x2], 0, width)
            y1, y2 = np.clip([y1, y2], 0, height)
            if x2 <= x1 or y2 <= y1 or (x2 - x1) * (y2 - y1) < cfg.min_box_area_px:
                continue
            detections.append({
                "class_id": int(item["class_id"]), "label": str(item["label"]),
                "confidence": score,
                "bbox_xyxy_pixels": [float(x1 + x), float(y1 + y), float(x2 + x), float(y2 + y)],
            })
        detections = sorted(detections, key=lambda d: d["confidence"], reverse=True)[:cfg.max_detections]
        annotated = frame.copy()
        if cfg.draw_roi:
            cv2.rectangle(annotated, (x, y), (x + width - 1, y + height - 1), (255, 180, 0), 1)
        for detection in detections:
            x1, y1, x2, y2 = [int(v) for v in detection["bbox_xyxy_pixels"]]
            cv2.rectangle(annotated, (x1, y1), (min(x2, cfg.width - 1), min(y2, cfg.height - 1)), (0, 220, 0), 2)
            if cfg.draw_labels:
                text = f"{detection['label']} {detection['confidence']:.2f}"
                cv2.putText(annotated, text, (x1, max(16, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 1)
        self.timestamps.append(float(stamp))
        observed_fps = ((len(self.timestamps) - 1) / (stamp - self.timestamps[0])
                        if len(self.timestamps) > 1 else None)
        elapsed = (time.perf_counter() - started) * 1000
        return FrameResult(annotated, detections, float(stamp), dt, observed_fps, elapsed,
                           cfg.budget_ms, cfg.roi_xywh)


_processor = None


def configure_processor(config_path=ROOT / "config" / "default.json", *, warmup=True):
    """Load config/model once, e.g. during application or ROS node startup."""
    global _processor
    processor = FrameProcessor(VisionConfig.load(config_path))
    if warmup:
        processor.warmup()
    _processor = processor
    return processor


def process_frame(frame, *, timestamp_s=None):
    """Public function for a single stream. Default call: process_frame(frame)."""
    if _processor is None:
        configure_processor()
    return _processor.process_frame(frame, timestamp_s=timestamp_s)
