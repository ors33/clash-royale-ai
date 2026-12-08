from __future__ import annotations

import json
from typing import Any

from .config import DATA_DIR, SETTINGS
from .gemini_decision import choose_with_gemini
from .placement import choose_placement


def _read_json(name: str) -> dict[str, Any]:
    with (DATA_DIR / name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


class DecisionEngine:
    def __init__(self) -> None:
        self.cards = _read_json("cards.json")
        self.threats = _read_json("threats.json")
        self.weights = _read_json("counters.json").get("weights", {})

    def decide(self, state: dict[str, Any]) -> dict[str, Any]:
        hand = state.get("hand_cards", [])
        enemies = state.get("enemy_units", [])
        if not enemies:
            return {
                "status": "no_threat",
                "reason": "Aucune troupe adverse reconnue.",
                "recommendation": None,
                "candidates": [],
            }
        known_hand: list[dict[str, Any]] = []
        for entry in hand:
            card_id = entry if isinstance(entry, str) else entry.get("id")
            if card_id in self.cards:
                info = dict(self.cards[card_id])
                info.update({"id": card_id, "slot": None if isinstance(entry, str) else entry.get("slot")})
                known_hand.append(info)
        if not known_hand:
            return {
                "status": "unknown_hand",
                "reason": "Aucune carte de la main n'est reconnue/configurée.",
                "recommendation": None,
                "candidates": [],
            }
        threat = max(enemies, key=lambda unit: float(unit.get("confidence", 0.5)))
        threat_tags = set(threat.get("tags") or self.threats.get(threat.get("label", ""), {}).get("tags", []))
        if not threat_tags:
            return {
                "status": "unknown_threat",
                "reason": f"Menace inconnue : {threat.get('label', 'inconnue')}.",
                "recommendation": None,
                "candidates": [],
            }
        elixir = state.get("elixir")
        if elixir is None:
            elixir = float(SETTINGS["decision"].get("unknown_elixir_budget", 4))
            elixir_is_estimated = True
        else:
            elixir = float(elixir)
            elixir_is_estimated = False
        candidates: list[dict[str, Any]] = []
        for card in known_hand:
            cost = float(card.get("elixir", 0))
            if cost > elixir:
                continue
            effectiveness = sum(
                float(card.get("counters", {}).get(tag, 0.0)) * float(self.weights.get(tag, 1.0))
                for tag in threat_tags
            )
            if effectiveness <= 0:
                continue
            efficiency = effectiveness / max(1.0, cost) ** 0.35
            candidates.append({
                "id": card["id"],
                "name": card.get("name", card["id"]),
                "elixir": int(cost),
                "tags": card.get("tags", []),
                "score": round(efficiency, 4),
                "slot": card.get("slot"),
                "effectiveness": round(effectiveness, 4),
            })
        candidates.sort(key=lambda item: item["score"], reverse=True)
        if not candidates:
            return {
                "status": "no_affordable_counter",
                "reason": "Aucun contre configuré dans la main avec l'élixir disponible.",
                "recommendation": None,
                "candidates": [],
            }
        selected = candidates[0]
        if len(candidates) > 1 and abs(candidates[0]["score"] - candidates[1]["score"]) < 0.18:
            model_choice = choose_with_gemini(state, candidates[:5])
            if model_choice:
                selected = model_choice
        # Score heuristique converti en confiance indicative, pas en probabilité statistique.
        confidence = min(0.95, max(0.35, 0.45 + selected["score"] * 0.28))
        placement = choose_placement(threat)
        slot = selected.get("slot")
        hand_cfg = SETTINGS["hand"]
        slot_count = max(1, int(hand_cfg.get("slots", 4)))
        card_tap = None
        if slot is not None:
            card_tap = {
                "x": round(float(hand_cfg["x0"]) + (int(slot) + 0.5) *
                           (float(hand_cfg["x1"]) - float(hand_cfg["x0"])) / slot_count, 4),
                "y": round(float(hand_cfg.get("card_tap_y", 0.88)), 4),
            }
        action = None
        if slot is not None and card_tap is not None:
            action = {
                "card": selected["id"],
                "slot": int(slot),
                "taps": [card_tap, placement],
                "confidence": round(confidence, 4),
            }
        return {
            "status": "recommendation",
            "reason": "Contre classé par tags, coût d'élixir et position. La confiance est heuristique.",
            "threat": threat,
            "elixir": elixir,
            "elixir_estimated": elixir_is_estimated,
            "recommendation": {
                **selected,
                "confidence": round(confidence, 4),
                "placement": placement,
            },
            "action": action,
            "candidates": candidates[:5],
        }
