"""HTTP API seam: a real Magic Moire Studio server, with its own settings folder."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from osc_control import parse_packet  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "moire_studio.py")


@pytest.fixture
def app(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"osc_enabled": False, "check_updates": False}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, PORT=str(port), MOIRE_CONFIG_DIR=str(tmp_path), MOIRE_NO_BROWSER="1")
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
    return {"layers": state["layers"], "mode": state["mode"], "background": state["background"]}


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
    assert (state["mode"], state["size"], state["fps"]) == ("difference", 1080, 60)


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
