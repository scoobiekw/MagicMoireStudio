"""Resolume plugins carry the app's version, and tools/install_plugins.ps1 keeps the installed
ones current (#17: Resolume ran plugins from before Zoom with nothing to show they were old).

The version tests need the built plugins (cmake --build build/resolume --config Release), so
they skip on CI. The install tests drive the script on stand-in DLLs and a throwaway
Documents folder, on Windows."""
import ctypes
import hashlib
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app_state import APP_VERSION  # noqa: E402

BUILT = os.path.join(ROOT, "build", "resolume", "Release")
SCRIPT = os.path.join(ROOT, "tools", "install_plugins.ps1")
PLUGINS = ("MoirePattern.dll", "MoireSynth.dll")
FF_GET_EXTENDED_INFO = 13
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Resolume plugin install is Windows")


@pytest.mark.parametrize("name", PLUGINS)
def test_built_plugin_reports_the_app_version(name):
    path = os.path.join(BUILT, name)
    if not os.path.exists(path):
        pytest.skip(f"plugin not built: {path}")
    main = ctypes.CDLL(path).plugMain
    main.restype = ctypes.c_void_p
    main.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]

    # PluginExtendedInfoStruct: uint32 major, uint32 minor, char* description, char* about
    class Info(ctypes.Structure):
        _fields_ = [("major", ctypes.c_uint32), ("minor", ctypes.c_uint32),
                    ("description", ctypes.c_char_p), ("about", ctypes.c_char_p)]
    info = Info.from_address(main(FF_GET_EXTENDED_INFO, None, None))
    major, minor = (int(n) for n in APP_VERSION.split(".")[:2])
    assert (info.major, info.minor) == (major, minor)
    assert info.about.decode().startswith(f"Magic Moire Studio {APP_VERSION} (")


def fake_dll(path, about):
    """A stand-in plugin: bytes around the about text, as a real DLL holds it."""
    with open(path, "wb") as f:
        f.write(b"MZ\0\0" + os.urandom(64) + about.encode() + b"\0" + os.urandom(64))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run(docs, build, *args):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SCRIPT,
                        "-Documents", str(docs), "-BuildDir", str(build), *args],
                       capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


@pytest.fixture
def setup(tmp_path):
    build, docs = tmp_path / "build", tmp_path / "Documents"
    build.mkdir()
    for p in PLUGINS:
        fake_dll(build / p, "Magic Moire Studio 9.9.9 (abc1234)")
    fx = docs / "Resolume Arena" / "Extra Effects"
    fx.mkdir(parents=True)
    for p in PLUGINS:
        fake_dll(fx / p, "no version in here")          # installed before plugins had versions
    return docs, build, fx


@windows_only
def test_check_reports_old_plugins_without_touching_them(setup):
    docs, build, fx = setup
    before = {p: sha(fx / p) for p in PLUGINS}
    code, out = run(docs, build, "-Check")
    assert code == 1, out
    assert out.count("STALE") == 2 and "unversioned" in out and "9.9.9 (abc1234)" in out
    assert {p: sha(fx / p) for p in PLUGINS} == before


@windows_only
def test_install_backs_up_the_old_plugins_and_installs_the_built_ones(setup):
    docs, build, fx = setup
    old = {p: sha(fx / p) for p in PLUGINS}
    code, out = run(docs, build, "-SkipBuild")
    assert code == 0, out
    for p in PLUGINS:
        assert sha(fx / p) == sha(build / p)
    backups = list((docs / "Resolume Arena" / "Moire plugins backup").iterdir())
    assert len(backups) == 1
    assert {p: sha(backups[0] / p) for p in PLUGINS} == old
    assert not (docs / "Resolume Avenue").exists()       # only the Resolume apps that are there

    code, out = run(docs, build, "-Check")
    assert code == 0, out
    assert out.count("OK") == 2 and "9.9.9 (abc1234)" in out


@windows_only
def test_install_skips_plugins_already_current(setup):
    docs, build, fx = setup
    for p in PLUGINS:
        shutil.copy(build / p, fx / p)
    code, out = run(docs, build, "-SkipBuild")
    assert code == 0, out
    assert out.count("Already installed") == 2
    assert not (docs / "Resolume Arena" / "Moire plugins backup").exists()


@windows_only
def test_missing_plugins_are_installed_and_checked_as_missing(setup):
    docs, build, fx = setup
    for p in PLUGINS:
        os.remove(fx / p)
    code, out = run(docs, build, "-Check")
    assert code == 1 and out.count("MISSING") == 2, out
    code, out = run(docs, build, "-SkipBuild")
    assert code == 0, out
    assert all(sha(fx / p) == sha(build / p) for p in PLUGINS)
