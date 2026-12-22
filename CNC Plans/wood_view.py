"""The Wood view: the box as Baltic birch plywood, drawn by the graphics card.

WoodRenderer draws a box_model.Model off screen through Metal, by way of the wgpu
package, at double size, reduces it and returns a Pillow picture. It opens no window,
so the tests use it directly. WoodView is the Tk widget that shows those pictures in
the app, turns, moves and zooms it as Blender does (trackpad.py), and plays the opening
and shutting of what swings. WoodWindow is the same view in a
window of its own, drawn as large as that window is made.

The wood is drawn from each point's place in its own part: how deep it lies in the
sheet decides which ply it belongs to, and whether that ply's fibers run along the
surface or end at it decides light long grain or dark end grain. Faces, striped edges,
pocket floors and rounded finger edges all come from that one rule.
"""

import math
import time

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import trackpad

BACKGROUND = (243, 241, 236)       # the window's warm ground, #f3f1ec (GROUND in window_widgets)
GROUND = "#%02x%02x%02x" % BACKGROUND
SHADOW_MAP = 2048                  # the key light's depth picture, in pixels each way
FIELD_OF_VIEW = 24.0               # degrees, top to bottom
START_TURN, START_TILT = 24.0, 15.0   # the opening angle: the front nearly facing, left side and top showing
WALL_LIGHT = (0.160, 0.240, 0.957)    # toward the lamp that throws the shadow on the wall: a short, soft shadow
FLOOR_SHADE_REACH = 16             # how far the shade around a foot on the floor spreads, in points
SMOOTHING = 4                      # samples per pixel along every edge
# The background's color under each strength of wall shadow, 0 to 255, for red, green and blue.
_SHADED_GROUND = [[int(ground * (1.0 - strength / 255.0 * tint) + 0.5) for strength in range(256)]
                  for ground, tint in zip(BACKGROUND, (0.12, 0.13, 0.15))]

# What every drawing pass is told about the view. 272 bytes; WoodRenderer.render fills it.
_SCENE = '''
struct Scene {
    rot: mat4x4<f32>,          // the box's directions to the viewer's
    light: mat4x4<f32>,        // the viewer's directions to the key lamp's
    proj: mat4x4<f32>,
    center: vec4<f32>,         // xyz the middle of the box; w how far away the eye is
    to_light: vec4<f32>,       // xyz toward the key lamp, as the viewer sees it; w the reach of all that it draws
    wall_light: vec4<f32>,     // xyz the direction the wall shadow is thrown from; w where the wall stands
    wood: vec4<f32>,           // x sheet thickness in inches; y ply count; z how far apart two touching parts may be
    photo: vec4<f32>,          // xy the inches of wood the face photograph covers; z 1 when there is one
};
@group(0) @binding(0) var<uniform> scene: Scene;
'''

