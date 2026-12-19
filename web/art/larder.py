"""Ingredients being added, each in its own way: poured, shaken, sliced, cracked or dropped in. 36 frames each.

blender -b -P larder.py -- OUT HDR SPOON [name ...]        (TEST=1 in the environment: four small, quick frames)

Names for each picture are in names-larder.json. Packets have a blank label: the page prints the ingredient's name on
it, so this also writes where the label's corners are in every picture (packet.json).
"""
import json
import math
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
import kit  # noqa: E402

out, hdr, _spoon, *wanted = sys.argv[sys.argv.index("--") + 1:]
TEST = bool(os.environ.get("TEST"))
TAU = math.tau
ease = kit.ease
IVORY, GOLD = (0.93, 0.88, 0.76), (0.90, 0.62, 0.22)


# --- stage and materials --------------------------------------------------------------------------

def stage(target, distance, elevation=32, azimuth=-14):
    quick = TEST and os.environ["TEST"] != "full"
    side = 256 if quick else kit.SIDE
    scene = kit.setup(side, side, 16 if quick else 64, hdr, look="AgX - Punchy")
    scene.cycles.film_transparent_glass = True
    kit.area_light((-0.34, -0.22, 0.36), 0.22, 3.4, (1, 0.96, 0.90), (0, 0, 0.04))
    kit.area_light((0.30, 0.28, 0.22), 0.14, 2.6, (1, 0.80, 0.56), (0, 0, 0.04))
    kit.area_light((-0.16, -0.55, 0.26), 0.30, 3.0, (1, 0.97, 0.93), (0, 0, 0.05))
    cam = kit.camera(85, 13)
    kit.aim(cam, target, distance, elevation, azimuth)
    return scene, cam


def shoot(scene, name, frame, after=None):
    kit.shoot(scene, out, name, lambda i: frame(i / kit.FPS), after, only=tuple(map(int, os.environ.get("AT", "0,10,18,35").split(","))) if TEST else None)


def rich(color, by=1.55):
    """Deeper, not darker. The camera's film look takes colour out of bright things, so put it in first."""
    top = max(color)
    return tuple(top * (c / top) ** by for c in color)


def food(name, light, dark, scale=0, bump=0.0, deep=1.55, **inputs):
    """Shade differs from piece to piece. Pale food gets a little light of its own, or its shadows go grey."""
    mat = kit.toned(name, rich(light, deep), rich(dark, deep), **inputs)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    if max(light) > 0.8:
        bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (*rich(light), 1), 0.13
    if bump:
        coord, noise, rough = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeBump")
        noise.inputs["Scale"].default_value, rough.inputs["Distance"].default_value = scale, bump
        links.new(coord.outputs["Object"], noise.inputs["Vector"])
        links.new(noise.outputs[0], rough.inputs["Height"])
        links.new(rough.outputs[0], bsdf.inputs["Normal"])
    return mat


def mottled(name, light, dark, scale=60, bump=0.0, detail=5, spread=(0.35, 0.65), **inputs):
    """Two shades mixed by noise, as in anything that grew or was baked."""
    light, dark = rich(light), rich(dark)
    mat = kit.material(name, light, **inputs)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord, noise, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeValToRGB")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = scale, detail
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = spread
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*light, 1), (*dark, 1)
    links.new(coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], nodes["Principled BSDF"].inputs["Base Color"])
    if bump:
        rough = nodes.new("ShaderNodeBump")
        rough.inputs["Distance"].default_value = bump
        links.new(noise.outputs[0], rough.inputs["Height"])
        links.new(rough.outputs[0], nodes["Principled BSDF"].inputs["Normal"])
    return mat


def grainy(name, light, dark, scale, bump):
    """What a jar or a bowl full of small things looks like from outside."""
    light, dark = rich(light), rich(dark)
    mat = kit.material(name, light, Roughness=0.55)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord, cells = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexVoronoi")
    cells.inputs["Scale"].default_value = scale
    mix, rough = nodes.new("ShaderNodeMix"), nodes.new("ShaderNodeBump")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*light, 1), (*dark, 1)
    rough.inputs["Distance"].default_value = -bump
    links.new(coord.outputs["Object"], cells.inputs["Vector"])
    links.new(cells.outputs["Distance"], mix.inputs[0])
    links.new(cells.outputs["Distance"], rough.inputs["Height"])
    links.new(mix.outputs[2], nodes["Principled BSDF"].inputs["Base Color"])
    links.new(rough.outputs[0], nodes["Principled BSDF"].inputs["Normal"])
    return mat


def glass(color=(1, 1, 1)):
    return kit.material("glass", color, Roughness=0.015, Transmission_Weight=1.0, IOR=1.42)


def steel(rough=0.27):
    return kit.material("steel", (0.94, 0.93, 0.91), Metallic=1.0, Roughness=rough, Emission_Color=(0.8, 0.82, 0.85, 1), Emission_Strength=0.07)


def fine_brass():
    return kit.brass(scale=170, depth=0.0005)


def walnut():
    mat = mottled("wood", (0.30, 0.13, 0.050), (0.14, 0.055, 0.020), scale=9, bump=0.0004, detail=9, Roughness=0.42, Coat_Weight=0.25)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    stretch = nodes.new("ShaderNodeMapping")
    stretch.inputs["Scale"].default_value = (1.2, 14, 14)
    noise = next(n for n in nodes if n.type == "TEX_NOISE")
    links.new(next(n for n in nodes if n.type == "TEX_COORD").outputs["Object"], stretch.inputs["Vector"])
    links.new(stretch.outputs[0], noise.inputs["Vector"])
    return mat


def liquid(name, color, gloss=0.08, clear=0.0):
    color = rich(color)
    mat = kit.material(name, color, Roughness=gloss, Subsurface_Weight=0.0 if clear else 0.4, Subsurface_Scale=0.003, Transmission_Weight=clear, IOR=1.34, Coat_Weight=0.4)
    if not clear and min(color) > 0.6:
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (1, 0.96, 0.90, 1), 0.10
    return mat


# --- shapes ---------------------------------------------------------------------------------------

def points(obj):
    co = np.empty(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def put(obj, co):
    obj.data.vertices.foreach_set("co", np.asarray(co, np.float32).ravel())
    obj.data.update()


def revolve(profile, sides=28):
    """(x, r) pairs spun around x, closed at both ends."""
    n = len(profile)
    a = np.arange(sides) / sides * TAU
    verts = np.array([(x, r * math.cos(b), r * math.sin(b)) for x, r in profile for b in a])
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(n - 1) for k in range(sides)]
    return verts, faces + [tuple(range(sides))[::-1], tuple((n - 1) * sides + k for k in range(sides))]


def slab(outline, thick, rounding=0.0018, rings=5):
    """An outline in x and z given thickness in y, with soft edges."""
    outline = np.asarray(outline, float)
    n = len(outline)
    tangent = np.roll(outline, -1, 0) - np.roll(outline, 1, 0)
    normal = np.stack([tangent[:, 1], -tangent[:, 0]], -1)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    if np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1]) < 0:
        normal = -normal
    layers = []
    for side in (-1, 1):
        for i in (range(rings) if side < 0 else reversed(range(rings))):
            a = math.pi / 2 * i / (rings - 1)
            layers.append((outline - normal * rounding * (1 - math.sin(a)), side * (thick / 2 - rounding + rounding * math.cos(a))))
    verts = np.concatenate([np.stack([p[:, 0], np.full(n, y), p[:, 1]], -1) for p, y in layers])
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(layers) - 1) for k in range(n)]
    return verts, faces + [tuple(range(n))[::-1], tuple((len(layers) - 1) * n + k for k in range(n))]


def rounded_rect(w, h, r, n=7):
    pts = []
    for cx, cz, a0 in ((w - r, h - r, 0), (-w + r, h - r, 1), (-w + r, -h + r, 2), (w - r, -h + r, 3)):
        pts += [(cx + r * math.cos((a0 + k / n) * math.pi / 2), cz + r * math.sin((a0 + k / n) * math.pi / 2)) for k in range(n + 1)]
    return pts


def tube(path, radius, mat, sides=14):
    """A round bar along a path. The radius may change along it."""
    path = np.asarray(path, float)
    radius = np.broadcast_to(radius, len(path))
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1)[:, None]
    side = np.cross(along, (0.02, 1, 0.03))
    side /= np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(along, side)
    a = np.arange(sides) / sides * TAU
    verts = (path[:, None] + radius[:, None, None] * (np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * up[:, None])).reshape(-1, 3)
    n = len(path)
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(n - 1) for k in range(sides)]
    return kit.mesh_object("tube", verts, faces + [tuple(range(sides))[::-1], tuple((n - 1) * sides + k for k in range(sides))], mat)


def copies(template, n, rng, jitter=0.12):
    """Many slightly different ones of the same shape, for kit.Pieces."""
    verts, faces = template
    return verts[None] * rng.uniform(1 - jitter, 1 + jitter, (n, 1, 3)), faces


def tint(obj, tones, n=1, rng=None, vary=0.0):
    """Shade by point instead of by piece: bone and meat, stripes, crust."""
    value = np.tile(tones, n)
    if vary:
        value = value + np.repeat(rng.normal(0, vary, n), len(tones))
    tone = obj.data.attributes.get("tone") or obj.data.attributes.new("tone", "FLOAT", "POINT")
    tone.data.foreach_set("value", np.clip(value, 0, 1).astype(np.float32))


# --- vessels. Each one's origin is the lip it pours from, so it can simply be turned around it -------

class Vessel:
    """`radius` is its widest, `height` its full height. `holds` is what can be seen inside, if anything."""

    def __init__(self, obj, lip, height, radius, inside=None, holds=None, full=0.8):
        self.object, self.lip, self.height, self.radius, self.full = obj, lip, height, radius, full
        self.shift = Vector((-lip, 0, -height))
        put(obj, points(obj) + np.array(self.shift))
        self.fill = None
        if inside:
            body = [(r - 0.0005, z) for r, z in inside]
            self.fill = kit.lathe([(0.0001, body[0][1])] + body + [(0.0001, body[-1][1])], holds, 64)
            self.rest = points(self.fill) + np.array(self.shift)
            self.axis = [np.array(self.shift) + (0, 0, inside[0][1] + 0.006), np.array(self.shift) + (0, 0, height * 0.66)]

    def add(self, obj):
        put(obj, points(obj) + np.array(self.shift))
        obj.parent = self.object

    def place(self, lip, angle, left=1.0):
        self.object.matrix_world = Matrix.Translation(lip) @ Matrix.Rotation(angle, 4, "Y")
        if self.fill:
            turn = np.array(Matrix.Rotation(angle, 3, "Y"))
            co = self.rest @ turn.T + np.array(lip)
            low, high = co[:, 2].min(), co[:, 2].max()
            level = low + (high - low) * self.full * left
            center = min((turn @ a + np.array(lip) for a in self.axis), key=lambda c: c[2])
            over = co[:, 2] > level
            if level > center[2] + 0.001:  # whatever is above the level slides down to it
                co[over] = center + (co[over] - center) * ((level - center[2]) / (co[over, 2] - center[2]))[:, None]
            put(self.fill, co)


def smooth_profile(keys, n=60):
    """A soft curve through (r, z) points."""
    keys = np.asarray(keys, float)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(keys, axis=0).T))])
    t = np.linspace(0, s[-1], n)
    curve = np.stack([np.interp(t, s, keys[:, 0]), np.interp(t, s, keys[:, 1])], -1)
    for _ in range(5):
        curve[1:-1] = (curve[:-2] + 2 * curve[1:-1] + curve[2:]) / 4
    return [tuple(p) for p in curve]


def shell(outside, wall, mat):
    """A hollow lathe shape from its outside."""
    inside = [(max(r - wall, 0.0002), max(z, wall)) for r, z in reversed(outside)]
    r, z = outside[-1]
    rim = [(r - wall / 2 + wall / 2 * math.cos(a), z + wall / 2 * math.sin(a)) for a in np.linspace(0.3, math.pi - 0.3, 6)]
    return kit.lathe([(0.0001, 0)] + outside + rim + inside + [(0.0001, wall)], mat, 128)


