"""Preset store seam: save, recall, export and import, with no server running."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from presets import PresetStore  # noqa: E402

LAYER_RED = {"kind": "spiral", "period": 40.0, "duty": 0.3, "count": 3, "spin": 12.0, "angle": 15.0,
             "x": -60.0, "y": 0.0, "on": True, "color": "#ff2200", "zoom": 1.5, "curl": "cw"}
LAYER_CYAN = {"kind": "circles", "period": 90.0, "duty": 0.6, "count": 1, "spin": -4.0, "angle": 0.0,
              "x": 200.0, "y": 10.0, "on": False, "color": "#00ccff", "zoom": 1.0, "curl": "spin"}
STATE = {"layers": [LAYER_RED, LAYER_CYAN], "mode": "difference", "background": "black",
         "codec": "prores", "width": 1920, "height": 1080, "fps": 60.0, "duration_mode": "fixed", "duration": 8.0,
         "max_loop": 120.0, "enabled": True, "name": "Magic Moire Studio", "flip": False,
         "playing": True, "t": 3.2}


def test_recall_both_restores_the_look_but_not_output_settings(tmp_path):
    store = PresetStore(tmp_path / "presets.json")
    store.save("look", "Red and cyan", STATE)

    patch = store.recall("look", "Red and cyan", target="both")

    assert patch == {
        "layers": {0: LAYER_RED, 1: LAYER_CYAN},
        "mode": "difference",
        "background": "black",
    }


def test_recall_layer_a_into_layer_b_changes_only_layer_b_and_shows_it(tmp_path):
    store = PresetStore(tmp_path / "presets.json")
    store.save("look", "Red and cyan", STATE)

    patch = store.recall("look", "Red and cyan", target="b", source="a")

    assert patch == {"layers": {1: {"kind": "spiral", "period": 40.0, "duty": 0.3, "count": 3,
                                    "spin": 12.0, "angle": 15.0, "x": -60.0, "y": 0.0,
                                    "color": "#ff2200", "zoom": 1.5, "curl": "cw", "on": True}}}


def test_recall_layer_b_into_layer_a_leaves_visibility_alone(tmp_path):
    store = PresetStore(tmp_path / "presets.json")
    store.save("look", "Red and cyan", STATE)

    patch = store.recall("look", "Red and cyan", target="a", source="b")

    assert patch == {"layers": {0: {"kind": "circles", "period": 90.0, "duty": 0.6, "count": 1,
                                    "spin": -4.0, "angle": 0.0, "x": 200.0, "y": 10.0,
                                    "color": "#00ccff", "zoom": 1.0, "curl": "spin"}}}


def test_presets_are_still_there_after_a_restart(tmp_path):
    PresetStore(tmp_path / "presets.json").save("look", "Red and cyan", STATE)

    reopened = PresetStore(tmp_path / "presets.json")

    assert reopened.names("look") == ["Red and cyan"]
    assert reopened.recall("look", "Red and cyan", target="a")["layers"][0]["kind"] == "spiral"


def test_import_merges_and_renames_a_clashing_name(tmp_path):
    mine = PresetStore(tmp_path / "mine.json")
    mine.save("look", "Red and cyan", STATE)
    exported = mine.export()

    theirs = PresetStore(tmp_path / "theirs.json")
    theirs.save("look", "Red and cyan", {**STATE, "mode": "add"})
    added = theirs.import_(exported)

    assert added == {"look": ["Red and cyan (2)"]}
    assert theirs.names("look") == ["Red and cyan", "Red and cyan (2)"]
    assert theirs.recall("look", "Red and cyan", target="both")["mode"] == "add"
    assert theirs.recall("look", "Red and cyan (2)", target="both")["mode"] == "difference"


def test_deleted_preset_is_gone_after_a_restart(tmp_path):
    store = PresetStore(tmp_path / "presets.json")
    store.save("look", "Keep", STATE)
    store.save("look", "Drop", STATE)

    store.delete("look", "Drop")

    assert PresetStore(tmp_path / "presets.json").names("look") == ["Keep"]


def test_output_preset_restores_only_output_settings_and_is_listed_apart_from_looks(tmp_path):
    store = PresetStore(tmp_path / "presets.json")
    store.save("output", "1080p60 ProRes 8s", STATE)

    assert store.names("look") == []
    assert store.names("output") == ["1080p60 ProRes 8s"]
    assert store.recall("output", "1080p60 ProRes 8s") == {
        "codec": "prores", "width": 1920, "height": 1080, "fps": 60.0,
        "duration_mode": "fixed", "duration": 8.0, "max_loop": 120.0,
    }
