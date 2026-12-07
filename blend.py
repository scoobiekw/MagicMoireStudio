"""Colour blending shared by every renderer.

The same maths runs in three places so they always agree:
  * the browser preview (WebGL 2)       - fragment_shader(webgl=True)
  * the live Spout/Syphon output (GL)   - fragment_shader(webgl=False)
  * MOV / PNG renders (NumPy)           - blend_np()

The patterns themselves are drawn twice, and the two must agree:
  * NumPy, moire_studio.render_pattern(): MOV / PNG renders.
  * GLSL, resolume/MoireField.glsl: drawn procedurally on the GPU by the browser
    preview and the live output (this shader includes it), and by both Resolume
    plugins. One file, so the app and the plugins stay in sync.
A pattern change goes in both. tests/test_resolume_shader.py compares them, and
tests/test_blend_shader.py checks this shader against blend_np(). Moire Synth's mixes,
styles, palettes and rates are its own, not the app's.

Layer A is the backdrop and layer B is drawn on top. For the colour modes we use
the W3C compositing model: the blend function B(Cb, Cs) is mixed in where the
layers overlap, then the result is composited source-over.
"""
import os
import re

import numpy as np

MODES = ["alpha", "add", "difference", "difference_inverted", "xor", "intersect"]
MODE_LABELS = {
    "alpha": "Alpha (normal)",
    "add": "Add",
    "difference": "Difference",
    "difference_inverted": "Difference inverted",
    "xor": "Mask: XOR (holes where both)",
    "intersect": "Mask: intersect (only where both)",
}
MODE_ALIASES = {"union": "alpha", "normal": "alpha", "over": "alpha", "plus": "add",
                "diff": "difference", "difference_inv": "difference_inverted", "inverted": "difference_inverted"}
BACKGROUNDS = {"transparent": None, "white": (1.0, 1.0, 1.0), "black": (0.0, 0.0, 0.0)}

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_color(v, default="#000000"):
    """'#rrggbb' / 'rrggbb' -> normalised '#rrggbb' (or default)."""
    m = _HEX.match(str(v).strip()) if v is not None else None
    return "#" + m.group(1).lower() if m else default


def hex_rgb(h):
    h = parse_color(h)
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def mode_name(v):
    v = MODE_ALIASES.get(str(v).lower(), str(v).lower())
    return v if v in MODES else None


# ------------------------------------------------------------------- GLSL ---
FIELD_GLSL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resolume", "MoireField.glsl")

_BODY = """
uniform int kindA;       // index into moire_studio.PATTERNS
uniform int kindB;
uniform float periodA;   // px at this frame's scale
uniform float periodB;
uniform float dutyA;
uniform float dutyB;
uniform float countA;
uniform float countB;
uniform float ref;       // the frame's long side, for patterns that depend on it (zone plate...)
uniform vec2 offA;
uniform vec2 offB;
uniform float angA;
uniform float angB;
uniform vec2 R;          // frame width, height in px
uniform int mode;        // index into MODES
uniform int hasB;
uniform vec3 colA;
uniform vec3 colB;
uniform int bgOn;        // 0 = transparent output
uniform vec3 bgCol;
out vec4 color;

float cover(int kind, float P, float duty, float n, vec2 off, float ang, vec2 p) {
    vec2 d = p - off;
    float c = cos(ang), s = sin(ang);
    vec2 q = vec2(c * d.x + s * d.y, -s * d.x + c * d.y);   // undo clockwise spin
    Field f = patternField(kind, q, P, floor(n + 0.5), ref);
    return shade(fieldSD(f, duty, P, 0.0), 0, 0.0);
}

void main() {
    // image coordinates: origin at frame centre, y pointing down
    vec2 p = vec2(gl_FragCoord.x, R.y - gl_FragCoord.y) - R * 0.5;
    float aa = cover(kindA, periodA, dutyA, countA, offA, angA, p);
    vec3 prem;
    float a;
    if (hasB == 0) {
        a = aa;
        prem = colA * aa;
    } else {
        float ab = cover(kindB, periodB, dutyB, countB, offB, angB, p);
        if (mode == 4) {            // mask XOR
            a = aa * (1.0 - ab) + ab * (1.0 - aa);
            prem = colA * aa * (1.0 - ab) + colB * ab * (1.0 - aa);
        } else if (mode == 5) {     // mask intersect
            a = aa * ab;
            prem = colB * a;
        } else {
            vec3 bl;
            if (mode == 1) bl = min(colA + colB, vec3(1.0));
            else if (mode == 2) bl = abs(colA - colB);
            else if (mode == 3) bl = vec3(1.0) - abs(colA - colB);
            else bl = colB;
            vec3 cr = (1.0 - aa) * colB + aa * bl;
            prem = ab * cr + (1.0 - ab) * aa * colA;
            a = ab + aa * (1.0 - ab);
        }
    }
    if (bgOn == 1) color = vec4(prem + (1.0 - a) * bgCol, 1.0);
    else color = vec4(a > 0.0 ? prem / a : vec3(0.0), a);
}
"""

