"""OSC seam: OscControl.handle(address, args) against the real state and preset stores."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app_state import StateStore  # noqa: E402
from osc_control import OscControl  # noqa: E402
from presets import PresetStore  # noqa: E402

PATTERNS = {"radial": {"count": 36}, "spiral": {"count": 1}, "circles": {}}


@pytest.fixture
def osc(tmp_path):
    state = StateStore(PATTERNS)
    ctl = OscControl(state, PATTERNS, {}, PresetStore(tmp_path / "presets.json"))
    ctl.state = lambda: state.snapshot()["state"]
    return ctl


def test_recall_saved_layer_a_into_layer_b(osc):
    osc.handle("/moire/a/pattern", ["spiral"])
    osc.handle("/moire/a/color", ["#ff2200"])
    osc.handle("/moire/a/spin", [12.0])
    assert osc.handle("/moire/preset/save", ["Red spiral"])

    osc.handle("/moire/b/on", [0])
    assert osc.handle("/moire/preset/recall", ["Red spiral", "b", "a"])

    b = osc.state()["layers"][1]
    assert (b["kind"], b["color"], b["spin"], b["on"]) == ("spiral", "#ff2200", 12.0, True)


def test_output_preset_recalled_by_index(osc):
    osc.handle("/moire/size", [1080])
    osc.handle("/moire/fps", [60])
    osc.handle("/moire/output/save", ["HD"])
    osc.handle("/moire/size", [720])
    osc.handle("/moire/output/save", ["Small"])
    osc.handle("/moire/fps", [24])

    assert osc.handle("/moire/output/recall", [0])

    st = osc.state()
    assert (st["width"], st["height"], st["fps"]) == (1080, 1080, 60)


def test_unknown_preset_name_or_index_is_ignored(osc):
    osc.handle("/moire/preset/save", ["Only one"])

    assert osc.handle("/moire/preset/recall", ["Nope"]) is False
    assert osc.handle("/moire/preset/recall", [5]) is False
    assert osc.handle("/moire/preset/recall", ["Only one", "c"]) is False


def test_width_and_height_are_set_separately(osc):
    assert osc.handle("/moire/width", [1920])
    assert osc.handle("/moire/height", [1080])

    st = osc.state()
    assert (st["width"], st["height"]) == (1920, 1080)


def test_size_still_sets_a_square_canvas(osc):
    osc.handle("/moire/width", [1920])
    osc.handle("/moire/height", [1080])

    assert osc.handle("/moire/size", [2160])

    st = osc.state()
    assert (st["width"], st["height"]) == (2160, 2160)


def test_offset_norm_spans_the_canvas_edge_to_edge(osc):
    osc.handle("/moire/width", [1920])
    osc.handle("/moire/height", [1080])

    osc.handle("/moire/a/x/norm", [1.0])
    osc.handle("/moire/a/y/norm", [0.0])

    a = osc.state()["layers"][0]
    assert (a["x"], a["y"]) == (960, -540)
