"""The Wood view: the box as Baltic birch plywood, drawn by the graphics card.

WoodRenderer draws a box_model.Model off screen with the moderngl package at double
size, reduces it and returns a Pillow picture. It opens no window, so the tests use it
directly. WoodView is the Tk widget that shows those pictures in the app and turns the
box as the mouse drags it.

The wood is drawn from each point's place in its own part: how deep it lies in the
sheet decides which ply it belongs to, and whether that ply's fibers run along the
surface or end at it decides light long grain or dark end grain. Faces, striped edges,
pocket floors and rounded finger edges all come from that one rule.
"""

import math

import numpy as np
from PIL import Image, ImageFilter

BACKGROUND = (240, 240, 240)       # the app's light gray, #f0f0f0
SHADOW_MAP = 2048                  # the key light's depth picture, in pixels each way
FIELD_OF_VIEW = 24.0               # degrees, top to bottom
START_TURN, START_TILT = 31.0, 11.0   # the opening angle: left side and top showing
WALL_LIGHT = (0.287, 0.383, 0.878)    # toward the lamp that throws the shadow on the wall

_VERTEX = '''
#version 330
uniform mat3 rot;
uniform vec3 center;
uniform float dist;
uniform mat4 proj;
uniform mat3 light;
uniform float radius;
uniform float wall_z;
uniform vec3 to_light;             // toward the key light, as the viewer sees it
uniform vec3 wall_light;           // the direction the wall shadow is thrown from
uniform int mode;                  // 0 picture, 1 the light's depth, 2 shadow on the wall
in vec3 in_pos;
in vec3 in_nrm;
in vec3 in_lpos;
in vec3 in_lnrm;
in vec2 in_part;
out vec3 v_pos;
out vec3 v_nrm;
out vec3 v_lpos;
out vec3 v_lnrm;
out vec2 v_part;
out vec3 v_shadow;
void main() {
    vec3 p = rot * (in_pos - center);
    vec3 n = rot * in_nrm;
    v_pos = p - vec3(0.0, 0.0, dist);
    v_nrm = n;
    v_lpos = in_lpos;
    v_lnrm = in_lnrm;
    v_part = in_part;
    // Looked up a little off the surface, so a face does not shadow itself.
    vec3 l = light * (p + n * radius * (3.0 / 2048.0)) / radius;
    v_shadow = vec3(l.xy * 0.5 + 0.5, -l.z * 0.5 + 0.5);
    if (mode == 1) {
        vec3 d = light * p / radius;
        gl_Position = vec4(d.xy, -d.z, 1.0);
    } else if (mode == 2) {
        vec3 w = p - wall_light * ((p.z - wall_z) / wall_light.z);
        gl_Position = proj * vec4(w.xy, wall_z - dist, 1.0);
    } else {
        gl_Position = proj * vec4(v_pos, 1.0);
    }
}
'''