VERTEX_GL = """#version 330
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""


def fragment_shader(webgl):
    """The blend shader for WebGL 2 (the preview) or desktop GL 3.3 (the live output)."""
    head = "#version 300 es\nprecision highp float;\nprecision highp int;\n" if webgl else "#version 330\n"
    with open(FIELD_GLSL, encoding="utf-8") as f:
        return head + f.read() + _BODY


def uniforms(state, layers, kinds, scale=1.0):
    """Uniform values (except offsets and angles) for the given state.

    kinds: the pattern names in order (moire_studio.PATTERNS). scale: frame px per
    output px (1 for the live output; the preview is smaller)."""
    A = layers[0]
    B = layers[1] if len(layers) > 1 else A
    bg = BACKGROUNDS.get(state.get("background", "transparent"))
    shape = {"ref": max(float(state.get("width", 1)), float(state.get("height", 1))) * scale}
    for sfx, L in (("A", A), ("B", B)):
        shape.update({"kind" + sfx: kinds.index(L["kind"]), "period" + sfx: float(L["period"]) * scale,
                      "duty" + sfx: float(L["duty"]), "count" + sfx: float(L.get("count", 1))})
    return {
        **shape,
        "mode": MODES.index(mode_name(state.get("mode", "alpha")) or "alpha"),
        "colA": hex_rgb(A.get("color")),
        "colB": hex_rgb(B.get("color")),
        "bgOn": 0 if bg is None else 1,
        "bgCol": bg or (0.0, 0.0, 0.0),
    }


# ------------------------------------------------------------------ NumPy ---
def blend_np(aa, ab, col_a, col_b, mode, background="transparent"):
    """aa, ab: coverage arrays (0..1, ab may be None). Returns uint8 RGBA, or RGB
    when the background is opaque. Mirrors the shader exactly."""
    m = mode_name(mode) or "alpha"
    ca = np.asarray(hex_rgb(col_a), np.float32)
    cb = np.asarray(hex_rgb(col_b), np.float32)
    aa = aa.astype(np.float32)[..., None]
    if ab is None:
        a = aa
        prem = ca * aa
    else:
        ab = ab.astype(np.float32)[..., None]
        if m == "xor":
            a = aa * (1 - ab) + ab * (1 - aa)
            prem = ca * aa * (1 - ab) + cb * ab * (1 - aa)
        elif m == "intersect":
            a = aa * ab
            prem = cb * a
        else:
            bl = {"alpha": cb, "add": np.minimum(ca + cb, 1.0), "difference": np.abs(ca - cb),
                  "difference_inverted": 1.0 - np.abs(ca - cb)}[m]
            cr = (1 - aa) * cb + aa * bl
            prem = ab * cr + (1 - ab) * aa * ca
            a = ab + aa * (1 - ab)
    bg = BACKGROUNDS.get(background)
    if bg is not None:
        rgb = prem + (1 - a) * np.asarray(bg, np.float32)
        return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    with np.errstate(invalid="ignore", divide="ignore"):
        rgb = np.where(a > 0, prem / np.maximum(a, 1e-8), 0.0)
    out = np.concatenate([np.clip(rgb, 0, 1), np.clip(a, 0, 1)], axis=-1)
    return (out * 255 + 0.5).astype(np.uint8)
