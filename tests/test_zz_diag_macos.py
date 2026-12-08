"""TEMPORARY diagnostic for macOS; removed before merge."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gl_context import standalone_context  # noqa: E402
from test_lumensynth_interference import render  # noqa: E402

FRAG = """#version 330 core
out vec4 o;
uniform float k;
void main() {
    float x = gl_FragCoord.x * k;
    float d = dFdx(x);
    float f = (gl_FragCoord.x - 0.5) / 128.0 * 0.2;
    float xx = 3.14159265358979 * f;
    o = vec4(d, sin(xx), xx > 0.0 ? sin(xx) / xx : 1.0, cos(2.0 * 3.14159265358979 * f));
}
"""
VERT = """#version 330 core
in vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }
"""


def test_diag():
    ctx = standalone_context(330)
    print("RENDERER", ctx.info["GL_RENDERER"], ctx.info["GL_VERSION"])
    prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
    prog["k"].value = 17.1875
    vbo = ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], "f4").tobytes())
    vao = ctx.vertex_array(prog, [(vbo, "2f", "p")])
    tex = ctx.texture((128, 4), 4, dtype="f4")
    fbo = ctx.framebuffer([tex])
    fbo.use()
    vao.render()
    a = np.frombuffer(tex.read(), "f4").reshape(4, 128, 4)
    f = np.arange(128) / 128 * 0.2
    print("dFdx", a[0, :8, 0], a[1, :8, 0])
    for i in (1, 2, 4, 8, 16, 64, 127):
        x = np.pi * f[i]
        print(f"f={f[i]:.5f} sin gpu={a[0, i, 1]:.7f} np={np.sin(x):.7f}  sinc gpu={a[0, i, 2]:.7f} "
              f"np={np.sinc(f[i]):.7f} cos gpu={a[0, i, 3]:.7f} np={np.cos(2 * x):.7f}")
    for spacing in (1.0, 2.0, 4.0, 16.0, 64.0):
        pic, ph = render(ctx, {"fringe_spacing": spacing})
        print(f"spacing {spacing}: vis(phase B) {ph[..., 2].min():.6f}..{ph[..., 2].max():.6f} "
              f"want {np.sinc(spacing / 128):.6f}")
    assert False, "diagnostic"
