"""HTTP API seam: a real Magic Moire Studio server, with its own settings folder."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("MOIRE_CONFIG_DIR", tempfile.mkdtemp())   # importing the app reads settings
import moire_studio  # noqa: E402
from osc_control import parse_packet  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "moire_studio.py")


@pytest.fixture
def app(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"osc_enabled": False, "check_updates": False}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, PORT=str(port), MOIRE_CONFIG_DIR=str(tmp_path), MOIRE_NO_BROWSER="1",
               MOIRE_RENDER_DIR=str(tmp_path / "renders"))
    proc = subprocess.Popen([sys.executable, APP, "--no-browser"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/api/config", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("server did not start")

    def call(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data), timeout=10) as r:
            return json.loads(r.read())

    call.dir = tmp_path
    call.base = base
    yield call
    proc.kill()
    proc.wait()


def look(state):
    """A state's look. A layer's phase (its turn folded in when a spin changed) is the live
    clock's, not part of the look."""
    layers = [{k: v for k, v in L.items() if k != "phase"} for L in state["layers"]]
    return {"layers": layers, "mode": state["mode"], "background": state["background"]}


def test_recall_both_puts_the_saved_look_back(app):
    app("/api/state", {"client": "test", "state": {
        "mode": "difference", "background": "black",
        "layers": {"0": {"kind": "spiral", "color": "#ff2200"}, "1": {"kind": "circles", "on": False}}}})
    saved = look(app("/api/state")["state"])
    app("/api/presets/save", {"kind": "look", "name": "Spiral on circles"})

    app("/api/state", {"client": "test", "state": {
        "mode": "add", "background": "white",
        "layers": {"0": {"kind": "lines", "color": "#000000"}, "1": {"kind": "radial", "on": True}}}})
    app("/api/presets/recall", {"kind": "look", "name": "Spiral on circles", "target": "both"})

    assert look(app("/api/state")["state"]) == saved
    assert app("/api/presets") == {"look": ["Spiral on circles"], "output": []}


def test_exported_file_imports_back_after_the_preset_is_deleted(app):
    app("/api/state", {"client": "test", "state": {"mode": "difference", "size": 1080, "fps": 60}})
    app("/api/presets/save", {"kind": "look", "name": "Diff"})
    app("/api/presets/save", {"kind": "output", "name": "1080p60"})

    with urllib.request.urlopen(app.base + "/api/presets/export", timeout=10) as r:
        assert "attachment" in r.headers["Content-Disposition"]
        exported = r.read()

    app("/api/presets/delete", {"kind": "look", "name": "Diff"})
    app("/api/presets/delete", {"kind": "output", "name": "1080p60"})
    assert app("/api/presets") == {"look": [], "output": []}

    app("/api/state", {"client": "test", "state": {"mode": "alpha", "size": 2160, "fps": 30}})
    added = app("/api/presets/import", json.loads(exported))
    assert added == {"added": {"look": ["Diff"], "output": ["1080p60"]}}

    app("/api/presets/recall", {"kind": "look", "name": "Diff"})
    app("/api/presets/recall", {"kind": "output", "name": "1080p60"})
    state = app("/api/state")["state"]
    assert (state["mode"], state["width"], state["height"], state["fps"]) == ("difference", 1080, 1080, 60)


def test_recalling_a_missing_preset_is_a_404_with_a_message(app):
    with pytest.raises(urllib.error.HTTPError) as e:
        app("/api/presets/recall", {"kind": "look", "name": "Nope"})

    assert e.value.code == 404
    assert json.loads(e.value.read()) == {"error": 'No look preset called "Nope".'}