def bottle(holds, kind="milk"):
    """Milk bottle, slim oil bottle or square-shouldered sauce bottle."""
    keys = {"milk": [(0.0225, 0.0015), (0.0245, 0.005), (0.0245, 0.055), (0.0225, 0.068), (0.0135, 0.084), (0.0128, 0.097), (0.0150, 0.100), (0.0150, 0.105)],
            "oil": [(0.0200, 0.0015), (0.0220, 0.005), (0.0220, 0.058), (0.0190, 0.070), (0.0090, 0.086), (0.0080, 0.108), (0.0100, 0.110), (0.0100, 0.115)],
            "sauce": [(0.0190, 0.0015), (0.0210, 0.005), (0.0195, 0.036), (0.0215, 0.056), (0.0120, 0.074), (0.0085, 0.092), (0.0085, 0.098), (0.0100, 0.099), (0.0100, 0.104)]}[kind]
    outline = smooth_profile(keys)
    obj = shell(outline, 0.0016, glass((0.55, 0.30, 0.10) if kind == "sauce" else (1, 1, 1)))
    vessel = Vessel(obj, outline[-1][0], keys[-1][1], 0.0245, [(r - 0.0019, max(z, 0.0035)) for r, z in outline], holds, 0.86)
    band = {"milk": ((0.0128, 0.089), 0.0075), "oil": ((0.0082, 0.093), 0.010), "sauce": ((0.0088, 0.0885), 0.007)}[kind]
    (r, z), h = band
    vessel.add(kit.lathe([(r + 0.0004, z), (r + 0.0014, z + 0.0005), (r + 0.0014, z + h - 0.0005), (r + 0.0004, z + h)], fine_brass(), 96))
    if kind != "milk":  # a paper label on its belly
        label = kit.material("label", (0.025, 0.11, 0.06) if kind == "oil" else (0.30, 0.015, 0.010), Roughness=0.5)
        r = 0.0222 if kind == "oil" else 0.0214
        vessel.add(kit.lathe([(r, 0.017), (r + 0.0003, 0.0172), (r + 0.0003, 0.0478), (r, 0.048)], label, 96))
        for z in (0.0195, 0.0445):
            vessel.add(kit.lathe([(r + 0.0003, z), (r + 0.0006, z + 0.0002), (r + 0.0006, z + 0.0010), (r + 0.0003, z + 0.0012)], kit.material("gold", GOLD, Metallic=1.0, Roughness=0.25), 96))
    return vessel


def jug(metal, height=0.080, radius=0.030):
    """Round belly, pinched lip and a handle. Opaque, so nothing inside is drawn."""
    s, k = height / 0.080, radius / 0.030
    outline = smooth_profile([(r * k, z * s) for r, z in ((0.018, 0.001), (0.020, 0.004), (0.029, 0.018), (0.030, 0.032), (0.024, 0.052), (0.0195, 0.064), (0.0225, 0.080))])
    obj = shell(outline, 0.0014, metal)
    co = points(obj)
    a, r = np.arctan2(co[:, 1], co[:, 0]), np.hypot(co[:, 0], co[:, 1])
    near = np.exp(-(a / 0.42) ** 2) * np.clip((co[:, 2] / height - 0.72) / 0.28, 0, 1) ** 1.6 * (r > 0.008)
    r2 = r + 0.0105 * near
    co[:, 0], co[:, 1] = r2 * np.cos(a * (1 - 0.35 * near)), r2 * np.sin(a * (1 - 0.35 * near))
    put(obj, co)
    vessel = Vessel(obj, outline[-1][0] + 0.0105, height, radius)
    b = np.linspace(0, 1, 30)
    path = np.stack([-outline[-1][0] * 0.95 - 0.021 * np.sin(math.pi * b) ** 0.75 - 0.006 * b, 0 * b, height * (0.95 - 0.62 * b) + 0.006 * np.sin(math.pi * b)], -1)
    vessel.add(tube(path, 0.0027 - 0.0007 * np.sin(math.pi * b), metal))
    return vessel


def lota():
    """The brass water pot, with its wide shoulder and flared neck."""
    outline = smooth_profile([(0.013, 0.001), (0.015, 0.004), (0.028, 0.014), (0.034, 0.029), (0.030, 0.045), (0.0185, 0.055), (0.0175, 0.060), (0.0250, 0.068)])
    vessel = Vessel(shell(outline, 0.0014, kit.brass(scale=120, depth=0.0007)), 0.0250, 0.068, 0.034)
    for z, r in ((0.0545, 0.0190), (0.0200, 0.0318)):
        vessel.add(kit.lathe([(r + 0.0012 * math.cos(b), z + 0.0012 * math.sin(b)) for b in np.linspace(0, TAU, 12)], fine_brass(), 96))
    return vessel


def jar(holds, height=0.074, radius=0.027):
    outline = smooth_profile([(radius * 0.93, 0.0015), (radius, 0.005), (radius, height * 0.74), (radius * 0.84, height * 0.86), (radius * 0.82, height * 0.95), (radius * 0.88, height)])
    vessel = Vessel(shell(outline, 0.0017, glass()), outline[-1][0], height, radius, [(r - 0.0020, max(z, 0.0035)) for r, z in outline[:-8]], holds, 0.82)
    r = radius * 0.84
    vessel.add(kit.lathe([(r, height * 0.87), (r + 0.0016, height * 0.875), (r + 0.0016, height * 0.915), (r, height * 0.92)], fine_brass(), 96))
    return vessel


def cup(metal, height=0.042, radius=0.026):
    """A measuring cup with a long flat handle."""
    outline = smooth_profile([(radius * 0.80, 0.001), (radius * 0.84, 0.003), (radius * 0.97, height * 0.8), (radius * 1.03, height)])
    vessel = Vessel(shell(outline, 0.0013, metal), radius * 1.03, height, radius)
    b = np.linspace(0, 1, 24)
    away = -radius - 0.034 * b
    vessel.add(tube(np.stack([away * 0.50, -away * 0.866, height - 0.004 + 0.004 * np.sin(b * 2.6)], -1), 0.0024 + 0.0018 * b ** 2, metal))
    return vessel


def shaker():
    outline = smooth_profile([(0.0205, 0.001), (0.0215, 0.004), (0.0170, 0.030), (0.0175, 0.048), (0.0185, 0.050)])
    obj = shell(outline, 0.0016, glass())
    vessel = Vessel(obj, 0.010, 0.066, 0.0215, [(r - 0.0020, max(z, 0.0035)) for r, z in outline[:-3]], grainy("salt", (0.95, 0.95, 0.95), (0.86, 0.87, 0.89), 900, 0.0003), 0.85)
    vessel.add(kit.lathe(smooth_profile([(0.0192, 0.0485), (0.0196, 0.052), (0.0180, 0.060), (0.0110, 0.0655), (0.0001, 0.0668)], 40), fine_brass(), 96))
    for k in range(7):
        a = TAU * k / 6
        r = 0.0 if k == 6 else 0.0065
        hole = kit.lathe([(0.0001, 0.0), (0.0011, 0.0001), (0.0001, 0.0002)], kit.material("hole", (0.02, 0.015, 0.01), Roughness=0.9), 16)
        put(hole, points(hole) + (r * math.cos(a), r * math.sin(a), 0.0669 - (0.0 if k == 6 else 0.0006)))
        vessel.add(hole)
    return vessel


POUCH = (0.0355, 0.0150, 0.094)  # half width, half depth, height


def pouch(body, label=None, band=True):
    """A matt paper pouch: soft full belly, pressed corners, a crisp folded top with a gold band."""
    w, d, h = POUCH
    n, m = 72, 90
    v = np.linspace(0, 1, m + 1)[:, None]
    a = (np.arange(n) / n * TAU)[None]
    c, s = np.cos(a), np.sin(a)
    fat = 0.16 + 0.84 * np.clip(np.sin(np.pi * np.clip(v * 0.98 + 0.10, 0, 1)), 0, 1) ** 0.55
    fat = np.where(v > 0.80, fat * (1 - 0.72 * np.clip((v - 0.80) / 0.10, 0, 1)), fat)
    x = np.sign(c) * np.abs(c) ** 0.42 * w * (1 - 0.035 * fat)
    y = np.sign(s) * np.abs(s) ** 0.75 * d * fat
    y = y * (1 + 0.05 * np.sin(x * 190 + v * 9) * (v > 0.1)) + 0.0007 * np.sin(x * 120 + 1.2) * np.clip((v - 0.8) / 0.2, 0, 1)
    z = -h + v * h + 0.0014 * np.cos(x / w * 1.5) * (v < 0.05)
    verts = np.stack([x, y, np.broadcast_to(z, x.shape)], -1).reshape(-1, 3)
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m) for i in range(n)] + [tuple(range(n))[::-1]]
    bag = kit.mesh_object("bag", verts - (w, 0, 0), faces, body)
    inner = np.stack([x * 0.97, y * 0.82, np.broadcast_to(z, x.shape)], -1).reshape(-1, 3)
    kit.mesh_object("dark", inner - (w, 0, 0), faces, kit.material("dark", (0.10, 0.07, 0.05), Roughness=0.9)).parent = bag

    def wrap(x0, x1, z0, z1, lift, mat, across=40, up=24):
        """A sheet that lies on the front of the pouch."""
        xs, zs = np.meshgrid(np.linspace(x0, x1, across + 1), np.linspace(z0, z1, up + 1))
        vv = (zs + h) / h
        f = 0.16 + 0.84 * np.clip(np.sin(np.pi * np.clip(vv * 0.98 + 0.10, 0, 1)), 0, 1) ** 0.55
        f = np.where(vv > 0.80, f * (1 - 0.72 * np.clip((vv - 0.80) / 0.10, 0, 1)), f)
        cosine = np.clip(np.abs(xs) / (w * (1 - 0.035 * f)), 0, 0.9999) ** (1 / 0.42)
        ys = -d * f * np.sqrt(1 - cosine ** 2) ** 0.75
        ys = ys * (1 + 0.05 * np.sin(xs * 190 + vv * 9)) + 0.0007 * np.sin(xs * 120 + 1.2) * np.clip((vv - 0.8) / 0.2, 0, 1) - lift
        faces = [(j * (across + 1) + i, j * (across + 1) + i + 1, (j + 1) * (across + 1) + i + 1, (j + 1) * (across + 1) + i) for j in range(up) for i in range(across)]
        sheet = kit.mesh_object("sheet", np.stack([xs - w, ys, zs], -1).reshape(-1, 3), faces, mat)
        sheet.parent = bag
        return ys

    gold = kit.material("gold", GOLD, Metallic=1.0, Roughness=0.22)
    if band:
        wrap(-w * 0.985, w * 0.985, -h * 0.155, -h * 0.095, 0.0006, gold)
        wrap(-w * 0.985, w * 0.985, -h * 0.080, -h * 0.068, 0.0006, gold)
    corners = []
    if label:
        x1, z0, z1 = 0.0300, -0.0815, -0.0235
        wrap(-x1 - 0.0012, x1 + 0.0012, z0 - 0.0012, z1 + 0.0012, 0.0005, gold)
        ys = wrap(-x1, x1, z0, z1, 0.0010, label)
        corners = [Vector((cx - w, float(ys[j][i]), cz)) for cx, cz, j, i in ((-x1, z0, 0, 0), (x1, z0, 0, -1), (x1, z1, -1, -1), (-x1, z1, -1, 0))]
    vessel = Vessel.__new__(Vessel)
    vessel.object, vessel.lip, vessel.height, vessel.radius, vessel.fill = bag, w, h, w, None
    return vessel, corners


