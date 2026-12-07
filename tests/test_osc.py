"""OSC seam: OscControl.handle(address, args) against the real state and preset stores."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app_state import StateStore  # noqa: E402
from osc_control import OscControl  # noqa: E402
from presets import PresetStore  # noqa: E402
from blend import bend_at, layer_turn  # noqa: E402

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


# Spiral curl following the spin (#11): on a reversal the arms ease through straight to
# trail the other way over blend.CURL_SECONDS (5 s), on an S-curve so it has weight, as
# players draw them on the running clock. bend_at is how far round that is, -1..1.
def spiral_at(osc, spin):
    osc.handle("/moire/a/pattern", ["spiral"])
    osc.handle("/moire/a/spin", [spin])


def test_reversed_spin_winds_the_spiral_round_over_five_seconds(osc):
    spiral_at(osc, 10.0)
    osc.handle("/moire/a/spin", [-10.0])

    L, now = osc.state()["layers"][0], osc.state()["t"]
    assert bend_at(L, now) == pytest.approx(-1.0, abs=0.01)       # still trailing the clockwise turn
    assert bend_at(L, now + 1.0) == pytest.approx(-0.792, abs=0.01)  # smoothstep(0.2): slow to start
    assert bend_at(L, now + 2.5) == pytest.approx(0.0, abs=0.01)  # half way: straight
    assert bend_at(L, now + 5.0) == pytest.approx(1.0)            # trailing the new turn
    assert bend_at(L) == 1.0                                      # where renders draw it


def test_a_stopped_spiral_keeps_trailing_its_last_turn(osc):
    spiral_at(osc, -10.0)
    osc.handle("/moire/a/spin", [0.0])

    assert bend_at(osc.state()["layers"][0], osc.state()["t"] + 10) == 1.0


def test_fixed_curl_ignores_the_spin(osc):
    spiral_at(osc, 10.0)
    osc.handle("/moire/a/curl", ["ccw"])
    osc.handle("/moire/a/spin", [20.0])

    L = osc.state()["layers"][0]
    assert L["curl"] == "ccw"
    assert bend_at(L, osc.state()["t"] + 10) == 1.0


def test_curl_by_index_and_zoom_by_norm(osc):
    osc.handle("/moire/b/curl", [1])
    osc.handle("/moire/b/zoom/norm", [1.0])

    b = osc.state()["layers"][1]
    assert (b["curl"], b["zoom"]) == ("cw", 10.0)


# The spin eases with the curl (#11, as LiquidTurntable's spiral follow): on a reversal a
# following spiral slows, stops half way through and comes back the other way.
def turn_rate(L, t):
    """Degrees per second the players turn the layer at time t."""
    return (layer_turn(L, t + 0.005) - layer_turn(L, t - 0.005)) / 0.01


def test_reversed_spiral_slows_stops_and_comes_back_the_other_way(osc):
    spiral_at(osc, 10.0)
    before, now = osc.state()["layers"][0], osc.state()["t"]
    osc.handle("/moire/a/spin", [-10.0])

    L, now = osc.state()["layers"][0], osc.state()["t"]
    assert layer_turn(L, now) == pytest.approx(layer_turn(before, now), abs=0.05)   # no jump
    assert turn_rate(L, now + 0.01) == pytest.approx(10.0, abs=0.1)     # still turning clockwise
    assert turn_rate(L, now + 2.5) == pytest.approx(0.0, abs=0.1)       # stopped, arms straight
    assert turn_rate(L, now + 6.0) == pytest.approx(-10.0)              # the new way round


def test_a_reversing_spiral_never_turns_faster_than_its_spin(osc):
    spiral_at(osc, 10.0)
    osc.handle("/moire/a/spin", [-10.0])

    L, now = osc.state()["layers"][0], osc.state()["t"]
    rates = [turn_rate(L, now + i / 10) for i in range(1, 60)]
    assert max(abs(r) for r in rates) <= 10.01
    assert all(b <= a + 1e-6 for a, b in zip(rates, rates[1:]))       # slowing all the way through


def test_reversed_radial_lines_turn_back_at_once(osc):
    osc.handle("/moire/a/pattern", ["radial"])
    osc.handle("/moire/a/spin", [10.0])
    osc.handle("/moire/a/spin", [-10.0])

    assert turn_rate(osc.state()["layers"][0], osc.state()["t"] + 0.01) == pytest.approx(-10.0)


def test_a_spiral_with_a_fixed_curl_turns_back_at_once(osc):
    spiral_at(osc, 10.0)
    osc.handle("/moire/a/curl", ["cw"])
    osc.handle("/moire/a/spin", [-10.0])

    assert turn_rate(osc.state()["layers"][0], osc.state()["t"] + 0.01) == pytest.approx(-10.0)


@pytest.mark.parametrize("args, colour", [
    (["white"], "#ffffff"), (["transparent"], "#00000000"), ([2], "#000000"),     # as before
    (["#FF000080"], "#ff000080"), ([1, 0, 0, 0.5], "#ff000080"), ([255, 255, 255], "#ffffff"),
])
def test_background_takes_a_name_an_index_or_a_colour(osc, args, colour):
    assert osc.handle("/moire/background", args)
    assert osc.state()["background"] == colour


def test_layer_colour_takes_an_alpha(osc):
    assert osc.handle("/moire/a/color", [1, 1, 1, 0.5])
    assert osc.state()["layers"][0]["color"] == "#ffffff80"
    assert osc.handle("/moire/b/color", ["#00ff0040"])
    assert osc.state()["layers"][1]["color"] == "#00ff0040"
    assert osc.handle("/moire/b/color", ["#00ff00ff"])          # opaque: written as before
    assert osc.state()["layers"][1]["color"] == "#00ff00"
