from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops


def compare_images(reference: Path, current: Path, pixel_threshold=24) -> dict:
    with Image.open(reference) as a, Image.open(current) as b:
        if a.size != b.size:
            return {"status": "incompatible_dimensions", "reference": a.size, "current": b.size}
        aa, bb = np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))
        delta = np.abs(aa.astype(np.int16) - bb.astype(np.int16))
        changed = np.max(delta, axis=2) > pixel_threshold
        result = {"status": "compared", "changed_fraction": float(changed.mean()),
                  "mean_absolute_error": float(delta.mean()), "pixel_threshold": pixel_threshold,
                  "classification": "observation", "method": "Pillow/numpy pixel difference"}
        try:
            import cv2
            gray = cv2.cvtColor(aa, cv2.COLOR_RGB2GRAY)
            other = cv2.cvtColor(bb, cv2.COLOR_RGB2GRAY)
            result.update(opencv_version=cv2.__version__, edge_changed_fraction=float(np.mean(
                cv2.Canny(gray, 80, 160) != cv2.Canny(other, 80, 160))))
        except ImportError:
            result["opencv_status"] = "not_installed"
        return result


class YOLOXDetector:
    """OpenCV DNN ONNX adapter, for operator-reviewed YOLOX checkpoints only."""
    def __init__(self, path: Path, checksum: str, input_size=640, weights_license_reviewed=False):
        if not weights_license_reviewed:
            raise ValueError("Exact checkpoint licensing must be reviewed before use")
        if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise ValueError("YOLOX weight checksum mismatch")
        import cv2
        self.cv2 = cv2
        self.net = cv2.dnn.readNetFromONNX(str(path))
        self.size = input_size

    def detect(self, png: bytes, threshold=0.5):
        cv = self.cv2
        image = cv.imdecode(np.frombuffer(png, dtype=np.uint8), cv.IMREAD_COLOR)
        h, w = image.shape[:2]
        scale = min(self.size / w, self.size / h)
        resized = cv.resize(image, (int(w * scale), int(h * scale)))
        padded = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        self.net.setInput(cv.dnn.blobFromImage(padded, 1.0, (self.size, self.size), swapRB=False))
        raw = self.net.forward()[0]
        grids, strides = [], []
        for stride in (8, 16, 32):
            gy, gx = np.meshgrid(np.arange(self.size // stride), np.arange(self.size // stride), indexing="ij")
            grids.append(np.stack((gx, gy), axis=-1).reshape(-1, 2))
            strides.append(np.full((gx.size, 1), stride))
        grid, stride = np.concatenate(grids), np.concatenate(strides)
        if len(raw) != len(grid):
            raise ValueError("Expected undecoded YOLOX output; checkpoint format differs")
        boxes = raw[:, :4].copy()
        boxes[:, :2] = (boxes[:, :2] + grid) * stride
        boxes[:, 2:4] = np.exp(boxes[:, 2:4]) * stride
        boxes /= scale
        candidates, scores, labels = [], [], []
        for box, pred in zip(boxes, raw):
            cls = int(np.argmax(pred[5:])); score = float(pred[4] * pred[5 + cls])
            if score >= threshold:
                cx, cy, bw, bh = map(float, box)
                candidates.append([cx - bw / 2, cy - bh / 2, bw, bh]); scores.append(score); labels.append(cls)
        # Class-wise NMS avoids suppressing overlapping objects of distinct classes.
        found = []
        for cls in set(labels):
            indices = [i for i, label in enumerate(labels) if label == cls]
            kept = cv.dnn.NMSBoxes([candidates[i] for i in indices], [scores[i] for i in indices], threshold, 0.45)
            for k in np.asarray(kept).reshape(-1):
                i = indices[int(k)]
                found.append({"box": candidates[i], "class_id": cls, "confidence": scores[i], "status": "observation"})
        return found
