@echo off
rem Build MagicMoireStudio.exe (uses ffmpeg on PATH) and, if ffmpeg is found,
rem MagicMoireStudio_with_ffmpeg.exe (ffmpeg bundled). Output goes to .\dist
setlocal
cd /d "%~dp0"

rem Needs Python 3.12+ (SpoutGL 0.1.2 needs 3.11+). Uses the py launcher's 3.12 unless PYTHON is set.
if not defined PYTHON set PYTHON=py -3.12
%PYTHON% -c "import sys; assert sys.version_info >= (3, 12), 'Python 3.12+ needed'" || exit /b 1

%PYTHON% -m pip install numpy pillow moderngl glcontext glfw SpoutGL pywebview pyinstaller || exit /b 1

rem --windowed: no console; the app shows the page in its own window (app_window.py), output goes to log.txt
set COMMON=--noconfirm --onefile --windowed --add-data "index.html;." --add-data "resolume/MoireField.glsl;resolume" --icon icon.ico --hidden-import live_output --hidden-import app_state --hidden-import osc_control --hidden-import updater --hidden-import blend --hidden-import presets --hidden-import app_window ^
 --collect-all SpoutGL --collect-all glfw --collect-all webview --collect-all glcontext --collect-all moderngl ^
 --exclude-module tkinter --exclude-module matplotlib --exclude-module scipy --exclude-module pandas

%PYTHON% -m PyInstaller %COMMON% --name MagicMoireStudio moire_studio.py || exit /b 1

for /f "delims=" %%F in ('where ffmpeg 2^>nul') do (
  %PYTHON% -m PyInstaller %COMMON% --name MagicMoireStudio_with_ffmpeg --add-binary "%%F;." moire_studio.py
  goto done
)
echo ffmpeg not found on PATH - skipped the bundled build.
:done
echo Built into %~dp0dist
