"""Benchmark process_frame on saved real images, without a camera or GUI."""

import argparse
from datetime import datetime
import json
import platform
import time
from pathlib import Path

import cv2
import numpy as np

from src.frame_processor import FrameProcessor
from src.reporting import performance_summary
from src.vision_config import ROOT, VisionConfig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/default.json')
    parser.add_argument('--images', type=Path, nargs='+', help='Explicit real images; defaults to saved raw evidence')
    parser.add_argument('--frames', type=int, default=120)
    parser.add_argument('--imgsz', type=int)
    parser.add_argument('--cpu-threads', type=int)
    parser.add_argument('--output', type=Path, default=ROOT / 'logs/processing_benchmark.json')
    args = parser.parse_args()
    if args.frames <= 0:
        parser.error('--frames must be positive')
    config = VisionConfig.load(args.config, imgsz=args.imgsz, cpu_threads=args.cpu_threads)
    paths = args.images or sorted((ROOT / 'outputs').glob('*_raw.jpg'))
    if not paths:
        raise ValueError('No saved images. Pass --images PATH or save real webcam evidence first.')
    frames = []
    for path in paths:
        frame = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None or frame.shape != (config.height, config.width, 3):
            raise ValueError(f'{path}: require BGR uint8 {config.width}x{config.height}')
        frames.append(frame)
    started = time.perf_counter()
    processor = FrameProcessor(config)
    processor.warmup()
    initialization_ms = (time.perf_counter() - started) * 1000
    latencies = []
    labels = set()
    started = time.perf_counter()
    for index in range(args.frames):
        result = processor.process_frame(frames[index % len(frames)])
        latencies.append(result.processing_ms)
        labels.update(item['label'] for item in result.detections)
    elapsed = time.perf_counter() - started
    report = performance_summary(latencies, config.target_fps)
    report.update(checked_at=datetime.now().astimezone().isoformat(), mode='saved-image replay; not a live camera or accuracy test',
                  platform=platform.platform(), python=platform.python_version(), opencv=cv2.__version__,
                  model=str(config.model_path), imgsz=config.imgsz, cpu_threads=config.cpu_threads,
                  input_shape=[config.height, config.width, 3], roi=list(config.roi_xywh),
                  images=[str(path) for path in paths], labels_seen=sorted(labels),
                  initialization_and_warmup_ms=initialization_ms, elapsed_seconds=elapsed,
                  unpaced_loop_fps=args.frames / elapsed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
