"""Run this checkout for development (used by .claude/launch.json).

Settings, presets and renders go to a throwaway temp folder, OSC is off and no
browser opens, so a dev copy never touches your real settings, your Pictures
folder, or ports 8765 / 9000 used by an installed copy.

    python dev_server.py            -> http://127.0.0.1:8795
"""
import json
import os
import runpy
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEV_DIR = os.path.join(tempfile.gettempdir(), "MagicMoireStudio-dev")

os.makedirs(DEV_DIR, exist_ok=True)
settings = os.path.join(DEV_DIR, "settings.json")
if not os.path.exists(settings):
    with open(settings, "w", encoding="utf-8") as f:
        json.dump({"osc_enabled": False, "check_updates": False}, f)

os.environ.setdefault("PORT", "8795")
os.environ.setdefault("MOIRE_CONFIG_DIR", DEV_DIR)
os.environ.setdefault("MOIRE_RENDER_DIR", os.path.join(DEV_DIR, "renders"))
os.environ["MOIRE_NO_BROWSER"] = "1"

sys.argv = [os.path.join(HERE, "moire_studio.py"), "--no-browser"]
runpy.run_path(sys.argv[0], run_name="__main__")
