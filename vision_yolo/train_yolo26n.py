"""Train YOLO26n detection on the local Roboflow db_dataset export."""
from pathlib import Path
import argparse
import sys

import yaml

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(__file__).resolve().parent
IMAGES = {'.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tif', '.tiff'}


def main():
    parser = argparse.ArgumentParser(description='Train YOLO26n on db_dataset.')
    parser.add_argument('--dataset', type=Path, default=ROOT / 'db_dataset')
    parser.add_argument('--model', default='yolo26n.pt', help='Pretrained YOLO26n weights or local path')
    parser.add_argument('--epochs', type=int, default=100)
    parser.add_argument('--imgsz', type=int, default=640)
    parser.add_argument('--batch', type=int, default=8)
    parser.add_argument('--device', default=None, help='cpu, 0, etc.; default chooses GPU if available')
    parser.add_argument('--workers', type=int, default=0)
    parser.add_argument('--check', action='store_true', help='Check paths and dataset counts without training')
    args = parser.parse_args()
    if min(args.epochs, args.imgsz, args.batch) <= 0 or args.workers < 0:
        parser.error('epochs, imgsz, batch must be positive; workers must be nonnegative')
    dataset = args.dataset.resolve()
    yaml_path = dataset / 'data.yaml'
    if not yaml_path.is_file():
        parser.error(f'Không tìm thấy {yaml_path}')
    config = yaml.safe_load(yaml_path.read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict) or not isinstance(config.get('names'), (list, dict)):
        parser.error('data.yaml phải chứa danh sách names hợp lệ')
    names = config['names']
    if config.get('nc', len(names)) != len(names):
        parser.error('nc không khớp số lượng names')
    # Roboflow paths in this export refer to siblings; use the actual dataset subdirectories.
    resolved = {}
    for key, directory in [('train', 'train'), ('val', 'valid'), ('test', 'test')]:
        image_dir = dataset / directory / 'images'
        label_dir = dataset / directory / 'labels'
        if key == 'test' and not image_dir.exists():
            continue
        if not image_dir.is_dir() or not label_dir.is_dir():
            parser.error(f'Thiếu thư mục images hoặc labels trong {dataset / directory}')
        images = [p for p in image_dir.rglob('*') if p.is_file() and p.suffix.lower() in IMAGES]
        labels = list(label_dir.rglob('*.txt'))
        print(f'{key}: {len(images)} ảnh, {len(labels)} file nhãn')
        if key in ('train', 'val') and not images:
            parser.error(f'Tập {key} không có ảnh')
        resolved[key] = image_dir.as_posix()
    print('Lớp:', names)
    if args.check:
        return 0
    from ultralytics import YOLO
    from datetime import datetime
    run_dir = ROOT / 'runs' / 'detect' / ('db_yolo26n_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    run_dir.mkdir(parents=True, exist_ok=False)
    generated = {'path': dataset.as_posix(), **resolved, 'nc': len(names), 'names': names}
    generated_yaml = run_dir / 'dataset_resolved.yaml'
    generated_yaml.write_text(yaml.safe_dump(generated, allow_unicode=True, sort_keys=False), encoding='utf-8')
    model = YOLO(args.model, task='detect')
    options = dict(data=str(generated_yaml), epochs=args.epochs, imgsz=args.imgsz,
                   batch=args.batch, workers=args.workers, project=str(run_dir), name='train', exist_ok=False)
    if args.device is not None:
        options['device'] = args.device
    model.train(**options)
    print(f'Kết quả: {run_dir / "train"}; trọng số tốt nhất: {run_dir / "train" / "weights" / "best.pt"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
