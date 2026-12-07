#!/bin/bash
# Build "Magic Moire Studio.app" for macOS (live output over Syphon).
#
#   ./build_mac.sh                         app uses ffmpeg from Homebrew / PATH
#   FFMPEG_BIN=/path/to/ffmpeg ./build_mac.sh
#                                          also builds "Magic Moire Studio (with ffmpeg).app"
#                                          with that ffmpeg bundled inside. It must be a
#                                          static build (e.g. from osxexperts.net or
#                                          evermeet.cx), not Homebrew's, which needs
#                                          Homebrew's libraries to run.
#   SKIP_GL_CHECK=1 ./build_mac.sh         skip the OpenGL / Syphon check (CI machines
#                                          have no GPU; the app is built the same)
#
# Needs Python 3.10+ (python.org installer or Homebrew) and macOS 12+.
# Builds for the Mac you run it on (Apple Silicon or Intel).
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ needed"'

echo "==> Setting up build environment (.venv-mac)"
"$PY" -m venv .venv-mac
source .venv-mac/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install numpy pillow moderngl glcontext "syphon-python[numpy]" pywebview pyinstaller

if [ -n "${SKIP_GL_CHECK:-}" ]; then
  echo "==> Skipping the OpenGL and Syphon check"
  python -c 'import moderngl, syphon, webview; print("moderngl, syphon and webview import OK")'
else
echo "==> Checking OpenGL, Syphon and the app window"
python - <<'EOF'
import moderngl, syphon, webview
ctx = moderngl.create_standalone_context(require=330)
print("OpenGL:", ctx.info["GL_RENDERER"], ctx.info["GL_VERSION"])
ctx.release()
s = syphon.SyphonMetalServer("Magic Moire Studio build check")
s.stop()
print("Syphon: OK")
EOF
fi

COMMON=(--noconfirm --windowed
        --osx-bundle-identifier com.magicmoirestudio.app
        --icon icon.icns
        --add-data "index.html:." --add-data "resolume/MoireField.glsl:resolume"
        --hidden-import live_output --hidden-import app_state --hidden-import osc_control --hidden-import updater --hidden-import blend --hidden-import presets --hidden-import app_window
        --collect-all syphon --collect-all moderngl --collect-all glcontext --collect-all webview
        --exclude-module tkinter --exclude-module matplotlib
        --exclude-module scipy --exclude-module pandas)

echo "==> Building Magic Moire Studio.app"
pyinstaller "${COMMON[@]}" --name "Magic Moire Studio" moire_studio.py

if [ -n "${FFMPEG_BIN:-}" ]; then
  if otool -L "$FFMPEG_BIN" | grep -qE '/opt/homebrew|/usr/local/(Cellar|opt)'; then
    echo "!! $FFMPEG_BIN links to Homebrew libraries and won't run on other Macs."
    echo "!! Use a static ffmpeg build to make the bundled version."
  else
    echo "==> Building Magic Moire Studio (with ffmpeg).app"
    pyinstaller "${COMMON[@]}" --name "Magic Moire Studio (with ffmpeg)" \
      --add-binary "$FFMPEG_BIN:." moire_studio.py
  fi
fi

echo
echo "Done. Apps are in: $(pwd)/dist"
ls -1 dist | grep '\.app$'
