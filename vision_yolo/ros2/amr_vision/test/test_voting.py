"""Chay: python -m unittest discover -s test   (khong can ROS)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from amr_vision.voting import (AMBIGUOUS, RECOGNIZED, TIMEOUT, UNKNOWN,
                               Observation, VoteConfig, decide)

CFG = VoteConfig(frames=10, timeout_s=5.0, min_frames=5, min_ratio=0.6, min_mean_conf=0.5)


class DecideTest(unittest.TestCase):
    def test_recognized(self):
        r = decide([("pallet", 0.8)] * 8 + [None, ("drum", 0.6)], CFG)
        self.assertEqual((r.status, r.label), (RECOGNIZED, "pallet"))
        self.assertAlmostEqual(r.confidence, 0.8)
        self.assertEqual(r.votes, {"pallet": 8, "drum": 1})

    def test_no_detection_is_unknown(self):
        self.assertEqual(decide([None] * 10, CFG).status, UNKNOWN)

    def test_mostly_empty_is_unknown(self):
        self.assertEqual(decide([("drum", 0.9)] * 3 + [None] * 7, CFG).status, UNKNOWN)

    def test_split_is_ambiguous(self):
        r = decide([("drum", 0.9)] * 5 + [("pallet", 0.9)] * 4 + [None], CFG)
        self.assertEqual(r.status, AMBIGUOUS)
        self.assertIsNone(r.label)

    def test_tie_is_ambiguous(self):
        self.assertEqual(decide([("a", 0.9)] * 5 + [("b", 0.9)] * 5, CFG).status, AMBIGUOUS)

    def test_low_confidence_is_unknown(self):
        cfg = VoteConfig(min_mean_conf=0.7)
        self.assertEqual(decide([("drum", 0.55)] * 10, cfg).status, UNKNOWN)

    def test_timeout_with_few_frames(self):
        self.assertEqual(decide([("drum", 0.9)] * 3, CFG, timed_out=True).status, TIMEOUT)

    def test_timeout_with_enough_frames_still_decides(self):
        r = decide([("drum", 0.9)] * 6, CFG, timed_out=True)
        self.assertEqual((r.status, r.label), (RECOGNIZED, "drum"))


class ObservationTest(unittest.TestCase):
    def test_takes_best_detection_per_frame_and_finishes(self):
        obs = Observation(CFG, started_at=100.0)
        for i in range(10):
            self.assertIsNone(obs.poll(100.0 + i * 0.1))
            obs.add_frame([("drum", 0.4), ("pallet", 0.9)])
        r = obs.poll(101.0)
        self.assertEqual((r.status, r.label, r.frames_used), (RECOGNIZED, "pallet", 10))

    def test_timeout_without_frames(self):
        obs = Observation(CFG, started_at=0.0)
        self.assertIsNone(obs.poll(4.9))
        r = obs.poll(5.0)
        self.assertEqual((r.status, r.frames_used), (TIMEOUT, 0))

    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            Observation(VoteConfig(frames=3, min_frames=5), 0.0)


if __name__ == "__main__":
    unittest.main()