def ladle(metal, size=1.0, length=0.086):
    """An ornate spoon: pointed oval bowl, beaded neck, twisted stem and a finial. Its origin is the middle of its bowl."""
    n, m = 64, 18
    verts = []
    for side, thin in ((1.0, 0.0), (0.94, 0.0011)):
        for j in range(m + 1):
            b = math.pi / 2 * j / m
            for k in range(n):
                a = TAU * k / n
                r = math.sin(b) * side
                tip = 1 + 0.10 * max(math.cos(a), 0) ** 3
                verts.append((0.0230 * r * math.cos(a) * tip, 0.0165 * r * math.sin(a), -0.0085 * math.cos(b) + thin + 0.0012 * abs(math.cos(a)) * math.sin(b) ** 6))
    faces = []
    for layer in range(2):
        o = layer * (m + 1) * n
        for j in range(m):
            for k in range(n):
                f = (o + j * n + k, o + j * n + (k + 1) % n, o + (j + 1) * n + (k + 1) % n, o + (j + 1) * n + k)
                faces.append(f if layer == 0 else f[::-1])
    o = (m + 1) * n
    faces += [(m * n + k, m * n + (k + 1) % n, o + m * n + (k + 1) % n, o + m * n + k) for k in range(n)]
    spoon = kit.mesh_object("ladle", np.array(verts) * size, faces, metal)
    s = np.linspace(0, 1, 120)
    path = np.stack([-0.0215 - length * s, 0 * s, 0.0012 + 0.010 * np.sin(s * 2.4) * s], -1)
    r = 0.0021 + 0.0005 * np.sin(s * 95) * (s > 0.16) * (s < 0.80)
    for at, big, wide in ((0.06, 0.0019, 0.016), (0.11, 0.0011, 0.012), (0.83, 0.0014, 0.012), (0.90, 0.0034, 0.040), (0.985, 0.0016, 0.012)):
        r = r + big * np.exp(-((s - at) / wide) ** 2)
    r[-1] = 0.0003
    tube(path * size, r * size, metal, 20).parent = spoon
    return spoon


# --- movements --------------------------------------------------------------------------------------

SHAKES = (0.50, 0.78, 1.06)


def carried(vessel, over=(-0.012, 0.0, 0.084), turn=112, shakes=False):
    """Standing beside the bowl, over it, and back."""
    home = Vector((-0.054 - vessel.radius + vessel.lip, 0, vessel.height))
    over = Vector(over)

    def at(t):
        tip = ease(t, 0.02, 0.42) * (1 - ease(t, 1.28, 1.78))
        lip = home.lerp(over, ease(tip, 0, 0.75))
        lip.z += 0.022 * math.sin(math.pi * tip)
        angle = math.radians(turn) * ease(tip, 0.12, 1)
        if shakes:
            jerk = sum(math.exp(-((t - s) / 0.055) ** 2) - 0.8 * math.exp(-((t - s + 0.11) / 0.05) ** 2) for s in SHAKES)
            lip += Vector((0.0035, 0, -0.0075)) * jerk
            angle += 0.10 * jerk
        return lip, angle

    return at


def mound(name, count, shape, light, dark, size, bowl, rng, level=0.027, dome=0.0125, **look):
    """Pieces at rest in the bowl, with something solid under them."""
    fine = size < 0.003
    mat = food(name, light, dark, Roughness=look.get("gloss", 0.5), Subsurface_Weight=0.15, Subsurface_Scale=0.0015, Transmission_Weight=look.get("clear", 0.0))
    rest = kit.heap(count, bowl, level, dome, rng, rough=0.0004 if fine else 0.0015, floor=0.003, margin=min(size * 0.42, 0.006) + 0.0006)
    if fine:
        r = np.hypot(rest[:, 0], rest[:, 1])
        rest[:, 2] = np.maximum(level + dome * (1 - (r / bowl.radius) ** 2) - rng.random(count) ** 2 * 0.004, 0.004)
        rest[:, :2] *= np.minimum(1, (bowl.inner(rest[:, 2]) - 0.0012) / np.maximum(r, 1e-6))[:, None]
    pieces = kit.Pieces(shape, mat, rng, rest, flat=0.3)
    core = kit.Surface(bowl, kit.material("core", rich(kit.blend(light, dark, 0.35 if fine else 0.6)), Roughness=0.85), 60, 96)

    def filled(full):
        low = 0.0015 if fine else 0.006
        core.place(0.003 + (level - 0.003 - low) * full if full > 0.03 else -5, swell=dome * 0.9 * full, width=0.032)

    return pieces, filled


def poured_grain(name, vessel, count, shape, light, dark, size, shakes=False, dust=0, corners=None, look=None, **move):
    """Grains leave the lip one by one and land where they will stay."""
    rng = np.random.default_rng(sum(map(ord, name)))
    scene, cam = stage((-0.0285, 0, 0.062), 0.505)
    vessel, corners = vessel()
    if dust or corners:  # a pouch is tall once it is tipped
        kit.aim(cam, (-0.0285, 0, 0.083), 0.515, 32, -14)
    bowl = kit.Bowl(0.046, 0.033, 0.0016, fine_brass(), belly=0.86)
    pieces, filled = mound(name, count, shape(rng), light, dark, size, bowl, rng, 0.0255, 0.012, **(look or {}))
    at = carried(vessel, shakes=shakes, **move)
    rest = pieces.rest
    order = np.argsort(np.argsort(rest[:, 2] + rng.normal(0, 0.003, count))) / count
    if shakes:
        which = np.minimum((order * 3).astype(int), 2)
        leave = np.array(SHAKES)[which] - 0.02 + np.abs(rng.normal(0, 0.065, count))
    else:
        leave = 0.42 + 0.78 * order + rng.normal(0, 0.015, count)
    flight = 0.23 + rng.uniform(-0.02, 0.02, count)
    lips = np.array([at(x)[0] for x in leave])
    start = lips + rng.normal(0, 1, (count, 3)) * ((0.0035, 0.0075, 0.0015) if corners else (0.0022, 0.0040, 0.0015))
    cloud = None
    if dust:
        shape_, _ = kit.blobs(dust, rng, (0.0010,) * 3, u=6, v=4), 0
        far = np.stack([rng.normal(0, 0.030, dust), rng.normal(0, 0.030, dust), rng.uniform(0.02, 0.085, dust)], -1)
        cloud = kit.Pieces(shape_, kit.material("dust", light, Roughness=0.9), rng, far, flat=0.3)
        born, fade = rng.uniform(0.55, 1.2, dust), rng.uniform(0.25, 0.6, dust)

    def frame(t):
        lip, angle = at(t)
        vessel.place(lip, angle, 1 - 0.55 * ease(t, 0.42, 1.3))
        u = np.clip((t - leave) / flight, 0, 1)[:, None]
        position = start + (rest - start) * np.concatenate([u, u, u ** 2], 1)
        pieces.place(position, np.maximum(leave + flight - t, 0), np.where(t < leave, 0.0, 1.0), bowl if t > 1.5 else None)
        filled(ease(t, 0.60, 1.42))
        if cloud:
            age = np.clip((t - born) / fade, 0, 1)
            center = np.array((0.0, 0.0, 0.040))
            spread = center + (cloud.rest - center) * (0.25 + 0.9 * age[:, None]) + age[:, None] * (0, 0, 0.010)
            cloud.place(spread, None, np.where((age > 0) & (age < 1), np.sin(math.pi * age), 0.0))

    track = {}

    def label(index):
        track[index] = [[round(p.x, 4), round(1 - p.y, 4)] for p in (world_to_camera_view(scene, cam, vessel.object.matrix_world @ c) for c in corners)]

    if corners:
        vessel.object.rotation_mode = "XYZ"
    shoot(scene, name, frame, label if corners else None)
    if corners and len(track) == kit.FRAMES:
        (pathlib.Path(out) / "packet.json").write_text(json.dumps([track[i] for i in sorted(track)]))


def plain(make):
    return lambda: (make(), None)


def poured_liquid(name, vessel, color, gloss=0.08, clear=0.0, radius=0.0046, thick=0.0, over=(-0.012, 0.0, 0.084), turn=104):
    """A stream from the lip, ripples while it lands, and a bowl that fills."""
    mat_of = lambda: liquid(name, color, gloss, clear)  # noqa: E731
    scene, _ = stage((-0.0285, 0, 0.062), 0.505)
    mat = mat_of()
    holder = vessel(mat)
    bowl = kit.Bowl(0.046, 0.033, 0.0016, fine_brass(), belly=0.86)
    surface, stream = kit.Surface(bowl, mat, 110, 160), kit.Stream(mat, 100, 36)
    at = carried(holder, over, turn)
    begin, end = 0.40, 1.22

    def frame(t):
        lip, angle = at(t)
        holder.place(lip, angle, 1 - 0.50 * ease(t, begin, end))
        full = ease(t, begin + 0.10, end + 0.16)
        level = 0.004 + 0.0235 * full
        since, after = t - begin, t - end
        bottom = max(lip.z - 0.25 * since - 2.6 * since ** 2, level - 0.0008)
        top = lip.z if after < 0 else lip.z - 0.25 * after - 2.8 * after ** 2
        on = since > 0 and top > bottom + 0.002
        spot = (lip.x + 0.0012, lip.y)
        stream.hide(not on)
        if on:
            stream.place(spot, top, bottom, radius=radius, phase=t * (9 if thick else 18), round_top=after >= 0, round_bottom=bottom > level)
        busy = float(on and bottom <= level)
        calm = math.exp(-max(after - 0.1, 0) * 5) if after > 0 else busy
        surface.place(level if full > 0.01 else -5, ripple=(0.00012 if thick else 0.00042) * calm, phase=t * 27, at=spot, swell=(0.006 if thick else 0.0032) * busy + thick * full, width=0.011 if thick else 0.0048)

    shoot(scene, name, frame)


def dropped(name, makers, bowl_size=(0.050, 0.034), metal=None, distance=0.350, gravity=2.0, aside=None, target=(0, 0, 0.047), ceiling=0.062):
    """Pieces fall straight in. `makers` gives (count, shape, light, dark, size, look, tones) for each kind."""
    rng = np.random.default_rng(sum(map(ord, name)))
    scene, _ = stage(target, distance, 35)
    bowl = kit.Bowl(*bowl_size, 0.0017, (metal or fine_brass)(), belly=0.86)
    level, dome = bowl_size[1] * 0.78, bowl_size[1] * 0.40
    total = sum(m[0] for m in makers)
    margin = min(max(m[5].get("reach", m[4] * 0.40) for m in makers), bowl_size[0] * 0.36)
    rest_all = kit.heap(total, bowl, level, dome, rng, rough=0.0015, floor=0.004, margin=margin)
    if total < 130:  # few and large: spread them out, so that each can be seen
        for _ in range(90):
            gap = rest_all[:, None] - rest_all[None]
            far = np.linalg.norm(gap, axis=2) + np.eye(total)
            close = np.clip(np.mean([m[4] for m in makers]) * 0.72 - far, 0, None)
            rest_all += (gap / far[..., None] * close[..., None]).sum(1) * 0.22
            r = np.hypot(rest_all[:, 0], rest_all[:, 1])
            limit = bowl.inner(rest_all[:, 2]) - margin
            rest_all[:, :2] *= np.minimum(1, limit / np.maximum(r, 1e-6))[:, None]
            rest_all[:, 2] = np.clip(rest_all[:, 2], 0.006, level + dome * (1 - np.minimum(r / bowl.radius, 1) ** 2))
    rng.shuffle(rest_all)
    groups, used = [], 0
    for count, shape, light, dark, size, look, tones in makers:
        rest = rest_all[used:used + count]
        used += count
        mat = food(name, light, dark, deep=look.get("deep", 1.55), Roughness=look.get("gloss", 0.4), Subsurface_Weight=look.get("soft", 0.12), Subsurface_Scale=0.002, Transmission_Weight=look.get("clear", 0.0), Coat_Weight=look.get("wet", 0.0), Coat_Roughness=0.12)
        pieces = kit.Pieces(shape(rng), mat, rng, rest, flat=look.get("flat", 0.35))
        if look.get("flat", 1) < 0.2:
            pieces.angles[2] = rng.normal(0, look["flat"], count)
        if tones is not None:
            tint(pieces.object, tones, count, rng, 0.10)
        groups.append((pieces, np.argsort(np.argsort(rest[:, 2])) / count, rng.uniform(-0.04, 0.04, count)))
    light, dark = makers[0][2], makers[0][3]
    core = None if makers[0][5].get("clear") else kit.Surface(bowl, kit.material("core", kit.blend(rich(dark), (0.02, 0.01, 0.005), 0.35), Roughness=0.8), 60, 96)
    if aside:
        aside()

    def frame(t):
        for pieces, order, late in groups:
            land = 0.28 + 1.0 * order + late
            ahead = np.maximum(land - t, 0)
            drop = 0.18 * ahead + gravity * ahead ** 2 / 2
            size = np.clip((ceiling - drop) / 0.022, 0, 1)  # they grow in at the top, so none is cut off by the picture's edge
            pieces.fall(t, land, spread=0.55, gravity=gravity, ceiling=0.17, speed=0.18, inside=bowl, scale=size)
        full = ease(t, 0.30, 1.35)
        if core:
            core.place(0.003 + (level - 0.013) * full if full > 0.05 else -5, swell=dome * 0.7 * full, width=0.034)

    shoot(scene, name, frame)


