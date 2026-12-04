"""Real-time GPU renderer for Magic Moire Studio with live video sharing.

Windows: Spout  (SpoutGL)       - GPU texture shared directly.
macOS:   Syphon (syphon-python) - frame read back from the GPU and published
                                  through a Syphon Metal server.

The two pattern layers are uploaded once as textures (the same anti-aliased
images the MOV renderer uses); each frame the GPU rotates/offsets and blends
them.
"""
import math
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

IS_MAC = sys.platform == "darwin"
BACKEND_NAME = "Syphon" if IS_MAC else "Spout"
GL_TEXTURE_2D = 0x0DE1

import blend

VERT = blend.VERTEX_GL
FRAG = blend.fragment_shader(webgl=False)


# ------------------------------------------------------------------ backends ---
class _SpoutBackend:
    """Shares the framebuffer texture directly (no copy back to the CPU)."""

    def __init__(self, name):
        import SpoutGL
        self.sender = SpoutGL.SpoutSender()
        self.sender.setSenderName(name)
        self.name = name

    def publish(self, fbo, fbo_tex, width, height, flip):
        # GL textures are stored bottom-up, which is what Spout receivers expect.
        self.sender.sendTexture(fbo_tex.glo, GL_TEXTURE_2D, width, height, bool(flip), 0)
        self.sender.setFrameSync(self.name)

    def close(self):
        self.sender.releaseSender()


class _SyphonBackend:
    """Reads the frame back and publishes it through a Syphon Metal server."""

    def __init__(self, name):
        import syphon
        from syphon.utils.numpy import copy_image_to_mtl_texture
        from syphon.utils.raw import create_mtl_texture
        self._copy = copy_image_to_mtl_texture
        self._create = create_mtl_texture
        self.server = syphon.SyphonMetalServer(name)
        self.texture = None
        self.tex_size = None

    def publish(self, fbo, fbo_tex, width, height, flip):
        data = fbo.read(components=4, alignment=1)
        img = np.frombuffer(data, np.uint8).reshape(height, width, 4)
        if not flip:
            img = img[::-1]  # GL rows are bottom-up; Metal textures are top-down
        if self.texture is None or self.tex_size != (width, height):
            self.texture = self._create(self.server.device, width, height)
            self.tex_size = (width, height)
        self._copy(np.ascontiguousarray(img), self.texture)
        self.server.publish_frame_texture(self.texture)

    def close(self):
        self.server.stop()


def _make_backend(name):
    return _SyphonBackend(name) if IS_MAC else _SpoutBackend(name)


# --------------------------------------------------------------- GL context ---
def _make_context():
    """Returns (moderngl context, cleanup function)."""
    import moderngl
    if IS_MAC:
        # GLFW windows must be created on the main thread on macOS; a standalone
        # CGL context works from this background thread.
        ctx = moderngl.create_standalone_context(require=330)
        return ctx, ctx.release

    import glfw
    if not glfw.init():
        raise RuntimeError("Could not initialise OpenGL (glfw).")
    glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    window = glfw.create_window(64, 64, "Magic Moire Studio live", None, None)
    if not window:
        glfw.terminate()
        raise RuntimeError("Could not create an OpenGL 3.3 context.")
    glfw.make_context_current(window)
    ctx = moderngl.create_context()

    def cleanup():
        glfw.destroy_window(window)
        glfw.terminate()
    return ctx, cleanup