_FRAGMENT = '''
#version 330
uniform float stock;               // sheet thickness, inches
uniform float plies;
uniform vec3 to_light;             // toward the key light, as the viewer sees it
uniform sampler2DShadow shadow_map;
in vec3 v_pos;
in vec3 v_nrm;
in vec3 v_lpos;
in vec3 v_lnrm;
in vec2 v_part;
in vec3 v_shadow;
layout(location = 0) out vec4 out_color;
layout(location = 1) out vec4 out_id;

const vec3 BIRCH = vec3(0.970, 0.845, 0.650);      // pale warm face veneer
const vec3 END_GRAIN = vec3(0.640, 0.465, 0.285);  // a ply seen end on

float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// Straight grain: fine streaks across `t`, drawn out along `s`. The streak width
// follows the size of a pixel, so a faint grain shows on a large box as on a small one.
float streaks(float t, float s, float seed) {
    float px = max(length(vec2(dFdx(t), dFdy(t))), 1e-5);
    float lod = max(log2(px * 7.0), -4.6);
    float l0 = floor(lod), k = lod - l0;
    float f0 = exp2(-l0), f1 = exp2(-l0 - 1.0);
    float a = noise(vec2(t * f0 + seed * 17.0, s * f0 * 0.035 + seed * 5.0));
    float b = noise(vec2(t * f1 + seed * 17.0, s * f1 * 0.035 + seed * 5.0));
    return mix(a, b, k) - 0.5;
}

// One ply's color at this point: `index` counts plies through the sheet.
vec3 ply_color(float index) {
    bool crossed = mod(index, 2.0) > 0.5;                 // alternate plies are turned 90 degrees
    bool along_x = (v_part.x < 0.5) != crossed;
    vec3 n = normalize(v_lnrm);
    float end_on = abs(along_x ? n.x : n.y);              // 1 where the fibers end at the surface
    float s = along_x ? v_lpos.x : v_lpos.y;
    float t = (along_x ? v_lpos.y : v_lpos.x) + v_lpos.z * 3.1;
    float seed = v_part.y * 0.37 + index * 0.11;
    float grain = streaks(t, s, seed);
    float cloud = noise(vec2(t * 0.35 + seed * 9.0, s * 0.08)) - 0.5;
    vec3 long_grain = BIRCH * (1.0 + 0.065 * grain + 0.04 * cloud);
    long_grain *= mix(vec3(1.0), vec3(0.93, 0.90, 0.86), 1.0 - abs(n.z));   // a cut edge is a shade duller than a face
    float speck = noise(v_lpos.xy * 40.0 + v_lpos.z * 90.0) - 0.5;
    vec3 end_grain = END_GRAIN * (1.0 + 0.16 * speck);
    return mix(long_grain, end_grain, smoothstep(0.25, 0.9, end_on));
}

void main() {
    vec3 ln = normalize(v_lnrm);
    // Plies: thin face veneers outside, equal plies between.
    float unit = stock / (plies - 0.6);
    float face = 0.7 * unit;
    float z = clamp(v_lpos.z - ln.z * 0.003, 0.0, stock);
    float q = z < face ? z / face
            : z > stock - face ? plies - 1.0 + (z - (stock - face)) / face
            : 1.0 + (z - face) / unit;
    q = clamp(q, 0.0, plies - 0.0001);
    float index = floor(q);
    vec3 color = ply_color(index);
    float edge = 1.0 - abs(ln.z);                         // 1 on a cut edge, 0 on a face
    if (edge > 0.01) {
        float fw = fwidth(q);
        // Stripes narrower than a pixel settle to their average.
        vec3 other = ply_color(index + (fract(q) > 0.5 ? 1.0 : -1.0));
        color = mix(color, 0.5 * (color + other), edge * smoothstep(0.45, 1.3, fw));
        // The dark glue line between plies.
        float to_line = min(fract(q), 1.0 - fract(q));
        float line = 1.0 - smoothstep(0.03, 0.10 + fw, to_line);
        color *= 1.0 - 0.30 * edge * line * (1.0 - smoothstep(0.5, 1.4, fw));
    }

    // Light: a key lamp up and to the right with a soft shadow, a weak fill from the
    // left, and daylight from above.
    vec3 n = normalize(v_nrm);
    vec3 v = normalize(-v_pos);
    if (dot(n, v) < 0.0) n = -n;
    float ndl = max(dot(n, to_light), 0.0);
    float lit = 0.0;
    vec2 texel = vec2(1.0 / 2048.0);
    for (int i = -2; i <= 2; i++)
        for (int j = -2; j <= 2; j++)
            lit += texture(shadow_map, vec3(v_shadow.xy + vec2(i, j) * texel * 3.0, v_shadow.z - 0.0016));
    lit = mix(0.30, 1.0, lit / 25.0);      // the room's own light softens every shadow
    float fill = max(dot(n, normalize(vec3(-0.65, 0.15, 0.75))), 0.0);
    float sky = 0.5 + 0.5 * n.y;
    float light = 0.55 + 0.08 * sky + 0.07 * fill + 0.42 * ndl * lit;
    // Satin sheen: a broad, weak highlight, weaker still on end grain.
    vec3 h = normalize(to_light + v);
    float sheen = pow(max(dot(n, h), 0.0), 22.0) * lit * 0.11 * (1.0 - 0.7 * edge)
                + pow(1.0 - max(dot(n, v), 0.0), 4.0) * 0.05;
    out_color = vec4(clamp(color * light + vec3(sheen), 0.0, 1.0), 1.0);
    out_id = vec4(v_part.y + 1.0, -v_pos.z, 0.0, 1.0);
}
'''