def laid(name, objects, distance, target, setting=None, height=0.085):
    """A few large things that drop, bounce a little and settle. `objects`: (object, place, turn, when it lands)."""
    def frame(t):
        for obj, place, turn, land in objects:
            z = kit.bounce(t, land, height, 3.4, 0.30)
            ahead = max(land - t, 0)
            wobble = 0.10 * math.exp(-max(t - land, 0) * 9) * math.sin(max(t - land, 0) * 34)
            obj.location = Vector(place) + Vector((0, 0, z))
            obj.rotation_euler = (turn[0] + 2.2 * ahead + wobble, turn[1] + 1.6 * ahead, turn[2] + 1.2 * ahead)
            obj.scale = (max(1 - ease(z, height * 0.45, height * 0.80), 0.001),) * 3
            obj.hide_render = ahead > 0.42

    return frame


# --- one by one -------------------------------------------------------------------------------------

def packet(name):
    looks = {"white": ((0.96, 0.95, 0.92), (0.88, 0.87, 0.85), (0.045, 0.12, 0.24)), "yellow": ((0.97, 0.72, 0.012), (0.88, 0.58, 0.008), (0.74, 0.48, 0.015)),
             "red": ((0.68, 0.055, 0.010), (0.48, 0.025, 0.005), (0.34, 0.022, 0.015)), "brown": ((0.42, 0.22, 0.09), (0.26, 0.13, 0.05), (0.24, 0.11, 0.05)),
             "any": ((0.80, 0.62, 0.36), (0.60, 0.42, 0.22), (0.030, 0.13, 0.08))}
    light, dark, paper = looks[name.split("-")[1]]
    coarse = name.endswith("any")
    poured_grain(name, lambda: pouch(mottled("paper", paper, kit.blend(paper, (0, 0, 0), 0.22), scale=260, bump=0.00010, Roughness=0.62), kit.material("ivory", (0.97, 0.92, 0.80), Roughness=0.6, Emission_Color=(1, 0.93, 0.80, 1), Emission_Strength=0.16)),
                 560 if coarse else 15000, (lambda rng: kit.blobs(560, rng, (0.0088, 0.0078, 0.0070), power=0.7, jitter=0.35, dent=0.08, u=12, v=8)) if coarse
                 else lambda rng: kit.blobs(15000, rng, (0.00100,) * 3, jitter=0.35, u=6, v=4), light, dark, 0.0088 if coarse else 0.0010, shakes=True, turn=118)


def flour(name):
    poured_grain(name, lambda: (pouch(mottled("cloth", (0.86, 0.78, 0.63), (0.74, 0.64, 0.48), scale=420, bump=0.0002, Roughness=0.85), band=True)[0], None),
                 15000, lambda rng: kit.blobs(15000, rng, (0.0010,) * 3, jitter=0.3, u=6, v=4), (0.96, 0.93, 0.86), (0.90, 0.86, 0.78), 0.0010, shakes=True, dust=1500, turn=118)


GRAINS = {  # count, size, light, dark, shape, how coarse the jar looks, vessel
    "sugar": (9000, (0.0017,) * 3, (0.97, 0.96, 0.94), (0.88, 0.88, 0.87), dict(power=0.3, u=8, v=5), dict(gloss=0.15, clear=0.3), 700, "steel"),
    "rice": (3000, (0.0078, 0.0021, 0.0019), (0.96, 0.94, 0.88), (0.88, 0.85, 0.76), {}, dict(gloss=0.3), 330, "jar"),
    "dal": (2200, (0.0052, 0.0050, 0.0026), (0.84, 0.50, 0.035), (0.68, 0.34, 0.015), dict(jitter=0.12), dict(gloss=0.4), 260, "jar"),
    "besan": (14000, (0.0010,) * 3, (0.93, 0.72, 0.30), (0.84, 0.58, 0.19), dict(u=6, v=4), dict(gloss=0.7), 800, "brass"),
    "tea": (3200, (0.0040, 0.0017, 0.0016), (0.15, 0.065, 0.028), (0.050, 0.022, 0.012), dict(jitter=0.45, dent=0.1), dict(gloss=0.45), 360, "steel"),
    "coffee": (420, (0.0105, 0.0078, 0.0056), (0.24, 0.095, 0.035), (0.095, 0.034, 0.014), dict(dent=0.05, u=16, v=12), dict(gloss=0.22), 120, "jar"),
}


def grain(name):
    count, size, light, dark, shape, look, scale, kind = GRAINS[name]
    vessel = {"steel": lambda: cup(steel(), 0.044, 0.030), "brass": lambda: cup(fine_brass(), 0.044, 0.030), "jar": lambda: jar(grainy("inside", light, dark, scale, 0.0006))}[kind]
    poured_grain(name, plain(vessel), count, lambda rng: kit.blobs(count, rng, size, **shape), light, dark, max(size), look=look, over=(-0.014, 0, 0.080), turn=116)


def salt(name):
    poured_grain(name, plain(shaker), 7000, lambda rng: kit.blobs(7000, rng, (0.0012,) * 3, power=0.3, u=6, v=4), (0.96, 0.96, 0.96), (0.89, 0.90, 0.91), 0.0012, shakes=True, turn=140, over=(-0.004, 0, 0.074))


LIQUIDS = {
    "milk": (lambda m: bottle(m, "milk"), (0.97, 0.94, 0.88), dict(gloss=0.12)),
    "water": (lambda m: lota(), (0.70, 0.90, 1.0), dict(gloss=0.02, clear=0.95, radius=0.0052, turn=96)),
    "oil": (lambda m: bottle(m, "oil"), (1.0, 0.76, 0.10), dict(gloss=0.03, clear=0.72, radius=0.0036)),
    "cream": (lambda m: jug(steel(0.24), 0.070, 0.027), (0.98, 0.94, 0.85), dict(gloss=0.18, radius=0.0062, thick=0.0012, turn=98)),
    "sauce": (lambda m: bottle(m, "sauce"), (0.055, 0.018, 0.008), dict(gloss=0.04, radius=0.0034)),
    "puree": (lambda m: jug(fine_brass(), 0.074, 0.029), (0.72, 0.075, 0.012), dict(gloss=0.16, radius=0.0070, thick=0.0016, turn=98)),
    "stock": (lambda m: jug(steel(0.24), 0.080, 0.030), (0.86, 0.46, 0.08), dict(gloss=0.03, clear=0.65, radius=0.0052, turn=98)),
}


def pour(name):
    vessel, color, look = LIQUIDS[name]
    poured_liquid(name, vessel, color, **look)


def spoon_at(t, tip_at=0.46, done=1.18, roll=118):
    """In from above, rolled over to let go, then left leaning in the bowl."""
    inn, over, down = ease(t, 0.0, 0.34), ease(t, tip_at - 0.08, tip_at + 0.34), ease(t, done, 1.80)
    place = Vector((0.014, -0.004, 0.106)).lerp(Vector((-0.004, 0.004, 0.077)), inn).lerp(Vector((0.010, 0.002, 0.041)), down)
    back = over * (1 - ease(t, done, done + 0.40))
    place.z += 0.012 * math.sin(math.pi * down)
    return Matrix.Translation(place) @ Matrix.Rotation(math.radians(-24), 4, "Z") @ Matrix.Rotation(math.radians(20 + 16 * down), 4, "Y") @ Matrix.Rotation(math.radians(roll) * back, 4, "X")


def spooned(name):
    """A heaped spoon of something powdery."""
    light, dark = {"white": ((0.96, 0.95, 0.92), (0.88, 0.87, 0.85)), "yellow": ((0.97, 0.72, 0.012), (0.88, 0.58, 0.008)),
                   "red": ((0.70, 0.050, 0.008), (0.48, 0.022, 0.004)), "brown": ((0.40, 0.20, 0.080), (0.24, 0.115, 0.045))}[name.split("-")[1]]
    rng = np.random.default_rng(len(name))
    scene, _ = stage((-0.016, 0, 0.062), 0.440, 34)
    count = 13000
    bowl = kit.Bowl(0.047, 0.033, 0.0016, fine_brass(), belly=0.86)
    pieces, filled = mound(name, count, kit.blobs(count, rng, (0.0010,) * 3, jitter=0.35, u=6, v=4), light, dark, 0.0010, bowl, rng, 0.019, 0.013)
    spoon = ladle(kit.material("royal", (0.88, 0.60, 0.24), Metallic=1.0, Roughness=0.2))
    heap = kit.Surface(type("S", (), {"inner": staticmethod(lambda z: 0.016)})(), kit.material("heap", rich(kit.blend(light, dark, 0.5)), Roughness=0.9), 24, 48)
    a, r = rng.uniform(0, TAU, count), np.sqrt(rng.random(count))
    held = np.stack([0.0205 * r * np.cos(a), 0.0148 * r * np.sin(a), 0.0005 + 0.0105 * (1 - r ** 2) ** 0.8 - 0.0012 * rng.random(count)], -1)
    side = held[:, 1]  # it is rolled to one side, so that side goes first
    leave = 0.52 + 0.26 * (1 - (side - side.min()) / np.ptp(side)) + np.abs(rng.normal(0, 0.05, count))
    flight = 0.21
    inside = np.concatenate([held, np.ones((count, 1))], 1)
    start = np.array([(np.array(spoon_at(x)) @ p)[:3] for x, p in zip(leave, inside)])

    def frame(t):
        m = spoon_at(t)
        spoon.matrix_world = m
        u = np.clip((t - leave) / flight, 0, 1)[:, None]
        falling = start + (pieces.rest - start) * np.concatenate([u, u, u ** 2], 1)
        position = np.where((t < leave)[:, None], (inside @ np.array(m).T)[:, :3], falling)
        pieces.place(position, np.maximum(leave + flight - t, 0) * (t >= leave), 1.0, None)
        left = 1 - ease(t, 0.50, 0.80)
        heap.place(0.0, radius=0.0001 + 0.0185 * left, swell=0.0085 * left, width=0.013)
        co = points(heap.object)
        put(heap.object, co * (1.04, 0.78, 1))
        heap.object.matrix_world = m
        heap.object.hide_render = left < 0.05
        filled(ease(t, 0.62, 1.05))

    shoot(scene, name, frame)


