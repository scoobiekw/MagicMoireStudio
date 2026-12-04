"""Shared state for Magic Moire Studio: one source of truth for the browser page,
OSC control and the live (Spout/Syphon) output, plus persistent settings."""
import copy
import json
import os
import sys
import threading
import time

from blend import MODES, mode_name, parse_color

APP_VERSION = "1.4.0"
REPO = "scoobiekw/MagicMoireStudio"
DEFAULT_UPDATE_SOURCE = f"github:{REPO}"

DEFAULT_LAYERS = [
    {"kind": "radial", "period": 84, "duty": 0.5, "count": 36, "spin": 4, "angle": 0, "x": 0, "y": 0, "on": True, "color": "#000000"},
    {"kind": "radial", "period": 84, "duty": 0.5, "count": 36, "spin": -6, "angle": 0, "x": 120, "y": 0, "on": True, "color": "#000000"},
]

DEFAULT_STATE = {
    "layers": DEFAULT_LAYERS,
    "mode": "alpha", "background": "transparent", "codec": "hap",
    "width": 2160, "height": 2160, "fps": 30, "duration_mode": "loop", "duration": 10, "max_loop": 120,
    "enabled": False, "name": "Magic Moire Studio", "flip": False,
    "playing": True, "t": 0.0,
}

# Slider ranges, shared with the page and used for OSC ".../norm" (0..1) messages.
# x / y are for the default canvas; layer_ranges() gives them for the current one.
RANGES = {
    "period": (6, 600), "duty": (0.05, 0.95), "count": (1, 180), "spin": (-90, 90),
    "angle": (-180, 180), "x": (-1080, 1080), "y": (-1080, 1080),
}
MAX_SIDE = 8192
CHOICES = {
    "mode": MODES,
    "background": ["transparent", "white", "black"],
    "codec": ["hap", "prores", "png"],
    "duration_mode": ["loop", "fixed"],
}
LAYER_KEYS = ("kind", "period", "duty", "count", "spin", "angle", "x", "y", "on", "color")


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def layer_ranges(state):
    """RANGES for this state: offsets reach from the centre to the canvas edge."""
    return dict(RANGES, x=(-state["width"] / 2, state["width"] / 2), y=(-state["height"] / 2, state["height"] / 2))


