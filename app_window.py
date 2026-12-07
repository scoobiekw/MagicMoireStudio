"""The app's own window: the control page in a native window instead of a browser tab.

pywebview shows the page in the system's web view (Edge WebView2 on Windows,
WKWebView on macOS), so the app gets one taskbar / Dock entry with its icon and
needs no terminal. The HTTP server still runs, so phones, /view and OSC work as
before. Closing the window quits the app; the page's Quit button closes the window.

If there's no web view (pywebview missing, or no WebView2 runtime), the page
opens in the browser as it always did.
"""
import os
import threading

TITLE = "Magic Moire Studio"


def launch_mode(argv, env, open_in_browser):
    """How to show the page: "window", "browser", or "none" (headless: tests, dev server)."""
    if "--no-browser" in argv or env.get("MOIRE_NO_BROWSER") == "1":
        return "none"
    if "--browser" in argv or open_in_browser:
        return "browser"
    return "window"


class WindowApi:
    """What the page can ask of its window, as window.pywebview.api.* (View > Full screen).
    pywebview shows the page every public attribute, so the window itself stays private."""
    def __init__(self):
        self._window = None

    def fullscreen(self):
        self._window.toggle_fullscreen()


def run(url, stopped, stop, storage):
    """Shows url in a window until it's closed (then calls stop()) or stopped is set
    (the server has stopped: Quit in the page, or an update restart).

    Returns False if no window could be made; the caller then opens the browser.
    """
    try:
        import webview
    except Exception as e:                       # not installed / no web view backend
        print(f"App window unavailable ({e}); opening the browser instead.", flush=True)
        return False
    # Links that open a new tab (the viewer, "Open in your browser") go to the system browser.
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    api = WindowApi()
    window = webview.create_window(TITLE, url, maximized=True, min_size=(720, 480),
                                   background_color="#0b0c0e", js_api=api)
    api._window = window

    def close_when_stopped():
        stopped.wait()
        try:
            window.destroy()
        except Exception:
            pass

    threading.Thread(target=close_when_stopped, daemon=True).start()
    window.events.closed += stop
    try:
        # private_mode off + a storage folder: localStorage (pane layout, widths) survives restarts.
        webview.start(private_mode=False, storage_path=os.path.join(storage, "webview"))
    except Exception as e:                       # e.g. no WebView2 runtime
        print(f"App window failed ({e}); opening the browser instead.", flush=True)
        return False
    return True
