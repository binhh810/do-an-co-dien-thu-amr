"""Observable input/output contracts, ROI geometry and real-time timing."""

from dataclasses import replace
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from src.camera_source import CameraFrame, WebcamSource, normalize_bgr
from src.frame_processor import FrameProcessor
from src.reporting import performance_summary, save_evidence
from src.vision_config import ROOT, VisionConfig


class Backend:
    def __init__(self, detections=()):
        self.items = list(detections)
        self.last = None

    def predict(self, frame):
        self.last = frame.copy()
        return self.items


def detection(box, score=.9):
    return dict(class_id=0, label='cardboard_box', confidence=score, bbox_xyxy_pixels=box)


class FrameProcessorTests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((480, 640, 3), dtype=np.uint8)
        self.config = VisionConfig(draw_labels=False, draw_roi=False)

    def test_strict_input_contract(self):
        processor = FrameProcessor(self.config, backend=Backend())
        for invalid in (None, self.image.astype(np.float32), self.image[:, :, 0],
                        np.zeros((480, 640, 4), np.uint8), np.zeros((640, 480, 3), np.uint8)):
            with self.subTest(shape=getattr(invalid, 'shape', None)):
                with self.assertRaises((ValueError, TypeError)):
                    processor.process_frame(invalid)

    def test_bgr_is_preserved_and_input_is_not_modified(self):
        self.image[:] = (11, 22, 233)  # B, G, R must arrive in exactly this order.
        original = self.image.copy()
        backend = Backend([detection([20, 30, 100, 140])])
        result = FrameProcessor(self.config, backend=backend).process_frame(self.image)
        np.testing.assert_array_equal(backend.last, original)
        np.testing.assert_array_equal(self.image, original)
        self.assertFalse(np.shares_memory(self.image, result.annotated_frame))
        self.assertEqual(result.annotated_frame.shape, (480, 640, 3))
        self.assertEqual(result.annotated_frame.dtype, np.uint8)

    def test_roi_crop_and_full_image_coordinate_mapping(self):
        backend = Backend([detection([-5, 10, 200, 90])])
        config = replace(self.config, roi=(100, 200, 150, 100))
        result = FrameProcessor(config, backend=backend).process_frame(self.image)
        self.assertEqual(backend.last.shape, (100, 150, 3))
        self.assertEqual(result.detections[0]['bbox_xyxy_pixels'], [100, 210, 250, 290])

    def test_detection_thresholds_and_invalid_boxes(self):
        backend = Backend([detection([1, 1, 30, 30], .49), detection([1, 1, 2, 2]),
                           detection([50, 50, 10, 10]), detection([1, 1, math.nan, 20]),
                           detection([50, 50, 100, 100], .8)])
        result = FrameProcessor(self.config, backend=backend).process_frame(self.image)
        self.assertEqual(len(result.detections), 1)
        self.assertEqual(result.detections[0]['confidence'], .8)

    def test_uneven_frame_gaps_use_actual_timestamps(self):
        processor = FrameProcessor(self.config, backend=Backend())
        first = processor.process_frame(self.image, timestamp_s=10.0)
        second = processor.process_frame(self.image, timestamp_s=10.1)
        third = processor.process_frame(self.image, timestamp_s=10.5)
        self.assertIsNone(first.dt_s)
        self.assertAlmostEqual(second.dt_s, .1)
        self.assertAlmostEqual(third.dt_s, .4)
        self.assertAlmostEqual(third.observed_fps, 4.0)
        self.assertNotAlmostEqual(third.dt_s, 1 / 15)

    def test_default_clock_uses_actual_arrival_times(self):
        times = iter([100.0, 100.25])
        processor = FrameProcessor(self.config, backend=Backend(), clock=lambda: next(times))
        processor.process_frame(self.image)
        result = processor.process_frame(self.image)
        self.assertAlmostEqual(result.dt_s, .25)

    def test_invalid_timestamps_are_rejected_and_new_stream_can_reset(self):
        processor = FrameProcessor(self.config, backend=Backend())
        processor.process_frame(self.image, timestamp_s=5.0)
        for stamp in (4.9, 5.0, math.nan, math.inf):
            with self.assertRaises(ValueError):
                processor.process_frame(self.image, timestamp_s=stamp)
        processor.reset_timing()
        self.assertIsNone(processor.process_frame(self.image, timestamp_s=1.0).dt_s)

    def test_warmup_does_not_create_fake_frame_intervals(self):
        processor = FrameProcessor(self.config, backend=Backend())
        processor.warmup()
        result = processor.process_frame(self.image)
        self.assertIsNone(result.dt_s)
        self.assertEqual(result.detections, [])
        self.assertFalse(result.metadata()['position_valid'])
        self.assertEqual(result.metadata()['motion_status'], 'not_estimated')

    def test_bad_configuration_fails_before_model_load(self):
        for change in (dict(roi=(600, 0, 100, 480)), dict(target_fps=0), dict(conf=1.1),
                       dict(width=True), dict(imgsz=417), dict(iou=float('nan'))):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    replace(self.config, **change)

    def test_source_normalization_is_explicit(self):
        big = np.zeros((720, 1280, 3), np.uint8)
        self.assertEqual(normalize_bgr(big, 640, 480, allow_resize=True).shape, self.image.shape)
        with self.assertRaises(ValueError):
            normalize_bgr(big, 640, 480, allow_resize=False)

    def test_latest_frame_source_releases_capture(self):
        class Capture:
            released = False
            def read(cap):
                cap.released = True
                return False, None
            def release(cap):
                cap.released = True
        cap = Capture()
        source = WebcamSource(self.config)
        with patch('src.camera_source.open_camera', return_value=(cap, self.image, 'test')):
            source.start()
            source.thread.join(timeout=2)
            source.close()
        self.assertTrue(cap.released)
        self.assertEqual(source.latest.frame.shape, self.image.shape)
        self.assertIsNotNone(source.error)

    def test_source_delivers_latest_sequence_and_refuses_duplicates(self):
        source = WebcamSource(replace(self.config, camera_timeout_s=.01))
        source.latest = CameraFrame(self.image, 10.0, 4, self.image.shape)
        packet = source.read()
        self.assertEqual(packet.sequence, 4)
        with self.assertRaises(TimeoutError):
            source.read()  # Do not reprocess the same image just to hit target FPS.

    def test_report_saves_new_result_without_changing_csv_contract(self):
        (ROOT / 'logs').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='report_test_', dir=ROOT / 'logs') as directory:
            target = Path(directory).resolve()
            self.assertTrue(target.is_relative_to((ROOT / 'logs').resolve()))
            result = FrameProcessor(self.config, backend=Backend([detection([10, 20, 40, 60])])).process_frame(self.image)
            with patch('src.reporting.ROOT', target):
                save_evidence(self.image, result, '2026-12-02T00:00:00+07:00')
            payload = json.loads(next((target / 'outputs').glob('*.json')).read_text(encoding='utf-8'))
            self.assertEqual(payload['detections'][0]['bbox_xyxy_pixels'], [10, 20, 40, 60])
            self.assertIn('dt_s', payload)
            self.assertFalse(payload['position_valid'])
            self.assertTrue(Path(payload['images']['annotated']).is_file())
            self.assertEqual((target / 'outputs/detections.csv').read_text(encoding='utf-8-sig').splitlines()[0],
                             'event_id,captured_at_local,label,confidence,bbox_xyxy_pixels,image')

    def test_budget_uses_target_and_reports_slow_frames(self):
        report = performance_summary([20, 30, 100], 15)
        self.assertAlmostEqual(report['budget_ms'], 1000 / 15)
        self.assertEqual(report['frames_over_budget'], 1)
        self.assertFalse(report['p95_meets_budget'])


if __name__ == '__main__':
    unittest.main()
