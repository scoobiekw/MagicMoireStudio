"""How the app shows its page: its own window, the browser, or nothing (headless)."""
import builtins
import threading

import pytest

import app_window
from app_window import launch_mode


def test_the_app_opens_its_own_window_by_default():
    assert launch_mode(["moire_studio.py"], {}, False) == "window"


@pytest.mark.parametrize("argv, env, setting", [
    (["moire_studio.py", "--browser"], {}, False),        # a flag, for one launch
    (["moire_studio.py"], {}, True),                      # the Settings checkbox
])
def test_the_browser_can_be_chosen_instead(argv, env, setting):
    assert launch_mode(argv, env, setting) == "browser"


@pytest.mark.parametrize("argv, env", [
    (["moire_studio.py", "--no-browser"], {}),
    (["moire_studio.py"], {"MOIRE_NO_BROWSER": "1"}),     # tests and dev_server.py
])
def test_headless_runs_show_nothing_whatever_the_setting(argv, env):
    assert launch_mode(argv, env, True) == "none"
    assert launch_mode(argv + ["--browser"], env, False) == "none"


def test_without_pywebview_the_caller_falls_back_to_the_browser(monkeypatch, tmp_path):
    real = builtins.__import__

    def no_webview(name, *a, **k):
        if name == "webview":
            raise ImportError("No module named 'webview'")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_webview)
    stopped = threading.Event()
    assert app_window.run("http://127.0.0.1:1", stopped, stopped.set, str(tmp_path)) is False
    assert not stopped.is_set()                           # the server is left running for the browser


# --self-test's verdict on what it read from the page in the window (exit code).
WORKS = {"ready": True, "menus": app_window.MENUS, "panes": 5, "webgl": "WebGL 2.0", "shader_error": False}


@pytest.mark.parametrize("change, result", [
    ({}, 0),
    ({"webgl": None}, 2),                                 # a machine without a GPU: the page works, the preview can't draw
    ({"ready": False}, 1),                                # the page never started
    ({"menus": ["Settings", "Outputs", "Help"]}, 1),
    ({"panes": 0}, 1),
    ({"shader_error": True}, 1),
])
def test_the_self_test_passes_only_a_working_window(change, result):
    assert app_window.check({**WORKS, **change}) == result


def test_a_self_test_that_never_got_a_window_fails(tmp_path):
    report = {"error": "no app window"}
    assert app_window.write_report(report, str(tmp_path / "self-test.json")) == 1
    assert '"result": 1' in (tmp_path / "self-test.json").read_text()