# The lamp's depth picture and the shadow on the wall need only the shape.
_FLAT_FRAGMENT = '''
#version 330
out vec4 out_color;
void main() { out_color = vec4(1.0); }
'''

_SCREEN_VERTEX = '''
#version 330
in vec2 in_xy;
void main() { gl_Position = vec4(in_xy, 0.0, 1.0); }
'''

# Draws the thin dark seam where two parts meet: a pixel is darkened when a neighbor
# belongs to another part at nearly the same distance.
_SEAM_FRAGMENT = '''
#version 330
uniform sampler2D picture;
uniform sampler2D ids;
uniform float reach;               // how far apart two touching parts may be, inches
out vec4 out_color;
void main() {
    ivec2 at = ivec2(gl_FragCoord.xy);
    vec4 c = texelFetch(picture, at, 0);
    vec2 me = texelFetch(ids, at, 0).rg;
    float seam = 0.0;
    if (me.r > 0.5) {
        for (int i = -1; i <= 1; i++)
            for (int j = -1; j <= 1; j++) {
                vec2 o = texelFetch(ids, at + ivec2(i, j), 0).rg;
                if (o.r > 0.5 && abs(o.r - me.r) > 0.5 && abs(o.g - me.g) < reach)
                    seam = max(seam, (i == 0 || j == 0) ? 1.0 : 0.6);
            }
    }
    c.rgb *= 1.0 - 0.34 * seam;
    out_color = c;
}
'''


def _turn(axis, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    if axis == 'x':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


# The box's X, Y (front to back) and Z (up) as the viewer's x, y (up) and z (toward the eye).
_UPRIGHT = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)


def start_rotation():
    return _turn('x', START_TILT) @ _turn('y', START_TURN) @ _UPRIGHT


def facing(turn, tilt):
    """The rotation that shows the box turned `turn` degrees to show its left side and
    tilted `tilt` degrees to show its top (negative values show the right and the bottom)."""
    return _turn('x', tilt) @ _turn('y', turn) @ _UPRIGHT


