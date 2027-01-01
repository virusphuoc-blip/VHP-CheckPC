"""GPU Stress & Benchmark Studio (3D OpenGL Shaders, Real-time Telemetry, VRAM Integrity)."""
from __future__ import annotations

import time
from typing import Any

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QPainter, QPen, QSurfaceFormat
from PyQt6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLFramebufferObject,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTextureBlitter,
    QOpenGLVersionFunctionsFactory,
    QOpenGLVersionProfile,
)
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core import gpu_bench as G
from ui.widgets import Badge, Card, Hint, run_async

# ------------------------------------------------------------------ GLSL Shaders (#version 120 để chạy mọi GPU OpenGL 2.1+)
_VERT_SRC = """
#version 120
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
    v_uv = a_pos * 0.5 + 0.5;
    gl_Position = vec4(a_pos, 0.0, 1.0);
}
"""

_FURMARK_FRAG = """
#version 120
varying vec2 v_uv;
uniform float u_time;
uniform vec2 u_res;
uniform int u_quality;

float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float noise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(mix(hash(i + vec3(0,0,0)), hash(i + vec3(1,0,0)), f.x),
            mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
        mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x),
            mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
}

float mapTorus(vec3 p) {
    float a = u_time * 0.65;
    float ca = cos(a), sa = sin(a);
    p.xz = mat2(ca, -sa, sa, ca) * p.xz;
    p.xy = mat2(cos(a*0.7), -sin(a*0.7), sin(a*0.7), cos(a*0.7)) * p.xy;
    vec2 q = vec2(length(p.xz) - 1.15, p.y);
    float twist = atan(p.z, p.x) * 6.0 + u_time * 2.0;
    float disp = 0.12 * sin(twist) * cos(atan(q.y, q.x) * 5.0);
    float fur = 0.14 * noise(p * 7.5 + vec3(0.0, 0.0, u_time * 0.8));
    return length(q) - (0.45 + disp + fur);
}

vec3 calcNormal(vec3 p) {
    vec2 e = vec2(0.004, 0.0);
    return normalize(vec3(
        mapTorus(p + e.xyy) - mapTorus(p - e.xyy),
        mapTorus(p + e.yxy) - mapTorus(p - e.yxy),
        mapTorus(p + e.yyx) - mapTorus(p - e.yyx)
    ));
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * u_res) / min(u_res.x, u_res.y);
    vec3 ro = vec3(0.0, 0.0, 3.1);
    vec3 rd = normalize(vec3(uv, -1.35));

    int steps = (u_quality == 1) ? 28 : ((u_quality == 2) ? 56 : 96);
    float t = 0.0;
    float glow = 0.0;
    bool hit = false;
    for (int i = 0; i < 96; i++) {
        if (i >= steps) break;
        vec3 p = ro + rd * t;
        float d = mapTorus(p);
        glow += exp(-abs(d) * 6.0) * 0.028;
        if (d < 0.003) {
            hit = true;
            break;
        }
        t += d * 0.62;
        if (t > 6.5) break;
    }

    vec3 bg = mix(vec3(0.03, 0.05, 0.10), vec3(0.12, 0.04, 0.02), length(uv) * 0.7);
    vec3 col = bg + vec3(1.0, 0.45, 0.1) * glow;

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 n = calcNormal(p);
        vec3 l1 = normalize(vec3(2.0, 2.5, 2.0));
        vec3 l2 = normalize(vec3(-2.5, -1.0, 1.5));
        float diff1 = max(dot(n, l1), 0.0);
        float diff2 = max(dot(n, l2), 0.0);
        vec3 h1 = normalize(l1 - rd);
        float spec = pow(max(dot(n, h1), 0.0), 48.0);
        float rim = pow(1.0 - max(dot(n, -rd), 0.0), 3.0);
        float f_pat = noise(p * 14.0);
        vec3 baseCol = mix(vec3(0.95, 0.35, 0.06), vec3(1.0, 0.85, 0.25), f_pat);
        col = baseCol * (0.18 + 0.85 * diff1 + 0.35 * diff2) + vec3(1.0, 0.9, 0.7) * spec * 0.8 + vec3(0.2, 0.6, 1.0) * rim * 0.45;
    }
    gl_FragColor = vec4(pow(clamp(col, 0.0, 1.0), vec3(0.85)), 1.0);
}
"""

