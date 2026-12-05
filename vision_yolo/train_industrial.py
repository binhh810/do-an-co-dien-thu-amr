"""Validate an exported dataset; training starts only with explicit --run."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path

from src.dataset_io import IMAGE_SUFFIXES, ROOT, file_hash, parse_labels, read_classes, taxonomy_hash


def validate_export(dataset, classes):
    import yaml
    dataset = Path(dataset).resolve()
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8-sig"))
    settings = yaml.safe_load((dataset / "data.yaml").read_text(encoding="utf-8-sig"))
    if manifest.get("taxonomy_sha256") != taxonomy_hash(classes):
        raise ValueError("Class mapping changed since export; prepare a new dataset")
    if settings.get("names") != {c["id"]: c["name"] for c in classes}:
        raise ValueError("data.yaml class names do not match the class configuration")
    if Path(settings.get("path", "")).resolve() != dataset:
        raise ValueError("data.yaml points to a different dataset location; prepare a new export here")
    for split in ("train", "val", "test"):
        if settings.get(split) != f"images/{split}":
            raise ValueError(f"Unexpected {split} path in data.yaml")
    groups = {}
    counts = defaultdict(int)
    present = defaultdict(set)
    seen_images = set()
    expected_images = set()
    expected_labels = set()
    for record in manifest.get("records", []):
        split, session = record["split"], record["session"]
        if split not in ("train", "val", "test"):
            raise ValueError("Invalid split in manifest")
        if session in groups and groups[session] != split:
            raise ValueError("A collection session appears in multiple splits")
        if manifest.get("sessions", {}).get(session) != split:
            raise ValueError("Session assignment disagrees with the manifest")
        groups[session] = split
        checked = {}
        for key in ("image", "label"):
            path = (dataset / record[key]).resolve()
            path.relative_to(dataset / ("images" if key == "image" else "labels") / split)
            if file_hash(path) != record[f"{key}_sha256"]:
                raise ValueError(f"Exported {key} changed after preparation: {path.name}")
            checked[key] = path
        expected_images.add(checked["image"])
        expected_labels.add(checked["label"])
        if record["image_sha256"] in seen_images:
            raise ValueError("Duplicate image content in export")
        seen_images.add(record["image_sha256"])
        present[split].update(c for c, *_ in parse_labels(checked["label"].read_text(encoding="utf-8-sig"), len(classes)))
        counts[split] += 1
    actual_images = {p.resolve() for p in (dataset / "images").rglob("*")
                     if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES}
    actual_labels = {p.resolve() for p in (dataset / "labels").rglob("*.txt") if p.is_file()}
    if actual_images != expected_images or actual_labels != expected_labels:
        raise ValueError("Images or labels were added/removed after export; prepare a new dataset")
    for split in ("train", "val", "test"):
        if present[split] != set(range(len(classes))):
            raise ValueError(f"{split} does not cover every target class")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, help="Prepared export directory containing data.yaml")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--run", action="store_true", help="Actually train; omitted means validation only")
    args = parser.parse_args()
    if min(args.epochs, args.imgsz, args.batch) <= 0:
        parser.error("epochs, imgsz and batch must be positive")
    if args.dataset is None:
        print("Chưa chọn bộ dữ liệu. Thu ảnh thật, gán nhãn, chạy dataset_pipeline.py prepare trước.")
        print("Ví dụ: python train_industrial.py --dataset datasets/prepared/TEN_BO_DU_LIEU")
        if args.run:
            return 1
        print("Không bắt đầu huấn luyện.")
        return 0
    counts = validate_export(args.dataset, read_classes())
    print(json.dumps({"validated_images": counts, "epochs": args.epochs, "imgsz": args.imgsz,
                      "device": args.device, "training_requested": args.run}, ensure_ascii=False, indent=2))
    if not args.run:
        print("Chỉ kiểm tra. Thêm --run khi đã đánh giá chất lượng và sẵn sàng huấn luyện.")
        return 0
    import os
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / '.config'))
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT / '.cache' / 'matplotlib'))
    from ultralytics import YOLO
    model = YOLO(str(ROOT / "models" / "yolo11n.pt"))
    model.train(data=str(args.dataset.resolve() / "data.yaml"), epochs=args.epochs,
                imgsz=args.imgsz, batch=args.batch, device=args.device, workers=0, amp=False,
                project=str(ROOT / "runs"), name="industrial_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError) as error:
        raise SystemExit(str(error))