class WoodRenderer:
    """Draws a box model off screen. One of these holds one graphics context."""

    def __init__(self, width=373, height=320, scale=2):
        import moderngl
        self._gl = moderngl
        self.width, self.height, self.scale = width, height, scale
        self.ctx = ctx = moderngl.create_standalone_context()
        big = (width * scale, height * scale)
        self.program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self.flat = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FLAT_FRAGMENT)
        self.seams = ctx.program(vertex_shader=_SCREEN_VERTEX, fragment_shader=_SEAM_FRAGMENT)

        samples = min(4, ctx.max_samples)
        self.smooth = ctx.framebuffer([ctx.renderbuffer(big, 4, samples=samples)],
                                      ctx.depth_renderbuffer(big, samples=samples))
        self.picture_tex = ctx.texture(big, 4)
        self.picture = ctx.framebuffer([self.picture_tex])
        self.id_tex = ctx.texture(big, 2, dtype='f4')
        self.id_color = ctx.texture(big, 4)
        self.id_pass = ctx.framebuffer([self.id_color, self.id_tex], ctx.depth_renderbuffer(big))
        self.final = ctx.framebuffer([ctx.texture(big, 4)])
        self.shadow_tex = ctx.depth_texture((SHADOW_MAP, SHADOW_MAP))
        self.shadow_tex.compare_func = '<='
        self.shadow_tex.repeat_x = self.shadow_tex.repeat_y = False
        self.shadow_pass = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.wall = ctx.framebuffer([ctx.texture((width, height), 1)])

        quad = ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], dtype='f4').tobytes())
        self.seam_quad = ctx.vertex_array(self.seams, [(quad, '2f', 'in_xy')])

        # The lamp: up, to the right and in front. Rows are the lamp's own x and y, then
        # the direction toward it.
        to_light = np.array([0.50, 0.62, 0.60])
        to_light /= np.linalg.norm(to_light)
        lx = np.cross([0.0, 1.0, 0.0], to_light)
        lx /= np.linalg.norm(lx)
        self.to_light = to_light
        self.light = np.array([lx, np.cross(to_light, lx), to_light])

        self.vbo = self.vao = self.flat_vao = None
        self.model = None
        self.count = 0

    def set_model(self, model):
        """Load a box. Its triangles go to the graphics card once; turning it is then cheap."""
        data = model.mesh()
        if self.vao is not None:
            self.vao.release()
            self.flat_vao.release()
            self.vbo.release()
        self.vbo = self.ctx.buffer(data.tobytes())
        self.vao = self.ctx.vertex_array(self.program, [
            (self.vbo, '3f 3f 3f 3f 2f', 'in_pos', 'in_nrm', 'in_lpos', 'in_lnrm', 'in_part')])
        self.flat_vao = self.ctx.vertex_array(self.flat, [(self.vbo, '3f 3f 32x', 'in_pos', 'in_nrm')])
        self.count = len(data)
        lo, hi = (np.array(b) for b in model.bounds())
        self.center = (lo + hi) / 2.0
        self.radius = float(np.linalg.norm(hi - lo)) / 2.0
        self.corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                                 for z in (lo[2], hi[2])]) - self.center
        self.model = model

    def render(self, rotation=None):
        """The loaded box as a Pillow picture, turned by `rotation` (a 3x3 from the box's
        directions to the viewer's; None for the opening angle)."""
        gl, ctx, prog = self._gl, self.ctx, self.program
        rot = start_rotation() if rotation is None else np.asarray(rotation, dtype=np.float64)
        w, h, k = self.width, self.height, self.scale
        radius = self.radius
        dist = radius / math.sin(math.radians(FIELD_OF_VIEW) / 2.0) * 1.03
        near, far = dist - radius * 1.1, dist + radius * 4.0
        f = 1.0 / math.tan(math.radians(FIELD_OF_VIEW) / 2.0)
        proj = np.array([[f * h / w, 0, 0, 0], [0, f, 0, 0],
                         [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
                         [0, 0, -1, 0]])
        # The wall the shadow falls on stands just behind the box's farthest corner.
        wall_z = float((self.corners @ rot.T)[:, 2].min()) - radius * 0.02

        for p in (prog, self.flat):
            for name, value in (('rot', rot.T), ('proj', proj.T), ('light', self.light.T)):
                if name in p:
                    p[name].write(value.astype('f4').tobytes())
            for name, value in (('center', tuple(float(c) for c in self.center)), ('dist', dist),
                                ('radius', radius), ('wall_z', wall_z),
                                ('to_light', tuple(float(c) for c in self.to_light)),
                                ('wall_light', WALL_LIGHT)):
                if name in p:
                    p[name].value = value
        prog['stock'].value = float(self.model.stock)
        prog['plies'].value = float(self.model.plies)
        prog['shadow_map'].value = 3
        prog['mode'].value = 0
        ctx.enable(gl.DEPTH_TEST)
        ctx.disable(gl.CULL_FACE | gl.BLEND)

        self.flat['mode'].value = 1                 # what the lamp sees
        self.shadow_pass.use()
        self.shadow_pass.clear(depth=1.0)
        self.flat_vao.render()

        self.flat['mode'].value = 2                 # the box's shadow on the wall
        self.wall.use()
        self.wall.clear(0.0, 0.0, 0.0, 1.0)
        ctx.disable(gl.DEPTH_TEST)
        self.flat_vao.render()
        ctx.enable(gl.DEPTH_TEST)

        self.shadow_tex.use(3)                      # the picture, smooth-edged
        self.smooth.use()
        self.smooth.clear(0.0, 0.0, 0.0, 0.0)
        self.vao.render()
        ctx.copy_framebuffer(self.picture, self.smooth)

        self.id_pass.use()                          # which part each pixel belongs to
        self.id_pass.clear(0.0, 0.0, 0.0, 0.0)
        self.vao.render()

        self.final.use()                            # the picture with its seams
        ctx.disable(gl.DEPTH_TEST)
        self.picture_tex.use(0)
        self.id_tex.use(1)
        self.seams['picture'].value = 0
        self.seams['ids'].value = 1
        self.seams['reach'].value = float(self.model.stock) * 0.5
        self.seam_quad.render()

        # Reduce to size and lay the box over the background and its shadow.
        rgba = np.frombuffer(self.final.read(components=4), dtype=np.uint8)
        rgba = rgba.reshape(h, k, w, k, 4).astype(np.float32).mean(axis=(1, 3))[::-1]
        mask = Image.frombytes('L', (w, h), self.wall.read(components=1)).transpose(Image.FLIP_TOP_BOTTOM)
        mask = mask.filter(ImageFilter.GaussianBlur(max(w, h) * 0.030))
        shade = np.asarray(mask, dtype=np.float32)[:, :, None] / 255.0
        ground = np.array(BACKGROUND, dtype=np.float32) * (1.0 - shade * np.array([0.23, 0.23, 0.20], dtype=np.float32))
        out = rgba[:, :, :3] + ground * (1.0 - rgba[:, :, 3:4] / 255.0)
        return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), 'RGB')

    def release(self):
        self.ctx.release()