def thread(name):
    """Ghee off a spoon, honey off a dipper: a slow thread beside the open jar."""
    honey = name == "honey"
    color, clear = ((0.90, 0.40, 0.020), 0.55) if honey else ((0.97, 0.60, 0.055), 0.25)
    scene, _ = stage((-0.0285, 0, 0.054), 0.475)
    mat = liquid(name, color, 0.05, clear)
    bowl = kit.Bowl(0.046, 0.033, 0.0016, fine_brass(), belly=0.86)
    pot = jar(liquid("full", color, 0.05), 0.066, 0.029)
    pot.place(Vector((-0.085 + pot.lip, 0.004, pot.height)), 0)
    surface, stream = kit.Surface(bowl, mat, 110, 160), kit.Stream(mat, 100, 32)
    if honey:
        wood = walnut()
        s = np.linspace(0, 1, 160)
        ridge = 0.0086 * np.sin(math.pi * np.clip(s / 0.30, 0, 1)) ** 0.6 * (0.80 + 0.20 * np.sign(np.sin(s * 125))) * (s < 0.30)
        holder = tube(np.stack([-0.084 * s, 0 * s, 0 * s], -1), np.maximum(ridge, 0.0021 + 0.0010 * (s > 0.95)), wood, 28)
        coat = tube(np.stack([-0.084 * s[:50], 0 * s[:50], 0 * s[:50]], -1), 0.0070 * np.sin(math.pi * np.clip(s[:50] / 0.31, 0.02, 0.98)) ** 0.6, mat, 28)
        coat.parent = holder
    else:
        holder = ladle(kit.material("royal", (0.88, 0.60, 0.24), Metallic=1.0, Roughness=0.2), 0.95)
        coat = kit.Surface(type("S", (), {"inner": staticmethod(lambda z: 0.016)})(), mat, 24, 48)
        coat.place(0.0, radius=0.016, swell=0.0015, width=0.014)
        coat = coat.object
        put(coat, points(coat) * (1.25, 0.86, 1))
        coat.parent = holder

    def frame(t):
        # up out of the jar, over to the bowl, then resting in the bowl
        rise, across, down = ease(t, 0.0, 0.26), ease(t, 0.12, 0.46), ease(t, 1.36, 1.84)
        place = Vector((-0.080, 0.004, 0.050)).lerp(Vector((-0.080, 0.004, 0.112)), rise).lerp(Vector((0.000, 0.0, 0.086)), across).lerp(Vector((0.014, 0.0, 0.040)), down)
        roll = ease(t, 0.40, 0.66) * (1 - ease(t, 1.30, 1.60))
        steep = 62 - 40 * across + 16 * down
        if honey:
            steep = 74 - 26 * across - 8 * down
        holder.matrix_world = Matrix.Translation(place) @ Matrix.Rotation(math.radians(-16), 4, "Z") @ Matrix.Rotation(math.radians(steep), 4, "Y") @ Matrix.Rotation(math.radians(0 if honey else 62 * roll), 4, "X")
        if not honey:
            coat.scale = (1 - 0.5 * ease(t, 0.6, 1.3),) * 3
        begin, end = 0.48, 1.22
        full = ease(t, begin + 0.12, end + 0.25)
        level = 0.004 + 0.0205 * full
        source = Vector((place.x, place.y - (0 if honey else 0.013), place.z - (-0.003 if honey else 0.006)))
        since, after = t - begin, t - end
        bottom = max(source.z - 0.12 * since - 1.5 * since ** 2, level - 0.0008)
        top = source.z if after < 0 else source.z - 0.15 * after - 2.2 * after ** 2
        on = since > 0 and top > bottom + 0.002
        stream.hide(not on)
        spot = (source.x, source.y)
        if on:
            stream.place(spot, top, bottom, radius=0.0038 if honey else 0.0044, phase=t * 5, round_top=after >= 0, round_bottom=bottom > level)
        busy = float(on and bottom <= level)
        surface.place(level if full > 0.01 else -5, ripple=0.0001 * busy, phase=t * 12, at=spot, swell=0.0075 * busy, width=0.0085)

    shoot(scene, name, frame)


def curd(name):
    """A thick spoonful slides off and sits where it lands."""
    scene, _ = stage((-0.016, 0, 0.062), 0.440, 34)
    mat = mottled(name, (0.98, 0.96, 0.92), (0.95, 0.92, 0.87), scale=90, bump=0.0004, Roughness=0.26, Subsurface_Weight=0.4, Subsurface_Scale=0.003, Coat_Weight=0.4)
    clay = mottled("clay", (0.56, 0.21, 0.085), (0.42, 0.13, 0.05), scale=70, bump=0.0003, Roughness=0.8)
    bowl = kit.Bowl(0.047, 0.035, 0.0032, clay, belly=0.86)
    surface = kit.Surface(bowl, mat, 110, 160)
    spoon = ladle(kit.material("royal", (0.88, 0.60, 0.24), Metallic=1.0, Roughness=0.2))
    shape, faces = kit.blobs(1, np.random.default_rng(4), (1, 1, 1), jitter=0, u=64, v=48)
    base = shape[0][:, [2, 1, 0]] * 2
    lumps = 1 + 0.07 * np.sin(base[:, 0] * 5 + 1) * np.cos(base[:, 1] * 4) + 0.05 * np.sin(base[:, 2] * 7)
    blob = kit.mesh_object("dollop", base, faces, mat)

    def frame(t):
        m = spoon_at(t, 0.40, 1.16, 100)
        spoon.matrix_world = m
        go = np.clip((t - 0.66) / 0.24, 0, 1)
        sit = np.array(m @ Vector((0, 0, 0.0055)))
        land = np.array((0.002, -0.006, 0.030))
        begin = np.array(spoon_at(0.66, 0.40, 1.16, 100) @ Vector((0, -0.006, 0.004)))
        where = sit if go <= 0 else begin + (land - begin) * np.array([go, go, go ** 2])
        squash = ease(t, 0.86, 1.10) - 0.18 * math.sin(math.pi * ease(t, 0.95, 1.30))
        size = np.array((0.0190, 0.0140, 0.0085)) * (1 - squash) + np.array((0.0245, 0.0215, 0.0090)) * squash
        size = size * (1, 1, 1 + 0.9 * math.sin(math.pi * go))
        peak = np.exp(-(np.hypot(base[:, 0], base[:, 1]) / 0.30) ** 2) * (base[:, 2] > 0) * 0.45 * squash
        put(blob, base * lumps[:, None] * size + np.stack([0 * peak, 0 * peak, peak * size[2]], -1) + where)
        surface.place(0.0245, ripple=0.0010 * math.exp(-max(t - 0.9, 0) * 4) * (t > 0.88), phase=t * 22, at=(0.002, -0.006), swell=0.0012, width=0.03)

    shoot(scene, name, frame)


def egg(name):
    """A tap on the rim, and the yolk slips out."""
    rng = np.random.default_rng(2)
    scene, _ = stage((-0.022, 0, 0.052), 0.450, 34)
    bowl = kit.Bowl(0.047, 0.033, 0.0016, fine_brass(), belly=0.86)
    shell_mat = mottled("shell", (0.80, 0.50, 0.33), (0.70, 0.40, 0.25), scale=140, bump=0.00012, Roughness=0.42, Subsurface_Weight=0.2, Subsurface_Scale=0.002)
    lining = kit.material("lining", (0.97, 0.95, 0.92), Roughness=0.4)
    long, wide = 0.0275, 0.0205
    halves = []
    n = 96
    jag = np.interp(np.arange(n) / n, np.linspace(0, 1, 29), np.append(j := rng.uniform(-0.0022, 0.0022, 28), j[0]))
    for side in (-1, 1):
        half = []
        for shrink in (1.0, 0.955):
            rows = []
            for b in np.linspace(0, 1, 28):
                a = math.pi / 2 * b
                x = long * math.cos(a) * (1.06 if side > 0 else 0.94)
                r = wide * math.sin(a) * shrink
                rows.append([(side * (x * shrink + jag[k] * b ** 8 * side), r * math.cos(TAU * k / n), r * math.sin(TAU * k / n)) for k in range(n)])
            half.append(np.array(rows).reshape(-1, 3))
        objs = [kit.mesh_object("half", part, [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(27) for k in range(n)], mat) for part, mat in zip(half, (shell_mat, lining))]
        objs[1].parent = objs[0]
        halves.append(objs[0])
    yolk_mat = liquid("yolk", (0.98, 0.44, 0.012), 0.08)
    yolk_mat.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value = 1.0
    ball, faces = kit.blobs(1, rng, (2, 2, 2), jitter=0, u=48, v=36)
    ball = ball[0][:, [2, 1, 0]]
    yolk = kit.mesh_object("yolk", ball, faces, yolk_mat)
    white = liquid("white", (0.97, 0.95, 0.80), 0.05, 0.80)
    drop, pool = kit.Stream(white, 80, 40), kit.Surface(bowl, white, 90, 140)

    def frame(t):
        tap = math.exp(-((t - 0.24) / 0.06) ** 2)
        lift = ease(t, 0.28, 0.56)
        center = Vector((-0.062, 0, 0.074)).lerp(Vector((0.0, 0, 0.086)), lift) + Vector((0.006, 0, -0.018)) * tap
        opened, away = ease(t, 0.58, 0.82), ease(t, 1.10, 1.72)
        for side, half, rest, turn in ((-1, halves[0], (-0.083, -0.012, 0.0165), -0.95), (1, halves[1], (-0.074, 0.030, 0.0165), 2.15)):
            place = (center + Vector((side * 0.019 * opened, 0, 0.005 * opened))).lerp(Vector(rest), away)
            place.z += 0.030 * math.sin(math.pi * away)
            angle = side * 0.95 * opened  # the cut faces tip downwards as they part
            half.matrix_world = Matrix.Translation(place) @ Matrix.Rotation(angle * (1 - away) + turn * away * (1 if side < 0 else -0.35), 4, "Y") @ Matrix.Rotation(0.5 * away, 4, "Z")
        u = float(np.clip((t - 0.68) / 0.26, 0, 1))
        full = ease(t, 0.86, 1.16)
        level = 0.004 + 0.0130 * full
        z = 0.084 + (level + 0.0045 - 0.084) * u ** 2 + (0.0035 * math.sin(min(max(t - 0.94, 0), 0.5) * 22) * math.exp(-max(t - 0.94, 0) * 7) if u >= 1 else 0)
        flat = ease(t, 0.92, 1.05)
        stretch = 0.35 * math.sin(math.pi * u)
        put(yolk, ball * (0.0135 * (1 + 0.12 * flat - 0.2 * stretch), 0.0135 * (1 + 0.12 * flat - 0.2 * stretch), 0.0135 * (1 - 0.34 * flat + stretch)) + (0.003 * flat, -0.004 * flat, z))
        yolk.hide_render = t < 0.62
        top, bottom = 0.088 - max(t - 0.86, 0) ** 2 * 3.5, max(0.084 - max(t - 0.64, 0) ** 2 * 2.2, level)
        on = t > 0.66 and top > bottom + 0.003
        drop.hide(not on)
        if on:
            drop.place((0.001, 0), top, bottom, radius=0.0105, phase=t * 8, round_top=True, round_bottom=bottom > level)
        pool.place(level if full > 0.02 else -5, ripple=0.0006 * math.exp(-max(t - 1.0, 0) * 4), phase=t * 24, swell=0.0015 * full, width=0.03)

    shoot(scene, name, frame)


def board(w, d, h=0.010):
    """A walnut board with a brass inlay."""
    verts, faces = slab(rounded_rect(w, d, 0.010, 10), h, 0.0022)
    obj = kit.mesh_object("board", verts[:, [0, 2, 1]] + (0, 0, h / 2), [f[::-1] for f in faces], walnut())
    line = np.array(rounded_rect(w - 0.0055, d - 0.0055, 0.007, 10))
    closed = np.concatenate([line, line[:1]])
    tube(np.stack([closed[:, 0], closed[:, 1], np.full(len(closed), h)], -1), 0.0007, kit.material("inlay", GOLD, Metallic=1.0, Roughness=0.25), 8)
    return obj