# ---------------------------------------------------------------- live output ---
class LiveOutput:
    """Owns a background thread with an OpenGL context and a Spout/Syphon sender."""

    backend = BACKEND_NAME

    def __init__(self, layer_canvas, loop_seconds, canvas_size):
        self._layer_canvas = layer_canvas      # (layer, width, height) -> (PIL L image, big, ox, oy)
        self._canvas_size = canvas_size        # state -> (width, height), rounded for the GPU
        self._loop_seconds = loop_seconds
        self._lock = threading.Lock()
        self._params = None
        self._thread = None
        self._stop = threading.Event()
        self._t_base = 0.0
        self._wall_base = time.perf_counter()
        self._playing = True
        self.status = {"running": False, "fps": 0.0, "name": "", "width": 0, "height": 0, "error": "",
                       "backend": BACKEND_NAME}

    # ---------------------------------------------------------------- control
    def update(self, params):
        with self._lock:
            self._params = params
            if params.get("sync"):
                self._t_base = float(params.get("t", 0.0))
                self._wall_base = time.perf_counter()
                self._playing = bool(params.get("playing", True))
        want = bool(params.get("enabled"))
        if want and not (self._thread and self._thread.is_alive()):
            self._stop.clear()
            self.status["error"] = ""
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        elif not want and self._thread and self._thread.is_alive():
            self._stop.set()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _now(self):
        with self._lock:
            if self._playing:
                return self._t_base + (time.perf_counter() - self._wall_base)
            return self._t_base

    # ----------------------------------------------------------------- thread
    def _run(self):
        import moderngl

        cleanup = sender = None
        try:
            ctx, cleanup = _make_context()
            prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
            vao = ctx.vertex_array(prog, [])
            prog["texA"].value = 0
            prog["texB"].value = 1

            pool = ThreadPoolExecutor(max_workers=2)
            tex = [None, None]        # (key, moderngl texture, big)
            pending = [None, None]    # (key, future)
            fbo = fbo_tex = None
            fbo_size = None
            sender_name = None
            frames, fps_t0 = 0, time.perf_counter()
            next_frame = time.perf_counter()

            while not self._stop.is_set():
                with self._lock:
                    P = self._params
                size = width, height = self._canvas_size(P)
                fps = max(1.0, float(P.get("fps", 30)))
                name = (P.get("name") or "Magic Moire Studio").strip()[:250]
                flip = bool(P.get("flip"))

                if name != sender_name:
                    if sender:
                        sender.close()
                    sender = _make_backend(name)
                    sender_name = name

                if size != fbo_size:
                    if fbo:
                        fbo.release()
                        fbo_tex.release()
                    fbo_tex = ctx.texture(size, 4)
                    fbo = ctx.framebuffer(color_attachments=[fbo_tex])
                    fbo_size = size

                # (Re)build pattern textures off-thread; keep showing the old one meanwhile.
                for i, L in enumerate(P["layers"][:2]):
                    if i == 1 and not L.get("on", True):
                        continue
                    key = (L["kind"], float(L["period"]), float(L["duty"]), int(L.get("count", 1)),
                           int(round(L.get("x", 0))), int(round(L.get("y", 0))), size)
                    if tex[i] and tex[i][0] == key:
                        continue
                    if pending[i] is None or pending[i][0] != key:
                        pending[i] = (key, pool.submit(self._layer_canvas, dict(L), width, height))
                    if pending[i][1].done():
                        img, big, _, _ = pending[i][1].result()
                        t = ctx.texture((big, big), 1, img.tobytes(), alignment=1)
                        t.filter = (moderngl.LINEAR, moderngl.LINEAR)
                        t.repeat_x = t.repeat_y = False
                        if tex[i]:
                            tex[i][1].release()
                        tex[i] = (key, t, big)
                        pending[i] = None

                if tex[0]:
                    t_now = self._now()
                    T, _ = self._loop_seconds(P["layers"])
                    if T:
                        t_now %= T
                    LA, LB = P["layers"][0], P["layers"][1]
                    fbo.use()
                    ctx.clear(0, 0, 0, 0)
                    tex[0][1].use(0)
                    prog["bigA"].value = float(tex[0][2])
                    prog["offA"].value = (float(LA.get("x", 0)), float(LA.get("y", 0)))
                    prog["angA"].value = math.radians(float(LA.get("angle", 0)) + float(LA["spin"]) * t_now)
                    if tex[1] and LB.get("on", True):
                        tex[1][1].use(1)
                        prog["bigB"].value = float(tex[1][2])
                        prog["offB"].value = (float(LB.get("x", 0)), float(LB.get("y", 0)))
                        prog["angB"].value = math.radians(float(LB.get("angle", 0)) + float(LB["spin"]) * t_now)
                    hasB = 1 if tex[1] and LB.get("on", True) else 0
                    prog["hasB"].value = hasB
                    prog["R"].value = (float(width), float(height))
                    for k, v in blend.uniforms(P, P["layers"]).items():
                        prog[k].value = v
                    vao.render(vertices=3)
                    ctx.finish()
                    sender.publish(fbo, fbo_tex, width, height, flip)
                    frames += 1

                now = time.perf_counter()
                if now - fps_t0 >= 1.0:
                    self.status.update(running=True, fps=frames / (now - fps_t0), name=sender_name,
                                       width=width, height=height, error="")
                    frames, fps_t0 = 0, now
                next_frame += 1.0 / fps
                delay = next_frame - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                else:
                    next_frame = time.perf_counter()  # running behind: don't try to catch up
        except Exception as e:
            self.status.update(error=f"{BACKEND_NAME} error: {e}")
        finally:
            try:
                if sender:
                    sender.close()
            except Exception:
                pass
            if cleanup:
                cleanup()
            self.status.update(running=False, fps=0.0)