# ==============================================================================
# The widget
# ==============================================================================

import tkinter as tk          # noqa: E402  (the renderer above needs no window)


class WoodView(tk.Frame):
    """The Wood view in the app's preview area. Drag to turn the box any way round."""

    DEGREES_PER_PIXEL = 0.55

    def __init__(self, parent, width=373, height=320):
        super().__init__(parent, bg="#f0f0f0", width=width, height=height)
        self.renderer = WoodRenderer(width, height)      # raises if the graphics card will not draw
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(Image.new('RGB', (width, height), BACKGROUND))
        self.label = tk.Label(self, image=self._photo, bd=0, highlightthickness=0, bg="#f0f0f0")
        self.label.pack()
        self.rotation = start_rotation()
        self._last = None
        self._pending = False
        self.label.bind("<Button-1>", self._press)
        self.label.bind("<B1-Motion>", self._drag)
        self.label.bind("<Double-Button-1>", self._reset)

    def show(self, model):
        """Draw this box, keeping the angle it is turned to."""
        self.renderer.set_model(model)
        self._redraw()

    def _press(self, event):
        self._last = (event.x, event.y)

    def _drag(self, event):
        if self._last is None or self.renderer.model is None:
            return
        dx, dy = event.x - self._last[0], event.y - self._last[1]
        self._last = (event.x, event.y)
        k = self.DEGREES_PER_PIXEL
        self.rotation = _turn('x', dy * k) @ _turn('y', dx * k) @ self.rotation
        if not self._pending:               # one drawing per screen refresh, however fast the mouse
            self._pending = True
            self.after_idle(self._redraw)

    def _reset(self, _event):
        self.rotation = start_rotation()
        self._redraw()

    def _redraw(self):
        self._pending = False
        if self.renderer.model is not None:
            self._photo.paste(self.renderer.render(self.rotation))

    def destroy(self):
        try:
            self.renderer.release()
        finally:
            super().destroy()
