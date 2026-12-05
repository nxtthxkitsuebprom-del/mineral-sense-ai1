"""Fixed-light color training and model comparison for Soil Nutrient Analyzer."""
from __future__ import annotations
import json
import os
import uuid
from pathlib import Path

import cv2
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ANALYTES = ("pH", "N", "P", "K")
LEVELS_BY_ANALYTE = {
    "pH": tuple(range(1, 15)),
    "N": (0, 1, 2, 3, 4),
    "P": (0, 1, 2, 3, 4),
    "K": (0, 1, 2, 3, 4),
}
MIN_PER_CLASS = 5
ROOT = Path(os.getenv("AI_COLOR_DATA_DIR") or (Path(os.getenv("DB_PATH", "users.sqlite3")).resolve().parent / "ai_color_training"))
DATASET = ROOT / "dataset"
MODELS = ROOT / "models"
REPORT = ROOT / "training_report.json"


def _decode(raw: bytes):
    if not raw or len(raw) > 8 * 1024 * 1024:
        raise ValueError("ไฟล์ภาพว่างหรือมีขนาดเกิน 8 MB")
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or min(image.shape[:2]) < 80:
        raise ValueError("ภาพไม่ถูกต้องหรือเล็กกว่า 80 x 80 พิกเซล")
    return image


def _roi(image):
    h, w = image.shape[:2]
    crop = image[int(h * .18):int(h * .82), int(w * .22):int(w * .78)]
    if crop.size == 0:
        raise ValueError("แยกบริเวณตัวอย่างจากภาพไม่ได้")
    return crop


def _features(image):
    crop = _roi(image)
    spaces = (
        cv2.cvtColor(crop, cv2.COLOR_BGR2RGB),
        cv2.cvtColor(crop, cv2.COLOR_BGR2HSV),
        cv2.cvtColor(crop, cv2.COLOR_BGR2LAB),
    )
    result = []
    for space in spaces:
        for channel in cv2.split(space):
            hist = cv2.calcHist([channel], [0], None, [16], [0, 256]).flatten()
            hist = hist / max(float(hist.sum()), 1.0)
            result.extend(hist.tolist())
            result.extend([float(np.mean(channel)), float(np.std(channel))])
    return np.asarray(result, dtype=np.float32)


def save_sample(analyte, level, raw):
    if analyte not in ANALYTES or level not in LEVELS_BY_ANALYTE[analyte]:
        raise ValueError("ชนิดสารหรือระดับอ้างอิงไม่ถูกต้อง")
    image = _decode(raw)
    folder = DATASET / analyte / str(level)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid.uuid4().hex + ".jpg")
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise ValueError("บันทึกภาพไม่สำเร็จ")
    path.write_bytes(buf.tobytes())
    return {"analyte": analyte, "level": level, "count": len(list(folder.glob("*.jpg")))}


def dataset_summary():
    samples, real_samples, augmented_samples = {}, {}, {}
    for analyte in ANALYTES:
        samples[analyte], real_samples[analyte], augmented_samples[analyte] = {}, {}, {}
        for level in LEVELS_BY_ANALYTE[analyte]:
            files = list((DATASET / analyte / str(level)).glob("*.jpg"))
            samples[analyte][str(level)] = len(files)
            augmented_samples[analyte][str(level)] = sum(p.name.startswith("aug_") for p in files)
            real_samples[analyte][str(level)] = len(files) - augmented_samples[analyte][str(level)]
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else None
    return {"samples": samples, "real_samples": real_samples, "augmented_samples": augmented_samples,
            "minimum_per_level": MIN_PER_CLASS, "report": report}



def augment_dataset(analytes=None, target_per_level=5):
    """Create conservative lighting/color variants from real seed images only."""
    target_per_level = max(MIN_PER_CLASS, min(int(target_per_level), 20))
    selected = tuple(analytes or ANALYTES)
    result = {"target_per_level": target_per_level, "levels": {}, "created": 0}
    for analyte in selected:
        if analyte not in ANALYTES:
            raise ValueError("ชนิดสารไม่ถูกต้อง")
        result["levels"][analyte] = {}
        for level in LEVELS_BY_ANALYTE[analyte]:
            folder = DATASET / analyte / str(level)
            folder.mkdir(parents=True, exist_ok=True)
            originals = sorted(p for p in folder.glob("*.jpg") if not p.name.startswith("aug_"))
            generated = sorted(folder.glob("aug_*.jpg"))
            if not originals:
                raise ValueError(f"{analyte} ระดับ {level} ยังไม่มีภาพจริง กรุณาถ่ายหรืออัปโหลดภาพต้นแบบอย่างน้อย 1 ภาพก่อน")
            needed = max(0, target_per_level - len(originals) - len(generated))
            made = 0
            for index in range(needed):
                source = _decode(originals[index % len(originals)].read_bytes())
                hsv = cv2.cvtColor(source, cv2.COLOR_BGR2HSV).astype(np.float32)
                hsv[:, :, 0] = (hsv[:, :, 0] + ((index % 5) - 2) * 1.2) % 180
                hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (0.94 + (index % 4) * 0.04), 0, 255)
                hsv[:, :, 2] = np.clip(hsv[:, :, 2] * (0.84 + (index % 6) * 0.065), 0, 255)
                variant = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
                variant = cv2.convertScaleAbs(variant, alpha=0.94 + (index % 4) * 0.04, beta=-5 + (index % 5) * 2.5)
                rng = np.random.default_rng(index + len(generated) + 17)
                noise = rng.normal(0, 1.2 + (index % 3) * 0.5, variant.shape)
                variant = np.clip(variant.astype(np.float32) + noise, 0, 255).astype(np.uint8)
                ok, buf = cv2.imencode(".jpg", variant, [cv2.IMWRITE_JPEG_QUALITY, 94])
                if ok:
                    (folder / f"aug_{uuid.uuid4().hex}.jpg").write_bytes(buf.tobytes())
                    made += 1
            result["levels"][analyte][str(level)] = {
                "real": len(originals), "generated": len(generated) + made,
                "total": len(originals) + len(generated) + made, "created_now": made,
            }
            result["created"] += made
    return result


