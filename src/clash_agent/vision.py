from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import DATA_DIR, SETTINGS, TEMPLATES_DIR


def decode_image(image_bytes: bytes) -> np.ndarray:
    data = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Image illisible : envoie un PNG ou JPEG valide.")
    return image


def _pixel_box(image: np.ndarray, roi: dict[str, float]) -> tuple[int, int, int, int]:
    height, width = image.shape[:2]
    x0 = max(0, min(width - 1, int(roi["x0"] * width)))
    y0 = max(0, min(height - 1, int(roi["y0"] * height)))
    x1 = max(x0 + 1, min(width, int(roi["x1"] * width)))
    y1 = max(y0 + 1, min(height, int(roi["y1"] * height)))
    return x0, y0, x1, y1


def _load_templates(kind: str) -> list[tuple[str, np.ndarray]]:
    folder = TEMPLATES_DIR / kind
    folder.mkdir(parents=True, exist_ok=True)
    templates: list[tuple[str, np.ndarray]] = []
    for path in sorted(folder.glob("*.png")):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is not None and image.size:
            templates.append((path.stem, image))
    return templates


class VisionEngine:
    def __init__(self) -> None:
        self.card_threshold = float(SETTINGS["vision"].get("card_template_threshold", 0.72))
        self.troop_threshold = float(SETTINGS["vision"].get("troop_template_threshold", 0.78))

    def analyze(self, image: np.ndarray) -> dict[str, Any]:
        height, width = image.shape[:2]
        elixir = self._detect_elixir(image)
        notes = [] if elixir is not None else ["Élixir non lu : estimation prudente par le moteur."]
        return {
            "width": width,
            "height": height,
            "hand_cards": self._detect_hand(image),
            "enemy_units": self._detect_troops(image),
            "templates": {
                "cards": len(_load_templates("cards")),
                "troops": len(_load_templates("troops")),
            },
            "elixir": elixir,
            "notes": notes,
        }

    def _detect_hand(self, image: np.ndarray) -> list[dict[str, Any]]:
        hand_roi = SETTINGS["hand"]
        x0, y0, x1, y1 = _pixel_box(image, hand_roi)
        hand = image[y0:y1, x0:x1]
        slots = max(1, int(hand_roi.get("slots", 4)))
        templates = _load_templates("cards")
        results: list[dict[str, Any]] = []
        slot_width = hand.shape[1] / slots
        for index in range(slots):
            sx0 = int(index * slot_width)
            sx1 = int((index + 1) * slot_width)
            crop = hand[:, sx0:sx1]
            gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            best_label: str | None = None
            best_score = 0.0
            for label, template in templates:
                gray_template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
                for scale in (0.55, 0.7, 0.85, 1.0, 1.15, 1.3):
                    tw = max(8, int(gray_template.shape[1] * scale))
                    th = max(8, int(gray_template.shape[0] * scale))
                    if tw >= gray_crop.shape[1] or th >= gray_crop.shape[0]:
                        continue
                    candidate = cv2.resize(gray_template, (tw, th), interpolation=cv2.INTER_AREA)
                    response = cv2.matchTemplate(gray_crop, candidate, cv2.TM_CCOEFF_NORMED)
                    _, score, _, _ = cv2.minMaxLoc(response)
                    if float(score) > best_score:
                        best_score, best_label = float(score), label
            if best_label and best_score >= self.card_threshold:
                center_x = (x0 + (sx0 + sx1) / 2) / image.shape[1]
                center_y = (y0 + y1) / (2 * image.shape[0])
                results.append({
                    "id": best_label,
                    "slot": index,
                    "confidence": round(best_score, 4),
                    "x": round(center_x, 4),
                    "y": round(center_y, 4),
                })
        return results

    def _detect_elixir(self, image: np.ndarray) -> int | None:
        """Lit le chiffre d'élixir si Tesseract est installé et le ROI bien calibré."""
        try:
            import pytesseract
        except ImportError:
            return None
        x0, y0, x1, y1 = _pixel_box(image, SETTINGS["elixir"])
        crop = image[y0:y1, x0:x1]
        if crop.size == 0:
            return None
        enlarged = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        try:
            text = pytesseract.image_to_string(
                gray, config="--psm 7 -c tessedit_char_whitelist=0123456789"
            )
        except Exception:
            return None
        digits = "".join(character for character in text if character.isdigit())
        if digits:
            value = int(digits[0])
            return value if 0 <= value <= 10 else None
        return None

    def _detect_troops(self, image: np.ndarray) -> list[dict[str, Any]]:
        ax0, ay0, ax1, ay1 = _pixel_box(image, SETTINGS["arena"])
        arena = image[ay0:ay1, ax0:ax1]
        height, width = image.shape[:2]
        matches: list[dict[str, Any]] = []
        threats = _load_json(DATA_DIR / "threats.json")
        for label, template in _load_templates("troops"):
            gray_arena = cv2.cvtColor(arena, cv2.COLOR_BGR2GRAY)
            gray_template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
            best_score = -1.0
            best_box: tuple[int, int, int, int] | None = None
            for scale in (0.65, 0.8, 1.0, 1.2, 1.4):
                tw = max(8, int(gray_template.shape[1] * scale))
                th = max(8, int(gray_template.shape[0] * scale))
                if tw >= gray_arena.shape[1] or th >= gray_arena.shape[0]:
                    continue
                candidate = cv2.resize(gray_template, (tw, th), interpolation=cv2.INTER_AREA)
                response = cv2.matchTemplate(gray_arena, candidate, cv2.TM_CCOEFF_NORMED)
                _, score, _, loc = cv2.minMaxLoc(response)
                if float(score) > best_score:
                    best_score = float(score)
                    best_box = (loc[0], loc[1], loc[0] + tw, loc[1] + th)
            if best_box is None or best_score < self.troop_threshold:
                continue
            bx0, by0, bx1, by1 = best_box
            center_x = (ax0 + (bx0 + bx1) / 2) / width
            center_y = (ay0 + (by0 + by1) / 2) / height
            threat_info = threats.get(label, {})
            matches.append({
                "label": label,
                "name": threat_info.get("name", label.replace("_", " ").title()),
                "tags": threat_info.get("tags", []),
                "preferred_placement": threat_info.get("preferred_placement", ""),
                "x": round(center_x, 4),
                "y": round(center_y, 4),
                "confidence": round(best_score, 4),
                "bbox": [
                    round((ax0 + bx0) / width, 4),
                    round((ay0 + by0) / height, 4),
                    round((ax0 + bx1) / width, 4),
                    round((ay0 + by1) / height, 4),
                ],
            })
        return matches


def _load_json(path: Path) -> dict[str, Any]:
    import json
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def register_template(
    image_bytes: bytes, kind: str, label: str, bbox: dict[str, float]
) -> Path:
    if kind not in {"cards", "troops"}:
        raise ValueError("kind doit être 'cards' ou 'troops'.")
    safe_label = re.sub(r"[^a-zA-Z0-9_-]+", "_", label.strip().lower()).strip("_")
    if not safe_label:
        raise ValueError("Identifiant du template vide ou invalide.")
    image = decode_image(image_bytes)
    x0, y0, x1, y1 = _pixel_box(image, {
        "x0": bbox["x"], "y0": bbox["y"],
        "x1": bbox["x"] + bbox["w"], "y1": bbox["y"] + bbox["h"],
    })
    crop = image[y0:y1, x0:x1]
    if crop.shape[0] < 8 or crop.shape[1] < 8:
        raise ValueError("La zone de recadrage est trop petite.")
    folder = TEMPLATES_DIR / kind
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"{safe_label}.png"
    if not cv2.imwrite(str(destination), crop):
        raise RuntimeError("Impossible d'écrire le template.")
    return destination
