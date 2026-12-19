"""Accessibility reader tests — privacy filtering, structured output."""
from __future__ import annotations

from agents_eyes.a11y import AccessibilityReader, UiNode, a11y_driver
from agents_eyes.config import EyesConfig


def sample_tree() -> UiNode:
    return UiNode(
        role="window",
        name="editor",
        bounds=(0, 0, 800, 600),
        children=[
            UiNode(role="button", name="Save", bounds=(10, 10, 80, 24), focused=True),
            UiNode(
                role="group",
                name="sidebar",
                bounds=(0, 40, 200, 560),
                children=[UiNode(role="text", name="main.py", bounds=(8, 48, 180, 20))],
            ),
        ],
    )


def test_structured_bounds_and_roles():
    reader = AccessibilityReader(EyesConfig(), provider_fn=lambda: sample_tree())
    out = reader.read_tree()
    assert out["ok"] is True
    assert out["driver"] == a11y_driver()
    tree = out["trees"][0]["tree"]
    assert tree["role"] == "window"
    assert tree["bounds"] == [0, 0, 800, 600]
    button = tree["children"][0]
    assert button["role"] == "button"
    assert button["name"] == "Save"
    assert button["bounds"] == [10, 10, 80, 24]
    assert button["focused"] is True
    assert out["nodes"] == 4


def test_excluded_apps_never_enter_the_tree():
    entries = [
        {"app": "code", "title": "main.py", "root": sample_tree()},
        {
            "app": "1password",
            "title": "1Password — Vault",
            "root": UiNode(role="window", name="vault", bounds=(0, 0, 100, 100),
                           children=[UiNode(role="text", name="SECRET_PASSWORD", bounds=(0, 0, 50, 10))]),
        },
    ]
    reader = AccessibilityReader(EyesConfig(), provider_fn=lambda: entries)
    out = reader.read_tree()
    assert out["ok"] is True
    assert len(out["trees"]) == 1, "excluded app nodes must never be serialized"
    assert out["trees"][0]["app"] == "code"
    assert "1password" in out["filtered_apps"]
    import json
    assert "SECRET_PASSWORD" not in json.dumps(out), "sensitive node content leaked into output"


def test_missing_provider_is_loud_and_honest():
    reader = AccessibilityReader(EyesConfig())
    out = reader.read_tree()
    assert out["ok"] is False
    assert "provider_fn" in out["error"]
    assert out["tree"] is None


def test_uinode_count_nodes():
    tree = sample_tree()
    assert tree.count_nodes() == 4
    assert UiNode(role="leaf", name="x").count_nodes() == 1


def test_uinode_serialization_omits_empty_children():
    node = UiNode(role="leaf", name="x", bounds=(1, 2, 3, 4))
    out = node.to_dict()
    assert "children" not in out
    assert "focused" not in out
    assert out["bounds"] == [1, 2, 3, 4]
