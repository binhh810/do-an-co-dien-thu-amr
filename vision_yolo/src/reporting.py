"""Explicit evidence saves and measured performance, outside process_frame."""

import csv
from datetime import datetime
import json

import cv2
import numpy as np

from .vision_config import ROOT


def performance_summary(durations_ms, target_fps):
    values = np.asarray(durations_ms, dtype=float)
    if not values.size:
        return {'frames': 0, 'target_fps': target_fps}
    budget = 1000.0 / target_fps
    mean, p95 = float(values.mean()), float(np.percentile(values, 95))
    return {'frames': len(values), 'target_fps': target_fps, 'budget_ms': budget,
            'mean_processing_ms': mean, 'p50_processing_ms': float(np.median(values)),
            'p95_processing_ms': p95, 'max_processing_ms': float(values.max()),
            'processing_capacity_fps': 1000.0 / mean if mean > 0 else None,
            'frames_over_budget': int((values > budget).sum()), 'p95_meets_budget': p95 <= budget}


def save_evidence(frame, result, captured_at):
    directory = ROOT / 'outputs'
    directory.mkdir(parents=True, exist_ok=True)
    event_id = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    paths = {}
    for suffix, image in [('raw', frame), ('annotated', result.annotated_frame)]:
        path = directory / f'{event_id}_{suffix}.jpg'
        ok, encoded = cv2.imencode('.jpg', image)
        if not ok:
            raise RuntimeError('Failed to encode evidence image')
        path.write_bytes(encoded.tobytes())
        paths[suffix] = str(path)
    metadata = result.metadata()
    metadata.update(event_id=event_id, captured_at_local=captured_at, images=paths)
    (directory / f'{event_id}.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    report = directory / 'detections.csv'
    needs_header = not report.exists() or report.stat().st_size == 0
    fields = ['event_id', 'captured_at_local', 'label', 'confidence', 'bbox_xyxy_pixels', 'image']
    with report.open('a', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        if needs_header:
            writer.writeheader()
        for item in result.detections or [{'label': 'no_detection', 'confidence': '', 'bbox_xyxy_pixels': []}]:
            writer.writerow(dict(event_id=event_id, captured_at_local=captured_at, label=item['label'],
                                 confidence=item['confidence'], bbox_xyxy_pixels=json.dumps(item['bbox_xyxy_pixels']),
                                 image=paths['annotated']))
    print(f'Saved evidence: {directory / (event_id + ".json")}', flush=True)
