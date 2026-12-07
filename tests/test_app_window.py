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
