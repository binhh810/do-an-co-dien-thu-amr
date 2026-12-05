"""Reviewed YOLO annotations and collection sessions, independent of the GUI."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def read_classes(path=ROOT / "config" / "industrial_classes.json"):
    classes = json.loads(Path(path).read_text(encoding="utf-8-sig"))["classes"]
    if not classes or [c["id"] for c in classes] != list(range(len(classes))):
        raise ValueError("Class IDs must be consecutive from 0")
    names = [c["name"] for c in classes]
    if len(set(names)) != len(names) or any(not re.fullmatch(r"[a-z][a-z0-9_]*", n) for n in names):
        raise ValueError("Class names must be unique lowercase identifiers")
    return classes


def taxonomy_hash(classes):
    canonical = [(c["id"], c["name"]) for c in classes]
    return hashlib.sha256(json.dumps(canonical).encode("utf-8")).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def list_images(raw):
    return sorted(p for p in Path(raw).rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)


def label_paths(image, raw, annotations):
    relative = Path(image).resolve().relative_to(Path(raw).resolve())
    if len(relative.parts) < 2:
        raise ValueError("Put images in a collection session folder under datasets/raw")
    label = Path(annotations) / relative.with_suffix(".txt")
    review = label.with_suffix(".review.json")
    return label, review, relative.parts[0]


def parse_labels(text, class_count):
    boxes = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 5 or not fields[0].isdigit():
            raise ValueError(f"Line {line_number}: require class_id x_center y_center width height")
        class_id = int(fields[0])
        x, y, width, height = map(float, fields[1:])
        if not 0 <= class_id < class_count or not all(math.isfinite(v) for v in (x, y, width, height)):
            raise ValueError(f"Line {line_number}: invalid class or non-finite coordinates")
        if not (0 < width <= 1 and 0 < height <= 1):
            raise ValueError(f"Line {line_number}: box size must be normalized and positive")
        if min(x - width / 2, y - height / 2) < -1e-6 or max(x + width / 2, y + height / 2) > 1 + 1e-6:
            raise ValueError(f"Line {line_number}: box extends outside the image")
        boxes.append((class_id, x, y, width, height))
    return boxes


def write_annotation(image, raw, annotations, boxes, classes, *, background=False):
    if background and boxes:
        raise ValueError("Background image must have no target bounding boxes")
    if not boxes and not background:
        raise ValueError("Draw all target objects, or explicitly mark this as a background image")
    label, review, session = label_paths(image, raw, annotations)
    text = "".join(f"{int(c)} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in boxes)
    parsed = parse_labels(text, len(classes))
    label.parent.mkdir(parents=True, exist_ok=True)
    label.write_text(text, encoding="utf-8")
    review.write_text(json.dumps({
        "reviewed": True, "background": background,
        "session": session, "image_sha256": file_hash(image),
        "label_sha256": file_hash(label), "taxonomy_sha256": taxonomy_hash(classes),
        "object_count": len(parsed),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return label


def inspect_dataset(raw, annotations, classes):
    images = list_images(raw)
    records, errors, pending = [], [], []
    used_keys = {}
    for image in images:
        try:
            label, review_path, session = label_paths(image, raw, annotations)
            key = label.resolve()
            if key in used_keys:
                raise ValueError(f"Same annotation filename as {used_keys[key].name}; rename one image")
            used_keys[key] = image
            if not label.is_file() or not review_path.is_file():
                pending.append(str(image))
                continue
            review = json.loads(review_path.read_text(encoding="utf-8-sig"))
            if not review.get("reviewed"):
                pending.append(str(image))
                continue
            if review.get("taxonomy_sha256") != taxonomy_hash(classes):
                raise ValueError("Class mapping changed; review and save the annotation again")
            image_digest = file_hash(image)
            if review.get("image_sha256") != image_digest or review.get("label_sha256") != file_hash(label):
                raise ValueError("Image or label changed since review; review and save again")
            from PIL import Image
            with Image.open(image) as picture:
                picture.verify()
            boxes = parse_labels(label.read_text(encoding="utf-8-sig"), len(classes))
            if not boxes and not review.get("background"):
                raise ValueError("Empty annotation was not explicitly reviewed as background")
            if boxes and review.get("background"):
                raise ValueError("Background review conflicts with target boxes")
            records.append({"image": image, "label": label, "session": session,
                            "boxes": boxes, "image_sha256": image_digest})
        except (ValueError, OSError, KeyError, TypeError) as error:
            errors.append(f"{image}: {error}")
    return {"total_images": len(images), "records": records, "pending": pending, "errors": errors}