_FRACTAL_FRAG = """
#version 120
varying vec2 v_uv;
uniform float u_time;
uniform vec2 u_res;
uniform int u_quality;

float mandelbulb(vec3 pos, out float trap) {
    vec3 z = pos;
    float dr = 1.0;
    float r = 0.0;
    trap = 1e10;
    float power = 6.0 + 2.0 * sin(u_time * 0.35);
    int iters = (u_quality == 1) ? 4 : ((u_quality == 2) ? 7 : 10);
    for (int i = 0; i < 10; i++) {
        if (i >= iters) break;
        r = length(z);
        if (r > 2.0) break;
        trap = min(trap, r);
        float theta = acos(clamp(z.z / max(r, 1e-5), -1.0, 1.0));
        float phi = atan(z.y, z.x);
        dr = pow(r, power - 1.0) * power * dr + 1.0;
        float zr = pow(r, power);
        theta *= power;
        phi *= power;
        z = zr * vec3(sin(theta) * cos(phi), sin(phi) * sin(theta), cos(theta)) + pos;
    }
    return 0.5 * log(max(r, 1e-5)) * r / max(dr, 1e-5);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * u_res) / min(u_res.x, u_res.y);
    float a = u_time * 0.4;
    vec3 ro = vec3(2.35 * sin(a), 0.7 * sin(u_time * 0.25), 2.35 * cos(a));
    vec3 ww = normalize(-ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + 1.5 * ww);

    int steps = (u_quality == 1) ? 32 : ((u_quality == 2) ? 64 : 100);
    float t = 0.0;
    float trap = 0.0;
    bool hit = false;
    int used = 0;
    for (int i = 0; i < 100; i++) {
        if (i >= steps) break;
        used = i;
        float tr;
        float d = mandelbulb(ro + rd * t, tr);
        trap = tr;
        if (d < 0.002) {
            hit = true;
            break;
        }
        t += d * 0.8;
        if (t > 5.0) break;
    }

    vec3 col = vec3(0.02, 0.04, 0.09) + vec3(0.05, 0.15, 0.35) * (float(used) / float(steps));
    if (hit) {
        float ao = 1.0 - float(used) / float(steps);
        vec3 pal = 0.5 + 0.5 * cos(6.2831 * (trap * 1.4 + vec3(0.0, 0.33, 0.67)) + u_time * 0.4);
        col = pal * ao * 1.25;
    }
    gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

_GEOMETRY_FRAG = """
#version 120
varying vec2 v_uv;
uniform float u_time;
uniform vec2 u_res;
uniform int u_quality;

float heightFn(vec2 p) {
    float h = sin(p.x * 1.4 + u_time * 1.8) * cos(p.y * 1.3 - u_time * 1.2) * 0.35;
    h += sin(length(p) * 3.0 - u_time * 2.5) * 0.15;
    if (u_quality >= 2) {
        h += sin(p.x * 4.2 - u_time * 2.1) * cos(p.y * 3.7 + u_time) * 0.06;
    }
    if (u_quality >= 3) {
        h += sin(p.x * 11.0 + p.y * 9.0 + u_time * 4.0) * 0.02;
    }
    return h;
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * u_res) / min(u_res.x, u_res.y);
    vec3 ro = vec3(0.0, 1.8, 3.6);
    vec3 rd = normalize(vec3(uv.x, uv.y - 0.25, -1.3));

    int steps = (u_quality == 1) ? 36 : ((u_quality == 2) ? 68 : 110);
    float t = 0.2;
    bool hit = false;
    vec3 p = ro;
    for (int i = 0; i < 110; i++) {
        if (i >= steps) break;
        p = ro + rd * t;
        float h = heightFn(p.xz);
        float d = p.y - h;
        if (d < 0.01) {
            hit = true;
            break;
        }
        t += max(d * 0.45, 0.03);
        if (t > 14.0) break;
    }

    vec3 sky = mix(vec3(0.05, 0.12, 0.25), vec3(0.35, 0.65, 0.95), clamp(uv.y + 0.4, 0.0, 1.0));
    vec3 col = sky;
    if (hit) {
        vec2 e = vec2(0.02, 0.0);
        vec3 n = normalize(vec3(
            heightFn(p.xz - e.xy) - heightFn(p.xz + e.xy),
            0.04,
            heightFn(p.xz - e.yx) - heightFn(p.xz + e.yx)
        ));
        vec3 l = normalize(vec3(0.6, 0.8, 0.4));
        float diff = max(dot(n, l), 0.0);
        vec3 r = reflect(-l, n);
        float spec = pow(max(dot(-rd, r), 0.0), 32.0);
        vec3 water = mix(vec3(0.02, 0.22, 0.45), vec3(0.08, 0.68, 0.85), clamp(p.y + 0.5, 0.0, 1.0));
        col = water * (0.25 + 0.85 * diff) + vec3(1.0) * spec * 0.7;
        float fog = exp(-0.08 * t);
        col = mix(sky, col, fog);
    }
    gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

_ARTIFACT_FRAG = """
#version 120
varying vec2 v_uv;
uniform float u_time;
uniform vec2 u_res;
uniform int u_quality;

void main() {
    vec2 px = gl_FragCoord.xy;
    float bar = step(0.5, fract((px.x - u_time * 260.0) / 160.0));
    float checker = mod(floor(px.x / 16.0) + floor(px.y / 16.0), 2.0);
    if (v_uv.y > 0.72) {
        // Thanh kiểm tra tearing chuyển động ngang tốc độ cao
        vec3 c = mix(vec3(0.05), vec3(0.95), bar);
        gl_FragColor = vec4(c, 1.0);
    } else if (v_uv.y > 0.42) {
        // Dải màu chuẩn + gradient mượt kiểm tra banding/artifact
        float hue = fract(v_uv.x + u_time * 0.08);
        vec3 rgb = clamp(abs(mod(hue * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
        gl_FragColor = vec4(rgb * (0.3 + 0.7 * v_uv.x), 1.0);
    } else {
        // Lưới checkerboard tần số cao
        float pulse = 0.5 + 0.5 * sin(u_time * 3.0);
        vec3 c = mix(vec3(0.08, 0.1, 0.14), vec3(0.2 + 0.7 * pulse, 0.85, 0.95), checker);
        gl_FragColor = vec4(c, 1.0);
    }
}
"""