_BOX = _SCENE + '''
// How each part, by its number, has moved from where the model places it.
@group(0) @binding(1) var<storage, read> moves: array<mat4x4<f32>>;
@group(1) @binding(0) var shadow_map: texture_depth_2d;
@group(1) @binding(1) var shadow_sampler: sampler_comparison;
@group(1) @binding(2) var face_photo: texture_2d<f32>;
@group(1) @binding(3) var face_sampler: sampler;

struct Corner {
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) lpos: vec3<f32>,      // the same point and direction in the part's own sheet
    @location(3) lnrm: vec3<f32>,
    @location(4) part: vec2<f32>,      // x the grain's direction, y the part's number
};
struct Point {
    @builtin(position) clip: vec4<f32>,
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) lpos: vec3<f32>,
    @location(3) lnrm: vec3<f32>,
    @location(4) part: vec2<f32>,
    @location(5) shadow: vec3<f32>,
};

fn turned(v: vec3<f32>) -> vec3<f32> { return (scene.rot * vec4<f32>(v, 0.0)).xyz; }
fn moved(v: vec4<f32>, part: vec2<f32>) -> vec3<f32> { return (moves[u32(part.y + 0.5)] * v).xyz; }
fn to_lamp(v: vec3<f32>) -> vec3<f32> { return (scene.light * vec4<f32>(v, 0.0)).xyz; }

@vertex
fn vs_picture(c: Corner) -> Point {
    let radius = scene.to_light.w;
    let p = turned(moved(vec4<f32>(c.pos, 1.0), c.part) - scene.center.xyz);
    let n = turned(moved(vec4<f32>(c.nrm, 0.0), c.part));
    var o: Point;
    o.pos = p - vec3<f32>(0.0, 0.0, scene.center.w);
    o.nrm = n;
    o.lpos = c.lpos;
    o.lnrm = c.lnrm;
    o.part = c.part;
    // Looked up a little off the surface, so a face does not shadow itself.
    let l = to_lamp(p + n * radius * (3.0 / 2048.0)) / radius;
    o.shadow = vec3<f32>(0.5 + 0.5 * l.x, 0.5 - 0.5 * l.y, 0.5 - 0.5 * l.z);
    o.clip = scene.proj * vec4<f32>(o.pos, 1.0);
    return o;
}

// What the key lamp sees: only depth is kept.
@vertex
fn vs_lamp(@location(0) pos: vec3<f32>, @location(4) part: vec2<f32>) -> @builtin(position) vec4<f32> {
    let d = to_lamp(turned(moved(vec4<f32>(pos, 1.0), part) - scene.center.xyz)) / scene.to_light.w;
    return vec4<f32>(d.xy, 0.5 - 0.5 * d.z, 1.0);
}

// The box flattened onto the wall behind it, along the wall lamp's rays.
@vertex
fn vs_wall(@location(0) pos: vec3<f32>, @location(4) part: vec2<f32>) -> @builtin(position) vec4<f32> {
    let p = turned(moved(vec4<f32>(pos, 1.0), part) - scene.center.xyz);
    let wall_z = scene.wall_light.w;
    let w = p - scene.wall_light.xyz * ((p.z - wall_z) / scene.wall_light.z);
    return scene.proj * vec4<f32>(w.xy, wall_z - scene.center.w, 1.0);
}

@fragment
fn fs_flat() -> @location(0) vec4<f32> { return vec4<f32>(1.0); }

const BIRCH = vec3<f32>(0.970, 0.845, 0.650);        // pale warm face veneer
const END_GRAIN = vec3<f32>(0.640, 0.465, 0.285);    // a ply seen end on

fn hash(at: vec2<f32>) -> f32 {
    var p = fract(at * vec2<f32>(123.34, 456.21));
    p = p + dot(p, p + 45.32);
    return fract(p.x * p.y);
}
fn noise(p: vec2<f32>) -> f32 {
    let i = floor(p);
    var f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2<f32>(1.0, 0.0)), f.x),
               mix(hash(i + vec2<f32>(0.0, 1.0)), hash(i + vec2<f32>(1.0, 1.0)), f.x), f.y);
}

// Straight grain: fine streaks across `t`, drawn out along `s`. The streak width
// follows `px`, the size of a pixel, so a faint grain shows on a large box as on a
// small one.
fn streaks(t: f32, s: f32, seed: f32, px: f32) -> f32 {
    let lod = max(log2(max(px, 1e-5) * 7.0), -4.6);
    let l0 = floor(lod);
    let f0 = exp2(-l0);
    let f1 = exp2(-l0 - 1.0);
    let a = noise(vec2<f32>(t * f0 + seed * 17.0, s * f0 * 0.035 + seed * 5.0));
    let b = noise(vec2<f32>(t * f1 + seed * 17.0, s * f1 * 0.035 + seed * 5.0));
    return mix(a, b, lod - l0) - 0.5;
}

// One ply's color at this point: `index` counts plies through the sheet. `px` holds a
// pixel's size across the grain for fibers along the part's x, then along its y; `gx`
// and `gy` are how far one pixel across and one pixel down move over the part.
fn ply_color(index: f32, lpos: vec3<f32>, n: vec3<f32>, part: vec2<f32>, px: vec2<f32>,
             gx: vec2<f32>, gy: vec2<f32>) -> vec3<f32> {
    let crossed = (abs(index) % 2.0) > 0.5;               // alternate plies are turned 90 degrees
    let along_x = (part.x < 0.5) != crossed;
    let end_on = abs(select(n.y, n.x, along_x));          // 1 where the fibers end at the surface
    let s = select(lpos.y, lpos.x, along_x);
    let t = select(lpos.x, lpos.y, along_x) + lpos.z * 3.1;
    let seed = part.y * 0.37 + index * 0.11;
    let grain = streaks(t, s, seed, select(px.y, px.x, along_x));
    let cloud = noise(vec2<f32>(t * 0.35 + seed * 9.0, s * 0.08)) - 0.5;
    // On a face, the photographed sheet's own figure at true size, laid along this ply's
    // grain; each part and ply takes a different patch of the sheet. Cut edges keep the
    // computed streaks.
    let shift = vec2<f32>(hash(vec2<f32>(seed, 3.7)), hash(vec2<f32>(1.3, seed)));
    let photo = textureSampleGrad(face_photo, face_sampler,
                                  select(lpos.yx, lpos.xy, along_x) / scene.photo.xy + shift,
                                  select(gx.yx, gx.xy, along_x) / scene.photo.xy,
                                  select(gy.yx, gy.xy, along_x) / scene.photo.xy).rgb - 0.5;
    let figure = mix(vec3<f32>(0.065 * grain + 0.04 * cloud), photo,
                     scene.photo.z * smoothstep(0.6, 0.95, abs(n.z)));
    var long_grain = BIRCH * (1.0 + figure);
    // A cut edge is a shade duller than a face.
    long_grain = long_grain * mix(vec3<f32>(1.0), vec3<f32>(0.93, 0.90, 0.86), 1.0 - abs(n.z));
    let speck = noise(lpos.xy * 40.0 + lpos.z * 90.0) - 0.5;
    let end_grain = END_GRAIN * (1.0 + 0.16 * speck);
    return mix(long_grain, end_grain, smoothstep(0.25, 0.9, end_on));
}

@fragment
fn fs_picture(i: Point) -> @location(0) vec4<f32> {
    let stock = scene.wood.x;
    let plies = scene.wood.y;
    let ln = normalize(i.lnrm);
    // Plies: thin face veneers outside, equal plies between.
    let unit = stock / (plies - 0.6);
    let face = 0.7 * unit;
    let z = clamp(i.lpos.z - ln.z * 0.003, 0.0, stock);
    var q = 1.0 + (z - face) / unit;
    q = select(q, plies - 1.0 + (z - (stock - face)) / face, z > stock - face);
    q = select(q, z / face, z < face);
    q = clamp(q, 0.0, plies - 0.0001);
    // A pixel's size in ply counts and across the grain, measured before anything branches.
    let fw = fwidth(q);
    let tx = i.lpos.y + i.lpos.z * 3.1;
    let ty = i.lpos.x + i.lpos.z * 3.1;
    let px = vec2<f32>(length(vec2<f32>(dpdx(tx), dpdy(tx))), length(vec2<f32>(dpdx(ty), dpdy(ty))));
    let gx = dpdx(i.lpos.xy);
    let gy = dpdy(i.lpos.xy);

    let index = floor(q);
    let edge = 1.0 - abs(ln.z);                           // 1 on a cut edge, 0 on a face
    var color = ply_color(index, i.lpos, ln, i.part, px, gx, gy);
    // Stripes narrower than a pixel settle to their average.
    let other = ply_color(index + select(-1.0, 1.0, fract(q) > 0.5), i.lpos, ln, i.part, px, gx, gy);
    color = mix(color, 0.5 * (color + other), edge * smoothstep(0.45, 1.3, fw));
    // The dark glue line between plies.
    let to_line = min(fract(q), 1.0 - fract(q));
    let glue = 1.0 - smoothstep(0.03, 0.10 + fw, to_line);
    color = color * (1.0 - 0.30 * edge * glue * (1.0 - smoothstep(0.5, 1.4, fw)));

    // Light: a key lamp up and to the right with a soft shadow, a weak fill from the
    // left, and daylight from above.
    let to_light = scene.to_light.xyz;
    let v = normalize(-i.pos);
    var n = normalize(i.nrm);
    n = select(n, -n, dot(n, v) < 0.0);
    let ndl = max(dot(n, to_light), 0.0);
    var lit = 0.0;
    for (var a = -2; a <= 2; a++) {
        for (var b = -2; b <= 2; b++) {
            lit += textureSampleCompareLevel(shadow_map, shadow_sampler,
                i.shadow.xy + vec2<f32>(f32(a), f32(b)) * (3.0 / 2048.0), i.shadow.z - 0.0016);
        }
    }
    lit = mix(0.30, 1.0, lit / 25.0);                     // the room's own light softens every shadow
    let fill = max(dot(n, normalize(vec3<f32>(-0.65, 0.15, 0.75))), 0.0);
    let sky = 0.5 + 0.5 * n.y;
    let light = 0.55 + 0.08 * sky + 0.07 * fill + 0.42 * ndl * lit;
    // Satin sheen: a broad, weak highlight, weaker still on end grain.
    let h = normalize(to_light + v);
    let sheen = pow(max(dot(n, h), 0.0), 22.0) * lit * 0.11 * (1.0 - 0.7 * edge)
              + pow(1.0 - max(dot(n, v), 0.0), 4.0) * 0.05;
    return vec4<f32>(clamp(color * light + vec3<f32>(sheen), vec3<f32>(0.0), vec3<f32>(1.0)), 1.0);
}

// Which part each pixel belongs to, and how far away it is.
@fragment
fn fs_ids(i: Point) -> @location(0) vec4<f32> {
    return vec4<f32>(i.part.y + 1.0, -i.pos.z, 0.0, 1.0);
}
'''

