"""Checks for data leakage, reviewed negatives, stale labels and normalized boxes."""

import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from dataset_pipeline import prepare
from src.dataset_io import ROOT, inspect_dataset, parse_labels, read_classes, write_annotation
from train_industrial import validate_export


class DatasetTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "logs").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="dataset_test_", dir=ROOT / "logs")
        self.base = Path(self.temp.name).resolve()
        self.assertTrue(self.base.is_relative_to((ROOT / "logs").resolve()))
        self.addCleanup(self.temp.cleanup)
        self.raw, self.labels = self.base / "raw", self.base / "labels"
        self.classes = read_classes()

    def image(self, group, name, color):
        path = self.raw / group / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (80, 60), color).save(path)
        return path

    def test_normalized_box_validation(self):
        self.assertEqual(parse_labels("0 0.5 0.5 1 1", 5)[0], (0, 0.5, 0.5, 1, 1))
        for invalid in ("5 0.5 0.5 0.1 0.1", "0 nan 0.5 0.1 0.1", "0 0.95 0.5 0.2 0.2"):
            with self.assertRaises(ValueError):
                parse_labels(invalid, 5)

    def test_pending_is_not_an_implicit_background(self):
        image = self.image("scene_a", "background.png", "white")
        pending = inspect_dataset(self.raw, self.labels, self.classes)
        self.assertEqual(len(pending["pending"]), 1)
        self.assertEqual(len(pending["records"]), 0)
        with self.assertRaises(ValueError):
            write_annotation(image, self.raw, self.labels, [], self.classes)
        write_annotation(image, self.raw, self.labels, [], self.classes, background=True)
        self.assertEqual(len(inspect_dataset(self.raw, self.labels, self.classes)["records"]), 1)

    def test_stale_review_is_rejected(self):
        image = self.image("scene_a", "box.png", "brown")
        label = write_annotation(image, self.raw, self.labels, [(0, .5, .5, .5, .5)], self.classes)
        label.write_text("1 0.5 0.5 0.5 0.5\n", encoding="utf-8")
        inspection = inspect_dataset(self.raw, self.labels, self.classes)
        self.assertTrue(inspection["errors"])
        self.assertFalse(inspection["records"])

    def test_insufficient_class_coverage_cannot_be_exported(self):
        for group in range(3):
            image = self.image(f"scene_{group}", "box.png", (group * 50, 80, 100))
            write_annotation(image, self.raw, self.labels, [(0, .5, .5, .5, .5)], self.classes)
        with self.assertRaisesRegex(ValueError, "covering every class"):
            prepare(self.raw, self.labels, self.base / "export", self.classes)
        self.assertFalse((self.base / "export").exists())

    def test_practice_export_is_blocked(self):
        with self.assertRaisesRegex(ValueError, "PRACTICE"):
            prepare(ROOT / "datasets" / "practice" / "raw", self.labels, self.base / "export", self.classes)

    def test_export_keeps_sessions_separate_and_checks_hashes(self):
        for group in range(3):
            for class_id in range(5):
                image = self.image(f"scene_{group}", f"object_{class_id}.png", (group * 50, class_id * 40, 100))
                write_annotation(image, self.raw, self.labels, [(class_id, .5, .5, .5, .5)], self.classes)
        destination = prepare(self.raw, self.labels, self.base / "export", self.classes)
        self.assertEqual(validate_export(destination, self.classes), {"train": 5, "val": 5, "test": 5})
        manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
        assignments = {}
        for record in manifest["records"]:
            assignments.setdefault(record["session"], set()).add(record["split"])
        self.assertTrue(all(len(splits) == 1 for splits in assignments.values()))
        with self.assertRaises(ValueError):
            prepare(self.raw, self.labels, destination, self.classes)
        changed_label = destination / manifest["records"][0]["label"]
        changed_label.write_text("", encoding="utf-8")
        with self.assertRaises(ValueError):
            validate_export(destination, self.classes)

    def test_untracked_images_cannot_enter_training(self):
        for group in range(3):
            for class_id in range(5):
                image = self.image(f"scene_{group}", f"object_{class_id}.png", (group * 50, class_id * 40, 100))
                write_annotation(image, self.raw, self.labels, [(class_id, .5, .5, .5, .5)], self.classes)
        destination = prepare(self.raw, self.labels, self.base / "export", self.classes)
        Image.new("RGB", (80, 60), "red").save(destination / "images" / "train" / "not_reviewed.png")
        with self.assertRaisesRegex(ValueError, "added/removed"):
            validate_export(destination, self.classes)


if __name__ == "__main__":
    unittest.main()
