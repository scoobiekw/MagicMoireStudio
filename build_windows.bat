@echo off
rem Build MagicMoireStudio.exe (uses ffmpeg on PATH) and, if ffmpeg is found,
rem MagicMoireStudio_with_ffmpeg.exe (ffmpeg bundled). Output goes to .\dist
setlocal
cd /d "%~dp0"

python -m pip install numpy pillow moderngl glcontext glfw SpoutGL pyinstaller || exit /b 1

set COMMON=--noconfirm --onefile --add-data "index.html;." --add-data "resolume/MoireField.glsl;resolume" --icon icon.ico --hidden-import live_output --hidden-import app_state --hidden-import osc_control --hidden-import updater --hidden-import blend --hidden-import presets ^
 --collect-all SpoutGL --collect-all glfw --collect-all glcontext --collect-all moderngl ^
 --exclude-module tkinter --exclude-module matplotlib --exclude-module scipy --exclude-module pandas

python -m PyInstaller %COMMON% --name MagicMoireStudio moire_studio.py || exit /b 1

for /f "delims=" %%F in ('where ffmpeg 2^>nul') do (
  python -m PyInstaller %COMMON% --name MagicMoireStudio_with_ffmpeg --add-binary "%%F;." moire_studio.py
  goto done
)
echo ffmpeg not found on PATH - skipped the bundled build.
:done
echo Built into %~dp0dist
