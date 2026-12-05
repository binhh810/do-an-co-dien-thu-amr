"""OpenCV webcam adapter; no detection. Replace this adapter for CSI later."""

from dataclasses import dataclass
import sys
import threading
import time

import cv2
import numpy as np


def normalize_bgr(frame, width, height, *, allow_resize):
    if not isinstance(frame, np.ndarray) or frame.dtype != np.uint8:
        raise TypeError('Camera must produce uint8 numpy images')
    if frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError('Camera adapter must convert native format to 3-channel BGR')
    if frame.shape[:2] != (height, width):
        if not allow_resize:
            raise ValueError(f'Camera returned {frame.shape}; requested {(height, width, 3)}')
        return cv2.resize(frame, (width, height), interpolation=cv2.INTER_LINEAR)
    return np.ascontiguousarray(frame)


def open_camera(index, cv2_module, width, height):
    """Compatibility helper also used by the manual dataset collector."""
    backends = ([('DirectShow', cv2_module.CAP_DSHOW), ('MediaFoundation', cv2_module.CAP_MSMF)]
                if sys.platform == 'win32' else [('Auto', cv2_module.CAP_ANY)])
    for name, backend in backends:
        capture = cv2_module.VideoCapture(index, backend)
        if capture.isOpened():
            capture.set(cv2_module.CAP_PROP_FRAME_WIDTH, width)
            capture.set(cv2_module.CAP_PROP_FRAME_HEIGHT, height)
            capture.set(cv2_module.CAP_PROP_BUFFERSIZE, 1)
            for _ in range(10):
                ok, frame = capture.read()
                if ok and frame is not None and frame.size:
                    return capture, frame, name
                time.sleep(0.05)
        capture.release()
    raise RuntimeError('Cannot read webcam. Close other camera apps; check index/shutter/access.')


@dataclass
class CameraFrame:
    frame: np.ndarray
    timestamp_s: float
    sequence: int
    original_shape: tuple


class WebcamSource:
    """One-slot buffer: consume latest frames instead of accumulating a queue."""

    def __init__(self, config):
        self.config = config
        self.condition = threading.Condition()
        self.stop_event = threading.Event()
        self.latest = None
        self.last_sequence = 0
        self.error = None
        self.backend = ''
        self.thread = None

    def start(self):
        if self.thread is not None:
            raise RuntimeError('Source already started')
        self.thread = threading.Thread(target=self._capture, name='amr-webcam', daemon=True)
        self.thread.start()
        return self

    def _capture(self):
        capture = None
        try:
            capture, frame, self.backend = open_camera(self.config.source, cv2, self.config.width, self.config.height)
            sequence = 0
            while not self.stop_event.is_set():
                stamp = time.monotonic()  # Software receipt time, not hardware exposure time.
                shape = frame.shape
                normalized = normalize_bgr(frame, self.config.width, self.config.height,
                                           allow_resize=self.config.resize_source)
                sequence += 1
                with self.condition:
                    self.latest = CameraFrame(normalized, stamp, sequence, shape)
                    self.condition.notify_all()
                ok, frame = capture.read()
                if not ok or frame is None:
                    raise RuntimeError('Webcam stopped supplying frames')
        except Exception as error:
            with self.condition:
                self.error = error
                self.condition.notify_all()
        finally:
            if capture is not None:
                capture.release()

    def read(self):
        with self.condition:
            ready = self.condition.wait_for(
                lambda: self.error is not None or (self.latest is not None and self.latest.sequence > self.last_sequence),
                timeout=self.config.camera_timeout_s)
            if self.error is not None:
                raise RuntimeError(str(self.error)) from self.error
            if not ready:
                raise TimeoutError('No new webcam frame before camera_timeout_s')
            self.last_sequence = self.latest.sequence
            return self.latest

    def close(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=self.config.camera_timeout_s)
            if self.thread.is_alive():
                raise RuntimeError('Camera read is blocked; capture thread did not stop in time')

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.close()
