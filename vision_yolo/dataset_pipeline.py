"""Inspect reviewed data and export YOLO splits by collection session."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import shutil

from src.dataset_io import ROOT, file_hash, inspect_dataset, read_classes, taxonomy_hash


def describe(inspection, classes):
    counts = Counter(c for record in inspection["records"] for c, *_ in record["boxes"])
    return {
        "total_images": inspection["total_images"],
        "reviewed_images": len(inspection["records"]),
        "pending_images": len(inspection["pending"]),
        "reviewed_sessions": len({r["session"] for r in inspection["records"]}),
        "objects_per_class": {c["name"]: counts[c["id"]] for c in classes},
        "errors": inspection["errors"],
    }


def assign_sessions(records, class_count, seed=42):
    groups = sorted({r["session"] for r in records})
    if len(groups) < 3:
        raise ValueError("Need at least 3 distinct scene sessions for train, validation and test")
    n_test = max(1, round(len(groups) * 0.15))
    n_val = max(1, round(len(groups) * 0.15))
    needed = set(range(class_count))
    for attempt in range(1000):
        ordered = groups.copy()
        random.Random(seed + attempt).shuffle(ordered)
        mapping = {g: "test" if i < n_test else "val" if i < n_test + n_val else "train"
                   for i, g in enumerate(ordered)}
        present = {name: set() for name in ("train", "val", "test")}
        for record in records:
            present[mapping[record["session"]]].update(c for c, *_ in record["boxes"])
        if all(present[name] == needed for name in present):
            return mapping
    raise ValueError(
        "Cannot keep sessions separate while covering every class in train/val/test. "
        "Collect each target class in several genuinely different scene sessions."
    )


def prepare(raw, annotations, destination, classes, seed=42):
    if Path(raw).resolve().is_relative_to((ROOT / "datasets" / "practice").resolve()):
        raise ValueError("PRACTICE images must not be exported as real training data")
    inspection = inspect_dataset(raw, annotations, classes)
    if inspection["errors"]:
        raise ValueError("Fix annotation errors before export:\n" + "\n".join(inspection["errors"][:10]))
    records = inspection["records"]
    if not records:
        raise ValueError("No reviewed images. Capture and label real objects first.")
    seen = set()
    for record in records:
        if record["image_sha256"] in seen:
            raise ValueError("Duplicate image content detected; remove duplicates from the selected dataset")
        seen.add(record["image_sha256"])
    mapping = assign_sessions(records, len(classes), seed)
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError("Export directory already exists; choose a new directory to preserve prior data")
    destination.mkdir(parents=True)
    manifest_records = []
    for split in ("train", "val", "test"):
        (destination / "images" / split).mkdir(parents=True)
        (destination / "labels" / split).mkdir(parents=True)
    for record in records:
        split = mapping[record["session"]]
        relative = record["image"].resolve().relative_to(Path(raw).resolve()).as_posix()
        prefix = hashlib.sha256(relative.encode("utf-8")).hexdigest()[:16]
        image_out = destination / "images" / split / (prefix + record["image"].suffix.lower())
        label_out = destination / "labels" / split / (prefix + ".txt")
        shutil.copy2(record["image"], image_out)
        shutil.copy2(record["label"], label_out)
        manifest_records.append({
            "source_image": relative, "session": record["session"], "split": split,
            "image": image_out.relative_to(destination).as_posix(),
            "label": label_out.relative_to(destination).as_posix(),
            "image_sha256": file_hash(image_out), "label_sha256": file_hash(label_out),
        })
    import yaml
    (destination / "data.yaml").write_text(yaml.safe_dump({
        "path": str(destination), "train": "images/train", "val": "images/val", "test": "images/test",
        "names": {c["id"]: c["name"] for c in classes},
    }, allow_unicode=True, sort_keys=False), encoding="utf-8")
    manifest = {"created_at": datetime.now().astimezone().isoformat(),
                "taxonomy_sha256": taxonomy_hash(classes), "sessions": mapping,
                "pending_images_excluded": len(inspection["pending"]), "records": manifest_records}
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "prepare"])
    parser.add_argument("--raw", type=Path, default=ROOT / "datasets" / "raw")
    parser.add_argument("--annotations", type=Path, default=ROOT / "datasets" / "annotations")
    parser.add_argument("--classes", type=Path, default=ROOT / "config" / "industrial_classes.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    classes = read_classes(args.classes)
    report = inspect_dataset(args.raw, args.annotations, classes)
    print(json.dumps(describe(report, classes), ensure_ascii=False, indent=2))
    if args.command == "prepare":
        output = args.output or ROOT / "datasets" / "prepared" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        print("Prepared dataset:", prepare(args.raw, args.annotations, output, classes, args.seed))
    elif report["errors"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))
