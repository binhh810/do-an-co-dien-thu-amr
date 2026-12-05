"""Webcam runner: capture, pacing, display and reporting. Processing is separate."""

import argparse
from datetime import datetime
import json
import time
from pathlib import Path

import cv2

from .camera_source import WebcamSource
from .frame_processor import FrameProcessor
from .reporting import performance_summary, save_evidence
from .vision_config import ROOT, VisionConfig


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config' / 'default.json')
    parser.add_argument('--source', type=int)
    parser.add_argument('--width', type=int)
    parser.add_argument('--height', type=int)
    parser.add_argument('--model')
    parser.add_argument('--conf', type=float)
    parser.add_argument('--imgsz', type=int)
    parser.add_argument('--target-fps', type=float)
    parser.add_argument('--check-camera', action='store_true')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--max-frames', type=int, default=0)
    parser.add_argument('--summary', type=Path)
    args = parser.parse_args()
    if args.max_frames < 0:
        parser.error('--max-frames must be non-negative')
    if args.check_camera and not args.max_frames:
        args.max_frames = 5
    if args.headless and not args.max_frames:
        parser.error('--headless requires positive --max-frames')
    config = VisionConfig.load(args.config, **{key: getattr(args, key) for key in
        ('source', 'width', 'height', 'model', 'conf', 'imgsz', 'target_fps')})
    return args, config


def main():
    args, config = arguments()
    processor = None if args.check_camera else FrameProcessor(config)
    if processor is not None:
        print('Warming up model before capture...', flush=True)
        processor.warmup()
    times, labels = [], set()
    source_stamps = []
    first_sequence = None
    last_sequence = None
    window = 'AMR Webcam - Q: quit | S: save evidence'
    try:
        with WebcamSource(config) as camera:
            started = time.monotonic()
            count = 0
            while True:
                loop_started = time.monotonic()
                packet = camera.read()
                if first_sequence is None:
                    first_sequence = packet.sequence
                    print(f'Camera OK: {camera.backend}, input={packet.frame.shape}, native={packet.original_shape}', flush=True)
                last_sequence = packet.sequence
                source_stamps.append(packet.timestamp_s)
                result = None if processor is None else processor.process_frame(packet.frame, timestamp_s=packet.timestamp_s)
                if result is not None:
                    times.append(result.processing_ms)
                    labels.update(d['label'] for d in result.detections)
                    display = result.annotated_frame.copy()
                    measured = result.observed_fps
                    text = (f'FPS observed: {measured:.1f}' if measured else 'FPS observed: warming up')
                    cv2.putText(display, text + f' | target {config.target_fps:g}', (10, 25),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
                    cv2.putText(display, f'process {result.processing_ms:.1f} ms | budget {config.budget_ms:.1f} ms',
                                (10, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
                else:
                    display = packet.frame
                count += 1
                if not args.headless:
                    cv2.imshow(window, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord('q'), ord('Q'), 27):
                        break
                    if key in (ord('s'), ord('S')) and result is not None:
                        save_evidence(packet.frame, result, datetime.now().astimezone().isoformat(timespec='milliseconds'))
                    if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                        break
                if args.max_frames and count >= args.max_frames:
                    break
                # Limit output rate only; never use this period as the real dt between frames.
                time.sleep(max(0.0, 1.0 / config.target_fps - (time.monotonic() - loop_started)))
            elapsed = time.monotonic() - started
            summary = performance_summary(times, config.target_fps)
            summary.update(status='ok', camera_only=args.check_camera, camera_frames=count,
                           labels_seen=sorted(labels), elapsed_seconds=elapsed,
                           observed_fps=((count - 1) / (source_stamps[-1] - source_stamps[0]) if count > 1 else None),
                           skipped_capture_frames=last_sequence - first_sequence + 1 - count,
                           resolution=[config.width, config.height], native_shape=list(packet.original_shape),
                           backend=camera.backend, timestamp_kind='software receipt monotonic',
                           note='Processing excludes camera/display/save/pacing; skipped capture frames are intentional latest-frame sampling.')
            print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
            if args.summary:
                args.summary.parent.mkdir(parents=True, exist_ok=True)
                args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        return 0
    finally:
        cv2.destroyAllWindows()