def test_slider_moved_on_the_page_reaches_the_feedback_target(app):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rx:
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(3)
        settings = app("/api/settings", {"osc_feedback": True, "osc_feedback_host": "127.0.0.1",
                                         "osc_feedback_port": rx.getsockname()[1]})["settings"]
        assert settings["osc_feedback_port"] == rx.getsockname()[1]

        app("/api/state", {"client": "page", "state": {"layers": {"0": {"spin": 45}}}})

        got = {}
        while got.get("/moire/a/spin") != [pytest.approx(45.0)]:   # may follow a full sync
            got.update(parse_packet(rx.recv(65536)))
    assert got["/moire/a/spin"] == [pytest.approx(45.0)]
    assert app("/api/osc")["feedback"]["sent"] > 0


def png_size(path):
    with Image.open(path) as im:
        return im.size


def png_pixels(path):
    with Image.open(path) as im:
        return np.asarray(im, np.int16)


def test_png_frame_is_saved_at_the_chosen_width_and_height(app):
    app("/api/state", {"client": "test", "state": {"width": 1920, "height": 1080}})

    saved = app("/api/png", {"t": 0})

    assert png_size(saved["path"]) == (1920, 1080)


def test_renders_go_to_the_folder_chosen_in_settings(app):
    chosen = app.dir / "my renders"
    assert app("/api/settings", {"render_dir": str(chosen)})["settings"]["render_dir"] == str(chosen)
    assert app("/api/config")["render_dir"] == str(chosen)

    saved = app("/api/png", {"t": 0})
    assert os.path.dirname(saved["path"]) == str(chosen)

    app("/api/settings", {"render_dir": ""})                 # blank: back to the default folder
    assert os.path.dirname(app("/api/png", {"t": 0})["path"]) == str(app.dir / "renders")


def test_wide_frame_is_the_middle_band_of_the_square_frame_not_a_stretch(app):
    app("/api/state", {"client": "test", "state": {
        "background": "white", "layers": {"0": {"kind": "circles", "x": 30, "y": -20}, "1": {"kind": "radial"}}}})

    app("/api/state", {"client": "test", "state": {"width": 960, "height": 960}})
    square = png_pixels(app("/api/png", {"t": 0})["path"])
    app("/api/state", {"client": "test", "state": {"width": 960, "height": 540}})
    wide = png_pixels(app("/api/png", {"t": 0})["path"])

    assert wide.shape[:2] == (540, 960)
    assert np.abs(wide - square[210:750]).max() <= 2


def test_old_size_only_output_preset_recalls_as_a_square(app):
    old = {"app": "Magic Moire Studio", "format": 1, "presets": {"output": {"4K square": {
        "codec": "hap", "size": 2160, "fps": 30, "duration_mode": "loop", "duration": 10, "max_loop": 120}}}}
    app("/api/presets/import", old)
    app("/api/state", {"client": "test", "state": {"width": 1920, "height": 1080}})

    app("/api/presets/recall", {"kind": "output", "name": "4K square"})

    state = app("/api/state")["state"]
    assert (state["width"], state["height"]) == (2160, 2160)


def test_output_preset_keeps_width_and_height(app):
    app("/api/state", {"client": "test", "state": {"width": 1920, "height": 1080}})
    app("/api/presets/save", {"kind": "output", "name": "HD"})
    app("/api/state", {"client": "test", "state": {"width": 1080, "height": 1920}})

    app("/api/presets/recall", {"kind": "output", "name": "HD"})

    state = app("/api/state")["state"]
    assert (state["width"], state["height"]) == (1920, 1080)


@pytest.mark.parametrize("width, height", [(960, 541), (961, 540)])
def test_pattern_stays_centred_when_width_and_height_differ_in_odd_or_even(app, width, height):
    app("/api/state", {"client": "test", "state": {
        "width": width, "height": height, "background": "white",
        "layers": {"0": {"kind": "circles", "period": 40}, "1": {"on": False}}}})

    frame = png_pixels(app("/api/png", {"t": 0})["path"])

    assert frame.shape[:2] == (height, width)
    assert np.abs(frame - frame[::-1]).max() <= 2         # top-bottom mirror
    assert np.abs(frame - frame[:, ::-1]).max() <= 2      # left-right mirror


