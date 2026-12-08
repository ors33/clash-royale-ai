from clash_agent.decision import DecisionEngine


def test_selects_skeleton_army_against_tank_when_affordable():
    engine = DecisionEngine()
    result = engine.decide({
        "hand_cards": ["skeleton_army", "fireball", "bats"],
        "enemy_units": [{
            "label": "giant",
            "tags": ["tank", "ground", "single_target"],
            "x": 0.5,
            "y": 0.35,
        }],
        "elixir": 5,
    })
    assert result["status"] == "recommendation"
    assert result["recommendation"]["id"] in {"skeleton_army", "bats"}
    assert result["recommendation"]["placement"]["y"] >= 0.52


def test_no_action_if_no_enemy():
    result = DecisionEngine().decide({
        "hand_cards": ["mini_pekka"],
        "enemy_units": [],
        "elixir": 8,
    })
    assert result["status"] == "no_threat"
    assert result["recommendation"] is None
