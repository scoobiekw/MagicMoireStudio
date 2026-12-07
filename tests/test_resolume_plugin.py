"""Resolume plugin seam: the built MoirePattern plugin, driven through its FFGL entry
point (plugMain) the way Resolume does, must draw what the app draws.

Needs the built plugin (cmake --build build/resolume --config Release, or set
MOIRE_FFGL_PLUGIN) and an OpenGL 4.1 context, so it skips on CI."""
import ctypes
import os
import struct
import sys
import tempfile
import time

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MOIRE_CONFIG_DIR", tempfile.mkdtemp())

moderngl = pytest.importorskip("moderngl")
import moire_studio  # noqa: E402

PLUGIN = os.environ.get("MOIRE_FFGL_PLUGIN") or os.path.join(ROOT, "build", "resolume", "Release", "MoirePattern.dll")
FF_GET_INFO, FF_INITIALISE_V2, FF_DEINITIALISE = 0, 34, 2
FF_GET_NUM_PARAMETERS, FF_GET_PARAMETER_NAME, FF_SET_PARAMETER = 4, 5, 8
FF_SET_BEATINFO, FF_GET_PARAM_GROUP = 38, 50
FF_PROCESS_OPENGL, FF_INSTANTIATE_GL, FF_DEINSTANTIATE_GL = 17, 18, 19
PARAM = {"Pattern": 0, "Spacing": 1, "Weight": 2, "Count": 3, "Spin": 4, "Angle": 5,
         "OffsetX": 6, "OffsetY": 7, "Color": 8, "Color_green": 9, "Color_blue": 10, "Background": 11,
         "Zoom": 12, "Curl": 13}     # added later go last, so saved compositions keep their indices
FOLLOW_SPIN, CLOCKWISE, COUNTERCLOCKWISE = 0, 1, 2


class Host:
    """The few FFGL host calls Resolume makes to draw a source."""

    def __init__(self, path, width, height, params=PARAM):
        self.params = params
        self.ctx = moderngl.create_standalone_context(require=410)
        self.fbo = self.ctx.simple_framebuffer((width, height), components=4)
        self.fbo.use()
        self.width, self.height = width, height
        self.main = ctypes.CDLL(path).plugMain
        self.main.restype = ctypes.c_void_p
        self.main.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        assert self.result(FF_INITIALISE_V2) == 0                   # FF_SUCCESS
        self._viewport = (ctypes.c_uint32 * 4)(0, 0, width, height)
        self.instance = self.main(FF_INSTANTIATE_GL, ctypes.addressof(self._viewport), None)
        assert self.instance, "InstantiateGL failed (shader didn't compile?)"

    def call(self, code, arg=None, instance=None):
        return self.main(code, arg, instance) or 0

    def result(self, code, arg=None, instance=None):
        """A UIntValue result: the low 32 bits of the returned FFMixed union."""
        return self.call(code, arg, instance) & 0xFFFFFFFF

    def set(self, name, value):
        # SetParameterStruct: uint32 index, then an 8-byte FFMixed holding the float's bits
        buf = ctypes.create_string_buffer(struct.pack("<I4xf4x", self.params[name], float(value)))
        assert self.result(FF_SET_PARAMETER, ctypes.addressof(buf), self.instance) == 0

    def name(self, index):
        return ctypes.string_at(self.call(FF_GET_PARAMETER_NAME, index)).decode()

    def group(self, index):
        out = ctypes.create_string_buffer(64)
        # GetStringStruct: uint32 parameter, then StringBufferStruct (char* address, uint32 maxToWrite)
        buf = ctypes.create_string_buffer(struct.pack("<I4xQI4x", index, ctypes.addressof(out), 63))
        assert self.result(FF_GET_PARAM_GROUP, ctypes.addressof(buf)) == 0
        return out.value.decode()

    def beat(self, bpm, bar_phase):
        """What Resolume sends every frame: tempo, and how far through the bar it is (0..1)."""
        buf = ctypes.create_string_buffer(struct.pack("<ff", bpm, bar_phase))
        assert self.result(FF_SET_BEATINFO, ctypes.addressof(buf), self.instance) == 0

    def draw(self):
        """One frame, as uint8 RGBA, top row first."""
        self.fbo.use()
        self.fbo.clear()
        gl = struct.pack("<I4xQI4x", 0, 0, self.fbo.glo)           # no inputs, null array, host FBO
        buf = ctypes.create_string_buffer(gl)
        assert self.result(FF_PROCESS_OPENGL, ctypes.addressof(buf), self.instance) == 0
        self.ctx.finish()
        rgba = np.frombuffer(self.fbo.read(components=4), np.uint8).reshape(self.height, self.width, 4)
        return rgba[::-1]

    def close(self):
        self.main(FF_DEINSTANTIATE_GL, None, self.instance)
        self.call(FF_DEINITIALISE)
        self.ctx.release()


