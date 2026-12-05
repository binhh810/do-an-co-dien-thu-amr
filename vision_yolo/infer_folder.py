"""Nhận diện tất cả ảnh trong thư mục bằng checkpoint Ultralytics YOLO."""
import argparse
import csv
from pathlib import Path
import sys

import cv2
import numpy as np
from ultralytics import YOLO

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff', '.webp'}


def main():
    parser = argparse.ArgumentParser(description='Nhận diện ảnh trong thư mục bằng YOLO.')
    parser.add_argument('input', type=Path, help='Thư mục chứa ảnh')
    parser.add_argument('--model', type=Path, default=Path(__file__).resolve().parent / 'models' / 'best2.pt')
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'outputs' / 'infer_folder')
    parser.add_argument('--conf', type=float, default=0.25, help='Ngưỡng confidence (mặc định 0.25)')
    parser.add_argument('--imgsz', type=int, default=640, help='Kích thước suy luận (mặc định 640)')
    parser.add_argument('--device', default='cpu', help='cpu hoặc chỉ số GPU, ví dụ 0')
    parser.add_argument('--recursive', action='store_true', help='Tìm ảnh trong cả thư mục con')
    args = parser.parse_args()
    source, output, model_path = args.input.resolve(), args.output.resolve(), args.model.resolve()
    if not source.is_dir() or not model_path.is_file():
        parser.error('Thư mục ảnh hoặc file model không tồn tại.')
    if output == source or output in source.parents:
        parser.error('Thư mục kết quả phải khác và không chứa thư mục ảnh đầu vào.')
    if not 0 <= args.conf <= 1 or args.imgsz <= 0:
        parser.error('--conf phải từ 0 đến 1 và --imgsz phải lớn hơn 0.')
    paths = sorted(p for p in (source.rglob('*') if args.recursive else source.iterdir())
                   if p.is_file() and p.suffix.lower() in EXTENSIONS and output not in p.resolve().parents)
    if not paths:
        print('Không tìm thấy ảnh trong thư mục đầu vào.', file=sys.stderr)
        return 1
    model = YOLO(str(model_path))
    output.mkdir(parents=True, exist_ok=True)
    count = failures = 0
    with (output / 'detections.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['image', 'class_id', 'label', 'confidence', 'x1', 'y1', 'x2', 'y2'])
        for index, path in enumerate(paths, 1):
            relative = path.relative_to(source)
            try:
                frame = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    raise ValueError('Không đọc được ảnh')
                result = model.predict(frame, conf=args.conf, imgsz=args.imgsz, device=args.device, verbose=False)[0]
                if result.boxes is None:
                    raise ValueError('Model không trả bounding box; cần checkpoint phát hiện vật thể')
                for box in result.boxes:
                    class_id = int(box.cls.item())
                    coords = box.xyxy[0].tolist()
                    writer.writerow([str(relative), class_id, result.names[class_id], f'{box.conf.item():.4f}', *[f'{v:.2f}' for v in coords]])
                    count += 1
                target = output / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                ok, encoded = cv2.imencode(target.suffix, result.plot())
                if not ok:
                    raise ValueError('Không mã hóa được ảnh kết quả')
                encoded.tofile(str(target))
                print(f'[{index}/{len(paths)}] {relative}: {len(result.boxes)} vật thể')
            except Exception as exc:
                failures += 1
                print(f'Lỗi {relative}: {exc}', file=sys.stderr)
    print(f'Hoàn tất: {len(paths)-failures}/{len(paths)} ảnh, {count} detection. Kết quả: {output}')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