SCENES = [
    ("furmark", "FurMark Stress (Volumetric Torus)", _FURMARK_FRAG),
    ("fractal", "3D Mandelbulb Raymarch (Shader)", _FRACTAL_FRAG),
    ("geometry", "3D Wave & Lighting (Game-like)", _GEOMETRY_FRAG),
    ("artifact", "Artifact & Tearing Scanner", _ARTIFACT_FRAG),
]

RESOLUTIONS = [
    ("720p (1280×720)", 1280, 720),
    ("1080p (1920×1080)", 1920, 1080),
    ("1440p (2560×1440)", 2560, 1440),
    ("Native (Theo cửa sổ)", 0, 0),
]


def _set_swap_interval(interval: int) -> bool:
    """Tắt/bật VSync trên Windows qua wglSwapIntervalEXT (phải gọi khi context đang current)."""
    import sys

    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        wgl = ctypes.windll.opengl32
        wgl.wglGetProcAddress.restype = ctypes.c_void_p
        wgl.wglGetProcAddress.argtypes = [ctypes.c_char_p]
        addr = wgl.wglGetProcAddress(b"wglSwapIntervalEXT")
        if not addr:
            return False
        fn = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int)(addr)
        fn(int(interval))
        return True
    except Exception:
        return False


class _GpuViewport(QOpenGLWidget):
    """Viewport OpenGL 3D thực thụ: render ra FBO độ phân giải chuẩn và blit lên màn hình."""

    gl_ready = pyqtSignal(str, str, str)
    frame_rendered = pyqtSignal(float)  # frame_time_ms

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 320)
        self._gl = None
        self._programs: dict[str, QOpenGLShaderProgram] = {}
        self._vbo: QOpenGLBuffer | None = None
        self._blitter: QOpenGLTextureBlitter | None = None
        self._fbo: QOpenGLFramebufferObject | None = None

        self._running = False
        self._scene_key = "furmark"
        self._quality = 2
        self._passes = 1
        self.vsync_off = True
        self._target_w = 1920
        self._target_h = 1080
        self._t_start = 0.0
        self._last_frame_t = 0.0

        self.renderer = "Unknown"
        self.vendor = "Unknown"
        self.gl_version = "Unknown"

    def configure(self, scene_key: str, width: int, height: int, quality: int) -> None:
        self._scene_key = scene_key
        self._target_w = width
        self._target_h = height
        self._quality = quality
        self._passes = {1: 1, 2: 2, 3: 4}.get(quality, 2)

    def start_render(self) -> None:
        self._running = True
        now = time.perf_counter()
        self._t_start = now
        self._last_frame_t = now
        self.update()

    def stop_render(self) -> None:
        self._running = False
        self.update()

    def current_render_size(self) -> tuple[int, int]:
        if self._target_w > 0 and self._target_h > 0:
            return self._target_w, self._target_h
        dpr = self.devicePixelRatioF()
        return max(320, int(self.width() * dpr)), max(240, int(self.height() * dpr))

    def initializeGL(self) -> None:  # noqa: N802
        ctx = self.context()
        _set_swap_interval(0 if self.vsync_off else 1)  # tắt VSync để đo FPS tối đa
        prof = QOpenGLVersionProfile()
        prof.setVersion(2, 0)
        self._gl = QOpenGLVersionFunctionsFactory.get(prof, ctx)
        if self._gl is not None:
            self.renderer = str(self._gl.glGetString(0x1F01) or "Unknown")
            self.vendor = str(self._gl.glGetString(0x1F00) or "Unknown")
            self.gl_version = str(self._gl.glGetString(0x1F02) or "Unknown")

        for key, _, frag in SCENES:
            prog = QOpenGLShaderProgram(self)
            prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, _VERT_SRC)
            prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, frag)
            prog.link()
            self._programs[key] = prog

        # Quad VBO (-1..1)
        import struct

        verts = struct.pack("8f", -1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0)
        self._vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self._vbo.create()
        self._vbo.bind()
        self._vbo.allocate(verts, len(verts))
        self._vbo.release()

        self._blitter = QOpenGLTextureBlitter()
        self._blitter.create()

        self.gl_ready.emit(self.renderer, self.vendor, self.gl_version)

    def paintGL(self) -> None:  # noqa: N802
        if self._gl is None:
            return
        gl = self._gl
        dpr = self.devicePixelRatioF()
        win_w = max(1, int(self.width() * dpr))
        win_h = max(1, int(self.height() * dpr))

        if not self._running:
            gl.glViewport(0, 0, win_w, win_h)
            gl.glClearColor(0.04, 0.06, 0.10, 1.0)
            gl.glClear(0x00004000)  # GL_COLOR_BUFFER_BIT
            if self._fbo is not None and self._fbo.isValid() and self._blitter is not None:
                self._blit_fbo(win_w, win_h)
            return

        rw, rh = self.current_render_size()
        if self._fbo is None or self._fbo.width() != rw or self._fbo.height() != rh:
            self._fbo = QOpenGLFramebufferObject(rw, rh)

        prog = self._programs.get(self._scene_key) or next(iter(self._programs.values()))
        now = time.perf_counter()
        elapsed = now - self._t_start

        if self._fbo is not None and self._fbo.isValid():
            # Render nhiều pass mỗi frame để đo thời gian GPU thuần (bỏ qua chờ VSync)
            passes = self._passes
            t_gpu0 = time.perf_counter()
            self._fbo.bind()
            gl.glViewport(0, 0, rw, rh)
            prog.bind()
            for _ in range(passes):
                prog.setUniformValue("u_time", float(elapsed))
                prog.setUniformValue("u_res", float(rw), float(rh))
                prog.setUniformValue("u_quality", int(self._quality))

                if self._vbo is not None:
                    self._vbo.bind()
                    loc = prog.attributeLocation("a_pos")
                    if loc >= 0:
                        prog.enableAttributeArray(loc)
                        prog.setAttributeBuffer(loc, 0x1406, 0, 2, 8)  # GL_FLOAT
                        gl.glDrawArrays(0x0005, 0, 4)  # GL_TRIANGLE_STRIP
                        prog.disableAttributeArray(loc)
                    self._vbo.release()

            gl.glFinish()  # chờ GPU làm xong TRƯỚC khi blit (đo chính xác)
            gpu_ms = (time.perf_counter() - t_gpu0) * 1000.0 / passes
            prog.release()
            self._fbo.release()

            # Blit về màn hình giữ tỉ lệ
            gl.glViewport(0, 0, win_w, win_h)
            gl.glClearColor(0.04, 0.06, 0.10, 1.0)
            gl.glClear(0x00004000)
            self._blit_fbo(win_w, win_h)

            self.frame_rendered.emit(gpu_ms)

        if self._running:
            QTimer.singleShot(0, self.update)

    def _blit_fbo(self, win_w: int, win_h: int) -> None:
        if self._fbo is None or self._blitter is None or self._gl is None:
            return
        from PyQt6.QtCore import QRect, QRectF

        fw, fh = self._fbo.width(), self._fbo.height()
        scale = min(win_w / max(fw, 1), win_h / max(fh, 1))
        dw, dh = int(fw * scale), int(fh * scale)
        ox, oy = (win_w - dw) // 2, (win_h - dh) // 2
        self._gl.glViewport(ox, oy, dw, dh)
        self._blitter.bind()
        target_rect = QRect(0, 0, dw, dh)
        mat = QOpenGLTextureBlitter.targetTransform(QRectF(target_rect), QRect(0, 0, dw, dh))
        self._blitter.blit(self._fbo.texture(), mat, QOpenGLTextureBlitter.Origin.OriginBottomLeft)
        self._blitter.release()


