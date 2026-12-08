from __future__ import annotations

from typing import Any

from .config import GEMINI_API_KEY, GEMINI_ENABLED, GEMINI_MODEL


def choose_with_gemini(state: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Optionnel : demander à Gemini Decision 1 de départager une liste bornée.

    Le moteur local reste la source de secours. Cet appel ne doit pas être fait pour
    chaque frame, mais seulement lorsqu'il existe plusieurs candidats proches.
    """
    if not GEMINI_ENABLED or not GEMINI_API_KEY or len(candidates) < 2:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})
        criteria = {
            item["id"]: (
                f"{item['name']}; coût {item['elixir']} élixir; "
                f"score moteur local {item['score']:.3f}; rôle {', '.join(item.get('tags', []))}"
            )
            for item in candidates
        }
        prompt = (
            "Choose the safest effective Clash Royale defensive card for the current state. "
            "Prioritize a reliable counter, affordable elixir, and avoiding overcommitment. "
            f"Game state: {state}."
        )
        result = client.decisions.create(
            model=GEMINI_MODEL,
            input=prompt,
            questions={
                "card": {
                    "type": "choice",
                    "instructions": "Which candidate card is the best defensive response to the current threat?",
                    "criteria": criteria,
                }
            },
        )
        answer = result.answers["card"]
        selected = next((item for item in candidates if item["id"] == answer.choice), None)
        if selected:
            selected = dict(selected)
            selected["decision_source"] = "gemini-decision-1"
            selected["model_confidence"] = float(getattr(answer, "confidence", 0.0))
            return selected
    except Exception as exc:  # noqa: BLE001 - optional external model must never break local loop
        print(f"[Gemini Decision] fallback local: {exc}")
    return None