# The geometry contract every renderer shares (NumPy here, the GLSL shader for the
# preview and live output): +x moves right, +y moves down, + angle turns clockwise.
def frame_with(app, layer):
    app("/api/state", {"client": "test", "state": {
        "width": 400, "height": 300, "background": "white", "playing": False, "t": 0,
        "layers": {"0": {"color": "#000000", "spin": 0, **layer}, "1": {"on": False}}}})
    return png_pixels(app("/api/png", {"t": 0})["path"])[..., 0]


def test_offset_moves_the_pattern_centre_right_and_down(app):
    frame = frame_with(app, {"kind": "circles", "period": 40, "duty": 0.5, "angle": 0, "x": 100, "y": 60})

    cx, cy = 200 + 100, 150 + 60
    assert frame[cy, cx] < 64                                         # the centre dot
    for dx, dy in ((20, 0), (-20, 0), (0, 20), (0, -20)):             # the gap around it
        assert frame[cy + dy, cx + dx] > 192


def test_positive_angle_turns_the_pattern_clockwise(app):
    frame = frame_with(app, {"kind": "radial", "count": 1, "duty": 0.1, "angle": 90, "x": 0, "y": 0})

    # one ray, pointing right at angle 0; turned 90° clockwise it points down
    assert frame[150 + 100, 200] < 64
    assert frame[150, 200 + 100] > 192
    assert frame[150 - 100, 200] > 192


def test_zoom_2_draws_circles_40_px_apart_when_spacing_is_20(app):
    # Concentric circles scale with the spacing alone, so zooming in 2x on 20 px circles
    # is exactly circles 40 px apart (#9).
    zoomed = frame_with(app, {"kind": "circles", "period": 20, "duty": 0.5, "angle": 0, "x": 0, "y": 0, "zoom": 2})
    wide = frame_with(app, {"kind": "circles", "period": 40, "duty": 0.5, "angle": 0, "x": 0, "y": 0, "zoom": 1})

    assert np.abs(zoomed.astype(int) - wide).max() <= 2


# Spiral curl (#11). A spiral turned clockwise trails its arms behind it: from the centre
# out, each arm bends counterclockwise. One arm 40 px apart, so 50 px straight down from
# the centre is on the arm when it bends clockwise going out and between arms when it
# bends counterclockwise; 50 px up, the other way round.
SPIRAL = {"kind": "spiral", "count": 1, "period": 40, "duty": 0.3, "angle": 0, "x": 0, "y": 0}
BELOW, ABOVE = (150 + 50, 200), (150 - 50, 200)


def test_clockwise_curl_trails_a_clockwise_turn(app):
    frame = frame_with(app, {**SPIRAL, "curl": "cw"})

    assert frame[ABOVE] < 64 and frame[BELOW] > 192


def test_counterclockwise_curl_trails_a_counterclockwise_turn(app):
    frame = frame_with(app, {**SPIRAL, "curl": "ccw"})

    assert frame[BELOW] < 64 and frame[ABOVE] > 192


# Following the spin, the arms trail as LiquidTurntable's spiral's do: the frame's edge
# lags half a turn behind the centre, the way the spin goes. On SPIRAL in a 400 px frame
# the pattern's own winding is 5 turns to the edge (200 px / 40), so that's a tenth of it;
# a pattern wound less than half a turn keeps its own. Stopped, it keeps the last way
# (the default layer was turning clockwise).
@pytest.mark.parametrize("spin, period, bend", [(10, 40, -0.1), (-10, 40, 0.1), (0, 40, -0.1), (10, 500, -1.0)])
def test_following_spiral_trails_half_a_turn_behind_its_spin(app, spin, period, bend):
    frame = frame_with(app, {**SPIRAL, "period": period, "curl": "spin", "spin": spin})

    want = moire_studio.render_pattern("spiral", 400, period, 0.3, 1, 400, bend=bend)[50:350]
    assert np.abs(frame / 255.0 - (1 - want)).mean() < 0.01