# Draws the thin dark seam where two parts meet: a pixel is darkened when a neighbor
# belongs to another part at nearly the same distance.
_SEAMS = _SCENE + '''
@group(0) @binding(1) var picture: texture_2d<f32>;
@group(0) @binding(2) var ids: texture_2d<f32>;

@vertex
fn vs_screen(@builtin(vertex_index) k: u32) -> @builtin(position) vec4<f32> {
    var xy = array<vec2<f32>, 3>(vec2<f32>(-1.0, -1.0), vec2<f32>(3.0, -1.0), vec2<f32>(-1.0, 3.0));
    return vec4<f32>(xy[k], 0.0, 1.0);
}

@fragment
fn fs_seams(@builtin(position) at: vec4<f32>) -> @location(0) vec4<f32> {
    let here = vec2<i32>(at.xy);
    let last = vec2<i32>(textureDimensions(ids)) - vec2<i32>(1, 1);
    var c = textureLoad(picture, here, 0);
    let me = textureLoad(ids, here, 0).rg;
    var seam = 0.0;
    if (me.r > 0.5) {
        for (var a = -1; a <= 1; a++) {
            for (var b = -1; b <= 1; b++) {
                let o = textureLoad(ids, clamp(here + vec2<i32>(a, b), vec2<i32>(0, 0), last), 0).rg;
                if (o.r > 0.5 && abs(o.r - me.r) > 0.5 && abs(o.g - me.g) < scene.wood.z) {
                    seam = max(seam, select(0.6, 1.0, a == 0 || b == 0));
                }
            }
        }
    }
    return vec4<f32>(c.rgb * (1.0 - 0.34 * seam), c.a);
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


MOST_ZOOM = 12.0


def zoom_about(zoom, shift, new_zoom, px, py):
    """The zoom and the shift that keep the spot under the pointer where it is.

    The picture is the fitted view enlarged `zoom` times about its center and then moved
    by `shift`, both measured as the picture runs from -1 at its left and bottom to +1
    at its right and top; (px, py) is the pointer on that scale. The zoom stays between
    1 and MOST_ZOOM. Zooming out brings the fitted view back to the middle: its edge does
    not come inside the picture, or, where moving the piece had put it there, soon leaves."""
    asked = new_zoom / zoom
    new_zoom = min(max(new_zoom, 1.0), MOST_ZOOM)
    moved = [p - new_zoom * (p - s) / zoom for p, s in ((px, shift[0]), (py, shift[1]))]
    if asked < 1.0:
        reach = [max(new_zoom - 1.0, abs(s) * asked ** 4) for s in shift]
        moved = [min(max(m, -r), r) for m, r in zip(moved, reach)]
    return new_zoom, tuple(moved)


def orbit(rotation, across, up):
    """`rotation` turned as Blender's turntable does: `across` degrees about the piece's own
    upright, so it never leans, and `up` degrees about the picture's level line."""
    turned = _turn('x', up) @ rotation @ _UPRIGHT.T @ _turn('y', across) @ _UPRIGHT
    u, _, v = np.linalg.svd(turned)         # still a rotation after thousands of small turns
    return u @ v


def facing(turn, tilt):
    """The rotation that shows the box turned `turn` degrees to show its left side and
    tilted `tilt` degrees to show its top (negative values show the right and the bottom)."""
    return _turn('x', tilt) @ _turn('y', turn) @ _UPRIGHT


def _swing_matrix(swing, opened):
    """The 4x4 that takes a box_model.Swing's parts from where the model has them to `opened`, 0 to 1."""
    angle = math.radians(swing.degrees * (opened - swing.shown))
    x, y, z = swing.axis
    cross = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    m = np.eye(4)
    m[:3, :3] += math.sin(angle) * cross + (1.0 - math.cos(angle)) * cross @ cross
    m[:3, 3] = swing.pivot - m[:3, :3] @ swing.pivot
    return m


# Play, in seconds: one after the other each lid or bin opens, all stand open, and in the
# same order they shut. As in Joel's Blender file of the shoe console, the top bin goes first.
OPENING, BETWEEN, STANDING = 1.4, 0.3, 0.9


def opened_at(clock, count):
    """How far open each of `count` swings is at this moment of Play, 0 to 1. It repeats."""
    half = count * (OPENING + BETWEEN) + STANDING
    shutting, moment = divmod(clock % (2.0 * half), half)

    def share(k):
        done = min(max((moment - k * (OPENING + BETWEEN)) / OPENING, 0.0), 1.0)
        done = 0.5 - 0.5 * math.cos(math.pi * done)         # starts and stops gently
        return 1.0 - done if shutting else done
    return [share(k) for k in range(count)]


def still_moment(swings):
    """The moment of Play at which everything stands as the still picture shows it: the
    first lid or bin partly or all the way open, the others shut."""
    return OPENING * math.acos(1.0 - 2.0 * swings[0].shown) / math.pi


def _as_columns(matrix):
    """A 3x3 or 4x4 as the 16 numbers of a 4x4 the graphics card reads, column by column."""
    m = np.eye(4)
    m[:len(matrix), :len(matrix)] = matrix
    return m.T.astype('f4').ravel()


# ==============================================================================
# The face photograph
# ==============================================================================

FACE_TILE = "birch_face.jpg"       # the prepared tile, beside this file when there is one
TILE_ACROSS = 2048                 # the tile's width in pixels, along the grain


def make_face_tile(photo, inches_wide, out, across=TILE_ACROSS):
    """Turn a photograph of a plywood face into the tile the Wood view draws with.

    `photo` is a picture file shot square-on; `inches_wide` is how much wood its width
    shows. The tile keeps only how each spot differs from the wood around it (so uneven
    light and the camera's color cast drop out and the view keeps its own birch color),
    has its grain running left to right, and repeats in both directions with no seam.
    The size of wood it covers is written into the file."""
    Image.MAX_IMAGE_PIXELS = None
    picture = Image.open(photo).convert('RGB')
    inches_high = inches_wide * picture.height / picture.width
    # Fine grain lines change fastest across the grain: turn the picture if they run up and down.
    small = np.asarray(picture.convert('L').resize((512, 512), Image.LANCZOS), dtype=np.float32)
    if np.abs(np.diff(small, axis=1)).mean() * picture.height > np.abs(np.diff(small, axis=0)).mean() * picture.width:
        picture = picture.transpose(Image.ROTATE_90)
        inches_wide, inches_high = inches_high, inches_wide
    # A margin on two sides is folded back over the opposite sides to hide the seam.
    fold = 0.12
    down = round(across * picture.height / picture.width)
    w, h = round(across * (1 + fold)), round(down * (1 + fold))
    picture = picture.resize((w, h), Image.LANCZOS)
    rgb = np.asarray(picture, dtype=np.float32) + 1.0
    # Even the light: each spot against the average of the wood within a fifth of the picture.
    soft = np.asarray(picture.filter(ImageFilter.GaussianBlur(0.2 * min(w, h))), dtype=np.float32) + 1.0
    ratio = rgb / soft - 1.0

    def folded(a, n, axis):
        """Blend the last `len - n` rows or columns into the first ones, keeping the contrast."""
        a = np.moveaxis(a, axis, 0)
        m = len(a) - n
        k = np.linspace(0.0, 1.0, m, dtype=np.float32).reshape(-1, 1, 1)
        k = k * k * (3.0 - 2.0 * k)
        head = (k * a[:m] + (1.0 - k) * a[n:]) / np.sqrt(k * k + (1.0 - k) ** 2)
        return np.moveaxis(np.concatenate([head, a[m:n]]), 0, axis)

    ratio = folded(folded(ratio, across, 1), down, 0)
    ratio -= ratio.mean(axis=(0, 1))
    tile = Image.fromarray(np.clip((ratio + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8), 'RGB')
    # The fold used up the margin, so the tile shows a little less wood than the picture did.
    tile.save(out, quality=90,
              comment=f"inches {inches_wide * across / w:.4f} {inches_high * down / h:.4f}".encode())
    return tile


def load_face_tile(path):
    """The prepared tile at `path` as (picture, inches wide, inches high), or None when
    there is no such file or it is not one make_face_tile wrote."""
    try:
        tile = Image.open(path)
        words = tile.info.get('comment', b'').decode('ascii', 'replace').split()
        if len(words) != 3 or words[0] != "inches":
            return None
        return tile.convert('RGB'), float(words[1]), float(words[2])
    except (OSError, ValueError):
        return None


def face_tile_path(chosen=""):
    """Where the face tile is: the file named in the settings, else the one beside this
    file. The Wood view draws computed grain when neither exists."""
    from pathlib import Path
    for path in ([Path(chosen).expanduser()] if chosen else []) + [Path(__file__).parent / FACE_TILE]:
        if path.is_file():
            return path
    return None


class WoodRenderer:
    """Draws a box model off screen. One of these holds one graphics device.

    `scale` is how many times the picture's size it is drawn at before being reduced:
    2 is the finished picture; render() can be asked for 1, which is quicker and a
    little coarser, while the box is being turned in a large window. `face` is what
    load_face_tile returned: the photographed face grain and the inches of wood it
    covers. Without it the face grain is computed."""

    def __init__(self, width=373, height=320, scale=2, face=None):
        import wgpu
        self.scale = scale
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        self.device = device = adapter.request_device_sync()
        self.graphics = f"{adapter.info.get('device', '')} ({adapter.info.get('backend_type', '')})"
        use, stage = wgpu.TextureUsage, wgpu.ShaderStage
        self._shadow = device.create_texture(size=(SHADOW_MAP, SHADOW_MAP, 1), format="depth32float",
                                             usage=use.RENDER_ATTACHMENT | use.TEXTURE_BINDING)
        self.shadow_view = self._shadow.create_view()

        self.scene = device.create_buffer(size=272, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
        scene_entry = {"binding": 0, "visibility": stage.VERTEX | stage.FRAGMENT, "buffer": {"type": "uniform"}}
        scene_layout = device.create_bind_group_layout(entries=[
            scene_entry, {"binding": 1, "visibility": stage.VERTEX, "buffer": {"type": "read-only-storage"}}])
        self._scene_layout = scene_layout
        shadow_layout = device.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": stage.FRAGMENT, "texture": {"sample_type": "depth"}},
            {"binding": 1, "visibility": stage.FRAGMENT, "sampler": {"type": "comparison"}},
            {"binding": 2, "visibility": stage.FRAGMENT, "texture": {"sample_type": "float"}},
            {"binding": 3, "visibility": stage.FRAGMENT, "sampler": {"type": "filtering"}}])
        # The face photograph with its smaller copies, so far-off wood does not shimmer.
        # With no photograph a single gray dot stands in and the shader is told to ignore it.
        tile, wide, high = face if face is not None else (Image.new('RGB', (1, 1), (128, 128, 128)), 1.0, 1.0)
        self.photo = (wide, high, 0.0 if face is None else 1.0, 0.0)
        levels = max(tile.size).bit_length()
        photo = device.create_texture(size=(*tile.size, 1), format="rgba8unorm", mip_level_count=levels,
                                      usage=use.TEXTURE_BINDING | use.COPY_DST)
        for level in range(levels):
            across, down = max(tile.width >> level, 1), max(tile.height >> level, 1)
            smaller = tile if level == 0 else tile.resize((across, down), Image.BOX)
            device.queue.write_texture({"texture": photo, "mip_level": level, "origin": (0, 0, 0)},
                                       smaller.convert('RGBA').tobytes(),
                                       {"offset": 0, "bytes_per_row": across * 4, "rows_per_image": down},
                                       (across, down, 1))
        seam_layout = device.create_bind_group_layout(entries=[
            scene_entry,
            {"binding": 1, "visibility": stage.FRAGMENT, "texture": {"sample_type": "float"}},
            {"binding": 2, "visibility": stage.FRAGMENT, "texture": {"sample_type": "unfilterable-float"}}])
        self.shadow_group = device.create_bind_group(layout=shadow_layout, entries=[
            {"binding": 0, "resource": self.shadow_view},
            {"binding": 1, "resource": device.create_sampler(compare="less-equal", mag_filter="linear",
                                                             min_filter="linear")},
            {"binding": 2, "resource": photo.create_view()},
            {"binding": 3, "resource": device.create_sampler(
                address_mode_u="repeat", address_mode_v="repeat", mag_filter="linear",
                min_filter="linear", mipmap_filter="linear", max_anisotropy=8)}])
        self._seam_layout = seam_layout

        box = device.create_shader_module(code=_BOX)
        seams = device.create_shader_module(code=_SEAMS)
        # One corner of a triangle is 14 numbers: see box_model's mesh.
        whole = [{"array_stride": 56, "attributes": [
            {"format": "float32x3", "offset": 0, "shader_location": 0},
            {"format": "float32x3", "offset": 12, "shader_location": 1},
            {"format": "float32x3", "offset": 24, "shader_location": 2},
            {"format": "float32x3", "offset": 36, "shader_location": 3},
            {"format": "float32x2", "offset": 48, "shader_location": 4}]}]
        place_only = [{"array_stride": 56, "attributes": [
            {"format": "float32x3", "offset": 0, "shader_location": 0},
            {"format": "float32x2", "offset": 48, "shader_location": 4}]}]
        depth = {"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}

        def pipeline(groups, vertex, buffers, fragment=None, target=None, depth_stencil=None, samples=1):
            return device.create_render_pipeline(
                layout=device.create_pipeline_layout(bind_group_layouts=groups),
                vertex={"module": fragment[0] if vertex == "vs_screen" else box, "entry_point": vertex,
                        "buffers": buffers},
                primitive={"topology": "triangle-list", "cull_mode": "none"},
                depth_stencil=depth_stencil,
                multisample={"count": samples},
                fragment=None if fragment is None else {"module": fragment[0], "entry_point": fragment[1],
                                                        "targets": [{"format": target}]})

        self.lamp_pipeline = pipeline([scene_layout], "vs_lamp", place_only, depth_stencil=depth)
        self.wall_pipeline = pipeline([scene_layout], "vs_wall", place_only, (box, "fs_flat"), "r8unorm")
        self.picture_pipeline = pipeline([scene_layout, shadow_layout], "vs_picture", whole,
                                         (box, "fs_picture"), "rgba8unorm", depth, SMOOTHING)
        self.id_pipeline = pipeline([scene_layout], "vs_picture", whole, (box, "fs_ids"), "rg32float", depth)
        self.seam_pipeline = pipeline([seam_layout], "vs_screen", [], (seams, "fs_seams"), "rgba8unorm")

        # The lamp: up, to the right and in front. Rows are the lamp's own x and y, then
        # the direction toward it.
        to_light = np.array([0.50, 0.62, 0.60])
        to_light /= np.linalg.norm(to_light)
        lx = np.cross([0.0, 1.0, 0.0], to_light)
        lx /= np.linalg.norm(lx)
        self.to_light = to_light
        self.light = np.array([lx, np.cross(to_light, lx), to_light])

        self._wgpu = wgpu
        self.corners_buffer = self.moves_buffer = None
        self.model = None
        self.count = 0
        self.wall = None
        self.floor = False              # the piece stands on a floor and not before a wall
        self.footprint = []             # where it touches that floor: triangles, from the center
        self._targets = {}
        self._drawn = None              # the last drawing: its scale, rotation, zoom and shift
        self.resize(width, height)

    def resize(self, width, height):
        """Draw pictures of this size from now on. The graphics device is kept."""
        self._drop_targets()
        self.width, self.height = int(width), int(height)
        use = self._wgpu.TextureUsage
        self.wall = self.device.create_texture(size=(self.width, self.height, 1), format="r8unorm",
                                               usage=use.RENDER_ATTACHMENT | use.COPY_SRC)
        # The wall shadow thins out to nothing at the picture's edges, so it never ends in a line.
        inset = max(4, round(min(self.width, self.height) * 0.04))
        self._edge_fade = Image.new("L", (self.width, self.height), 0)
        ImageDraw.Draw(self._edge_fade).rectangle(
            (inset, inset, self.width - 1 - inset, self.height - 1 - inset), fill=255)
        self._edge_fade = self._edge_fade.filter(ImageFilter.GaussianBlur(inset / 2.5))

    def _drop_targets(self):
        for target in self._targets.values():
            for made in target["textures"]:
                made.destroy()
        self._targets = {}
        self._drawn = None
        if self.wall is not None:
            self.wall.destroy()
            self.wall = None

    def _target(self, scale):
        """The pictures the passes draw into at `scale` times the size, made when first asked for."""
        if scale not in self._targets:
            use = self._wgpu.TextureUsage
            big = (self.width * scale, self.height * scale, 1)
            made = []

            def texture(kind, usage, samples=1):
                made.append(self.device.create_texture(size=big, format=kind, usage=usage, sample_count=samples))
                return made[-1]

            t = {"smooth_view": texture("rgba8unorm", use.RENDER_ATTACHMENT, SMOOTHING).create_view(),
                 "smooth_depth": texture("depth32float", use.RENDER_ATTACHMENT, SMOOTHING).create_view(),
                 "picture_view": texture("rgba8unorm", use.RENDER_ATTACHMENT | use.TEXTURE_BINDING).create_view(),
                 "ids": texture("rg32float", use.RENDER_ATTACHMENT | use.TEXTURE_BINDING | use.COPY_SRC),
                 "id_depth": texture("depth32float", use.RENDER_ATTACHMENT).create_view(),
                 "final": texture("rgba8unorm", use.RENDER_ATTACHMENT | use.COPY_SRC),
                 "textures": made}
            t["id_view"] = t["ids"].create_view()
            t["seam_group"] = self.device.create_bind_group(layout=self._seam_layout, entries=[
                {"binding": 0, "resource": {"buffer": self.scene}},
                {"binding": 1, "resource": t["picture_view"]},
                {"binding": 2, "resource": t["id_view"]}])
            self._targets[scale] = t
        return self._targets[scale]

    def set_model(self, model, floor=False):
        """Load a piece. Its triangles go to the graphics card once; turning it is then
        cheap. With `floor` it stands on a floor, and is shaded there and not on a wall."""
        data = model.mesh()
        if self.corners_buffer is not None:
            self.corners_buffer.destroy()
        self.corners_buffer = self.device.create_buffer_with_data(
            data=data.tobytes(), usage=self._wgpu.BufferUsage.VERTEX)
        self.count = len(data)
        lo, hi = (np.array(b) for b in model.bounds())
        self.center = (lo + hi) / 2.0
        self.radius = float(np.linalg.norm(hi - lo)) / 2.0
        self.still = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                               for z in (lo[2], hi[2])]) - self.center
        self.swept = self._swept(model) - self.center if model.swings else self.still
        self.reach = max(self.radius, float(np.linalg.norm(self.swept, axis=1).max()))
        if self.moves_buffer is not None:
            self.moves_buffer.destroy()
        self.moves_buffer = self.device.create_buffer(
            size=64 * len(model.parts), usage=self._wgpu.BufferUsage.STORAGE | self._wgpu.BufferUsage.COPY_DST)
        self.scene_group = self.device.create_bind_group(layout=self._scene_layout, entries=[
            {"binding": 0, "resource": {"buffer": self.scene}},
            {"binding": 1, "resource": {"buffer": self.moves_buffer}}])
        self.floor = floor
        self.footprint = []
        if floor:
            faces = data[:, :3].reshape(-1, 3, 3)
            self.footprint = faces[(faces[:, :, 2] < lo[2] + 0.01).all(axis=1)] - self.center
        self.model = model
        self.pose(None)

    @staticmethod
    def _swept(model):
        """Points around all the space the piece takes up, from shut to open."""
        moving = frozenset().union(*(s.names for s in model.swings))
        lo, hi = model.bounds([p.name for p in model.parts if p.name not in moving])
        points = [np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])]
        for swing in model.swings:
            own = np.array([part.to_box(x, y, z) for part in model.parts if part.name in swing.names
                            for x, y in part.nominal for z in (0.0, part.thickness)])
            for opened in np.linspace(0.0, 1.0, 13):
                move = _swing_matrix(swing, opened)
                points.append(own @ move[:3, :3].T + move[:3, 3])
        return np.concatenate(points)

    def pose(self, opened):
        """Move what swings: `opened` says how far open each of the model's swings is, 0 shut
        to 1 open. None puts everything where the model has it. Only the matrices go to the
        graphics card, so this costs next to nothing. `corners`, what the piece is framed by,
        takes in the whole swing except while it is still."""
        self.corners = self.still if opened is None else self.swept
        moves = np.tile(np.eye(4), (len(self.model.parts), 1, 1))
        for swing, share in zip(self.model.swings, opened or ()):
            moves[[part.name in swing.names for part in self.model.parts]] = _swing_matrix(swing, share)
        self.device.queue.write_buffer(self.moves_buffer, 0, moves.transpose(0, 2, 1).astype('f4').tobytes())

    def _distance(self):
        """From the eye to the model's center: near enough that the sphere around the
        model just fits the picture, so the model does whichever way it is turned."""
        half = math.atan(math.tan(math.radians(FIELD_OF_VIEW) / 2.0) * min(1.0, self.width / self.height))
        return self.radius / math.sin(half) * 1.03

    def seen_at(self, points, rotation):
        """Where these points, measured from the piece's center, fall in the unzoomed picture
        (-1 to +1 each way). The center itself always falls in the middle."""
        seen = np.atleast_2d(points) @ np.asarray(rotation, dtype=np.float64).T
        f = 1.0 / math.tan(math.radians(FIELD_OF_VIEW) / 2.0)
        return f * seen[:, :2] * [self.height / self.width, 1.0] / (self._distance() - seen[:, 2:])

    def framing(self, rotation=None, room=0.07):
        """(zoom, shift) for `render` that make the model itself fill the picture at this
        angle, centered, with `room` of the picture's width and height left free on each
        side. The sphere of `_distance` leaves a long or shallow piece small."""
        at = self.seen_at(self.corners, start_rotation() if rotation is None else rotation)
        lo, hi = at.min(axis=0), at.max(axis=0)
        zoom = 2.0 * (1.0 - 2.0 * room) / max(*(hi - lo), 1e-9)
        return zoom, tuple(-zoom * (hi + lo) / 2.0)

    def wood_near(self, px, py):
        """The point of the piece, measured from its center, that the last picture shows at
        (px, py), or nearest to it; None when the picture shows none of the piece."""
        if self._drawn is None:
            return None
        k, rot, zoom, shift = self._drawn
        across, down = self.width * k, self.height * k
        data = self.device.queue.read_texture(
            {"texture": self._targets[k]["ids"], "mip_level": 0, "origin": (0, 0, 0)},
            {"offset": 0, "bytes_per_row": across * 8, "rows_per_image": down}, (across, down, 1))
        step = 2 * k                    # every second point is near enough
        ids = np.frombuffer(data, dtype=np.float32).reshape(down, across, 2)[k::step, k::step]
        rows, columns = np.nonzero(ids[:, :, 0])
        if not len(rows):
            return None
        x = (columns * step + k + 0.5) * 2.0 / across - 1.0
        y = 1.0 - (rows * step + k + 0.5) * 2.0 / down
        nearest = np.argmin(((x - px) * self.width) ** 2 + ((y - py) * self.height) ** 2)
        away = float(ids[rows[nearest], columns[nearest], 1])
        f = 1.0 / math.tan(math.radians(FIELD_OF_VIEW) / 2.0)
        return np.array([(x[nearest] - shift[0]) * away * self.width / (zoom * f * self.height),
                         (y[nearest] - shift[1]) * away / (zoom * f), self._distance() - away]) @ rot

    def render(self, rotation=None, scale=None, zoom=1.0, shift=(0.0, 0.0)):
        """The loaded box as a Pillow picture, turned by `rotation` (a 3x3 from the box's
        directions to the viewer's; None for the opening angle), drawn at `scale` times
        its size (None for the renderer's own), then enlarged `zoom` times about the
        picture's center and moved by `shift` (see zoom_about)."""
        device = self.device
        rot = start_rotation() if rotation is None else np.asarray(rotation, dtype=np.float64)
        w, h, k = self.width, self.height, self.scale if scale is None else scale
        target = self._target(k)
        reach = self.reach
        dist = self._distance()
        near, far = dist - reach * 1.1, dist + reach * 4.0
        f = 1.0 / math.tan(math.radians(FIELD_OF_VIEW) / 2.0)
        # Depth runs from 0 at the near plane to 1 at the far one.
        proj = np.array([[f * h / w, 0, 0, 0], [0, f, 0, 0],
                         [0, 0, far / (near - far), far * near / (near - far)],
                         [0, 0, -1, 0]])
        # Zoom after the perspective, so the box is drawn again at full sharpness.
        proj = np.array([[zoom, 0, 0, shift[0]], [0, zoom, 0, shift[1]], [0, 0, 1, 0], [0, 0, 0, 1]]) @ proj
        # The wall the shadow falls on stands just behind the box's farthest corner, lid open or shut.
        wall_z = float((self.swept @ rot.T)[:, 2].min()) - reach * 0.02
        stock = float(self.model.stock)
        device.queue.write_buffer(self.scene, 0, np.concatenate([
            _as_columns(rot), _as_columns(self.light), _as_columns(proj),
            [*self.center, dist], [*self.to_light, reach], [*WALL_LIGHT, wall_z],
            [stock, float(self.model.plies), stock * 0.5, 0.0], self.photo]).astype('f4').tobytes())

        def draw(encoder, pipeline, groups, color=None, depth=None, resolve=None):
            passed = encoder.begin_render_pass(
                color_attachments=[] if color is None else [{
                    "view": color, "resolve_target": resolve, "clear_value": (0, 0, 0, 0),
                    "load_op": "clear", "store_op": "discard" if resolve is not None else "store"}],
                depth_stencil_attachment=None if depth is None else {
                    "view": depth, "depth_clear_value": 1.0, "depth_load_op": "clear",
                    "depth_store_op": "store"})
            passed.set_pipeline(pipeline)
            for number, group in enumerate(groups):
                passed.set_bind_group(number, group)
            if pipeline is self.seam_pipeline:
                passed.draw(3)
            else:
                passed.set_vertex_buffer(0, self.corners_buffer)
                passed.draw(self.count)
            passed.end()

        encoder = device.create_command_encoder()
        scene = [self.scene_group]
        draw(encoder, self.lamp_pipeline, scene, depth=self.shadow_view)          # what the lamp sees
        draw(encoder, self.wall_pipeline, scene, color=self.wall.create_view())   # the box's shadow on the wall
        draw(encoder, self.picture_pipeline, scene + [self.shadow_group],         # the picture, smooth-edged
             color=target["smooth_view"], depth=target["smooth_depth"], resolve=target["picture_view"])
        draw(encoder, self.id_pipeline, scene, color=target["id_view"], depth=target["id_depth"])   # which part is where
        draw(encoder, self.seam_pipeline, [target["seam_group"]], color=target["final"].create_view())   # the seams
        device.queue.submit([encoder.finish()])
        self._drawn = (k, rot, zoom, shift)

        def read(texture, across, down, channels, mode):
            data = device.queue.read_texture(
                {"texture": texture, "mip_level": 0, "origin": (0, 0, 0)},
                {"offset": 0, "bytes_per_row": across * channels, "rows_per_image": down}, (across, down, 1))
            return Image.frombuffer(mode, (across, down), data, "raw", mode, 0, 1)

        # Reduce to size (each pixel the average of the k by k drawn for it) and lay the
        # box over the background and its shadow. Pillow does this in whole numbers,
        # which is what keeps a large picture quick. "CMYK" is only Pillow's name for
        # four plain channels: red, green, blue and how much of the pixel the box covers.
        drawn = read(target["final"], w * k, h * k, 4, "CMYK")
        if k > 1:
            drawn = drawn.reduce(k)
        red, green, blue, cover = drawn.split()
        if self.floor:
            shade = self._floor_shade(rot, proj, dist)
        else:
            shade = read(self.wall, w, h, 1, "L").filter(ImageFilter.GaussianBlur(max(w, h) * 0.030))
            shade = ImageChops.multiply(shade, self._edge_fade)
        ground = Image.merge("RGB", [shade.point(table) for table in _SHADED_GROUND])
        bare = ImageChops.invert(cover)
        ground = ImageChops.multiply(ground, Image.merge("RGB", (bare, bare, bare)))
        return ImageChops.add(Image.merge("RGB", (red, green, blue)), ground)

    def _floor_shade(self, rot, proj, dist):
        """The soft dark patch around each spot where the piece meets the floor, darkest
        against the foot and gone FLOOR_SHADE_REACH points away. Seen from below the
        floor there is none."""
        shade = Image.new("L", (self.width, self.height), 0)
        if rot[2, 2] <= 0.02 or not len(self.footprint):
            return shade
        seen = self.footprint.reshape(-1, 3) @ rot.T - [0.0, 0.0, dist]
        clip = np.column_stack([seen, np.ones(len(seen))]) @ proj.T
        at = np.column_stack([(clip[:, 0] / clip[:, 3] + 1.0) * self.width / 2.0,
                              (1.0 - clip[:, 1] / clip[:, 3]) * self.height / 2.0]).reshape(-1, 3, 2)
        pen = ImageDraw.Draw(shade)
        for a, b, c in at:
            corners = [tuple(a), tuple(b), tuple(c)]
            pen.polygon(corners, fill=255)
            pen.line(corners + corners[:1], fill=255, width=FLOOR_SHADE_REACH // 2, joint="curve")
        return shade.filter(ImageFilter.GaussianBlur(FLOOR_SHADE_REACH / 3.0))

    def release(self):
        """Give back everything held on the graphics card, the device included."""
        if self.device is None:
            return
        if self.corners_buffer is not None:
            self.corners_buffer.destroy()
            self.moves_buffer.destroy()
            self.corners_buffer = self.moves_buffer = None
        self._drop_targets()
        self._shadow.destroy()
        self.scene.destroy()
        self.device.destroy()
        self.device = None


# ==============================================================================
# The widget
# ==============================================================================

import tkinter as tk          # noqa: E402  (the renderer above needs no window)

from window_widgets import PlayButton   # noqa: E402


# A picture with more points than this is drawn at its own size and not at double, so a
# very large window stays quick and light on the graphics card's memory.
DOUBLE_SIZE_LIMIT = 2_400_000


class WoodView(tk.Frame):
    """The Wood view as a Tk widget, handled as Blender's 3D view is. Two fingers swiped on
    the trackpad turn the piece, with Shift they move it, with Command or Ctrl they zoom, and
    so does a pinch. A mouse turns it by dragging, moves it by dragging with Shift, and zooms
    with its wheel. Double-click for the last chosen view, whole.

    With all of the piece in the picture it turns about its own center, which stays where it
    is. Closer in, it turns about the wood under the pointer. With `fills`, the picture is as
    large as the space the widget is given, and is drawn again whenever that space changes.

    Under a piece with a lid or bins that swing stands a Play button. They open and shut
    over and over until it is pressed again, and stay as they then are."""

    DEGREES_PER_POINT = 0.4             # of a swipe or a drag, as in Blender
    ZOOM_PER_POINT = 0.005              # of a swipe with Command
    SAME_SWIPE = 0.15                   # seconds: a longer pause starts a new one
    PLAY_ROW = 50                       # the height of the Play button and the space around it
    FRAME = 0.016                       # seconds from one drawing to the next while playing, at best

    def __init__(self, parent, width=373, height=320, fills=False, face_tile=""):
        """`face_tile` names a prepared face photograph (see make_face_tile); left empty,
        the one beside this file is used, and computed grain when there is none."""
        super().__init__(parent, bg=GROUND, width=width, height=height)
        path = face_tile_path(face_tile)
        face = load_face_tile(path) if path else None
        self.renderer = WoodRenderer(width, height, face=face)   # raises if the graphics card will not draw
        from PIL import ImageTk
        self._photo_class = ImageTk.PhotoImage
        self._photo = ImageTk.PhotoImage(Image.new('RGB', (width, height), BACKGROUND))
        self.label = tk.Label(self, image=self._photo, bd=0, highlightthickness=0, bg=GROUND)
        self.rotation = start_rotation()
        self.size, self.place = 1.0, (0.0, 0.0)     # render's zoom and shift: how large, and where the center is
        self.framed = True              # the whole piece, neither zoomed nor moved
        self.home = start_rotation()    # the angle a double-click returns to
        self.current = False            # the picture is of the last design that could be read (kept by the window)
        self.drawn = False              # some design has been drawn (kept by the window)
        self.turned = None              # called when the piece begins to be turned
        self._last = None               # where the drag now is
        self._about = None              # what the piece is being turned about, and where that is in the picture
        self._side = 1.0                # -1 while the piece is upside down, so it still follows the fingers
        self._swiped = (0.0, 0, 0)      # when and where the last swipe turned the piece
        self._pending = None            # a drawing waiting for the next idle moment
        self._fitting = None            # a change of size waiting for the window to settle
        self._watching = None           # the next look at the trackpad, while the pointer is here
        self.clock = None               # the moment of Play that is shown; None before it was ever pressed
        self._ticking = None            # the next moment of Play, while it runs
        self._ticked = 0.0              # when the last one was
        self._widening = 0.0            # seconds left for making room for the whole swing
        self.play_row = 0               # what the Play button takes of the height, where there is one
        self.fills = fills
        self.play_button = PlayButton(self, self.play_or_pause)
        if fills:
            self.pack_propagate(False)
            self.label.place(relx=0.5, rely=0.5, anchor="center")
            self.bind("<Configure>", self._resized)
        else:
            self.label.pack()
        self.label.bind("<Button-1>", self._press)
        self.label.bind("<B1-Motion>", self._drag)
        self.label.bind("<Double-Button-1>", self._reset)
        self.label.bind("<MouseWheel>", self._wheel)
        self.listening = trackpad.listen()
        if self.listening:              # Tk says nothing of a pinch, so it is looked for
            self.label.bind("<Enter>", self._watch)
            self.label.bind("<Motion>", self._watch)
            self.label.bind("<Leave>", self._unwatch)

    def show(self, model, floor=False):
        """Draw this piece, keeping the angle it is turned to and how close it is. A
        table stands on a `floor`; a box has its shadow on the wall behind it."""
        self.renderer.set_model(model, floor)
        self._about = None
        if not model.swings:
            self.pause()
            self.clock = None
        elif self.clock is not None:
            self.renderer.pose(opened_at(self.clock, len(model.swings)))
        self._offer_play(bool(model.swings))
        if self.framed:
            self._frame()
        self._redraw()

    def _offer_play(self, moves):
        """Put the Play button under the picture, or take it away."""
        if moves == bool(self.play_row):
            return
        self.play_row = self.PLAY_ROW if moves else 0
        if not self.fills:
            self.play_button.pack(pady=(self.PLAY_ROW - self.play_button.h, 0)) if moves else self.play_button.pack_forget()
            return
        self.label.place_configure(y=-self.play_row // 2)
        if moves:
            self.play_button.place(relx=0.5, rely=1.0, y=-6, anchor="s")
        else:
            self.play_button.place_forget()
        self._take_size()

    @property
    def playing(self):
        return self._ticking is not None

    def play_or_pause(self):
        self.pause() if self.playing else self.play()

    def play(self):
        """Open and shut what swings, on from where it stands."""
        if self.playing or self.renderer.model is None or not self.renderer.model.swings:
            return
        if self.clock is None:
            self.clock = still_moment(self.renderer.model.swings)
            self._widening = 0.5
        self._ticked = time.monotonic()
        self._ticking = self.after(1, self._tick)
        self.play_button.show(True)

    def pause(self):
        if self.playing:
            self.after_cancel(self._ticking)
            self._ticking = None
            self.play_button.show(False)

    def _tick(self):
        """One moment of Play. The time comes from the clock, so a slow picture skips and does not drag."""
        now = time.monotonic()
        passed, self._ticked = min(now - self._ticked, 0.1), now
        if not self.winfo_viewable():       # the window is put away: wait there
            self._ticking = self.after(200, self._tick)
            return
        self.clock += passed
        self.renderer.pose(opened_at(self.clock, len(self.renderer.model.swings)))
        if self._widening > 0.0 and self.framed:
            size, place = self.renderer.framing(self.rotation)
            step = min(passed / self._widening, 1.0)
            self.size += (size - self.size) * step
            self.place = tuple(a + (b - a) * step for a, b in zip(self.place, place))
        self._widening = max(self._widening - passed, 0.0)
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._redraw()
        # Always a few milliseconds free, in which the window sees to everything else.
        left = self.FRAME - (time.monotonic() - now)
        self._ticking = self.after(max(4, round(left * 1000)), self._tick)

    def look(self, rotation):
        """Turn the piece to this angle, whole in the picture. A double-click returns here."""
        self.home = rotation
        self._reset(None)

    def _frame(self):
        self.size, self.place = self.renderer.framing(self.rotation)
        self.framed = True

    def _outline(self):
        """The left, bottom and the right, top of the piece in the picture."""
        at = self.renderer.seen_at(self.renderer.corners, self.rotation) * self.size + self.place
        return at.min(axis=0), at.max(axis=0)

    def _spot(self, x, y):
        return 2.0 * x / self.renderer.width - 1.0, 1.0 - 2.0 * y / self.renderer.height

    def _redraw_soon(self):
        if self._pending is None:           # one drawing per screen refresh, however fast the fingers
            self._pending = self.after_idle(self._redraw)

    # Turning, moving and zooming: x and y are points in the picture, dx and dy points right and down.

    def _take_hold(self, x, y):
        """Choose what the piece turns about, for as long as this swipe or drag lasts."""
        self._side = -1.0 if self.rotation[1, 2] < -1e-9 else 1.0
        lo, hi = self._outline()
        point = None
        if min(*lo, *-hi) < -1.0:           # part of the piece is out of the picture
            if self._pending is not None:   # the picture on screen is not the last one asked for
                self.after_cancel(self._pending)
                self._redraw()
            point = self.renderer.wood_near(*self._spot(x, y))
        if point is None:
            point = np.zeros(3)
        self._about = point, self.renderer.seen_at(point, self.rotation)[0] * self.size + self.place

    def _orbit(self, dx, dy):
        if self.turned is not None and (dx or dy):
            self.turned()
        k = self.DEGREES_PER_POINT
        self.rotation = orbit(self.rotation, dx * k * self._side, dy * k)
        if self.framed:                     # whole when the turn began: kept whole, by drawing it smaller
            at = self.renderer.seen_at(self.renderer.corners, self.rotation)
            free = 0.92 - np.sign(at) * self.place
            self.size = min(self.size, float((free / np.maximum(np.abs(at), 1e-9)).min()))
        point, held = self._about
        self.place = tuple(held - self.renderer.seen_at(point, self.rotation)[0] * self.size)
        self._redraw_soon()

    def _pan(self, dx, dy):
        """Move the piece with the fingers, never quite out of the picture."""
        lo, hi = self._outline()
        moved = np.array([2.0 * dx / self.renderer.width, -2.0 * dy / self.renderer.height])
        kept = np.minimum(0.4, hi - lo)
        moved = np.clip(moved, np.minimum(kept - 1.0 - hi, 0.0), np.maximum(1.0 - kept - lo, 0.0))
        self.place = tuple(self.place + moved)
        self.framed, self._about = False, None
        self._redraw_soon()

    def _zoom(self, factor, x, y):
        """Closer to the spot under the pointer, or away from it until the whole piece shows."""
        fit, middle = self.renderer.framing(self.rotation)
        fit = min(fit, self.size)           # turning may have drawn it smaller than that
        near = self.size / fit
        off = tuple(p - m * near for p, m in zip(self.place, middle))
        near, off = zoom_about(near, off, near * factor, *self._spot(x, y))
        self.size, self.place = near * fit, tuple(o + m * near for o, m in zip(off, middle))
        self._about = None
        self.framed = near <= 1.0 and max(map(abs, off)) < 0.01
        if self.framed:
            self._frame()
        self._redraw_soon()

    # What the mouse and the trackpad do.

    def _press(self, event):
        self._last = (event.x, event.y)
        if self.renderer.model is not None:
            self._take_hold(event.x, event.y)

    def _drag(self, event):
        if self._last is None or self.renderer.model is None:
            return
        dx, dy = event.x - self._last[0], event.y - self._last[1]
        self._last = (event.x, event.y)
        if event.state & 1:                 # Shift
            self._pan(dx, dy)
        else:
            if self._about is None:
                self._take_hold(event.x, event.y)
            self._orbit(dx, dy)

    def _wheel(self, event):
        """Tk's word that something scrolled. On a Mac the trackpad's own is used in its place."""
        if self.listening:
            self._gestures()
        elif self.renderer.model is not None:
            self._zoom_steps(event.delta, event.x, event.y)
        return "break"

    def _zoom_steps(self, steps, x, y):
        """A mouse's wheel: up zooms in on the spot under the pointer, down zooms back out."""
        steps = steps / 120.0 if abs(steps) >= 120 else steps       # a wheel on Windows counts in 120s
        self._zoom(math.exp(0.06 * min(max(steps, -8.0), 8.0)), x, y)

    def _watch(self, _event=None):
        if self._watching is None:
            self._look()

    def _look(self):
        self._watching = self.after(15, self._look)
        self._gestures()

    def _unwatch(self, _event=None):
        if self._watching is not None:
            self.after_cancel(self._watching)
            self._watching = None

    def _gestures(self):
        """Do what the trackpad has said since the last look."""
        if not trackpad.waiting:
            return
        x, y = self.winfo_pointerx() - self.label.winfo_rootx(), self.winfo_pointery() - self.label.winfo_rooty()
        here = 0 <= x < self.renderer.width and 0 <= y < self.renderer.height
        while trackpad.waiting:
            g = trackpad.waiting.popleft()
            # One left from before the pointer came here was meant for something else.
            if here and self.renderer.model is not None and time.monotonic() - g.when < 0.5:
                self._do(g, x, y)

    def _do(self, g, x, y):
        if g.kind == "orbit":
            when, at_x, at_y = self._swiped
            if self._about is None or g.when - when > self.SAME_SWIPE or math.hypot(x - at_x, y - at_y) > 4:
                self._take_hold(x, y)
            self._swiped = (g.when, x, y)
            self._orbit(g.x, g.y)
        elif g.kind == "pan":
            self._pan(g.x, g.y)
        elif g.kind == "zoom":
            self._zoom(math.exp(self.ZOOM_PER_POINT * g.y), x, y)
        elif g.kind == "pinch":
            self._zoom(max(1.0 + g.y, 0.2), x, y)
        else:
            self._zoom_steps(g.y, x, y)

    def _reset(self, _event):
        self.rotation = self.home
        self._about = None
        if self.renderer.model is not None:
            self._frame()
        self._redraw()

    def _resized(self, event):
        if event.widget is self:            # wait until the window's edge stops moving
            if self._fitting is not None:
                self.after_cancel(self._fitting)
            self._fitting = self.after(40, self._fit)

    def _fit(self):
        """Make the picture the size the widget now is, and draw it."""
        self._fitting = None
        if self._take_size():
            if self.renderer.model is not None and self.framed:
                self._frame()
            self._redraw()

    def _take_size(self):
        """Give the picture the room there is for it. Says whether that changed its size."""
        width, height = self.winfo_width(), self.winfo_height() - self.play_row
        if (width, height) == (self.renderer.width, self.renderer.height) or min(width, height) < 40:
            return False
        self.renderer.resize(width, height)
        self._photo = self._photo_class(Image.new('RGB', (width, height), BACKGROUND))
        self.label.configure(image=self._photo)
        self._about = None
        return True

    def _redraw(self):
        self._pending = None
        renderer = self.renderer
        if renderer.model is not None:
            double = renderer.width * renderer.height <= DOUBLE_SIZE_LIMIT
            self._photo.paste(renderer.render(self.rotation, scale=2 if double else 1,
                                              zoom=self.size, shift=self.place))

    def destroy(self):
        for waiting in (self._pending, self._fitting, self._watching, self._ticking):
            if waiting is not None:
                self.after_cancel(waiting)
        try:
            self.renderer.release()
        finally:
            super().destroy()


class WoodWindow(tk.Toplevel):
    """The Wood view in a window of its own: the same box, turned the same way, with
    the picture as large as the window. Closing the window gives back its graphics device."""

    def __init__(self, parent, width=1000, height=860, face_tile=""):
        super().__init__(parent)
        self.title("Wood view")
        self.configure(bg=GROUND)
        self._note_trace = None
        width = min(width, self.winfo_screenwidth() - 80)
        height = min(height, self.winfo_screenheight() - 140)
        self.geometry(f"{width}x{height}")
        self.minsize(320, 280)
        try:
            self.view = WoodView(self, width, height, fills=True, face_tile=face_tile)
        except Exception:
            super().destroy()
            raise
        self.view.pack(fill=tk.BOTH, expand=True)
        # Why the picture is not the box in the form, over the picture's bottom edge;
        # shown only while there is something to say.
        self.note = tk.StringVar(self, value="")
        self._note_label = tk.Label(self, textvariable=self.note, font=("Lato", 15), bg=GROUND, fg="#a01515",
                                    justify="left", anchor="w", padx=14, pady=10)
        self._note_trace = self.note.trace_add('write', self._place_note)

    def destroy(self):
        # Tk would otherwise keep the note's callback, and with it this window and its
        # view, for as long as the app runs.
        if self._note_trace is not None:
            self.note.trace_remove('write', self._note_trace)
            self._note_trace = None
        super().destroy()

    def _place_note(self, *_):
        if self.note.get():
            self._note_label.configure(wraplength=max(200, self.winfo_width() - 28))
            self._note_label.place(relx=0.0, rely=1.0, y=-self.view.play_row, anchor="sw", relwidth=1.0)
            self._note_label.lift()
        else:
            self._note_label.place_forget()


if __name__ == "__main__":
    # Prepare a face photograph:  wood_view.py <photo> <inches of wood across it> [tile to write]
    import sys
    from pathlib import Path
    if len(sys.argv) not in (3, 4):
        sys.exit("usage: wood_view.py <photo of the sheet> <inches of wood across the photo> [tile file to write]")
    written = sys.argv[3] if len(sys.argv) == 4 else str(Path(__file__).parent / FACE_TILE)
    make_face_tile(sys.argv[1], float(sys.argv[2]), written)
    _, wide, high = load_face_tile(written)
    print(f"Wrote {written}: {wide:.1f} by {high:.1f} inches of wood.")