def butter(name):
    """The knife comes down, and a slice falls over."""
    scene, _ = stage((0.006, 0, 0.034), 0.395, 34, -24)
    board(0.066, 0.040)
    mat = mottled(name, (1.0, 0.74, 0.20), (0.99, 0.66, 0.14), scale=40, bump=0.0002, Roughness=0.30, Subsurface_Weight=0.35, Subsurface_Scale=0.004, Coat_Weight=0.2)

    def brick(length):
        verts, faces = slab(rounded_rect(0.0200, 0.0170, 0.0026), length, 0.0011)
        return kit.mesh_object("butter", np.stack([verts[:, 1], verts[:, 0], verts[:, 2] + 0.0170], -1), [f[::-1] for f in faces], mat)

    block = brick(0.052)
    block.location = (-0.024, 0, 0.010)
    old = brick(0.0085)
    old.location, old.rotation_euler = (0.030, -0.004, 0.0103), (0, math.radians(78), 0.10)
    old.location.x += 0.004
    cut = brick(0.0085)
    blade = [(-0.052, -0.004), (-0.052, 0.0085), (0.030, 0.0085), (0.040, 0.005), (0.044, -0.001), (0.040, -0.0055), (0.030, -0.007)]
    verts, faces = slab(smooth_profile([*blade, blade[0]], 70)[:-1], 0.0011, 0.0005, 3)
    knife = kit.mesh_object("knife", verts[:, [1, 0, 2]], [f[::-1] for f in faces], steel(0.24))
    s = np.linspace(0, 1, 60)
    grip = tube(np.stack([0 * s, -0.050 - 0.034 * s, 0.0025 - 0.002 * s], -1), 0.0040 + 0.0012 * np.sin(s * 3) + 0.0014 * np.exp(-((s - 0.04) / 0.03) ** 2), fine_brass(), 20)
    grip.parent = knife

    def frame(t):
        down, up = ease(t, 0.16, 0.66), ease(t, 1.16, 1.66)
        knife.location = (0.0066, 0.012, 0.018 + 0.050 * (1 - down))
        knife.rotation_euler = (0.10 * math.sin(t * 9) * down * (1 - down) * 4, 0, 0)
        knife.location = knife.location.lerp(Vector((-0.020, -0.0295, 0.0112)), up)
        knife.location.z += 0.030 * math.sin(math.pi * up)
        knife.rotation_euler = (knife.rotation_euler.x, math.radians(90) * up, math.radians(90) * up)
        fall = ease(t, 0.70, 1.02)
        tip = fall - 0.06 * math.sin(math.pi * ease(t, 1.02, 1.22))
        cut.rotation_euler = (0, math.radians(79) * tip, 0.04 * tip)
        cut.location = (0.0066 + 0.0060 * tip, 0.001, 0.010 + 0.0030 * math.sin(math.pi * tip))

    old.hide_render = True
    shoot(scene, name, frame)


def bread(name):
    """A row of slices goes over like dominoes."""
    scene, _ = stage((0.004, 0, 0.038), 0.455, 33, -22)
    board(0.082, 0.040)
    crumb = mottled("crumb", (0.96, 0.82, 0.56), (0.86, 0.66, 0.38), scale=190, bump=0.0012, detail=3, spread=(0.42, 0.72), Roughness=0.85, Subsurface_Weight=0.15, Subsurface_Scale=0.002)
    crust = mottled("crust", (0.58, 0.25, 0.065), (0.34, 0.115, 0.025), scale=45, bump=0.0003, Roughness=0.55)
    outline = smooth_profile([(0, 0), (0.023, 0), (0.0262, 0.003), (0.0255, 0.026), (0.0300, 0.034), (0.0290, 0.045), (0.018, 0.0505), (0, 0.052),
                              (-0.018, 0.0505), (-0.0290, 0.045), (-0.0300, 0.034), (-0.0255, 0.026), (-0.0262, 0.003), (-0.023, 0), (0, 0)], 120)[:-1]
    thick, n = 0.0098, 6
    slices = []
    for k in range(n):
        verts, faces = slab(outline, thick, 0.0014, 4)
        co = np.stack([verts[:, 1] - thick / 2, verts[:, 0], verts[:, 2]], -1)
        slice_ = kit.mesh_object("slice", co, [f[::-1] for f in faces], [crust, crumb])
        slice_.data.polygons[-1].material_index = slice_.data.polygons[-2].material_index = 1
        slice_.data.polygons[-1].use_smooth = slice_.data.polygons[-2].use_smooth = False
        slices.append(slice_)
    pitch = 0.0150
    lean = math.acos(min(thick / pitch, 1)) if thick < pitch else 0.4
    final = [math.pi / 2 - math.asin(thick / pitch)] * (n - 1) + [math.pi / 2]

    def frame(t):
        for k, slice_ in enumerate(slices):
            go = ease(t, 0.16 + 0.15 * k, 0.62 + 0.15 * k) ** 1.7
            angle = final[k] * go - 0.05 * math.sin(math.pi * ease(t, 0.62 + 0.15 * k, 0.84 + 0.15 * k))
            slice_.location = (-0.052 + pitch * k + thick, 0.0006 * (-1) ** k, 0.0102)
            slice_.rotation_euler = (0, angle, 0.02 * (-1) ** k)

    _ = lean
    shoot(scene, name, frame)


def noodles(name):
    """A nest of dry noodles drops into the pan."""
    rng = np.random.default_rng(9)
    scene, _ = stage((0, 0, 0.045), 0.375, 36)
    bowl = kit.Bowl(0.056, 0.030, 0.0018, kit.brass(scale=150, depth=0.0006), belly=0.80)
    mat = food(name, (0.97, 0.76, 0.34), (0.88, 0.58, 0.19), Roughness=0.42, Subsurface_Weight=0.2, Subsurface_Scale=0.002)

    def nest(strands, radius, tall):
        parts, faces, tones = [], [], []
        sides, steps = 6, 150
        for i in range(strands):
            s = np.linspace(0, 1, steps)
            turns = rng.uniform(1.4, 2.4)
            a = rng.uniform(0, TAU) + s * turns * TAU
            r = radius * (0.50 + 0.46 * math.sqrt(rng.random())) * (1 + 0.10 * np.sin(a * rng.integers(2, 5) + rng.uniform(0, 6))) + 0.0011 * np.sin(s * 95 + i)
            base = tall * rng.random()
            z = base * (1.25 - 0.6 * (r / radius) ** 2) + 0.0016 * np.sin(s * 60 + i * 1.7)
            path = np.stack([r * np.cos(a), r * np.sin(a), z], -1)
            along = np.gradient(path, axis=0)
            along /= np.linalg.norm(along, axis=1)[:, None]
            side = np.cross(along, (0, 0, 1))
            side /= np.linalg.norm(side, axis=1)[:, None]
            up = np.cross(side, along)
            b = np.arange(sides) / sides * TAU
            o = len(parts) * steps * sides
            parts.append((path[:, None] + 0.00095 * (np.cos(b)[None, :, None] * side[:, None] + np.sin(b)[None, :, None] * up[:, None])).reshape(-1, 3))
            faces += [(o + j * sides + k, o + j * sides + (k + 1) % sides, o + (j + 1) * sides + (k + 1) % sides, o + (j + 1) * sides + k) for j in range(steps - 1) for k in range(sides)]
            tones.append(np.full(steps * sides, rng.random()))
        obj = kit.mesh_object("nest", np.concatenate(parts), faces, mat)
        tint(obj, np.concatenate(tones))
        return obj

    nests = [(nest(44, 0.0245, 0.014), (-0.021, -0.013, 0.013), (0.12, 0.20, 0), 0.42), (nest(44, 0.0245, 0.014), (0.022, -0.009, 0.013), (0.10, -0.20, 1), 0.74),
             (nest(44, 0.0245, 0.014), (-0.001, 0.016, 0.022), (-0.10, 0.04, 2), 1.06)]
    shoot(scene, name, laid(name, nests, 0, 0))


def meat_on(name):
    """Larger cuts, each placed so that it can be recognised."""
    rng = np.random.default_rng(sum(map(ord, name)))
    scene, _ = stage((0, 0, 0.041), 0.415, 38)
    kit.Bowl(0.068, 0.013, 0.0020, kit.brass(scale=130, depth=0.0006), belly=0.55)
    skin = dict(Roughness=0.26, Subsurface_Weight=0.35, Subsurface_Scale=0.004, Coat_Weight=0.5, Coat_Roughness=0.15)
    things = []
    if name == "chicken":
        mat = food(name, (0.93, 0.50, 0.33), (0.97, 0.86, 0.66), scale=520, bump=0.0005, **skin)
        profile = smooth_profile([(-0.034, 0.0002), (-0.033, 0.0075), (-0.026, 0.0150), (-0.014, 0.0178), (0.000, 0.0145), (0.012, 0.0090), (0.021, 0.0056), (0.0270, 0.0044), (0.0275, 0.0034),
                                  (0.036, 0.0030), (0.0375, 0.0046), (0.0400, 0.0052), (0.0425, 0.0040), (0.0432, 0.0003)], 90)
        for place, turn, land in (((-0.006, 0.024, 0.0215), (0.4, 0.06, 0.16), 0.36), ((0.012, 0.000, 0.0290), (1.2, 0.04, math.pi - 0.06), 0.62), ((-0.006, -0.025, 0.0215), (2.0, 0.06, -0.20), 0.88)):
            verts, faces = revolve(profile, 48)
            fat = np.clip((0.018 - verts[:, 0]) / 0.010, 0, 1)
            verts[:, 2] *= 1 - 0.14 * fat
            verts[:, 1] += 0.0035 * np.sin(verts[:, 0] * 60 + land * 5) * fat
            verts[:, 1:] *= (1 + fat * (0.018 * np.sin(verts[:, 0] * 330 + verts[:, 1] * 110) + 0.035 * np.sin(verts[:, 2] * 180 + land * 5)))[:, None]
            obj = kit.mesh_object("leg", verts * 1.04, faces, mat)
            tint(obj, np.clip((verts[:, 0] - 0.0225) / 0.0035, 0, 1) + 0.30 * (0.5 + 0.5 * np.sin(verts[:, 1] * 260 + verts[:, 0] * 130)) * fat)
            things.append((obj, place, turn, land))
    elif name == "fish":
        mat = food(name, (0.97, 0.36, 0.14), (0.99, 0.80, 0.64), **skin)
        grey = mottled("skin", (0.22, 0.24, 0.26), (0.10, 0.11, 0.13), scale=300, Roughness=0.22, Metallic=0.5)
        for place, turn, land in (((-0.018, 0.013, 0.0150), (0.02, 0.0, 0.32), 0.40), ((0.010, -0.016, 0.0215), (0.10, 0.04, 0.02), 0.80)):
            u, v = np.meshgrid(np.linspace(0, 1, 120), np.linspace(0, 1, 60))
            x = (u - 0.5) * 0.086
            half = 0.0205 * (1 - 0.28 * u) * (1 - np.abs(2 * u - 1) ** 7)
            y = (v * 2 - 1) * half
            thick = 0.0135 * (1 - 0.35 * u) * (1 - np.abs(v * 2 - 1) ** 2.6) ** 0.55 * (1 - np.abs(2 * u - 1) ** 9)
            stripe = np.abs(np.sin((x * 1.0 + np.abs(y) * 0.95) * 300)) ** 9
            top = np.stack([x, y, 0.0045 + thick - 0.0007 * stripe], -1).reshape(-1, 3)
            grid = [(j * 120 + i, j * 120 + i + 1, (j + 1) * 120 + i + 1, (j + 1) * 120 + i) for j in range(59) for i in range(119)]
            obj = kit.mesh_object("fillet", top, grid, mat)
            tint(obj, (0.92 * stripe + 0.15 * np.abs(v * 2 - 1) ** 3).ravel())
            under = np.stack([x, y * 1.01, 0.0045 - 0.0045 * (1 - np.abs(v * 2 - 1) ** 4)], -1).reshape(-1, 3)
            kit.mesh_object("under", under, [f[::-1] for f in grid], grey).parent = obj
            things.append((obj, place, turn, land))
        # a wheel of lemon beside it
        rind, flesh = kit.material("rind", (0.96, 0.72, 0.04), Roughness=0.35), food("flesh", (0.98, 0.82, 0.20), (0.99, 0.95, 0.74), Roughness=0.2, Subsurface_Weight=0.3, Subsurface_Scale=0.003)
        wheel = kit.lathe([(0.0001, 0), (0.0125, 0), (0.0138, 0.0008), (0.0138, 0.0036), (0.0128, 0.0044)], rind, 96)
        rr, aa = np.meshgrid(np.linspace(0, 1, 40), np.arange(121) / 120 * TAU)
        face = np.stack([0.0130 * rr * np.cos(aa), 0.0130 * rr * np.sin(aa), np.full(rr.shape, 0.0045)], -1).reshape(-1, 3)
        disc = kit.mesh_object("flesh", face, [(j * 40 + i, j * 40 + i + 1, (j + 1) * 40 + i + 1, (j + 1) * 40 + i) for j in range(120) for i in range(39)], flesh)
        tint(disc, np.maximum(np.maximum(np.exp(-(np.abs(np.sin(aa * 4.5)) * rr / 0.07) ** 2), rr > 0.90), rr < 0.08).astype(float).ravel())
        disc.parent = wheel
        things.append((wheel, (0.040, 0.020, 0.0105), (0.42, -0.10, 0), 1.10))
    else:  # sausages
        mat = mottled(name, (0.62, 0.20, 0.085), (0.42, 0.10, 0.040), scale=70, bump=0.0003, **skin)
        char = kit.material("char", (0.055, 0.022, 0.012), Roughness=0.5)
        for k, (y, land) in enumerate(((-0.024, 0.34), (-0.002, 0.58), (0.020, 0.82))):
            s = np.linspace(-1, 1, 70)
            path = np.stack([0.039 * s, 0.0075 * s ** 2, 0 * s], -1)
            r = 0.0105 * (1 - np.abs(s) ** 9) ** 0.5 * (1 + 0.02 * np.sin(s * 21 + k)) + 0.0012
            obj = tube(path, r, mat, 32)
            for at in (-0.55, -0.18, 0.18, 0.55):
                b = np.linspace(-0.95, 0.95, 20)
                tube(np.stack([0.039 * at + 0.0045 * b, 0.0075 * at ** 2 + 0.0117 * np.sin(b), 0.0113 * np.cos(b)], -1), 0.0010 * np.cos(b * 1.5) + 0.0002, char, 8).parent = obj
            things.append((obj, (0.002, y, 0.0170), (0.1 * k, 0, 0.16), land))
    shoot(scene, name, laid(name, things, 0, 0))