class StateStore:
    """Thread-safe state with a version counter that clients can long-poll."""

    def __init__(self, patterns, on_change=None):
        self.patterns = patterns
        self.on_change = on_change
        self.cond = threading.Condition()
        self.data = copy.deepcopy(DEFAULT_STATE)
        self.version = 0
        self.source = ""
        self.time_version = 0          # bumps when play/pause/time is set
        self._t_base = 0.0
        self._wall = time.perf_counter()

    # play clock ------------------------------------------------------------
    def _now(self):
        if self.data["playing"]:
            return self._t_base + (time.perf_counter() - self._wall)
        return self._t_base

    def snapshot(self):
        with self.cond:
            return self._snapshot()

    def _snapshot(self):
        s = copy.deepcopy(self.data)
        s["t"] = self._now()
        return {"v": self.version, "source": self.source, "time_v": self.time_version, "state": s}

    # updates ---------------------------------------------------------------
    def apply(self, patch, source, sync=False):
        """Merge a (partial) state. `layers` may be a list or {index: {...}}."""
        with self.cond:
            d = self.data
            if "size" in patch:                 # square shorthand (OSC /moire/size, old presets)
                patch = {"width": patch["size"], "height": patch["size"], **patch}
            canvas_changed = False
            for k in ("width", "height"):
                if k in patch:
                    try:
                        v = int(_clamp(float(patch[k]), 64, MAX_SIDE))
                    except (TypeError, ValueError):
                        continue
                    canvas_changed |= v != d[k]
                    d[k] = v
            ranges = layer_ranges(d)
            if canvas_changed:                  # keep offsets on the (smaller) canvas
                for L in d["layers"]:
                    for k in ("x", "y"):
                        L[k] = _clamp(L[k], *ranges[k])
            layers = patch.get("layers")
            if isinstance(layers, list):
                layers = dict(enumerate(layers))
            for i, lp in (layers or {}).items():
                i = int(i)
                if i not in (0, 1) or not isinstance(lp, dict):
                    continue
                L = d["layers"][i]
                if "kind" in lp and lp["kind"] in self.patterns and lp["kind"] != L["kind"]:
                    L["kind"] = lp["kind"]
                    if "count" not in lp and "count" in self.patterns[L["kind"]]:
                        L["count"] = self.patterns[L["kind"]]["count"]
                if "color" in lp:
                    L["color"] = parse_color(lp["color"], L["color"])
                if "on" in lp and i > 0:       # layer A is always on
                    L["on"] = bool(lp["on"])
                for k, (lo, hi) in ranges.items():
                    if k in lp:
                        try:
                            v = _clamp(float(lp[k]), lo, hi)
                        except (TypeError, ValueError):
                            continue
                        L[k] = int(round(v)) if k == "count" else round(v, 4)  # OSC floats are 32-bit
            if "mode" in patch:
                patch = dict(patch, mode=mode_name(patch["mode"]))   # accepts old names like "union"
            for k, opts in CHOICES.items():
                if k in patch and patch[k] in opts:
                    d[k] = patch[k]
            num = {"fps": (1, 120), "duration": (0.1, 3600), "max_loop": (1, 36000)}
            for k, (lo, hi) in num.items():
                if k in patch:
                    try:
                        d[k] = _clamp(float(patch[k]), lo, hi)
                    except (TypeError, ValueError):
                        pass
            for k in ("enabled", "flip"):
                if k in patch:
                    d[k] = bool(patch[k])
            if "name" in patch and str(patch["name"]).strip():
                d["name"] = str(patch["name"]).strip()[:250]
            if sync or "t" in patch or "playing" in patch:
                t_now = float(patch["t"]) if "t" in patch else self._now()
                if "playing" in patch:
                    d["playing"] = bool(patch["playing"])
                self._t_base, self._wall = t_now, time.perf_counter()
                self.time_version += 1
                sync = True
            self.version += 1
            self.source = source
            snap = self._snapshot()
            self.cond.notify_all()
        if self.on_change:
            self.on_change(dict(snap["state"], sync=sync))
        return snap

    def reset(self, what, source):
        """what: 'all', 0 or 1 (a layer), or (layer, key)."""
        if what == "all":
            return self.apply({"layers": copy.deepcopy(DEFAULT_LAYERS), "mode": "alpha"}, source)
        if isinstance(what, tuple) and what[1] == "on":
            return self.apply({"layers": {what[0]: {"on": True}}}, source)
        if isinstance(what, tuple):
            i, k = what
            v = DEFAULT_LAYERS[i][k]
            if k == "count":
                v = self.patterns[self.data["layers"][i]["kind"]].get("count", v)
            return self.apply({"layers": {i: {k: v}}}, source)
        return self.apply({"layers": {what: copy.deepcopy(DEFAULT_LAYERS[what])}}, source)

    def wait(self, since, timeout=15.0):
        with self.cond:
            self.cond.wait_for(lambda: self.version > since, timeout)
            return self._snapshot()


# ---------------------------------------------------------------- settings ---
def config_dir():
    if os.environ.get("MOIRE_CONFIG_DIR"):          # tests, portable installs
        path = os.environ["MOIRE_CONFIG_DIR"]
        os.makedirs(path, exist_ok=True)
        return path
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(base, "MoireStudio")
    os.makedirs(path, exist_ok=True)
    return path


DEFAULT_SETTINGS = {
    "osc_enabled": True,
    "osc_port": 9000,
    "osc_feedback": False,           # send state changes back to controllers
    "osc_feedback_host": "",         # fixed target, e.g. a TouchDesigner machine
    "osc_feedback_port": 9001,       # TouchOSC's usual receive port
    "osc_feedback_reply": True,      # also send to whichever IP last sent us OSC
    "osc_feedback_echo": False,      # send a change back to the controller that made it
    "update_source": DEFAULT_UPDATE_SOURCE,   # "github:owner/repo" or a URL to a JSON manifest
    "check_updates": True,
}


class Settings:
    def __init__(self):
        self.path = os.path.join(config_dir(), "settings.json")
        self.data = dict(DEFAULT_SETTINGS)
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data.update({k: v for k, v in json.load(f).items() if k in DEFAULT_SETTINGS})
        except (OSError, ValueError):
            pass
        if not self.data["update_source"]:      # blank means "use the official releases"
            self.data["update_source"] = DEFAULT_UPDATE_SOURCE

    def update(self, patch):
        for k, v in patch.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k in ("osc_port", "osc_feedback_port"):
                v = int(_clamp(int(v), 1024, 65535))
            elif isinstance(DEFAULT_SETTINGS[k], bool):
                v = bool(v)
            else:
                v = str(v).strip()
                if k == "update_source" and not v:
                    v = DEFAULT_UPDATE_SOURCE
            self.data[k] = v
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        return self.data