@pytest.fixture
def host():
    if not os.path.exists(PLUGIN):
        pytest.skip(f"plugin not built: {PLUGIN}")
    try:
        h = Host(PLUGIN, 256, 256)
    except moderngl.Error as e:
        pytest.skip(f"no OpenGL 4.1 context: {e}")
    yield h
    h.close()


def test_plugin_describes_itself_as_a_moire_pattern_source(host):
    info = ctypes.string_at(host.call(FF_GET_INFO), 32)
    assert info[8:12] == b"MMSP"
    assert info[12:28].rstrip(b"\0") == b"Moire Pattern"
    assert struct.unpack_from("<I", info, 28)[0] == 1           # FF_SOURCE
    assert host.result(FF_GET_NUM_PARAMETERS) == len(PARAM)


def test_plugin_draws_the_apps_pattern(host):
    for name, value in {"Pattern": 2, "Spacing": 24, "Weight": 0.5, "Count": 12, "Spin": 0, "Angle": 0,
                        "OffsetX": 0, "OffsetY": 0, "Color": 1, "Color_green": 1, "Color_blue": 1,
                        "Background": 1}.items():                    # white concentric circles on black
        host.set(name, value)

    frame = host.draw()

    app = moire_studio.render_pattern("circles", 256, 24.0, 0.5, 12, 256)
    assert (frame[..., 3] == 255).all()                             # opaque black background
    assert np.abs(frame[..., 0] / 255.0 - app).mean() < 0.01


def spiral_on_black(host, **extra):
    for name, value in {"Pattern": 5, "Spacing": 24, "Weight": 0.5, "Count": 3, "Spin": 0, "Angle": 0,
                        "OffsetX": 0, "OffsetY": 0, "Color": 1, "Color_green": 1, "Color_blue": 1,
                        "Background": 1, "Zoom": 1, "Curl": FOLLOW_SPIN, **extra}.items():
        host.set(name, value)
    return host.draw()[..., 0] / 255.0


def spiral(bend, zoom=1.0):
    return moire_studio.render_pattern("spiral", 256, 24.0, 0.5, 3, 256, zoom=zoom, bend=bend)


def test_zoom_scales_the_pattern(host):
    frame = spiral_on_black(host, Zoom=2.5, Curl=COUNTERCLOCKWISE)
    assert np.abs(frame - spiral(1.0, zoom=2.5)).mean() < 0.01


@pytest.mark.parametrize("curl, bend", [(CLOCKWISE, -1.0), (COUNTERCLOCKWISE, 1.0)])
def test_fixed_curl_bends_the_arms_that_way(host, curl, bend):
    assert np.abs(spiral_on_black(host, Curl=curl, Spin=-20) - spiral(bend)).mean() < 0.01


def test_follow_spin_starts_trailing_the_spin_without_winding_round(host):
    # the first frame knows the spin: a clockwise one is trailed at once (as the app opens)
    assert np.abs(spiral_on_black(host, Spin=0.001) - spiral(-1.0)).mean() < 0.01


def turned_spiral(degrees, bend):
    """The app's 3-arm spiral, curled by bend and turned clockwise by degrees."""
    big = 368                                        # covers 256 x 256 at any turn
    a = moire_studio.pattern_u8("spiral", big, 24.0, 0.5, 3, 256, bend=bend)
    return moire_studio.layer_frame(Image.fromarray(a, "L"), big, 0, 0, 256, 256, degrees)


def test_reversed_spin_eases_a_following_spiral_round(host):
    # Spin 90 then -90: easing, the spiral first carries on clockwise, at 90 - 36u deg/s for
    # u seconds, so half a second on it has turned 90u - 18u^2 = ~40 deg, not back 45.
    spiral_on_black(host, Spin=90)
    host.set("Spin", -90)
    start = time.perf_counter()
    while time.perf_counter() - start < 0.5:
        time.sleep(0.02)
        frame = host.draw()[..., 0] / 255.0
    u = time.perf_counter() - start
    eased, instant, bend = 90 * u - 18 * u * u, -90 * u, -1 + 0.4 * u    # the arms straighten either way
    assert np.abs(frame - turned_spiral(eased, bend)).mean() < 0.05
    assert np.abs(frame - turned_spiral(instant, bend)).mean() > 0.2