def prawn_shape():
    steps, sides = 90, 20
    s = np.linspace(0, 1, steps)
    a = 0.25 + 4.1 * s ** 0.92
    bend = 0.0098 * (1 + 0.35 * s)
    center = np.stack([bend * np.cos(a), bend * np.sin(a) * 1.05, 0 * s], -1)
    ring = np.abs(np.sin(s * math.pi * 6.5))
    r = 0.0062 * np.sin(math.pi * np.clip(s * 0.80 + 0.16, 0, 1)) ** 0.75 * (0.88 + 0.14 * ring ** 0.5)
    tail = s > 0.90
    out_ = np.stack([np.cos(a), np.sin(a), 0 * a], -1)
    b = np.arange(sides) / sides * TAU
    flat = np.where(tail, 0.28, 0.92)
    wide = np.where(tail, 0.0030 + 0.030 * (s - 0.90), r)
    verts = center[:, None] + (np.where(tail, 0.0016, r))[:, None, None] * np.cos(b)[None, :, None] * out_[:, None] + (wide * np.where(tail, 1, flat))[:, None, None] * np.sin(b)[None, :, None] * np.array([0, 0, 1.0])
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(steps - 1) for k in range(sides)]
    tones = np.repeat(np.clip((1 - ring ** 0.6) * 0.95 + tail * 0.9 + 0.10, 0, 1), sides) * np.tile(0.65 + 0.35 * np.cos(b), steps)
    return (verts.reshape(-1, 3), faces + [tuple(range(sides))[::-1], tuple((steps - 1) * sides + k for k in range(sides))]), tones


def penne_shape():
    sides = 40
    rows = []
    for x, r in ((-0.013, 0.0052), (0.013, 0.0052), (0.013, 0.0038), (-0.013, 0.0038), (-0.013, 0.0052)):
        for k in range(sides):
            a = TAU * k / sides
            q = r * (1 + 0.05 * math.cos(a * 14) * (r > 0.005))
            rows.append((x + 0.0052 * math.sin(a) * (r / 0.0052), q * math.cos(a), q * math.sin(a)))
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(4) for k in range(sides)]
    return np.array(rows) * 0.92, faces


def cube_shape(size, rounding, squash=1.0):
    verts, faces = slab(rounded_rect(size / 2, size / 2 * squash, rounding), size, rounding)
    return verts, faces


def star_shape():
    """Star anise: eight boats, each with a seed."""
    verts, faces, tones = [], [], []
    for k in range(8):
        a = TAU * k / 8
        shape, f = kit.blobs(1, np.random.default_rng(k), (0.0115, 0.0046, 0.0040), jitter=0.08, point=0.75, u=14, v=10)
        body = shape[0] + (0.0060, 0, 0)
        body[:, 2] = np.where(body[:, 2] > 0.0004, body[:, 2] * 0.35 - 0.0005 * (np.abs(body[:, 1]) < 0.0012), body[:, 2])
        seed, g = kit.blobs(1, np.random.default_rng(k + 20), (0.0042, 0.0024, 0.0024), jitter=0.05, u=10, v=8)
        for part, quads, tone in ((body, f, 0.35), (seed[0] + (0.0062, 0, 0.0008), g, 1.0)):
            o = sum(map(len, verts))
            verts.append(np.stack([part[:, 0] * math.cos(a) - part[:, 1] * math.sin(a), part[:, 0] * math.sin(a) + part[:, 1] * math.cos(a), part[:, 2]], -1))
            faces += [tuple(o + i for i in q) for q in quads]
            tones.append(np.full(len(part), tone))
    return (np.concatenate(verts), faces), np.concatenate(tones)


def stick_shape():
    """Cinnamon: a rolled sheet of bark."""
    turn = np.linspace(0, 1, 60)
    a, r = turn * TAU * 1.9, 0.0024 + 0.0026 * turn
    rows = [np.stack([np.full(60, x), r * np.cos(a), r * np.sin(a)], -1) for x in np.linspace(-0.019, 0.019, 8)]
    inner = [np.stack([np.full(60, x), (r - 0.0006) * np.cos(a), (r - 0.0006) * np.sin(a)], -1) for x in np.linspace(0.019, -0.019, 8)]
    verts = np.concatenate(rows + inner)
    return verts, [(i * 60 + k, i * 60 + k + 1, ((i + 1) % 16) * 60 + k + 1, ((i + 1) % 16) * 60 + k) for i in range(16) for k in range(59)]


def leaf_shape():
    u, v = np.meshgrid(np.linspace(0, 1, 30), np.linspace(-1, 1, 13))
    half = 0.0085 * np.sin(math.pi * u ** 0.85) ** 0.8
    x, y = (u - 0.5) * 0.040, v * half
    z = 0.0032 * np.abs(v) ** 1.4 + 0.004 * (u - 0.5) ** 2 * 4 - 0.0007 * np.exp(-(v / 0.06) ** 2)
    verts = np.stack([x, y, z], -1).reshape(-1, 3)
    faces = [(j * 30 + i, j * 30 + i + 1, (j + 1) * 30 + i + 1, (j + 1) * 30 + i) for j in range(12) for i in range(29)]
    return (verts, faces), np.maximum(np.exp(-(v / 0.08) ** 2), 0.25 + 0.2 * np.sin(u * 60 + np.abs(v) * 9)).ravel()


def chocolate_shape():
    """One square of a bar, with its raised middle."""
    levels = ((0.0080, 0.0000), (0.0083, 0.0008), (0.0083, 0.0040), (0.0078, 0.0046), (0.0066, 0.0048), (0.0056, 0.0064), (0.0050, 0.0066), (0.0040, 0.0060))
    verts, n = [], 32
    for half, z in levels:
        verts += [(x, y, z - 0.0033) for x, y in rounded_rect(half, half, 0.0016, 7)]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(levels) - 1) for k in range(n)]
    return np.array(verts), faces + [tuple(range(n))[::-1], tuple((len(levels) - 1) * n + k for k in range(n))]


def ball(n, size, **look):
    return lambda rng: kit.blobs(n, rng, size, **look)


def many(n, template, jitter=0.12):
    return lambda rng: copies(template, n, rng, jitter)


def wedge():
    """The cheese that the strands came from."""
    mat = mottled("cheese", (0.98, 0.66, 0.12), (0.95, 0.58, 0.08), scale=30, Roughness=0.35, Subsurface_Weight=0.3, Subsurface_Scale=0.004)
    verts, faces = slab(smooth_profile([(0, -0.026), (0.030, 0.018), (0, 0.027), (-0.030, 0.018), (0, -0.026)], 60)[:-1], 0.026, 0.0016)
    obj = kit.mesh_object("wedge", verts[:, [0, 2, 1]] + (0, 0, 0.013), [f[::-1] for f in faces], mat)
    obj.location, obj.rotation_euler = (-0.078, 0.004, 0), (0, 0, 0.5)
    rng = np.random.default_rng(5)
    hole = kit.material("hole", (0.70, 0.36, 0.04), Roughness=0.5, Subsurface_Weight=0.2, Subsurface_Scale=0.003)
    for _ in range(9):
        shape, quads = kit.blobs(1, rng, (rng.uniform(0.004, 0.008),) * 3, jitter=0.1, u=20, v=14)
        f = rng.uniform(0.15, 0.85)
        side = -1 if rng.random() < 0.6 else 1
        spot = kit.mesh_object("eye", shape[0] * (1, 0.12, 1) + (0, 0, 0), quads, hole)
        spot.parent = obj
        edge = Vector((0.030 * f * side, -0.026 + 0.044 * f, 0.0045 + rng.random() * 0.016))
        spot.location, spot.rotation_euler = edge * 0.985, (0, 0, side * math.atan2(0.044, 0.030))


