"""Local webcam collection and manual YOLO labeling. No automatic labels."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import time
import tkinter as tk
from tkinter import messagebox, ttk

import cv2
from PIL import Image, ImageTk

from src.dataset_io import ROOT, inspect_dataset, label_paths, list_images, parse_labels, read_classes, write_annotation
from src.camera_source import open_camera
from src.vision_config import VisionConfig


class DatasetTool(tk.Tk):
    def __init__(self, raw, annotations, practice=False):
        super().__init__()
        self.title("AMR Dataset Tool - Thu anh va gan nhan" + (" - PRACTICE" if practice else ""))
        self.geometry("1100x820")
        self.minsize(850, 650)
        self.raw, self.annotations = Path(raw), Path(annotations)
        self.classes = read_classes()
        self.practice = practice
        self.capture_config = VisionConfig.load()
        self.capture = None
        self.latest_frame = None
        self.session_directory = None
        self.last_save = 0.0
        self.images = []
        self.index = 0
        self.boxes = []
        self.dirty = False
        self.image = None
        self.drag_start = None
        self.drag_item = None
        self.status = tk.StringVar(value="Sẵn sàng. Ảnh chỉ lưu khi bạn nhấn nút Lưu ảnh.")
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=8)
        self.capture_tab = ttk.Frame(self.notebook, padding=10)
        self.label_tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.capture_tab, text="1. Thu ảnh thật")
        self.notebook.add(self.label_tab, text="2. Gán nhãn")
        self.build_capture_tab()
        self.build_label_tab()
        ttk.Label(self, textvariable=self.status, wraplength=1050).pack(fill="x", padx=12, pady=6)
        self.bind("<KeyPress>", self.keyboard)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_images()
        if practice:
            self.notebook.select(self.label_tab)
        self.after(50, self.update_camera)

    def report_callback_exception(self, exception, value, trace):
        messagebox.showerror("Không thực hiện được", str(value), parent=self)

    def build_capture_tab(self):
        ttk.Label(self.capture_tab, text="Thu ảnh gốc; không chạy YOLO và không tự đoán nhãn.",
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        controls = ttk.Frame(self.capture_tab)
        controls.pack(fill="x", pady=10)
        ttk.Label(controls, text="Camera:").pack(side="left")
        self.source = tk.IntVar(value=self.capture_config.source)
        ttk.Spinbox(controls, from_=0, to=5, textvariable=self.source, width=4).pack(side="left", padx=6)
        self.camera_button = ttk.Button(controls, text="Mở webcam", command=self.toggle_camera)
        self.camera_button.pack(side="left", padx=5)
        ttk.Button(controls, text="Lưu ảnh (S)", command=self.save_capture).pack(side="left", padx=5)
        ttk.Button(controls, text="Bắt đầu phiên / cảnh mới", command=self.new_session).pack(side="left", padx=5)
        ttk.Label(self.capture_tab, text="Mô tả cảnh (ghi trước khi lưu ảnh đầu tiên của phiên):").pack(anchor="w")
        self.scene_notes = tk.StringVar(value="")
        ttk.Entry(self.capture_tab, textvariable=self.scene_notes).pack(fill="x", pady=5)
        self.preview = ttk.Label(self.capture_tab, text="Chưa mở camera", anchor="center")
        self.preview.pack(fill="both", expand=True, pady=8)
        ttk.Label(self.capture_tab, wraplength=1000, text=(
            "Đổi góc nhìn, nền, ánh sáng và vật mẫu để tăng độ đa dạng. Chỉ bấm phiên mới khi đã đổi cảnh thực tế; "
            "đổi tên phiên không làm các ảnh gần giống nhau trở nên độc lập. Không thu ảnh minh họa PRACTICE làm ảnh thật."
        )).pack(fill="x")
        if self.practice:
            self.camera_button.configure(state="disabled")

    def build_label_tab(self):
        row = ttk.Frame(self.label_tab)
        row.pack(fill="x")
        ttk.Button(row, text="Nạp lại danh sách ảnh", command=self.refresh_images).pack(side="left", padx=3)
        ttk.Label(row, text="Lớp:").pack(side="left", padx=6)
        self.class_choice = ttk.Combobox(row, state="readonly", width=43,
            values=[f"{c['id'] + 1}. {c['display_name']} ({c['name']})" for c in self.classes])
        self.class_choice.current(0)
        self.class_choice.pack(side="left")
        self.background = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Ảnh nền: không có lớp mục tiêu", variable=self.background,
                        command=self.mark_dirty).pack(side="left", padx=8)
        self.image_name = ttk.Label(self.label_tab, text="Chưa có ảnh", wraplength=1000)
        self.image_name.pack(anchor="w", pady=7)
        self.canvas = tk.Canvas(self.label_tab, background="#202020", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.render_image())
        self.canvas.bind("<ButtonPress-1>", self.start_box)
        self.canvas.bind("<B1-Motion>", self.drag_box)
        self.canvas.bind("<ButtonRelease-1>", self.finish_box)
        buttons = ttk.Frame(self.label_tab)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Ảnh trước (P)", command=lambda: self.navigate(-1)).pack(side="left", padx=3)
        ttk.Button(buttons, text="Ảnh sau (N)", command=lambda: self.navigate(1)).pack(side="left", padx=3)
        ttk.Button(buttons, text="Bỏ khung cuối (U)", command=self.undo_box).pack(side="left", padx=3)
        ttk.Button(buttons, text="Lưu nhãn + xác nhận (S)", command=self.save_labels).pack(side="left", padx=3)
        ttk.Button(buttons, text="Kiểm tra dữ liệu", command=self.check_data).pack(side="left", padx=3)
        ttk.Label(self.label_tab, wraplength=1000, text=(
            "Chọn lớp rồi kéo chuột để bao sát từng vật nhìn thấy. Gán đủ mọi vật thuộc bộ lớp trong ảnh. "
            "Phím 1–5 chọn lớp. Chỉ đánh dấu ảnh nền khi chắc chắn không có bất kỳ lớp mục tiêu nào."
        )).pack(fill="x")

    def mark_dirty(self):
        self.dirty = True

    def new_session(self):
        self.session_directory = None
        self.status.set("Phiên mới sẽ được tạo ở lần Lưu ảnh tiếp theo. Hãy đổi cảnh và ghi mô tả.")

    def toggle_camera(self):
        if self.capture is not None:
            self.capture.release()
            self.capture = None
            self.camera_button.configure(text="Mở webcam")
            self.status.set("Đã dừng webcam và nhả camera.")
            return
        self.capture, self.latest_frame, backend = open_camera(
            self.source.get(), cv2, self.capture_config.width, self.capture_config.height)
        self.camera_button.configure(text="Dừng webcam")
        self.status.set(f"Webcam hoạt động: {backend}. Đặt vật mẫu vào khung hình rồi nhấn S.")

    def update_camera(self):
        if self.capture is not None:
            ok, frame = self.capture.read()
            if ok:
                self.latest_frame = frame
                picture = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                picture.thumbnail((800, 480))
                self.preview_photo = ImageTk.PhotoImage(picture)
                self.preview.configure(image=self.preview_photo, text="")
            else:
                self.toggle_camera()
                self.status.set("Webcam ngừng cấp ảnh. Kiểm tra kết nối rồi mở lại.")
        self.after(40, self.update_camera)

    def save_capture(self):
        if self.practice:
            raise ValueError("Chế độ PRACTICE không thu ảnh huấn luyện thật")
        if self.capture is None or self.latest_frame is None:
            raise ValueError("Mở webcam trước khi lưu ảnh")
        if time.monotonic() - self.last_save < 1:
            self.status.set("Chờ ít nhất 1 giây và đổi góc nhìn trước khi lưu ảnh tiếp.")
            return
        if not self.scene_notes.get().strip():
            raise ValueError("Ghi mô tả cảnh, vật mẫu và ánh sáng trước khi lưu")
        if self.session_directory is None:
            self.session_directory = self.raw / datetime.now().strftime("session_%Y%m%d_%H%M%S_%f")
            self.session_directory.mkdir(parents=True)
            (self.session_directory / "session.json").write_text(json.dumps({
                "created_at": datetime.now().astimezone().isoformat(),
                "scene_notes": self.scene_notes.get().strip(), "camera_source": self.source.get(),
                "resolution": [self.latest_frame.shape[1], self.latest_frame.shape[0]],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        path = self.session_directory / (datetime.now().strftime("image_%H%M%S_%f") + ".jpg")
        ok, encoded = cv2.imencode(".jpg", self.latest_frame)
        if not ok:
            raise RuntimeError("Không mã hóa được ảnh")
        path.write_bytes(encoded.tobytes())
        self.last_save = time.monotonic()
        self.status.set(f"Đã lưu ảnh gốc: {path.relative_to(self.raw)}. Ảnh chưa được gán nhãn.")

    def clean_to_navigate(self):
        if self.dirty:
            messagebox.showwarning("Nhãn chưa lưu", "Hãy lưu nhãn trước khi chuyển ảnh hoặc nạp lại danh sách.", parent=self)
            return False
        return True

    def refresh_images(self):
        if not self.clean_to_navigate():
            return
        self.images = list_images(self.raw)
        self.index = min(self.index, max(0, len(self.images) - 1))
        self.load_image()

    def load_image(self):
        self.boxes = []
        self.background.set(False)
        self.dirty = False
        if not self.images:
            self.image = None
            self.image_name.configure(text="Chưa có ảnh. Thu ảnh ở tab 1 rồi nhấn Nạp lại danh sách ảnh.")
            self.canvas.delete("all")
            return
        path = self.images[self.index]
        with Image.open(path) as source:
            self.image = source.convert("RGB")
        label, review, _ = label_paths(path, self.raw, self.annotations)
        if label.is_file():
            self.boxes = parse_labels(label.read_text(encoding="utf-8-sig"), len(self.classes))
        if review.is_file():
            reviewed = json.loads(review.read_text(encoding="utf-8-sig"))
            self.background.set(bool(reviewed.get("background")))
        self.image_name.configure(text=f"{self.index + 1}/{len(self.images)} — {path.relative_to(self.raw)}")
        self.render_image()
        self.status.set("Kiểm tra tất cả khung bao, sau đó nhấn Lưu nhãn + xác nhận. PRACTICE không dùng để train." if self.practice
                        else "Gán đủ các vật mục tiêu trong ảnh rồi lưu. Nhãn hiện có vẫn cần kiểm tra lại.")

    def render_image(self):
        self.canvas.delete("all")
        if self.image is None:
            return
        width, height = max(self.canvas.winfo_width(), 10), max(self.canvas.winfo_height(), 10)
        image_width, image_height = self.image.size
        scale = min(width / image_width, height / image_height)
        shown_width, shown_height = max(1, round(image_width * scale)), max(1, round(image_height * scale))
        self.offset_x, self.offset_y = (width - shown_width) / 2, (height - shown_height) / 2
        self.shown_width, self.shown_height = shown_width, shown_height
        self.annotation_photo = ImageTk.PhotoImage(self.image.resize((shown_width, shown_height)))
        self.canvas.create_image(self.offset_x, self.offset_y, image=self.annotation_photo, anchor="nw")
        colors = ["#ffcc33", "#33ddff", "#ff88dd", "#77ff88", "#ff9966"]
        for class_id, x, y, w, h in self.boxes:
            x1 = self.offset_x + (x - w / 2) * shown_width
            y1 = self.offset_y + (y - h / 2) * shown_height
            x2 = x1 + w * shown_width
            y2 = y1 + h * shown_height
            color = colors[class_id % len(colors)]
            self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=3)
            self.canvas.create_text(x1 + 3, y1 + 3, text=self.classes[class_id]["name"], anchor="nw",
                                    fill=color, font=("Segoe UI", 11, "bold"))

    def normalized_point(self, event):
        return (min(1, max(0, (event.x - self.offset_x) / self.shown_width)),
                min(1, max(0, (event.y - self.offset_y) / self.shown_height)))

    def start_box(self, event):
        if self.image is None:
            return
        self.canvas.focus_set()
        self.drag_start = self.normalized_point(event)
        self.drag_item = self.canvas.create_rectangle(event.x, event.y, event.x, event.y, outline="white", width=2)

    def drag_box(self, event):
        if self.drag_start is not None:
            x, y = self.drag_start
            self.canvas.coords(self.drag_item, self.offset_x + x * self.shown_width,
                               self.offset_y + y * self.shown_height, event.x, event.y)

    def finish_box(self, event):
        if self.drag_start is None:
            return
        x1, y1 = self.drag_start
        x2, y2 = self.normalized_point(event)
        self.drag_start = None
        if abs(x2 - x1) * self.image.width >= 3 and abs(y2 - y1) * self.image.height >= 3:
            self.boxes.append((self.class_choice.current(), (x1 + x2) / 2, (y1 + y2) / 2,
                               abs(x2 - x1), abs(y2 - y1)))
            self.background.set(False)
            self.dirty = True
        self.render_image()

    def undo_box(self):
        if self.boxes:
            self.boxes.pop()
            self.dirty = True
            self.render_image()

    def save_labels(self):
        if not self.images:
            raise ValueError("Chưa có ảnh để gán nhãn")
        label = write_annotation(self.images[self.index], self.raw, self.annotations, self.boxes,
                                 self.classes, background=self.background.get())
        self.dirty = False
        self.status.set(f"Đã lưu {len(self.boxes)} khung và xác nhận: {label.name}" +
                        (" — PRACTICE, không thuộc bộ dữ liệu thật." if self.practice else ""))

    def navigate(self, step):
        if self.clean_to_navigate() and self.images:
            self.index = min(max(0, self.index + step), len(self.images) - 1)
            self.load_image()

    def check_data(self):
        report = inspect_dataset(self.raw, self.annotations, self.classes)
        counts = {c["name"]: 0 for c in self.classes}
        for record in report["records"]:
            for class_id, *_ in record["boxes"]:
                counts[self.classes[class_id]["name"]] += 1
        text = (f"Tổng ảnh: {report['total_images']}\nĐã duyệt: {len(report['records'])}\n"
                f"Chưa duyệt: {len(report['pending'])}\nLỗi: {len(report['errors'])}\n\n" +
                "\n".join(f"{name}: {count} vật" for name, count in counts.items()))
        if report["errors"]:
            text += "\n\n" + "\n".join(report["errors"][:3])
        messagebox.showinfo("Thống kê PRACTICE" if self.practice else "Thống kê dữ liệu thật", text, parent=self)

    def keyboard(self, event):
        if isinstance(event.widget, (ttk.Entry, ttk.Combobox, ttk.Spinbox)):
            return
        key = event.keysym.lower()
        if self.notebook.index(self.notebook.select()) == 0:
            if key == "s":
                self.save_capture()
        else:
            if key in "12345" and len(key) == 1 and int(key) <= len(self.classes):
                self.class_choice.current(int(key) - 1)
            elif key == "s":
                self.save_labels()
            elif key == "n":
                self.navigate(1)
            elif key == "p":
                self.navigate(-1)
            elif key == "u":
                self.undo_box()

    def close(self):
        if self.dirty and not messagebox.askyesno("Nhãn chưa lưu", "Đóng cửa sổ và bỏ thay đổi nhãn chưa lưu?", parent=self):
            return
        if self.capture is not None:
            self.capture.release()
        self.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--practice", action="store_true")
    args = parser.parse_args()
    if args.practice:
        from src.practice_image import ensure_practice_image
        raw = ROOT / "datasets" / "practice" / "raw"
        annotations = ROOT / "datasets" / "practice" / "annotations"
        ensure_practice_image(raw)
    else:
        raw, annotations = ROOT / "datasets" / "raw", ROOT / "datasets" / "annotations"
    DatasetTool(raw, annotations, args.practice).mainloop()


if __name__ == "__main__":
    main()
