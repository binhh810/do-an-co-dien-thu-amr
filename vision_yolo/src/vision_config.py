"""Validated configuration shared by processing, sources and benchmarks."""

from dataclasses import dataclass
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class VisionConfig:
    width: int = 640
    height: int = 480
    target_fps: float = 15.0
    source: int = 0
    model: str = "models/yolo11n.pt"
    conf: float = 0.5
    iou: float = 0.45
    imgsz: int = 416
    max_detections: int = 100
    min_box_area_px: float = 25.0
    roi: tuple | None = None  # x, y, width, height; pixels in the full input image
    cpu_threads: int = 4
    fps_window: int = 60
    warmup_frames: int = 3
    draw_roi: bool = True
    draw_labels: bool = True
    resize_source: bool = True
    camera_timeout_s: float = 3.0

    def __post_init__(self):
        for name in ("width", "height", "imgsz", "max_detections", "cpu_threads", "fps_window"):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.imgsz % 32:
            raise ValueError("imgsz must be a multiple of 32")
        if self.fps_window < 2:
            raise ValueError("fps_window must be at least 2")
        if type(self.source) is not int or self.source < 0:
            raise ValueError("source must be a non-negative camera index")
        if type(self.warmup_frames) is not int or self.warmup_frames < 0:
            raise ValueError("warmup_frames must be a non-negative integer")
        for name in ("target_fps", "conf", "iou", "min_box_area_px", "camera_timeout_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if self.target_fps <= 0 or self.camera_timeout_s <= 0 or self.min_box_area_px < 0:
            raise ValueError("target_fps, camera_timeout_s > 0; min_box_area_px >= 0")
        if not 0 < self.conf <= 1 or not 0 < self.iou <= 1:
            raise ValueError("conf and iou must be in (0, 1]")
        for name in ("draw_roi", "draw_labels", "resize_source"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be true or false")
        if not isinstance(self.model, str) or not self.model:
            raise ValueError("model must be a non-empty path")
        if self.roi is not None:
            if len(self.roi) != 4 or any(type(v) is not int for v in self.roi):
                raise ValueError("roi must contain integer x, y, width, height")
            x, y, width, height = self.roi
            if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > self.width or y + height > self.height:
                raise ValueError("roi must be completely inside the input image")

    @property
    def model_path(self):
        path = Path(self.model)
        return path if path.is_absolute() else ROOT / path

    @property
    def roi_xywh(self):
        return self.roi or (0, 0, self.width, self.height)

    @property
    def budget_ms(self):
        return 1000.0 / self.target_fps

    @classmethod
    def load(cls, path=ROOT / "config" / "default.json", **overrides):
        path = Path(path)
        if not path.is_absolute():
            path = ROOT / path
        values = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(values, dict):
            raise ValueError("Configuration must be a JSON object")
        values.update({k: v for k, v in overrides.items() if v is not None})
        if isinstance(values.get("roi"), dict):
            region = values["roi"]
            if set(region) != {"x", "y", "width", "height"}:
                raise ValueError("roi requires exactly x, y, width, height")
            values["roi"] = tuple(region[k] for k in ("x", "y", "width", "height"))
        unknown = set(values) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"Unknown configuration keys: {sorted(unknown)}")
        return cls(**values)
