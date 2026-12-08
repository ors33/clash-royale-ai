from __future__ import annotations

from typing import Any

from .config import SETTINGS


def choose_placement(threat: dict[str, Any]) -> dict[str, float]:
    deploy = SETTINGS["deployment"]
    threat_x = float(threat.get("x", 0.5))
    threat_y = float(threat.get("y", 0.42))
    x = min(float(deploy["x_max"]), max(float(deploy["x_min"]), threat_x))
    # Intercepte la troupe sur la moitié basse, sans placer directement sur la tour.
    y = threat_y + float(deploy.get("intercept_offset_y", 0.10))
    y = min(float(deploy["y_max"]), max(float(deploy["y_min"]), y))
    # Les bâtiments défensifs sont généralement plus centraux pour attirer une unité.
    if threat.get("preferred_placement", "") in {"building_or_high_damage", "building"}:
        x = min(float(deploy["x_max"]), max(float(deploy["x_min"]), 0.5 + (threat_x - 0.5) * 0.35))
    return {"x": round(x, 4), "y": round(y, 4)}