def test_look_preset_from_before_zoom_and_curl_recalls_at_their_defaults(app):
    old = {"app": "Magic Moire Studio", "format": 1, "presets": {"look": {"Old spiral": {
        "mode": "alpha", "background": "white",
        "layers": [{"kind": "spiral", "period": 30, "duty": 0.5, "count": 1, "spin": 5, "angle": 0, "x": 0, "y": 0,
                    "on": True, "color": "#000000"}]}}}}
    app("/api/presets/import", old)
    app("/api/state", {"client": "test", "state": {"layers": {"0": {"zoom": 3, "curl": "ccw"}}}})

    app("/api/presets/recall", {"kind": "look", "name": "Old spiral"})

    a = app("/api/state")["state"]["layers"][0]
    assert (a["zoom"], a["curl"]) == (1, "spin")


def page(app):
    with urllib.request.urlopen(app.base + "/", timeout=10) as r:
        return r.read().decode()


def test_what_is_played_live_is_in_foldable_draggable_panes(app):
    html = page(app)
    for name in ["layerA", "preview", "blend", "presets", "layerB"]:
        start = html.index(f'<fieldset data-box="{name}">')
        pane = html[start:html.index("</fieldset>", start)]
        assert 'class="grip"' in pane and 'class="fold"' in pane and 'class="boxBody' in pane, name


@pytest.mark.parametrize("dialog, controls", [
    ("prefs", ["oscOn", "fbOn", "renderDir", "browserOn", "remoteOn", "updSource"]),
    ("output", ["codec", "width", "duration_mode", "render", "savePng", "spoutOn"]),
    ("osc", ["oscLog", "oscAddr"]),
    ("updates", ["updateInfo", "updCheck"]),
    ("about", ["version"]),
])
def test_what_isnt_played_live_is_in_dialogs_the_menus_open(app, dialog, controls):
    html = page(app)
    start = html.index(f'data-dialog="{dialog}"')
    box = html[start:html.index('<div class="dlg"', start + 1) if dialog != "about" else html.index("<script>")]
    for c in controls:
        assert f'id="{c}"' in box, (dialog, c)
    assert f'dialog("{dialog}"' in html         # a menu command opens it


def test_the_menu_bar_is_file_edit_view_playback_output_help(app):
    html = page(app)
    start = html.index("const MENUS = [")
    names = re.findall(r'^  \["(\w+)", \[\r?$', html[start:html.index("];", start)], re.M)   # CRLF on a CI checkout
    assert names == ["File", "Edit", "View", "Playback", "Output", "Help"]
    for label, key in [("Save look…", "Mod+S"), ("Quit", "Mod+Q"), ("Preferences…", "Mod+,"),
                       ("User guide", "F1"), ("Full screen", "F11")]:
        assert re.search(rf'label: "{re.escape(label)}", key: "{re.escape(key)}"', html), label


def test_new_look_starts_from_the_apps_own_defaults(app):
    assert app("/api/config")["look_defaults"] == {"mode": "alpha", "background": "#00000000"}