def _load(analyte):
    features, labels = [], []
    for level in LEVELS_BY_ANALYTE[analyte]:
        folder = DATASET / analyte / str(level)
        files = sorted(folder.glob("*.jpg")) if folder.exists() else []
        if len(files) < MIN_PER_CLASS:
            raise ValueError(
                f"{analyte} ระดับ {level} มี {len(files)} ภาพ ต้องมีอย่างน้อย {MIN_PER_CLASS} ภาพ"
            )
        for path in files:
            image = _decode(path.read_bytes())
            features.append(_features(image))
            labels.append(level)
    return np.asarray(features, dtype=np.float32), np.asarray(labels, dtype=np.int64)


def train_compare(analytes=None):
    MODELS.mkdir(parents=True, exist_ok=True)
    report = {"models": {}, "minimum_per_level": MIN_PER_CLASS,
              "validation_note": "ภาพสังเคราะห์ช่วยเพิ่มความหลากหลาย แต่คะแนนประเมินอาจมองโลกในแง่ดีเมื่อภาพต้นแบบจริงมีน้อย ต้องทดสอบกับภาพจริงที่ไม่เคยใช้ฝึกก่อนนำไปใช้งาน"}
    for analyte in (analytes or ANALYTES):
        if analyte not in ANALYTES:
            raise ValueError("ชนิดสารไม่ถูกต้อง")
        try:
            x, y = _load(analyte)
        except ValueError as exc:
            report.setdefault("skipped", {})[analyte] = str(exc)
            continue

        x_train, x_test, y_train, y_test = train_test_split(
            x, y, test_size=0.2, random_state=42, stratify=y
        )
        estimators = {
            "random_forest": RandomForestClassifier(
                n_estimators=250, class_weight="balanced", random_state=42
            ),
            "svm": make_pipeline(
                StandardScaler(),
                SVC(C=3, kernel="rbf", probability=True, class_weight="balanced", random_state=42),
            ),
        }
        candidates = {}
        for name, model in estimators.items():
            model.fit(x_train, y_train)
            prediction = model.predict(x_test)
            candidates[name] = {
                "model": model,
                "accuracy": float(accuracy_score(y_test, prediction)),
                "f1": float(f1_score(y_test, prediction, average="macro", zero_division=0)),
            }

        winner = max(candidates, key=lambda name: (candidates[name]["f1"], candidates[name]["accuracy"]))
        metrics = {}
        for name, candidate in candidates.items():
            metrics[name] = {
                "accuracy": round(candidate["accuracy"], 4),
                "macro_f1": round(candidate["f1"], 4),
            }
            joblib.dump(candidate["model"], MODELS / f"{analyte}_{name}.joblib")

        report["models"][analyte] = {
            "winner": winner,
            "metrics": metrics,
            "samples": int(len(y)),
            "levels": list(LEVELS_BY_ANALYTE[analyte]),
        }

    if not report["models"]:
        details = "; ".join(report.get("skipped", {}).values()) or "ยังไม่มีข้อมูลครบ"
        raise ValueError("ยังไม่มีชนิดสารใดมีภาพครบทุกระดับอ้างอิง: " + details)

    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def predict(analyte, raw):
    if analyte not in ANALYTES:
        raise ValueError("ชนิดสารไม่ถูกต้อง")
    if not REPORT.exists():
        raise ValueError("ยังไม่มีโมเดลที่ฝึกแล้ว")
    metadata = json.loads(REPORT.read_text(encoding="utf-8")).get("models", {}).get(analyte)
    if not metadata:
        raise ValueError(f"ยังไม่มีโมเดลสำหรับ {analyte}")

    image = _decode(raw)
    winner = metadata["winner"]
    model = joblib.load(MODELS / f"{analyte}_{winner}.joblib")
    probabilities = model.predict_proba(_features(image).reshape(1, -1))[0]
    class_index = int(np.argmax(probabilities))
    value = int(model.classes_[class_index])
    confidence = float(probabilities[class_index])
    return {
        "analyte": analyte,
        "value": value,
        "confidence": round(confidence, 4),
        "model": winner,
        "uncertain": confidence < 0.70,
        "warning": "ความมั่นใจต่ำ ควรถ่ายซ้ำ" if confidence < 0.70 else None,
    }
