"""OSC feedback seam: a real StateStore drives OscFeedback, a local UDP socket plays the controller."""
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app_state import StateStore  # noqa: E402
from osc_control import OscControl, parse_packet  # noqa: E402
from osc_feedback import OscFeedback  # noqa: E402
from presets import PresetStore  # noqa: E402

PATTERNS = {"radial": {"count": 36}, "spiral": {"count": 1}, "circles": {}}


class Controller:
    """A UDP socket on 127.0.0.1 standing in for TouchOSC."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]

    def received(self, timeout=0.3):
        """Every (address, args) that arrived, in order, until the socket goes quiet."""
        out = []
        self.sock.settimeout(timeout)
        while True:
            try:
                data, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                return out
            out.extend(parse_packet(data))

    def close(self):
        self.sock.close()


@pytest.fixture
def ctl():
    c = Controller()
    yield c
    c.close()


@pytest.fixture
def rig(ctl):
    store = StateStore(PATTERNS)
    fb = OscFeedback(list(PATTERNS), lambda: store.snapshot()["state"])
    fb.configure(enabled=True, host="127.0.0.1", port=ctl.port)
    store.on_change = fb.on_change
    yield store, fb
    fb.close()


def test_page_change_sends_only_the_changed_value_and_its_norm(rig, ctl):
    store, fb = rig
    fb.sync()
    ctl.received()

    store.apply({"layers": {0: {"spin": 12}}}, "page-1")

    msgs = ctl.received()
    assert [m[0] for m in msgs] == ["/moire/a/spin", "/moire/a/spin/norm"]
    assert msgs[0][1] == [pytest.approx(12.0)]
    assert msgs[1][1] == [pytest.approx(102 / 180, abs=1e-4)]


def test_choices_colour_and_switches_are_sent_in_controller_friendly_forms(rig, ctl):
    store, fb = rig
    fb.sync()
    ctl.received()

    store.apply({"layers": {1: {"kind": "spiral", "color": "#FF2200", "on": False}},
                 "mode": "xor", "background": "black", "playing": False, "enabled": True}, "page-1")

    got = dict(ctl.received())
    t = got.pop("/moire/time")
    assert t == [pytest.approx(0.0, abs=1.0)]
    assert got == {
        "/moire/b/pattern": ["spiral"],
        "/moire/b/pattern/index": [1],
        "/moire/b/count": [1],
        "/moire/b/count/norm": [0.0],
        "/moire/b/color": ["#ff2200"],
        "/moire/b/on": [0],
        "/moire/mode": [4],
        "/moire/background": [2],
        "/moire/background/color": ["#000000"],
        "/moire/play": [0],
        "/moire/live": [1],
    }


def test_a_background_colour_with_no_name_is_sent_as_a_colour_only(rig, ctl):
    store, fb = rig
    fb.sync()
    ctl.received()

    store.apply({"background": "#ff000080"}, "page-1")

    assert dict(ctl.received()) == {"/moire/background/color": ["#ff000080"]}


def test_change_from_a_controller_is_not_echoed_back_to_it(rig, ctl):
    store, fb = rig
    osc = OscControl(store, PATTERNS, {}, feedback=fb)
    fb.sync()
    ctl.received()

    osc.handle("/moire/a/spin", [12.0], sender="127.0.0.1")
    assert ctl.received() == []

    fb.configure(echo=True)
    osc.handle("/moire/a/spin", [20.0], sender="127.0.0.1")
    assert [m[0] for m in ctl.received()] == ["/moire/a/spin", "/moire/a/spin/norm"]


def test_controller_that_connects_later_gets_every_value_on_first_contact(rig, ctl):
    store, fb = rig
    fb.configure(host="", reply_to_sender=True)        # no fixed target: answer whoever talks to us
    osc = OscControl(store, PATTERNS, {}, feedback=fb)
    store.apply({"mode": "add"}, "page-1")
    assert ctl.received() == []                        # nobody to tell yet

    osc.handle("/moire/a/spin", [12.0], sender="127.0.0.1")

    got = dict(ctl.received())
    assert got["/moire/a/spin"] == [pytest.approx(12.0)]
    assert got["/moire/mode"] == [1]
    assert len(got) == 52                              # A 20, B 21 (with "on"), 10 globals, time

    store.apply({"mode": "xor"}, "page-1")             # and now it follows changes
    assert ctl.received() == [("/moire/mode", [4])]


def test_sync_resends_everything(rig, ctl):
    store, fb = rig
    osc = OscControl(store, PATTERNS, {}, feedback=fb)
    fb.sync()
    ctl.received()

    assert osc.handle("/moire/sync", [], sender="127.0.0.1")

    assert len(dict(ctl.received())) == 52


def test_preset_names_are_sent_when_presets_change_and_on_sync(rig, ctl, tmp_path):
    store, fb = rig
    presets = PresetStore(tmp_path / "presets.json")
    fb.presets = presets                                # the rig's feedback was built without one
    osc = OscControl(store, PATTERNS, {}, presets, feedback=fb)
    fb.sync()
    ctl.received()

    osc.handle("/moire/preset/save", ["Red spiral"])
    osc.handle("/moire/output/save", ["HD"])
    assert ctl.received() == [("/moire/preset/names", ["Red spiral"]),
                              ("/moire/output/names", ["HD"])]

    fb.sync()
    got = dict(ctl.received())
    assert got["/moire/preset/names"] == ["Red spiral"]
    assert got["/moire/output/names"] == ["HD"]


def test_rapid_changes_are_coalesced_and_the_latest_value_wins(rig, ctl):
    store, fb = rig
    fb.min_interval = 0.3                               # default is 1/30 s; widened to observe
    fb.sync()
    ctl.received(timeout=0.4)

    for spin in (10, 11, 12):
        store.apply({"layers": {0: {"spin": spin}}}, "page-1")

    spins = [args[0] for addr, args in ctl.received(timeout=0.6) if addr == "/moire/a/spin"]
    assert spins == [pytest.approx(10.0), pytest.approx(12.0)]   # first at once, 11 superseded



def test_side_effects_of_a_controllers_change_still_reach_it(rig, ctl):
    store, fb = rig
    osc = OscControl(store, PATTERNS, {}, feedback=fb)
    fb.sync()
    ctl.received()

    osc.handle("/moire/b/pattern", ["spiral"], sender="127.0.0.1")   # also resets count to 1

    assert dict(ctl.received()) == {"/moire/b/count": [1], "/moire/b/count/norm": [0.0]}


def test_reset_or_preset_recall_from_a_controller_moves_its_own_controls(rig, ctl, tmp_path):
    store, fb = rig
    osc = OscControl(store, PATTERNS, {}, PresetStore(tmp_path / "presets.json"), feedback=fb)
    osc.handle("/moire/a/spin", [30.0])
    osc.handle("/moire/preset/save", ["Fast"])
    fb.sync()
    ctl.received()

    osc.handle("/moire/a/reset", [], sender="127.0.0.1")
    assert dict(ctl.received())["/moire/a/spin"] == [pytest.approx(4.0)]

    assert osc.handle("/moire/preset/recall", ["Fast", "both"], sender="127.0.0.1")
    assert dict(ctl.received())["/moire/a/spin"] == [pytest.approx(30.0)]


def test_output_settings_are_sent_too(rig, ctl):
    store, fb = rig
    fb.sync()
    ctl.received()

    store.apply({"width": 2160, "height": 1080, "fps": 60, "flip": True, "name": "Wall"}, "page-1")

    assert dict(ctl.received()) == {"/moire/height": [1080], "/moire/fps": [60.0],
                                    "/moire/live/flip": [1], "/moire/live/name": ["Wall"]}


def test_resizing_the_canvas_moves_offset_faders_to_their_new_position(rig, ctl):
    store, fb = rig
    store.apply({"layers": {1: {"x": 540}}}, "page-1")      # 3/4 across a 2160 canvas
    fb.sync()
    ctl.received()

    store.apply({"size": 1080}, "page-1")                    # now the right-hand edge

    got = dict(ctl.received())
    assert (got["/moire/width"], got["/moire/height"]) == ([1080], [1080])
    assert got["/moire/b/x/norm"] == [pytest.approx(1.0)]
    assert "/moire/b/x" not in got


def test_sync_request_is_answered_even_when_the_device_is_not_a_target(rig, ctl):
    store, fb = rig
    fb.configure(host="", reply_to_sender=False)
    osc = OscControl(store, PATTERNS, {}, feedback=fb)

    osc.handle("/moire/sync", [], sender="127.0.0.1")

    assert len(dict(ctl.received())) == 52