class _GpuChart(QWidget):
    """Biểu đồ real-time: FPS (xanh dương), Nhiệt độ GPU °C (đỏ), Xung Core MHz (xanh lá)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(145)
        self._fps: list[float] = []
        self._temps: list[float] = []
        self._clocks: list[float] = []

    def add_point(self, fps: float | None, temp: float | None, clock: float | None) -> None:
        if fps is not None:
            self._fps.append(fps)
        if temp is not None:
            self._temps.append(temp)
        if clock is not None:
            self._clocks.append(clock)
        for arr in (self._fps, self._temps, self._clocks):
            if len(arr) > 120:
                del arr[0]
        self.update()

    def reset(self) -> None:
        self._fps.clear()
        self._temps.clear()
        self._clocks.clear()
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#ffffff"))
        p.setPen(QPen(QColor("#e2e8f0"), 1))
        p.drawRect(0, 0, w - 1, h - 1)
        for i in range(1, 4):
            p.drawLine(0, h * i // 4, w, h * i // 4)

        def _draw_series(data: list[float], max_val: float, color: str) -> None:
            if len(data) < 2:
                return
            p.setPen(QPen(QColor(color), 2))
            pts = []
            for i, v in enumerate(data):
                x = int(i / max(len(data) - 1, 1) * (w - 20)) + 10
                y = int(h - 14 - (min(v, max_val) / max(max_val, 1.0)) * (h - 28))
                pts.append((x, y))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(*a, *b)

        max_fps = max(max(self._fps) * 1.15, 60.0) if self._fps else 120.0
        max_clk = max(max(self._clocks) * 1.15, 1000.0) if self._clocks else 2200.0

        _draw_series(self._fps, max_fps, "#0ea5e9")
        _draw_series(self._temps, 105.0, "#dc2626")
        _draw_series(self._clocks, max_clk, "#16a34a")

        p.setPen(QColor("#0369a1"))
        fps_txt = f"FPS: {self._fps[-1]:.1f}" if self._fps else "FPS: --"
        p.drawText(10, 18, fps_txt)
        p.setPen(QColor("#dc2626"))
        t_txt = f"Nhiệt: {self._temps[-1]:.0f}°C" if self._temps else "Nhiệt: --"
        p.drawText(110, 18, t_txt)
        p.setPen(QColor("#15803d"))
        c_txt = f"Xung: {self._clocks[-1]:.0f} MHz" if self._clocks else "Xung: --"
        p.drawText(215, 18, c_txt)

        if not self._fps and not self._temps:
            p.setPen(QColor("#94a3b8"))
            p.drawText(14, h // 2 + 4, "Biểu đồ FPS / Nhiệt độ / Xung nhịp sẽ cập nhật theo thời gian thực...")
        p.end()


class GpuTestDialog(QDialog):
    """Cửa sổ chuyên nghiệp để test & stress GPU."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("VHP CheckPC — GPU Stress & Benchmark Studio")
        self.resize(1160, 760)
        self.setMinimumSize(980, 660)

        self.final_result: dict[str, Any] | None = None
        self._vram_result: dict[str, Any] | None = None
        self._running = False
        self._fullscreen_view = False
        self._duration_limit = 30.0
        self._start_time = 0.0
        self._frame_times: list[float] = []
        self._recent_frames: list[float] = []
        self._telemetry_samples: list[dict[str, Any]] = []
        self._telem_busy = False
        self._last_telem: dict[str, Any] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # ----- Header: Thông tin GPU + OpenGL Renderer
        self._header_card = Card()
        hc = self._header_card.layout()
        hc.setContentsMargins(14, 10, 14, 10)
        h_top = QHBoxLayout()
        self._gpu_title = QLabel("<b>Đang nhận diện GPU & OpenGL Renderer...</b>")
        self._gpu_title.setWordWrap(True)
        self._gl_badge = Badge("khong_ro", "OpenGL")
        h_top.addWidget(self._gpu_title, 1)
        h_top.addWidget(self._gl_badge)
        hc.addLayout(h_top)
        self._gpu_warn = Hint("")
        self._gpu_warn.hide()
        hc.addWidget(self._gpu_warn)
        root.addWidget(self._header_card)

        # ----- Control bar
        self._ctrl_card = Card()
        cc = self._ctrl_card.layout()
        cc.setContentsMargins(14, 10, 14, 10)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Bài test:"))
        self._scene_cb = QComboBox()
        for _, label, _ in SCENES:
            self._scene_cb.addItem(label)
        r1.addWidget(self._scene_cb, 1)

        r1.addWidget(QLabel("Độ phân giải:"))
        self._res_cb = QComboBox()
        for label, _, _ in RESOLUTIONS:
            self._res_cb.addItem(label)
        self._res_cb.setCurrentIndex(1)  # 1080p mặc định
        r1.addWidget(self._res_cb)

        r1.addWidget(QLabel("Độ nặng:"))
        self._qual_cb = QComboBox()
        self._qual_cb.addItems(["Nhẹ (1x)", "Tiêu chuẩn (2x)", "Cực nặng (3x)"])
        self._qual_cb.setCurrentIndex(1)
        r1.addWidget(self._qual_cb)
        cc.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Thời gian:"))
        self._dur_cb = QComboBox()
        self._dur_cb.addItems(["15 giây (Nhanh)", "30 giây (Chuẩn)", "60 giây (Stress)", "Vô hạn (Tự dừng)"])
        self._dur_cb.setCurrentIndex(1)
        r2.addWidget(self._dur_cb)

        r2.addWidget(QLabel("Tự dừng quá nhiệt:"))
        self._temp_cb = QComboBox()
        self._temp_cb.addItems(["85°C", "90°C", "92°C", "95°C"])
        self._temp_cb.setCurrentIndex(2)
        r2.addWidget(self._temp_cb)

        self._vsync_chk = QCheckBox("Tắt VSync (đo FPS tối đa)")
        self._vsync_chk.setChecked(True)
        self._vsync_chk.toggled.connect(self._apply_vsync)
        r2.addWidget(self._vsync_chk)
        r2.addStretch(1)

        self._start_btn = QPushButton("Bắt đầu Stress / Benchmark")
        self._start_btn.clicked.connect(self._start)
        self._stop_btn = QPushButton("Dừng khẩn cấp")
        self._stop_btn.setObjectName("danger")
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(lambda: self._finish(stopped_by_user=True))
        self._vram_btn = QPushButton("Test VRAM (256 MB)")
        self._vram_btn.setObjectName("secondary")
        self._vram_btn.clicked.connect(self._run_vram_test)
        self._full_btn = QPushButton("Phóng to 3D")
        self._full_btn.setObjectName("secondary")
        self._full_btn.clicked.connect(self._toggle_fullscreen_view)

        for b in (self._start_btn, self._stop_btn, self._vram_btn, self._full_btn):
            r2.addWidget(b)
        cc.addLayout(r2)
        root.addWidget(self._ctrl_card)

        # ----- Body: Left (3D Viewport + Live Strip + Chart), Right (Telemetry + Verdict)
        body = QHBoxLayout()
        body.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(8)
        vp_frame = QFrame()
        vp_frame.setStyleSheet("background:#090d16; border-radius:12px; border:1px solid #1e293b;")
        vp_lay = QVBoxLayout(vp_frame)
        vp_lay.setContentsMargins(4, 4, 4, 4)

        fmt = QSurfaceFormat()
        fmt.setSwapInterval(0)
        self._viewport = _GpuViewport()
        self._viewport.setFormat(fmt)
        self._viewport.gl_ready.connect(self._on_gl_ready)
        self._viewport.frame_rendered.connect(self._on_frame)
        vp_lay.addWidget(self._viewport, 1)
        left.addWidget(vp_frame, 1)

        # Thanh thông số FPS tức thời
        self._live_strip = QLabel("FPS: --  |  1% Low: --  |  Frame Time: -- ms  |  Thời gian: 0.0s")
        self._live_strip.setStyleSheet(
            "background:#0f172a; color:#38bdf8; border-radius:8px; padding:7px 12px; font-weight:700; font-size:14px;"
        )
        left.addWidget(self._live_strip)

        self._chart = _GpuChart()
        left.addWidget(self._chart)
        body.addLayout(left, 1)

        # Right panel: Telemetry & Summary
        self._side_panel = QWidget()
        self._side_panel.setFixedWidth(340)
        side = QVBoxLayout(self._side_panel)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(10)

        t_card = Card()
        tc = t_card.layout()
        tc.addWidget(QLabel("<b>Cảm biến GPU (Real-time)</b>"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self._lbl_temp = QLabel("--")
        self._lbl_load = QLabel("--")
        self._lbl_vram = QLabel("--")
        self._lbl_clock = QLabel("--")
        self._lbl_mclock = QLabel("--")
        self._lbl_power = QLabel("--")
        self._lbl_fan = QLabel("--")
        self._lbl_src = QLabel("--")
        rows = [
            ("Nhiệt độ GPU:", self._lbl_temp),
            ("Tải GPU / Mem:", self._lbl_load),
            ("VRAM đang dùng:", self._lbl_vram),
            ("Xung Core:", self._lbl_clock),
            ("Xung VRAM:", self._lbl_mclock),
            ("Công suất:", self._lbl_power),
            ("Tốc độ quạt:", self._lbl_fan),
            ("Nguồn cảm biến:", self._lbl_src),
        ]
        for idx, (k, v) in enumerate(rows):
            kl = QLabel(k)
            kl.setStyleSheet("color:#64748b; font-size:13.5px;")
            v.setStyleSheet("font-weight:700; font-size:14px;")
            grid.addWidget(kl, idx, 0)
            grid.addWidget(v, idx, 1)
        tc.addLayout(grid)
        side.addWidget(t_card)

        r_card = Card()
        rc = r_card.layout()
        h_res = QHBoxLayout()
        h_res.addWidget(QLabel("<b>Kết quả & Đánh giá</b>"))
        h_res.addStretch(1)
        self._res_badge = Badge("khong_ro", "Chưa test")
        h_res.addWidget(self._res_badge)
        rc.addLayout(h_res)
        self._res_score = QLabel("Điểm 3D: --")
        self._res_score.setStyleSheet("font-size:20px; font-weight:800; color:#0369a1;")
        rc.addWidget(self._res_score)
        self._res_detail = QLabel("Bấm 'Bắt đầu Stress / Benchmark' hoặc 'Test VRAM' để kiểm tra GPU.")
        self._res_detail.setWordWrap(True)
        self._res_detail.setStyleSheet("font-size:13.5px;")
        rc.addWidget(self._res_detail)
        side.addWidget(r_card, 1)

        body.addWidget(self._side_panel)
        root.addLayout(body, 1)

        # Timers
        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(500)
        self._ui_timer.timeout.connect(self._tick_ui)

        self._telem_timer = QTimer(self)
        self._telem_timer.setInterval(1000)
        self._telem_timer.timeout.connect(self._poll_telemetry)
        self._telem_timer.start()

        self._adapters = G.list_gpu_adapters()
        self._poll_telemetry()

    # ------------------------------------------------------------------ GL & VSync
    def _on_gl_ready(self, renderer: str, vendor: str, gl_ver: str) -> None:
        names = ", ".join(a.get("ten", "") for a in self._adapters if a.get("ten")) or "Không rõ"
        self._gpu_title.setText(f"<b>GPU máy:</b> {names}<br><b>Đang render OpenGL:</b> {renderer} ({gl_ver})")

        low = renderer.lower()
        is_sw = any(k in low for k in ("microsoft basic", "gdi generic", "llvmpipe"))
        has_dgpu = any(k in names.lower() for k in ("nvidia", "geforce", "rtx", "gtx", "radeon rx", "quadro"))
        using_igpu = "intel" in low and has_dgpu

        if is_sw:
            self._gl_badge.set_muc("xau", "Driver cơ bản!")
            self._gpu_warn.setText("Cảnh báo: Đang chạy bằng Microsoft Basic Render Driver. Hãy cài/cập nhật driver GPU!")
            self._gpu_warn.show()
        elif using_igpu:
            self._gl_badge.set_muc("canh_bao", "Đang dùng iGPU")
            self._gpu_warn.setText(
                "Lưu ý: Máy có GPU rời nhưng OpenGL đang chạy trên Intel iGPU. "
                "Để test GPU rời, vào Windows Settings → System → Display → Graphics và chọn High Performance cho ứng dụng."
            )
            self._gpu_warn.show()
        else:
            self._gl_badge.set_muc("tot", "GPU Sẵn sàng")
            self._gpu_warn.hide()

    def _apply_vsync(self, off: bool) -> None:
        vp = self._viewport
        vp.vsync_off = off
        if vp.isValid():
            try:
                vp.makeCurrent()
                _set_swap_interval(0 if off else 1)
            finally:
                try:
                    vp.doneCurrent()
                except Exception:
                    pass

    def _toggle_fullscreen_view(self) -> None:
        self._fullscreen_view = not self._fullscreen_view
        for w in (self._header_card, self._ctrl_card, self._side_panel, self._chart):
            w.setVisible(not self._fullscreen_view)
        if self._fullscreen_view:
            self.showFullScreen()
        else:
            self.showNormal()

    def keyPressEvent(self, e: QKeyEvent | None) -> None:  # noqa: N802
        if e and e.key() == Qt.Key.Key_Escape and self._fullscreen_view:
            self._toggle_fullscreen_view()
            return
        if e and e.key() == Qt.Key.Key_F11:
            self._toggle_fullscreen_view()
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------------ Telemetry
    def _poll_telemetry(self) -> None:
        if self._telem_busy:
            return
        self._telem_busy = True

        def _done(t: dict[str, Any]) -> None:
            self._telem_busy = False
            self._last_telem = t
            self._update_telemetry_labels(t)
            if self._running:
                self._telemetry_samples.append(t)
                temp = t.get("temp_c")
                limit = int(self._temp_cb.currentText().replace("°C", ""))
                if temp is not None and temp >= limit:
                    self._finish(stopped_by_temp=True)

        def _fail(_err: str) -> None:
            self._telem_busy = False

        run_async(self, G.get_gpu_telemetry, _done, _fail)

    def _update_telemetry_labels(self, t: dict[str, Any]) -> None:
        temp = t.get("temp_c")
        if temp is not None:
            color = "#dc2626" if temp >= 85 else "#d97706" if temp >= 75 else "#16a34a"
            self._lbl_temp.setText(f"<span style='color:{color}'>{temp:.0f}°C</span>")
        else:
            self._lbl_temp.setText("Không hỗ trợ")

        gl = t.get("gpu_load_pct")
        ml = t.get("mem_load_pct")
        if gl is not None:
            self._lbl_load.setText(f"{gl:.0f}%" + (f" / {ml:.0f}%" if ml is not None else ""))
        else:
            self._lbl_load.setText("--")

        vu, vt = t.get("vram_used_mb"), t.get("vram_total_mb")
        if vu is not None:
            self._lbl_vram.setText(f"{vu:.0f} / {vt:.0f} MB" if vt else f"{vu:.0f} MB")
        else:
            self._lbl_vram.setText("--")

        cc = t.get("core_clock_mhz")
        self._lbl_clock.setText(f"{cc:.0f} MHz" if cc is not None else "--")
        mc = t.get("mem_clock_mhz")
        self._lbl_mclock.setText(f"{mc:.0f} MHz" if mc is not None else "--")

        pw, pl = t.get("power_w"), t.get("power_limit_w")
        if pw is not None:
            self._lbl_power.setText(f"{pw:.1f} / {pl:.0f} W" if pl else f"{pw:.1f} W")
        else:
            self._lbl_power.setText("--")

        fan = t.get("fan_pct")
        self._lbl_fan.setText(f"{fan:.0f}%" if fan is not None else "--")
        src = {"nvidia-smi": "NVIDIA NVSMI", "wmi-perf": "Windows GPU Perf", "none": "Không có cảm biến"}.get(
            t.get("source", "none"), "--"
        )
        self._lbl_src.setText(src)

    # ------------------------------------------------------------------ Run / Stop
    def _start(self) -> None:
        if self._running:
            return
        scene_idx = self._scene_cb.currentIndex()
        scene_key, _, _ = SCENES[scene_idx]
        _, rw, rh = RESOLUTIONS[self._res_cb.currentIndex()]
        quality = self._qual_cb.currentIndex() + 1
        dur_map = {0: 15.0, 1: 30.0, 2: 60.0, 3: 0.0}
        self._duration_limit = dur_map.get(self._dur_cb.currentIndex(), 30.0)

        self._frame_times.clear()
        self._recent_frames.clear()
        self._telemetry_samples.clear()
        self._chart.reset()
        self._running = True
        self._start_time = time.perf_counter()

        self._start_btn.setEnabled(False)
        self._vram_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._res_badge.set_muc("canh_bao", "Đang chạy...")
        self._res_score.setText("Đang đo...")
        self._res_detail.setText("Đang stress GPU... Bấm 'Phóng to 3D' (F11) để xem toàn màn hình.")

        self._viewport.configure(scene_key, rw, rh, quality)
        self._viewport.start_render()
        self._ui_timer.start()

    def _on_frame(self, dt_ms: float) -> None:
        if not self._running:
            return
        # Bỏ frame đầu tiên khi vừa compile/FBO alloc để khỏi méo Min FPS
        if len(self._frame_times) == 0 and dt_ms > 250.0:
            self._frame_times.append(16.6)
            return
        self._frame_times.append(dt_ms)
        self._recent_frames.append(dt_ms)

    def _tick_ui(self) -> None:
        if not self._running:
            return
        elapsed = time.perf_counter() - self._start_time
        if self._recent_frames:
            avg_recent = sum(self._recent_frames) / len(self._recent_frames)
            inst_fps = 1000.0 / max(avg_recent, 0.05)
            self._recent_frames.clear()
        else:
            inst_fps = 0.0

        stats = G.compute_percentiles(self._frame_times[-300:]) if self._frame_times else {"p1_low_fps": 0.0, "avg_frame_ms": 0.0}
        rw, rh = self._viewport.current_render_size()
        limit_str = f" / {self._duration_limit:.0f}s" if self._duration_limit > 0 else " (Liên tục)"
        self._live_strip.setText(
            f"FPS: {inst_fps:.1f}  |  1% Low: {stats['p1_low_fps']:.1f}  |  "
            f"Frame: {stats['avg_frame_ms']:.1f} ms  |  {rw}×{rh}  |  {elapsed:.1f}s{limit_str}"
        )

        self._chart.add_point(
            inst_fps if inst_fps > 0 else None,
            self._last_telem.get("temp_c"),
            self._last_telem.get("core_clock_mhz"),
        )

        if self._duration_limit > 0 and elapsed >= self._duration_limit:
            self._finish()

    def _finish(self, stopped_by_temp: bool = False, stopped_by_user: bool = False) -> None:
        if not self._running:
            return
        self._running = False
        self._ui_timer.stop()
        self._viewport.stop_render()
        if self._fullscreen_view:
            self._toggle_fullscreen_view()

        self._start_btn.setEnabled(True)
        self._vram_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)

        elapsed = max(time.perf_counter() - self._start_time, 0.1)
        rw, rh = self._viewport.current_render_size()
        _, scene_label, _ = SCENES[self._scene_cb.currentIndex()]
        quality = self._qual_cb.currentIndex() + 1

        res = G.evaluate_gpu_benchmark(
            frame_times_ms=self._frame_times,
            duration_s=elapsed,
            width=rw,
            height=rh,
            scene_name=scene_label.split("(")[0].strip(),
            quality_level=quality,
            renderer=self._viewport.renderer,
            vendor=self._viewport.vendor,
            gl_version=self._viewport.gl_version,
            telemetry_samples=self._telemetry_samples,
            stopped_by_temp=stopped_by_temp,
            stopped_by_user=stopped_by_user,
            vram_result=self._vram_result,
        )
        self.final_result = res

        self._res_badge.set_muc(res["muc"])
        self._res_score.setText(f"Điểm 3D: {res['score']:,}")
        self._res_detail.setText(
            f"<b>FPS TB:</b> {res['avg_fps']:.1f} &nbsp;|&nbsp; <b>1% Low:</b> {res['p1_low_fps']:.1f}<br>"
            f"<b>Min / Max:</b> {res['min_fps']:.1f} / {res['max_fps']:.1f} FPS<br>"
            f"<b>Stutter:</b> {res['stutter_pct']}% &nbsp;|&nbsp; <b>Frame TB:</b> {res['avg_frame_ms']} ms<br>"
            f"<b>Nhiệt tối đa:</b> {res['max_temp_c'] or '--'}°C &nbsp;|&nbsp; "
            f"<b>Xung đỉnh:</b> {res['max_clock_mhz'] or '--'} MHz<br><br>"
            f"{res['ket_luan']}"
        )
        if stopped_by_temp:
            QMessageBox.warning(self, "Quá nhiệt GPU", "GPU đã chạm ngưỡng nhiệt an toàn và tự động dừng bài test!")

    # ------------------------------------------------------------------ VRAM Test
    def _run_vram_test(self) -> None:
        if self._running:
            return
        self._vram_btn.setEnabled(False)
        self._start_btn.setEnabled(False)
        self._res_badge.set_muc("canh_bao", "Đang test VRAM...")
        self._res_detail.setText("Đang cấp phát & kiểm tra toàn vẹn 256 MB VRAM...")

        def _done(vr: dict[str, Any]) -> None:
            self._vram_btn.setEnabled(True)
            self._start_btn.setEnabled(True)
            self._vram_result = vr
            self._res_badge.set_muc(vr["muc"], "VRAM OK" if vr["ok"] else "VRAM Lỗi!")
            self._res_detail.setText(vr["ket_luan"])
            if self.final_result is None:
                self.final_result = vr

        def _fail(err: str) -> None:
            self._vram_btn.setEnabled(True)
            self._start_btn.setEnabled(True)
            self._res_badge.set_muc("xau", "Lỗi test VRAM")
            self._res_detail.setText(f"Lỗi: {err}")

        run_async(self, lambda: G.run_vram_offscreen_test(256), _done, _fail)

    def closeEvent(self, e) -> None:  # noqa: N802
        self._running = False
        self._ui_timer.stop()
        self._telem_timer.stop()
        self._viewport.stop_render()
        super().closeEvent(e)
