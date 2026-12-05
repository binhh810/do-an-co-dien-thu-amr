"""Điểm khởi động của dự án. Mở cấu hình Webcam trong Run and Debug rồi nhấn F5."""

import sys

from src.webcam_detect import main


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Stopped.", flush=True)
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1)