def network_address():
    """This machine's address on the network: a request made to it comes from a device that isn't
    the computer's own loopback, as a phone's or an iPad's would."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))     # picks the outgoing interface; sends nothing
            ip = s.getsockname()[0]
    except OSError:
        ip = None
    if not ip or ip.startswith("127."):
        pytest.skip("no network address to stand in for another device")
    return ip


def from_other_device(app, path, body=None):
    """(status, reply) for a request from another device on the network."""
    url = app.base.replace("127.0.0.1", network_address()) + path
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_other_devices_are_refused_until_control_from_the_network_is_turned_on(app):
    assert from_other_device(app, "/")[0] == 403
    assert from_other_device(app, "/api/state")[0] == 403
    assert app("/api/config")["version"]          # the computer itself is never refused


def test_with_network_control_on_another_device_opens_the_page_and_changes_the_look(app):
    app("/api/settings", {"remote_control": True})
    assert from_other_device(app, "/")[0] == 200
    state = app("/api/state")["state"]
    state["layers"][0]["spin"] = 12.5
    status, _ = from_other_device(app, "/api/state", {"client": "ipad", "state": state})
    assert status == 200
    assert app("/api/state")["state"]["layers"][0]["spin"] == 12.5


def test_another_device_cannot_change_settings_update_or_quit(app):
    app("/api/settings", {"remote_control": True})
    assert from_other_device(app, "/api/settings", {"update_source": "https://example.invalid/m.json"})[0] == 403
    assert from_other_device(app, "/api/update/install", {})[0] == 403
    assert from_other_device(app, "/api/quit", {})[0] == 403
    assert app("/api/config")["settings"]["update_source"] != "https://example.invalid/m.json"


def test_config_says_where_other_devices_find_the_page_and_whether_this_is_one(app):
    port = app.base.rsplit(":", 1)[1]
    app("/api/settings", {"remote_control": True})
    config = app("/api/config")
    assert f"http://{network_address()}:{port}/" in config["remote_urls"]
    assert config["local"] is True
    assert json.loads(from_other_device(app, "/api/config")[1])["local"] is False


def test_opening_in_the_browser_instead_of_the_app_window_is_a_setting_of_the_computer(app):
    assert app("/api/config")["settings"]["open_in_browser"] is False
    app("/api/settings", {"open_in_browser": True})
    assert app("/api/config")["settings"]["open_in_browser"] is True
    app("/api/settings", {"remote_control": True})
    assert from_other_device(app, "/api/settings", {"open_in_browser": False})[0] == 403
    assert app("/api/config")["settings"]["open_in_browser"] is True


def test_viewer_page_is_the_same_page_in_viewer_mode(app):
    with urllib.request.urlopen(app.base + "/view", timeout=10) as r:
        viewer = r.read().decode()
    assert viewer == page(app)         # one renderer: the page draws the picture either way
    assert 'location.pathname === "/view"' in viewer


def test_other_devices_get_the_viewer_only_with_network_control_on(app):
    assert from_other_device(app, "/view")[0] == 403
    app("/api/settings", {"remote_control": True})
    assert from_other_device(app, "/view")[0] == 200


# RGBA colours: a line colour's alpha draws its layer that much fainter, and the background is a
# colour the picture is laid over (alpha 0 is transparent).
def still(app, background, **layer):
    app("/api/state", {"client": "test", "state": {
        "width": 400, "height": 300, "background": background, "playing": False, "t": 0,
        "layers": {"0": {"kind": "lines", "period": 40, "duty": 0.5, "spin": 0, "angle": 0, "x": 0, "y": 0,
                         **layer}, "1": {"on": False}}}})
    return png_pixels(app("/api/png", {"t": 0})["path"])


def test_white_lines_at_half_alpha_on_black_are_mid_grey(app):
    px = still(app, "#000000", color="#ffffff80")

    assert px.shape[2] == 3                       # an opaque background: no alpha channel
    assert abs(px[..., 0].max() - 128) <= 2       # the lines' cores, half of white
    assert px[..., 0].min() <= 2                  # the gaps, black


def test_a_translucent_background_stays_translucent_in_the_frame(app):
    px = still(app, "#ff000080", color="#00000000")   # lines with no alpha: only the background shows

    assert px.shape[2] == 4
    assert np.abs(px - [255, 0, 0, 128]).max() <= 1


def test_a_half_alpha_line_on_a_transparent_background_is_half_opaque(app):
    px = still(app, "#00000000", color="#ffffff80")

    assert abs(px[..., 3].max() - 128) <= 2
    assert (px[..., :3][px[..., 3] > 64] >= 253).all()   # and white wherever it shows


@pytest.mark.parametrize("old, colour", [("transparent", "#00000000"), ("white", "#ffffff"), ("black", "#000000")])
def test_old_background_names_still_set_the_background(app, old, colour):
    app("/api/state", {"client": "test", "state": {"background": old}})
    assert app("/api/state")["state"]["background"] == colour