def drops(name):
    prawn, prawn_tone = prawn_shape()
    star, star_tone = star_shape()
    leaf, leaf_tone = leaf_shape()
    ceramic = lambda: mottled("ceramic", (0.030, 0.055, 0.085), (0.045, 0.080, 0.115), scale=40, Roughness=0.18, Coat_Weight=0.6)  # noqa: E731
    meat = dict(gloss=0.32, soft=0.3, wet=0.35)
    round_, turn = np.repeat(np.linspace(0, math.pi, 21), 26), np.tile(np.arange(26) / 26 * TAU, 21)
    marble = np.clip(np.sin(round_ * 5.5 + 1.3 * np.sin(turn * 2)) * 3 - 2.35, 0, 1) * 0.9
    recipes = {
        "paneer": ([(46, many(46, cube_shape(0.0150, 0.0017, 0.9), 0.08), (0.99, 0.96, 0.88), (0.95, 0.90, 0.79), 0.0150, dict(gloss=0.42, soft=0.35), None)], {}),
        "tofu": ([(34, many(34, cube_shape(0.0170, 0.0011, 0.85), 0.05), (0.97, 0.93, 0.82), (0.93, 0.87, 0.73), 0.0170, dict(gloss=0.3, soft=0.4), None)], dict(metal=ceramic)),
        "prawn": ([(26, many(26, prawn, 0.10), (0.97, 0.50, 0.28), (0.90, 0.20, 0.05), 0.0220, dict(meat, flat=0.15, reach=0.0165), prawn_tone)], dict(bowl_size=(0.055, 0.035), distance=0.385)),
        "mutton": ([(40, lambda rng: kit.blobs(40, rng, (0.0190, 0.0165, 0.0150), power=0.72, dent=0.09, jitter=0.25, u=26, v=20), (0.36, 0.050, 0.038), (0.86, 0.60, 0.50), 0.0190, dict(meat, deep=1.1), marble),
                    (9, many(9, revolve([(-0.006, 0.0032), (-0.006, 0.0070), (0.006, 0.0070), (0.006, 0.0032), (-0.006, 0.0032)], 26)), (0.96, 0.89, 0.76), (0.90, 0.78, 0.60), 0.0140, dict(gloss=0.35, soft=0.3), None)], {}),
        "mince": ([(900, ball(900, (0.0125, 0.0040, 0.0037), bend=0.55, dent=0.10, jitter=0.3, u=12, v=12), (0.50, 0.085, 0.062), (0.80, 0.38, 0.30), 0.0080, dict(meat, deep=1.1), None)], {}),
        "pasta": ([(105, many(105, penne_shape(), 0.06), (0.98, 0.74, 0.28), (0.91, 0.58, 0.16), 0.0280, dict(gloss=0.35, soft=0.2, flat=0.2, reach=0.0150), None)], dict(bowl_size=(0.060, 0.037), distance=0.415)),
        "cheese": ([(1500, lambda rng: kit.shreds(1500, rng, length=(0.012, 0.026), width=0.0016, thick=0.0010), (0.99, 0.70, 0.17), (0.96, 0.60, 0.09), 0.0090, dict(gloss=0.35, soft=0.3), None)], dict(aside=wedge, distance=0.465, target=(-0.030, 0, 0.044))),
        "chocolate": ([(44, many(44, chocolate_shape(), 0.05), (0.115, 0.040, 0.018), (0.070, 0.022, 0.010), 0.0166, dict(gloss=0.2, soft=0.1), None)], {}),
        "nuts": ([(46, ball(46, (0.0220, 0.0122, 0.0080), point=0.55, dent=0.035, u=26, v=18), (0.46, 0.165, 0.045), (0.28, 0.085, 0.020), 0.0190, {}, None),
                  (44, ball(44, (0.0215, 0.0088, 0.0080), bend=0.45, u=26, v=18), (0.93, 0.66, 0.34), (0.82, 0.48, 0.20), 0.0190, {}, None),
                  (46, ball(46, (0.0135, 0.0078, 0.0070), dent=0.07, u=20, v=14), (0.46, 0.60, 0.12), (0.34, 0.28, 0.10), 0.0130, {}, None)], {}),
        "dryfruit": ([(80, ball(80, (0.0130, 0.0088, 0.0080), dent=0.12, u=24, v=18), (0.42, 0.13, 0.03), (0.17, 0.036, 0.012), 0.0130, dict(gloss=0.28, soft=0.25), None),
                      (16, ball(16, (0.0270, 0.0130, 0.0125), dent=0.07, u=34, v=26), (0.32, 0.095, 0.030), (0.18, 0.045, 0.016), 0.0220, dict(gloss=0.2, wet=0.5), None),
                      (20, ball(20, (0.0180, 0.0165, 0.0085), dent=0.06, u=30, v=20), (0.97, 0.46, 0.06), (0.90, 0.33, 0.03), 0.0170, dict(gloss=0.35, soft=0.35), None)], {}),
        "ice": ([(26, many(26, cube_shape(0.0185, 0.0032), 0.08), (0.86, 0.95, 1.0), (0.78, 0.91, 1.0), 0.0185, dict(gloss=0.10, clear=0.62, soft=0.3, wet=0.8), None)], dict(metal=lambda: steel(0.27))),
        "spices": ([(9, many(9, star, 0.08), (0.42, 0.155, 0.055), (0.30, 0.095, 0.030), 0.0250, dict(gloss=0.35, flat=0.12), star_tone),
                    (9, many(9, stick_shape(), 0.12), (0.56, 0.235, 0.080), (0.36, 0.125, 0.040), 0.0250, dict(gloss=0.55, flat=0.14), None),
                    (34, ball(34, (0.0155, 0.0078, 0.0075), point=0.4, dent=0.06, u=22, v=16), (0.42, 0.54, 0.14), (0.26, 0.36, 0.07), 0.0130, dict(flat=0.2), None),
                    (40, ball(40, (0.0125, 0.0036, 0.0036), point=0.6, dent=0.08), (0.22, 0.080, 0.036), (0.10, 0.034, 0.017), 0.0100, {}, None),
                    (6, many(6, leaf, 0.10), (0.30, 0.36, 0.14), (0.46, 0.46, 0.22), 0.0260, dict(gloss=0.45, flat=0.12), leaf_tone)], {}),
    }
    makers, more = recipes[name]
    dropped(name, makers, **more)


def masala_dabba(name):
    """The hero: a hammered brass spice box. Its lid rises and comes to rest behind seven bowls of colour."""
    rng = np.random.default_rng(12)
    scene, _ = stage((0, 0.028, 0.064), 0.650, 37, -14)
    royal = kit.brass(scale=110, depth=0.0007)
    plain_brass = kit.material("polished", (0.88, 0.60, 0.24), Metallic=1.0, Roughness=0.16)
    radius, tall = 0.0790, 0.0340
    outline = smooth_profile([(radius * 0.96, 0.0008), (radius, 0.004), (radius, tall * 0.9), (radius + 0.0006, tall)], 40)
    shell(outline, 0.0018, royal)
    for z in (0.0065, tall - 0.0030):
        kit.lathe([(radius + 0.0014 * math.cos(b) + 0.0004, z + 0.0014 * math.sin(b)) for b in np.linspace(0, TAU, 14)], plain_brass, 160)
    beads, quads = kit.blobs(72, rng, (0.0046,) * 3, jitter=0, u=16, v=12)
    a = np.arange(72) / 72 * TAU
    kit.Pieces((beads, quads), plain_brass, rng, np.zeros((72, 3))).place(np.stack([(radius + 0.0008) * np.cos(a), (radius + 0.0008) * np.sin(a), np.full(72, tall * 0.55)], -1))
    cup_metal = steel(0.27)
    spices = [((0.97, 0.72, 0.012), (0.88, 0.58, 0.008)), ((0.70, 0.045, 0.008), (0.48, 0.020, 0.004)), ((0.50, 0.40, 0.15), (0.36, 0.28, 0.09)), ("cumin",),
              ((0.28, 0.125, 0.050), (0.16, 0.070, 0.028)), ("mustard",), ((0.96, 0.95, 0.93), (0.87, 0.86, 0.85))]
    spots = [(0, 0)] + [(0.0500 * math.cos(TAU * k / 6 + 0.3), 0.0500 * math.sin(TAU * k / 6 + 0.3)) for k in range(6)]
    for (x, y), spice in zip(spots, spices):
        bowl = kit.Bowl(0.0222, 0.0240, 0.0011, cup_metal, belly=0.70)
        bowl.object.location = (x, y, 0.0022)
        if len(spice) == 1:
            cumin = spice[0] == "cumin"
            count = 900 if cumin else 1000
            shape = kit.blobs(count, rng, (0.0058, 0.0019, 0.0019) if cumin else (0.0025,) * 3, point=0.3 if cumin else 0, jitter=0.15)
            light, dark = ((0.50, 0.30, 0.12), (0.28, 0.15, 0.05)) if cumin else ((0.12, 0.062, 0.040), (0.05, 0.028, 0.022))
            seeds = kit.Pieces(shape, food("seeds", light, dark, Roughness=0.4), rng, kit.heap(count, bowl, 0.0200, 0.0052, rng, rough=0.0004, floor=0.012, margin=0.0016), flat=0.3)
            seeds.object.location = bowl.object.location
            seeds.place(seeds.rest, inside=bowl)
            powder = (kit.blend(light, dark, 0.7),) * 2
        else:
            powder = spice
            grains = kit.Pieces(kit.blobs(5000, rng, (0.0010,) * 3, u=6, v=4), food("powder", *spice, Roughness=0.85), rng, np.zeros((5000, 3)), flat=0.3)
            b, r = rng.uniform(0, TAU, 5000), 0.0208 * np.sqrt(rng.random(5000))
            z = 0.0190 + 0.0072 * (1 - (r / 0.0215) ** 2) + 0.0006 * np.sin(b * 3 + r * 300)
            grains.object.location = bowl.object.location
            grains.place(np.stack([r * np.cos(b), r * np.sin(b), z], -1))
        base = kit.Surface(bowl, mottled("base", powder[0], powder[1], scale=500, bump=0.0002, Roughness=0.9), 40, 80)
        base.object.location = bowl.object.location
        base.place(0.0172, swell=0.0070, width=0.0165)
    little = ladle(plain_brass, 0.60, 0.070)
    little.matrix_world = Matrix.Translation((0.0000, -0.002, 0.0330)) @ Matrix.Rotation(math.radians(148), 4, "Z") @ Matrix.Rotation(math.radians(16), 4, "Y")

    rings = [(radius + 0.0026, -0.0085), (radius + 0.0032, -0.0075), (radius + 0.0032, 0.0005), (radius + 0.0020, 0.0030), (radius * 0.93, 0.0048), (radius * 0.90, 0.0040), (radius * 0.87, 0.0056),
             (radius * 0.55, 0.0105), (radius * 0.52, 0.0096), (radius * 0.49, 0.0112), (radius * 0.20, 0.0140), (0.0075, 0.0146), (0.0052, 0.0175), (0.0052, 0.0195), (0.0088, 0.0225), (0.0098, 0.0262), (0.0070, 0.0300), (0.0030, 0.0318), (0.0001, 0.0330)]
    under = [(0.0001, 0.0130), (radius * 0.5, 0.0092), (radius * 0.90, 0.0030), (radius + 0.0016, 0.0), (radius + 0.0016, -0.0085)]
    cover = kit.lathe(smooth_profile(under, 40) + rings, royal, 192)
    petals = kit.material("enamel", (0.30, 0.020, 0.030), Roughness=0.12, Coat_Weight=1.0)
    for k in range(12):  # a ring of enamel petals on the lid
        shape, faces = kit.blobs(1, rng, (0.0180, 0.0095, 0.0024), jitter=0, point=0.6, u=24, v=16)
        petal = kit.mesh_object("petal", shape[0], faces, petals)
        b = TAU * k / 12
        petal.parent = cover
        petal.location, petal.rotation_euler = (0.0545 * math.cos(b), 0.0545 * math.sin(b), 0.0080), (0, math.radians(9), b)

    def frame(t):
        up, back = ease(t, 0.14, 0.78), ease(t, 0.52, 1.50)
        place = Vector((0, 0, tall + 0.0015)).lerp(Vector((0, 0.010, 0.098)), up).lerp(Vector((0.004, 0.103, 0.0765)), back)
        angle = math.radians(72) * back - 0.03 * math.sin(math.pi * ease(t, 1.50, 1.80))
        cover.location, cover.rotation_euler = place, (angle, 0, 0.5 * ease(t, 0.14, 1.5))
        cover.matrix_world = Matrix.Translation(place) @ Matrix.Rotation(angle, 4, "X") @ Matrix.Rotation(0.9 * ease(t, 0.14, 1.5), 4, "Z")

    shoot(scene, name, frame)


MAKE = {
    **{f"packet-{c}": packet for c in ("white", "yellow", "red", "brown", "any")}, **{f"spoon-{c}": spooned for c in ("white", "yellow", "red", "brown")},
    "masala-dabba": masala_dabba, **{n: pour for n in LIQUIDS}, **{n: grain for n in GRAINS}, "salt": salt, "flour": flour, "egg": egg, "butter": butter, "bread": bread,
    "ghee": thread, "honey": thread, "curd": curd, "noodles": noodles, "chicken": meat_on, "fish": meat_on, "sausage": meat_on,
    **{n: drops for n in ("paneer", "tofu", "prawn", "mutton", "mince", "pasta", "cheese", "chocolate", "nuts", "dryfruit", "ice", "spices")},
}
for thing in wanted or MAKE:
    MAKE[thing](thing)
