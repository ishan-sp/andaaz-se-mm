"""Whole vegetables and fruit that drop onto a brass thali, bounce and settle. 36 frames each; the last is the still.

blender -b -P produce.py -- OUT HDR SPOON [name ...]

To add one, write a function under "the food" that returns pieces, add it to MAKE, and its other names to
names-produce.json. Colours are worked out per point here; the fine pores and speckles come from the material.
"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402
import kit  # noqa: E402

out, hdr, _spoon, *wanted = sys.argv[sys.argv.index("--") + 1:]
TAU = math.tau
FLOOR = 0.0048
rng = np.random.default_rng(1)


# --- helpers --------------------------------------------------------------------------------------

def noise(p, scale, seed=0):
    """Smooth noise from 0 to 1 at every point."""
    q = np.asarray(p) * scale + seed * 17.31 + 100
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)

    def corner(dx, dy, dz):
        n = (i[..., 0] + dx) * 374761393 + (i[..., 1] + dy) * 668265263 + (i[..., 2] + dz) * 2147483647
        n = (n ^ (n >> 13)) * 1274126177
        return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0

    total = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = np.abs(1 - dx - f[..., 0]) * np.abs(1 - dy - f[..., 1]) * np.abs(1 - dz - f[..., 2])
                total = total + w * corner(dx, dy, dz)
    return total


def fbm(p, scale, seed=0, octaves=3):
    return sum(noise(p, scale * 2 ** k, seed + k) / 2 ** k for k in range(octaves)) / sum(1 / 2 ** k for k in range(octaves))


def mix(a, b, f):
    f = np.clip(np.asarray(f, float), 0, 1)[..., None]
    return np.asarray(a, float) * (1 - f) + np.asarray(b, float) * f


def step(x, a, b):
    x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curve(points, n):
    """A smooth line through the points."""
    p = np.asarray(points, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    t = np.linspace(0, len(p) - 1 - 1e-9, n)
    i = t.astype(int)
    f = (t - i)[:, None]
    a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    return 0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (3 * b - a - 3 * c + d) * f ** 3)


def skin(rough=0.35, coat=0.0, sss=0.12, radius=(1.0, 0.35, 0.15), pores=None, grain=None, specks=None, clear=0.0, sheen=0.0):
    """pores and grain: (scale, depth in metres). specks: (scale, size 0..1, colour)."""
    mat = kit.material("skin", (0.5,) * 3, Roughness=rough, Coat_Weight=coat, Coat_Roughness=0.08, Subsurface_Weight=sss,
                       Subsurface_Scale=0.004, Transmission_Weight=clear, Sheen_Weight=sheen, IOR=1.42)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Subsurface Radius"].default_value = radius
    attribute = nodes.new("ShaderNodeAttribute")
    attribute.attribute_name = "col"
    colour = attribute.outputs["Color"]
    coord = nodes.new("ShaderNodeTexCoord").outputs["Object"]
    if specks:
        scale, size, tint = specks
        cells = nodes.new("ShaderNodeTexVoronoi")
        cells.inputs["Scale"].default_value = scale
        cells.inputs["Randomness"].default_value = 1
        ramp = nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = size * 0.6, size
        ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.75, 0
        blend = nodes.new("ShaderNodeMix")
        blend.data_type = "RGBA"
        blend.inputs[7].default_value = (*tint, 1)
        links.new(coord, cells.inputs["Vector"])
        links.new(cells.outputs["Distance"], ramp.inputs[0])
        links.new(ramp.outputs[0], blend.inputs[0])
        links.new(colour, blend.inputs[6])
        colour = blend.outputs[2]
    links.new(colour, bsdf.inputs["Base Color"])
    normal = None
    for setting, kind in ((grain, "ShaderNodeTexNoise"), (pores, "ShaderNodeTexVoronoi")):
        if not setting:
            continue
        texture = nodes.new(kind)
        texture.inputs["Scale"].default_value = setting[0]
        if kind.endswith("Noise"):
            texture.inputs["Detail"].default_value = 5
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = setting[1]
        bump.inputs["Strength"].default_value = 0.7
        links.new(coord, texture.inputs["Vector"])
        links.new(texture.outputs[0], bump.inputs["Height"])
        if normal:
            links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs[0]
    if normal:
        links.new(normal, bsdf.inputs["Normal"])
    return mat


def mesh(verts, faces, colours, mat):
    verts = np.asarray(verts, float).reshape(-1, 3)
    obj = kit.mesh_object("part", verts, faces, mat)
    layer = obj.data.attributes.new("col", "FLOAT_COLOR", "POINT")
    rgba = np.ones((len(verts), 4), np.float32)
    # the film look washes colours out, so they are deepened here
    rgba[:, :3] = np.broadcast_to(np.asarray(colours, float).reshape(-1, 3) if np.ndim(colours) > 1 else colours, (len(verts), 3))
    rgba[:, :3] = np.clip(rgba[:, :3], 0, 1) ** 1.32
    layer.data.foreach_set("color", rgba.ravel())
    return obj


def sheet(m, n, closed=True):
    return [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(m - 1) for k in range(n if closed else n - 1)]


def solid(profile, colour, mat, m=80, n=112, swell=None, bend=None, lumps=(0, 1, 0), squash=1.0):
    """Turns (r, z) points around z. swell(t, a) scales the radius, bend(z) moves the centre, lumps = (depth, scale, seed)."""
    line = curve(profile, m)
    r, z = np.maximum(line[:, 0], 1e-5)[:, None], line[:, 1][:, None]
    a, t = (np.arange(n) / n * TAU)[None], np.linspace(0, 1, m)[:, None]
    rr = r * (swell(t, a) if swell else 1)
    p = np.stack(np.broadcast_arrays(rr * np.cos(a), rr * np.sin(a) * squash, z + 0 * a), -1)
    if lumps[0]:
        p = p * (1 + lumps[0] * (fbm(p, lumps[1], lumps[2], 2) - 0.5) * 2)[..., None]
    c = colour(t + 0 * a, a + 0 * t, p) if callable(colour) else colour
    if np.ndim(c) == 1:
        c = np.broadcast_to(c, p.shape)
    if bend:
        x, y = bend(z)
        p = p + np.stack(np.broadcast_arrays(x + 0 * a, y + 0 * a, 0 * z + 0 * a), -1)
    return mesh(p, sheet(m, n), c, mat)


def tube(points, radii, colour, mat, m=26, n=12, sides=0.0):
    line = curve(points, m)
    r = np.interp(np.linspace(0, 1, m), np.linspace(0, 1, len(radii)), radii)
    along = np.gradient(line, axis=0)
    along /= np.linalg.norm(along, axis=1)[:, None] + 1e-12
    up = np.array([0.13, 0.21, 0.97]) if abs(along[0, 2]) < 0.9 else np.array([0.97, 0.13, 0.21])
    side = np.cross(along, up)
    side /= np.linalg.norm(side, axis=1)[:, None]
    other = np.cross(along, side)
    a = np.arange(n) / n * TAU
    ring = r[:, None] * (1 + sides * np.cos(5 * a))
    p = line[:, None] + (ring * np.cos(a))[..., None] * side[:, None] + (ring * np.sin(a))[..., None] * other[:, None]
    t = np.repeat(np.linspace(0, 1, m)[:, None], n, 1)
    c = colour(t, a + 0 * t, p) if callable(colour) else colour
    faces = sheet(m, n) + [tuple(range(n))[::-1], tuple((m - 1) * n + k for k in range(n))]
    return mesh(p, [f[::-1] for f in faces], np.reshape(c, (-1, 3)) if np.ndim(c) > 1 else c, mat)


def leaf(base, direction, length, width, light, dark, mat, droop=0.5, fold=0.25, wave=0.0, teeth=0.0, lobes=0.0, roll=0.0, up=(0, 0, 1), seed=0, thick=0.0, shape=0.8, cup=0.0):
    """A blade from `base` along `direction`, falling by `droop`, with a paler midrib and side veins."""
    m, n = 34, 17
    d = Vector(direction).normalized()
    side = d.cross(Vector(up)).normalized()
    top = side.cross(d)
    if roll:
        turn = Vector(d)
        side.rotate(__import__("mathutils").Quaternion(turn, roll))
        top.rotate(__import__("mathutils").Quaternion(turn, roll))
    d, side, top = (np.array(v) for v in (d, side, top))
    t, s = np.meshgrid(np.linspace(0, 1, m), np.linspace(-1, 1, n), indexing="ij")
    half = width / 2 * np.sin(math.pi * np.clip(t, 0.015, 0.985) ** shape) ** 0.8
    half = half * (1 + teeth * np.abs(np.sin(t * 34)) * np.abs(s)) * (1 - lobes * np.abs(np.sin(t * math.pi * 3)) ** 0.6)
    x = s * half
    lift = fold * np.abs(x) + wave * width * np.sin(t * 19 + s * 2 + seed) * s ** 2 - droop * length * t ** 2 + cup * length * np.sin(t * math.pi)
    p = np.asarray(base, float) + (t * length)[..., None] * d + x[..., None] * side + lift[..., None] * top
    rib = np.exp(-(np.abs(x) / (width * 0.035)) ** 2)
    veins = np.exp(-((np.mod(t * 9 - np.abs(s) * 1.3, 1) - 0.5) / 0.09) ** 2) * 0.35
    c = mix(mix(dark, light, fbm(p, 90, seed)), np.asarray(light) * 1.35 + 0.06, np.maximum(rib * 0.8, veins))
    obj = mesh(p, sheet(m, n, False), c, mat)
    if thick:
        mod = obj.modifiers.new("thick", "SOLIDIFY")
        mod.thickness = thick
    return obj


def half(outline, depth, face, skin_colour, face_mat, skin_mat, relief=None, n=180, m=70):
    """A cut fruit, cut side up at z=0. outline(a) is its radius; face(u, a, p) the colour of the cut."""
    a = np.arange(n) / n * TAU
    edge = outline(a) if callable(outline) else np.full(n, outline)
    e = np.linspace(0, math.pi / 2, 40)[:, None]
    under = np.stack(np.broadcast_arrays(edge * np.cos(e) * np.cos(a), edge * np.cos(e) * np.sin(a), -depth * np.sin(e)), -1)
    c = skin_colour(under) if callable(skin_colour) else np.broadcast_to(skin_colour, under.shape)
    parts = [mesh(under, [f[::-1] for f in sheet(40, n)], c, skin_mat)]
    u = np.linspace(1, 0.002, m)[:, None]
    top = np.stack(np.broadcast_arrays(u * edge * np.cos(a), u * edge * np.sin(a), 0 * u * a), -1)
    grid_u, grid_a = np.broadcast_arrays(u, a[None])
    if relief:
        top = top.copy()
        top[..., 2] += relief(grid_u, grid_a)
    parts.append(mesh(top, sheet(m, n) + [tuple((m - 1) * n + k for k in range(n))], face(grid_u, grid_a, top), face_mat))
    return parts


def berry(points, sizes, light, dark, mat, stretch=(1, 1, 1), normal=None, u=18, v=12):
    """Many small rounded things in one mesh. `normal` turns their z axis outward."""
    n = len(points)
    th, ph = np.linspace(0, math.pi, v + 1), np.arange(u) / u * TAU
    ball = np.stack(np.broadcast_arrays(np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph), -np.cos(th)[:, None]), -1).reshape(-1, 3) * np.asarray(stretch)
    sizes = np.broadcast_to(np.asarray(sizes, float), (n,))
    local = ball[None] * sizes[:, None, None]
    if normal is not None:
        z = np.asarray(normal, float)
        z = z / np.linalg.norm(z, axis=1)[:, None]
        x = np.cross(np.where(np.abs(z[:, [2]]) < 0.95, [[0, 0, 1.0]], [[1.0, 0, 0]]), z)
        x /= np.linalg.norm(x, axis=1)[:, None]
        y = np.cross(z, x)
        local = local[..., [0]] * x[:, None] + local[..., [1]] * y[:, None] + local[..., [2]] * z[:, None]
    p = np.asarray(points)[:, None] + local
    per = len(ball)
    faces = [tuple(i * per + f for f in face) for i in range(n) for face in sheet(v + 1, u)]
    tone = np.repeat(rng.random(n)[:, None], per, 1) * 0.7 + 0.3 * fbm(p, 160)
    return mesh(p, faces, mix(light, dark, tone), mat)


class Piece:
    def __init__(self, parts, x=0.0, y=0.0, yaw=0.0, tilt=(0.0, 0.0), land=0.34, sink=0.0, wobble=0.16):
        """Degrees. tilt = around x, then around y. It always rests on its lowest point."""
        self.empty = kit.link(bpy.data.objects.new("piece", None))
        bpy.context.view_layer.update()
        cloud = []
        for part in parts if isinstance(parts, (list, tuple)) else [parts]:
            co = np.empty(len(part.data.vertices) * 3, np.float32)
            part.data.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            if not part.get("soft"):
                cloud.append(co[:: max(1, len(co) // 2500)])
            part.parent = self.empty
        self.cloud = np.concatenate(cloud)
        self.size, self.fall = 1.0, 0.062
        self.at, self.land, self.sink, self.wobble = (x, y), land, sink, wobble
        self.turn = Euler([math.radians(v) for v in (tilt[0], tilt[1], yaw)], "XYZ").to_matrix()
        self.axis = rng.uniform(0, TAU)

    def place(self, t):
        fall, gravity = self.fall, 2.7
        if t >= 50:
            height, lean, grown, flat = 0, 0, 1, 0
        else:
            ahead = self.land - t
            grown = kit.ease(-ahead, -0.34, -0.17)
            height = min(gravity * ahead ** 2 / 2, fall) if ahead > 0 else kit.bounce(t, self.land, fall, gravity, 0.40)
            since = max(-ahead, 0)
            settle = 1 - kit.ease(t, 1.45, 1.85)
            lean = self.wobble * (1.5 * min(height / fall, 1) if ahead > 0 else math.exp(-3.6 * since) * math.cos(since * 15) * 0.9) * settle
            flat = 0.10 * math.exp(-((t - self.land - 0.03) / 0.045) ** 2)
        matrix = Euler((lean * math.cos(self.axis), lean * math.sin(self.axis), lean * 0.8), "XYZ").to_matrix() @ self.turn
        low = (self.cloud @ np.array(matrix).T)[:, 2].min()
        scale = max(grown, 0.0001) * self.size
        self.empty.matrix_world = __import__("mathutils").Matrix.LocRotScale(
            Vector((self.at[0] * self.size, self.at[1] * self.size, FLOOR + height - self.sink - low * scale * (1 - flat))), None, Vector((scale * (1 + flat / 2), scale * (1 + flat / 2), scale * (1 - flat)))) @ matrix.to_4x4()


def stalk(points, radii=(0.0022, 0.0018, 0.0028), colour=((0.20, 0.36, 0.06), (0.36, 0.30, 0.12))):
    return tube(points, radii, lambda t, a, p: mix(colour[0], colour[1], t), skin(0.6, grain=(400, 0.0004)), sides=0.12)


def star(z, count, length, width, droop, light=(0.17, 0.38, 0.05), dark=(0.06, 0.20, 0.02), rise=0.25, r=0.0, **more):
    """The green calyx on top of a tomato, a brinjal or a strawberry."""
    mat = skin(0.5, sss=0.1, grain=(300, 0.0003))
    parts = []
    for k in range(count):
        a = TAU * k / count + rng.uniform(-0.15, 0.15)
        d = (math.cos(a), math.sin(a), rise)
        parts.append(leaf((r * d[0], r * d[1], z), d, length * rng.uniform(0.85, 1.1), width, light, dark, mat, droop=droop * rng.uniform(0.7, 1.3), thick=0.0007, seed=k, **more))
    return parts


# --- the food -------------------------------------------------------------------------------------

def tomato():
    def whole(size, seed):
        s = size
        red = lambda t, a, p: mix(mix((0.80, 0.030, 0.010), (0.60, 0.012, 0.006), fbm(p, 45, seed)), (0.86, 0.22, 0.02), step(t, 0.80, 1.0) * 0.75 * noise(p, 70, seed))
        body = solid([(0, 0.001 * s), (0.016 * s, 0), (0.033 * s, 0.013 * s), (0.037 * s, 0.028 * s), (0.030 * s, 0.047 * s), (0.013 * s, 0.054 * s), (0.005 * s, 0.050 * s), (0, 0.048 * s)], red,
                     skin(0.22, coat=0.5, sss=0.16, grain=(700, 0.00006), specks=(520, 0.12, (0.95, 0.42, 0.08))), swell=lambda t, a: 1 + 0.045 * np.cos(5 * a + seed) * step(t, 0.4, 0.95) + 0.02 * np.cos(3 * a), lumps=(0.02, 30, seed))
        return [body, *star(0.0530 * s, 6, 0.031 * s, 0.0095, 0.42, rise=0.22), stalk([(0, 0, 0.049 * s), (0.001, 0, 0.056 * s), (0.004, 0.001, 0.064 * s)])]

    def face(u, a, p):
        wall = np.abs(np.mod(a / TAU * 5, 1) - 0.5) * 2
        pocket = step(wall, 0.22, 0.42) * step(u, 0.26, 0.40) * (1 - step(u, 0.74, 0.86))
        flesh = mix((0.88, 0.14, 0.050), (0.95, 0.36, 0.16), (1 - step(u, 0, 0.3)) * 0.8)
        return mix(mix(flesh, (0.70, 0.045, 0.010), step(u, 0.93, 0.99)), (0.80, 0.13, 0.015), pocket)

    cut = half(lambda a: 0.030 * (1 + 0.03 * np.cos(5 * a)), 0.026, face, (0.78, 0.028, 0.01), skin(0.12, coat=0.8, sss=0.3), skin(0.22, coat=0.5),
               relief=lambda u, a: -0.0018 * step(np.abs(np.mod(a / TAU * 5, 1) - 0.5) * 2, 0.22, 0.42) * step(u, 0.26, 0.4) * (1 - step(u, 0.74, 0.86)))
    k = rng.integers(0, 5, 70)
    a, r = (k + 0.5 + 0.5 + rng.uniform(-0.24, 0.24, 70)) / 5 * TAU, rng.uniform(0.012, 0.0225, 70)
    cut.append(berry(np.stack([r * np.cos(a), r * np.sin(a), np.full(70, -0.0008)], -1), 0.0013, (0.95, 0.72, 0.30), (0.88, 0.52, 0.16), skin(0.2, coat=0.6), stretch=(1, 0.7, 0.6), u=8, v=6))
    return [Piece(whole(1.12, 1), -0.022, 0.026, 20, (6, -8), 0.34), Piece(whole(0.95, 4), 0.048, 0.030, 80, (-4, 12), 0.50), Piece(cut, 0.022, -0.040, 30, (34, 0), 0.66)]


def onion():
    def whole(s, seed):
        def colour(t, a, p):
            lines = np.abs(np.sin(a * 17 + 3 * noise(p, 40, seed))) ** 8
            c = mix(mix((0.46, 0.045, 0.12), (0.27, 0.015, 0.065), fbm(p, 40, seed)), (0.72, 0.28, 0.30), lines * 0.45)
            c = mix(c, (0.62, 0.36, 0.17), step(t, 0.84, 0.95) * 0.9)
            return mix(c, (0.50, 0.32, 0.18), 1 - step(t, 0.02, 0.08))
        body = solid([(0, 0), (0.011 * s, 0.0005), (0.031 * s, 0.014 * s), (0.036 * s, 0.028 * s), (0.028 * s, 0.045 * s), (0.011 * s, 0.056 * s), (0.005 * s, 0.067 * s), (0.0062 * s, 0.076 * s), (0.0008, 0.077 * s)], colour,
                     skin(0.28, coat=0.35, sss=0.08, grain=(220, 0.0004)), m=100, n=160, swell=lambda t, a: 1 + 0.007 * np.cos(a * 17) + 0.10 * np.sin(a * 5 + t * 9) * step(t, 0.82, 0.95), lumps=(0.025, 28, seed))
        hair = [tube([(0.004 * math.cos(b), 0.004 * math.sin(b), 0.002), (0.010 * math.cos(b), 0.010 * math.sin(b), 0.0008), (0.018 * math.cos(b + 0.3), 0.018 * math.sin(b + 0.3), 0.0002)], (0.0006, 0.0004, 0.0002), (0.60, 0.45, 0.26), skin(0.8), m=8, n=5) for b in rng.uniform(0, TAU, 10)]
        return [body, *hair]

    def face(u, a, p):
        ring = np.mod(u * 7.2 + 0.05 * np.sin(a * 3), 1)
        line = np.exp(-((ring - 0.5) / 0.085) ** 2)
        base = mix((0.93, 0.82, 0.84), (0.97, 0.93, 0.92), fbm(p, 60))
        return mix(mix(base, (0.50, 0.06, 0.22), line * (0.35 + 0.65 * u)), (0.40, 0.03, 0.10), step(u, 0.965, 0.99))

    cut = half(lambda a: 0.031 * (1 + 0.02 * np.cos(2 * a)), 0.030, face, lambda p: mix((0.46, 0.045, 0.12), (0.27, 0.015, 0.065), fbm(p, 40)), skin(0.14, coat=0.7, sss=0.35), skin(0.28, coat=0.35),
               relief=lambda u, a: 0.0007 * np.cos(u * 7.2 * TAU))
    return [Piece(whole(1.18, 2), -0.028, 0.026, 0, (8, -10), 0.34), Piece(whole(0.98, 7), 0.046, 0.032, 50, (-8, 14), 0.50), Piece(cut, 0.020, -0.042, 0, (38, 0), 0.66)]


def potato():
    def one(s, seed, long):
        eyes = rng.normal(0, 1, (9, 3))
        eyes /= np.linalg.norm(eyes, axis=1)[:, None]
        def colour(t, a, p):
            c = mix((0.66, 0.42, 0.18), (0.46, 0.26, 0.095), fbm(p, 55, seed, 4))
            c = mix(c, (0.30, 0.16, 0.06), step(noise(p, 130, seed + 3), 0.70, 0.85) * 0.6)
            d = p / np.linalg.norm(p - 0, axis=-1)[..., None].clip(1e-6)
            return mix(c, (0.26, 0.13, 0.05), sum(np.exp(-(np.linalg.norm(d - e, axis=-1) / 0.10) ** 2) for e in eyes) * 0.8)
        body = solid([(0, -0.030 * long * s), (0.015 * s, -0.027 * long * s), (0.027 * s, -0.012 * long * s), (0.028 * s, 0.008 * long * s), (0.018 * s, 0.026 * long * s), (0, 0.031 * long * s)], colour,
                     skin(0.62, sss=0.06, grain=(260, 0.0010), specks=(300, 0.16, (0.24, 0.12, 0.045))), lumps=(0.16, 24, seed), squash=0.86)
        co = np.array([v.co for v in body.data.vertices])
        d = co / np.linalg.norm(co, axis=1)[:, None]
        for e in eyes:
            co -= (0.0022 * np.exp(-(np.linalg.norm(d - e, axis=1) / 0.09) ** 2))[:, None] * d
        body.data.vertices.foreach_set("co", co.astype(np.float32).ravel())
        return body
    return [Piece(one(1.2, 3, 1.28), -0.030, 0.020, 30, (90, 0), 0.34), Piece(one(1.05, 8, 1.1), 0.044, 0.026, -40, (90, 20), 0.48), Piece(one(0.96, 5, 1.15), 0.016, -0.042, 75, (90, 10), 0.62)]


def carrot():
    def one(s, seed, long=1.0):
        def colour(t, a, p):
            rings = np.exp(-((np.mod(p[..., 2] * 155 + 1.4 * noise(p * [1, 1, 0.2], 120, seed), 1) - 0.5) / 0.10) ** 2) * step(noise(p, 190, seed), 0.42, 0.7)
            c = mix(mix((0.92, 0.25, 0.018), (0.80, 0.145, 0.008), fbm(p, 60, seed)), (0.45, 0.10, 0.01), rings * 0.75)
            return mix(c, (0.34, 0.30, 0.06), step(t, 0.92, 1.0) * 0.8)
        body = solid([(0, -0.122 * long * s), (0.0022 * s, -0.112 * long * s), (0.0068 * s, -0.078 * long * s), (0.0125 * s, -0.035 * long * s), (0.0165 * s, 0.004 * s), (0.0155 * s, 0.013 * s), (0.008 * s, 0.018 * s), (0, 0.016 * s)], colour,
                     skin(0.36, coat=0.2, sss=0.2, grain=(240, 0.0005)), m=150, n=72, lumps=(0.07, 40, seed), bend=lambda z: (0.10 * z ** 2 * (40 * 0.12), 0 * z))
        green = []
        mat = skin(0.5, sss=0.15)
        for k in range(9):
            a, lean, tall = rng.uniform(0, TAU), rng.uniform(0.15, 0.5), rng.uniform(0.032, 0.050) * s
            end = np.array([math.cos(a) * lean * tall, math.sin(a) * lean * tall, 0.016 * s + tall])
            root = np.array([math.cos(a) * 0.004, math.sin(a) * 0.004, 0.015 * s])
            green.append(tube([root, (root + end) / 2 + [0, 0, 0.003], end], (0.0013, 0.0010, 0.0006), (0.24, 0.46, 0.07), mat, m=10, n=7))
            for j in range(7):
                q = root + (end - root) * (0.35 + 0.1 * j)
                b = rng.uniform(0, TAU)
                green.append(leaf(q, (math.cos(b), math.sin(b), 1.0), 0.013 * s, 0.008, (0.16, 0.42, 0.04), (0.05, 0.22, 0.015), mat, droop=0.3, lobes=0.75, seed=j))
        return [body, *green]
    return [Piece(one(1.06, 1), 0.034, 0.030, 62, (90, 0), 0.32, wobble=0.10), Piece(one(0.98, 6), 0.034, -0.002, 74, (90, 40), 0.46, wobble=0.10), Piece(one(0.90, 9, 0.95), 0.030, -0.036, 88, (90, 90), 0.60, wobble=0.10)]


def brinjal():
    def one(s, seed, slim=1.0):
        colour = lambda t, a, p: mix(mix((0.060, 0.008, 0.075), (0.022, 0.003, 0.030), fbm(p, 30, seed)), (0.30, 0.10, 0.20), step(t, 0.86, 0.93) * 0.6)
        body = solid([(0, -0.050 * s), (0.016 * s * slim, -0.047 * s), (0.029 * s * slim, -0.026 * s), (0.027 * s * slim, 0.002 * s), (0.018 * s * slim, 0.030 * s), (0.0125 * s, 0.046 * s), (0.006 * s, 0.051 * s), (0, 0.051 * s)], colour,
                     skin(0.12, coat=1.0, sss=0.02), m=90, lumps=(0.025, 22, seed), bend=lambda z: (2.6 * z ** 2, 0 * z))
        x = 2.6 * (0.047 * s) ** 2
        cap = star(0.0515 * s, 5, 0.027 * s, 0.014, 0.85, (0.24, 0.40, 0.09), (0.09, 0.22, 0.04), rise=0.10, r=0.004)
        for c in cap:
            c.data.transform(__import__("mathutils").Matrix.Translation((x, 0, 0)))
        return [body, *cap, tube([(x, 0, 0.049 * s), (x + 0.002, 0, 0.060 * s), (x + 0.009, 0.001, 0.072 * s)], (0.0048, 0.0036, 0.0045), lambda t, a, p: mix((0.22, 0.36, 0.08), (0.42, 0.38, 0.18), t), skin(0.6, grain=(300, 0.0005)), sides=0.1)]
    return [Piece(one(1.22, 1), -0.006, 0.030, 66, (90, 10), 0.34), Piece(one(0.98, 4), -0.026, -0.034, 96, (90, -60), 0.50), Piece(one(0.66, 8, 1.15), 0.056, -0.026, 20, (90, 30), 0.64)]


def okra():
    def one(s, seed):
        def colour(t, a, p):
            ridge = np.cos(a * 5) * 0.5 + 0.5
            return mix(mix((0.20, 0.42, 0.06), (0.09, 0.26, 0.025), fbm(p, 70, seed)), (0.42, 0.60, 0.16), ridge ** 4 * 0.6 + step(t, 0.9, 1) * 0.3)
        bow = rng.uniform(1.0, 3.2)
        body = solid([(0, -0.062 * s), (0.0022 * s, -0.052 * s), (0.0062 * s, -0.026 * s), (0.0092 * s, 0.004 * s), (0.0098 * s, 0.018 * s), (0.0086 * s, 0.024 * s), (0.0105 * s, 0.027 * s), (0.0062 * s, 0.033 * s), (0.0030 * s, 0.037 * s), (0.0030 * s, 0.048 * s), (0, 0.0485 * s)], colour,
                     skin(0.5, sss=0.12, grain=(420, 0.0003), sheen=0.3), m=110, n=80, swell=lambda t, a: 1 + 0.13 * np.cos(a * 5) * (1 - step(t, 0.80, 0.88)), bend=lambda z: (bow * z ** 2, 0 * z))
        return body
    spots = [(-0.040, 0.034, 70, 0), (0.004, 0.026, 100, 60), (0.046, 0.030, 58, 20), (-0.030, -0.026, 112, -30), (0.022, -0.034, 80, 90), (0.010, -0.004, 92, 140)]
    return [Piece(one(rng.uniform(0.95, 1.14), k), x, y, yaw, (90, r), 0.30 + 0.08 * k, wobble=0.12) for k, (x, y, yaw, r) in enumerate(spots)]


def head(light, dark, deep, radius, flat, count, bud, seed, stalky):
    """A dome of florets, each a bumpy ball of its own: cauliflower or broccoli."""
    k = np.arange(count) + 0.5
    phi = np.arccos(1 - 1.28 * k / count)
    a = math.pi * (1 + 5 ** 0.5) * k
    way = np.stack([np.sin(phi) * np.cos(a), np.sin(phi) * np.sin(a), np.cos(phi)], -1)
    way += rng.normal(0, 0.05, way.shape)
    way /= np.linalg.norm(way, axis=1)[:, None]
    parts, mat = [], skin(0.72, sss=0.16, grain=(620, 0.0011))
    th, ph = np.linspace(0, math.pi, 26), np.arange(36) / 36 * TAU
    ball = np.stack(np.broadcast_arrays(np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph), -np.cos(th)[:, None]), -1)
    verts, faces, colours = [], [], []
    for n, d in enumerate(way):
        size = bud * rng.uniform(0.82, 1.2)
        knobs = rng.normal(0, 1, (110 if stalky else 46, 3))
        knobs /= np.linalg.norm(knobs, axis=1)[:, None]
        bumps = np.sqrt(np.clip(1 - (np.linalg.norm(ball[..., None, :] - knobs, axis=-1).min(-1) / (0.31 if stalky else 0.46)) ** 2, 0, 1))
        local = ball * size * (0.84 + 0.24 * bumps + 0.16 * (noise(ball * 0.5 + n, 7) - 0.5))[..., None]
        p = local + d * [radius, radius, radius * flat] * rng.uniform(0.96, 1.05)
        out = np.clip((ball * d).sum(-1) * 0.5 + 0.5, 0, 1)
        colours.append(mix(deep, mix(dark, light, bumps * 0.8 + 0.2 * noise(p, 150)), step(out, 0.18, 0.75)).reshape(-1, 3))
        faces += [tuple(len(verts) * 26 * 36 + f for f in q) for q in sheet(26, 36)]
        verts.append(p.reshape(-1, 3))
    parts.append(mesh(np.concatenate(verts), faces, np.concatenate(colours), mat))
    parts.append(solid([(0, 0), (radius * 0.7, 0), (radius * 0.86, radius * 0.22), (radius * 0.6, radius * 0.6 * flat), (0, radius * 0.7 * flat)], deep, mat, m=20, n=40))
    if stalky:
        stem = lambda t, a, p: mix((0.40, 0.56, 0.18), (0.22, 0.40, 0.08), fbm(p, 80))
        parts.append(solid([(0, -radius * 1.15), (radius * 0.34, -radius * 1.14), (radius * 0.30, -radius * 0.6), (radius * 0.46, -radius * 0.1), (radius * 0.75, radius * 0.25)], stem, skin(0.5, sss=0.2, grain=(200, 0.0006)), m=40, n=60, swell=lambda t, a: 1 + 0.10 * np.cos(a * 5 + 1)))
    return parts


def cauliflower():
    parts = head((0.95, 0.89, 0.74), (0.86, 0.75, 0.54), (0.62, 0.52, 0.30), 0.047, 0.82, 74, 0.0098, 1, False)
    mat = skin(0.45, sss=0.2, coat=0.1, grain=(160, 0.0005))
    for k in range(11):
        a = TAU * k / 11 + rng.uniform(-0.15, 0.15)
        tall = rng.uniform(0.060, 0.082)
        parts.append(leaf((0.026 * math.cos(a), 0.026 * math.sin(a), -0.018), (math.cos(a) * 1.0, math.sin(a) * 1.0, 0.62), tall, 0.056, (0.38, 0.58, 0.15), (0.14, 0.36, 0.05), mat, droop=-0.42 + 0.30 * (k % 2), wave=0.13, fold=0.25, seed=k, thick=0.0012, shape=0.62))
    parts.append(solid([(0, -0.026), (0.016, -0.026), (0.020, -0.012), (0.034, 0.004), (0, 0.006)], (0.72, 0.76, 0.46), mat, m=20, n=40))
    return [Piece(parts, 0, 0.006, 0, (20, 0), 0.36, wobble=0.12)]


def broccoli():
    green = ((0.17, 0.36, 0.050), (0.055, 0.19, 0.022), (0.018, 0.075, 0.010))
    return [Piece(head(*green, 0.034, 0.85, 66, 0.0078, 1, True), -0.024, 0.020, -20, (14, -52), 0.34), Piece(head(*green, 0.022, 0.85, 40, 0.0062, 4, True), 0.046, 0.016, 30, (10, 58), 0.52), Piece(head(*green, 0.0165, 0.85, 30, 0.0052, 9, True), 0.014, -0.046, -30, (0, -78), 0.66)]


def cabbage():
    parts = [solid([(0, -0.044), (0.026, -0.038), (0.043, -0.014), (0.045, 0.010), (0.030, 0.036), (0, 0.045)], (0.45, 0.62, 0.26), skin(0.4), m=50, n=70)]
    mat = skin(0.36, coat=0.2, sss=0.22, grain=(130, 0.0006))
    for k in range(13):
        size = 0.0452 + 0.0011 * k
        centre = k * 2.4
        spread = np.linspace(0, 1, 70)[:, None]
        a = np.linspace(-1, 1, 70)[None]
        reach = 1.25 + 0.15 * rng.random()
        ruffle = step(spread, 0.62, 1) * (np.sin(a * 22 + k) * 0.05 + np.sin(a * 41 + k) * 0.025)
        up = -1.25 + spread * (2.15 + (0.35 if k < 5 else 0) - 0.14 * max(k - 8, 0)) + 0.05 * np.sin(a * 5 + k) * spread
        turn = centre + a * reach * np.sin(math.pi * (0.10 + 0.78 * spread)) ** 0.75
        away = size * (1 + ruffle + (0.20 + 0.04 * k) * step(spread, 0.60, 1.0) * (0.15 if k < 7 else 1.0 if k > 9 else 0.5))
        p = np.stack(np.broadcast_arrays(away * np.cos(up) * np.cos(turn), away * np.cos(up) * np.sin(turn), away * np.sin(up)), -1)
        rib = np.exp(-(a / (0.06 * (1.3 - spread))) ** 2)
        side = np.exp(-((np.mod(spread * 6 - np.abs(a) * 2.2, 1) - 0.5) / 0.07) ** 2) * step(np.abs(a), 0.02, 0.12)
        fine = np.exp(-((np.mod(spread * 9 + np.abs(a) * 12, 1) - 0.5) / 0.08) ** 2) * 0.3
        vein = np.clip(rib + 0.75 * side + fine, 0, 1) * (1 - 0.5 * spread)
        p = p * (1 + 0.016 * vein)[..., None]
        outer = k / 12
        c = mix(mix((0.50, 0.68, 0.28), (0.17, 0.42, 0.08), outer * 0.75 + 0.25 * fbm(p, 60, k)), (0.80, 0.88, 0.60), vein * 0.75)
        obj = mesh(p, sheet(70, 70, False), c, mat)
        obj.modifiers.new("thick", "SOLIDIFY").thickness = 0.0009
        parts.append(obj)
    return [Piece(parts, 0, 0.004, 20, (30, 10), 0.36, wobble=0.12)]


def cucumber():
    def colour(t, a, p):
        stripes = step(np.cos(a * 9 + 2 * noise(p * [1, 1, 0.15], 60)), 0.45, 0.95) * step(t, 0.05, 0.4)
        return mix(mix((0.055, 0.20, 0.022), (0.020, 0.095, 0.010), fbm(p, 50)), (0.30, 0.48, 0.12), stripes * 0.55 + (1 - step(t, 0.0, 0.10)) * 0.3)
    body = solid([(0, -0.078), (0.010, -0.076), (0.0175, -0.062), (0.019, -0.02), (0.0185, 0.03), (0.015, 0.064), (0.007, 0.078), (0.0028, 0.081), (0, 0.081)], colour, skin(0.3, coat=0.4, sss=0.06, grain=(110, 0.0012)),
                 m=150, n=120, swell=lambda t, a: 1 + 0.02 * np.cos(a * 9), lumps=(0.04, 40, 2), bend=lambda z: (1.1 * z ** 2, 0 * z))

    def slice_(seed):
        def face(t, a, p):
            u = np.hypot(p[..., 0], p[..., 1]) / 0.0195
            core = step(0.55 + 0.10 * np.cos(a * 3), 0, 1)
            c = mix((0.72, 0.86, 0.46), (0.88, 0.94, 0.68), step(u, 0.25, 0.75))
            c = mix(c, (0.62, 0.80, 0.36), np.exp(-((u - 0.62 - 0.05 * np.cos(a * 3)) / 0.05) ** 2) * 0.7)
            return mix(c, (0.045, 0.17, 0.02), step(u, 0.93, 0.97)) * core[..., None]
        body = solid([(0, -0.002), (0.010, -0.002), (0.0188, -0.002), (0.0195, 0), (0.0188, 0.002), (0.0145, 0.002), (0.009, 0.0018), (0.004, 0.0018), (0, 0.0018)], face, skin(0.15, coat=0.7, sss=0.35), m=60, n=90)
        n = 30
        a = (np.arange(n) % 3 + 0.5 + rng.uniform(-0.36, 0.36, n)) / 3 * TAU
        r = rng.uniform(0.004, 0.0105, n)
        seeds = berry(np.stack([r * np.cos(a), r * np.sin(a), np.full(n, 0.0019)], -1), 0.0013, (0.95, 0.95, 0.74), (0.82, 0.88, 0.52), skin(0.2, coat=0.5), stretch=(1.0, 0.5, 0.35), u=8, v=6)
        return [body, seeds]
    return [Piece(body, 0.004, 0.034, 78, (90, 40), 0.32, wobble=0.10), Piece(slice_(1), -0.044, -0.026, 0, (12, 6), 0.50), Piece(slice_(2), -0.002, -0.044, 40, (4, -4), 0.60), Piece(slice_(3), 0.042, -0.024, 70, (14, -8), 0.70)]


def garlic():
    def colour(seed):
        def inner(t, a, p):
            streak = step(noise(np.stack([np.cos(a) * 3, np.sin(a) * 3, t * 0.8], -1), 4.2, seed), 0.52, 0.80)
            c = mix(mix((0.94, 0.88, 0.78), (0.82, 0.71, 0.56), fbm(p * [1, 1, 0.3], 130, seed)), (0.50, 0.23, 0.34), streak * 0.45 * step(t, 0.10, 0.35) * (1 - step(t, 0.66, 0.85)))
            return mix(c, (0.62, 0.50, 0.32), step(t, 0.93, 1.0))
        return inner
    def bulb(s, seed):
        return [solid([(0, 0.002 * s), (0.008 * s, 0), (0.026 * s, 0.010 * s), (0.033 * s, 0.024 * s), (0.026 * s, 0.042 * s), (0.011 * s, 0.056 * s), (0.0065 * s, 0.070 * s), (0.0055 * s, 0.088 * s), (0, 0.089 * s)], colour(seed),
                skin(0.45, sss=0.18, coat=0.1, grain=(170, 0.0007)), m=110, n=180, swell=lambda t, a: 1 - 0.14 * np.abs(np.cos(a * 4.5 + seed)) ** 7 * (1 - step(t, 0.62, 0.85)) + 0.012 * np.sin(a * 31), lumps=(0.04, 30, seed), bend=lambda z: (1.4 * np.maximum(z - 0.04, 0) ** 1.5, 0 * z))]
    def clove(seed):
        return solid([(0, -0.016), (0.006, -0.015), (0.0105, -0.006), (0.0092, 0.005), (0.004, 0.015), (0.0012, 0.021), (0, 0.0215)], colour(seed), skin(0.32, coat=0.3, sss=0.25), m=60, n=60, squash=0.75, swell=lambda t, a: 1 + 0.12 * np.cos(a * 3), bend=lambda z: (7 * z ** 2, 0 * z))
    return [Piece(bulb(1.16, 1), -0.022, 0.018, 0, (10, -10), 0.34), Piece(bulb(0.86, 5), 0.050, 0.024, 120, (64, 24), 0.48), Piece(clove(2), 0.018, -0.044, 50, (90, 20), 0.62), Piece(clove(6), 0.050, -0.030, 110, (90, -30), 0.72)]


def ginger():
    def root(knobs, seed):
        made = []
        for (x, y, z), (a, b, c), turn in knobs:
            th, ph = np.linspace(0, math.pi, 30), np.arange(40) / 40 * TAU
            p = np.stack(np.broadcast_arrays(np.sin(th)[:, None] * np.cos(ph) * b, np.sin(th)[:, None] * np.sin(ph) * c, -np.cos(th)[:, None] * a), -1)
            p = p[..., [2, 0, 1]]
            q = p.copy()
            q[..., 0], q[..., 1] = p[..., 0] * math.cos(turn) - p[..., 1] * math.sin(turn), p[..., 0] * math.sin(turn) + p[..., 1] * math.cos(turn)
            q = q * (1 + 0.22 * (fbm(q + [x, y, z], 60, seed, 2) - 0.5))[..., None] + [x, y, z]
            made.append((q.reshape(-1, 3), sheet(30, 40)))
        verts = np.concatenate([v for v, _ in made])
        faces = [tuple(i * 1200 + f for f in q) for i, (_, s) in enumerate(made) for q in s]
        rough = kit.mesh_object("rough", verts, faces, skin())
        remesh = rough.modifiers.new("one", "REMESH")
        remesh.mode, remesh.voxel_size = "VOXEL", 0.0008
        smooth = rough.modifiers.new("soft", "SMOOTH")
        smooth.iterations = 5
        bpy.context.view_layer.update()
        done = rough.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        co = np.array([v.co for v in done.vertices])
        polys = [tuple(p.vertices) for p in done.polygons]
        bpy.data.objects.remove(rough)
        rings = np.exp(-((np.mod(co[:, 0] * 120 + co[:, 1] * 60 + 1.5 * noise(co, 60, seed), 1) - 0.5) / 0.09) ** 2)
        c = mix(mix((0.74, 0.50, 0.24), (0.54, 0.32, 0.13), fbm(co, 70, seed, 4)), (0.36, 0.19, 0.07), rings * 0.65)
        ends = np.zeros(len(co))
        for (x, y, z), (a, b, _), turn in knobs[1:]:
            tip = np.array([x + a * 0.96 * math.cos(turn), y + a * 0.96 * math.sin(turn), z])
            ends = np.maximum(ends, 1 - step(np.linalg.norm(co - tip, axis=1), b * 0.45, b * 0.62))
        c = mix(c, (0.93, 0.76, 0.34), ends * 0.85)
        return mesh(co + 0.0005 * rings[:, None] * [0, 0, 1], polys, c, skin(0.58, sss=0.12, grain=(230, 0.0009)))
    big = [((0, 0, 0), (0.046, 0.0165, 0.0150), 0.15), ((-0.026, 0.020, 0.002), (0.026, 0.0130, 0.0125), 1.9), ((0.010, -0.022, 0), (0.024, 0.0125, 0.0120), -1.25), ((0.036, 0.020, 0.001), (0.028, 0.0135, 0.0130), 0.95), ((-0.042, -0.012, 0), (0.024, 0.0125, 0.0120), 3.7)]
    small = [((0, 0, 0), (0.024, 0.0125, 0.0115), 0.2), ((0.014, 0.012, 0), (0.016, 0.0095, 0.0090), 1.0)]
    return [Piece(root(big, 3), -0.004, 0.018, 12, (0, 0), 0.34), Piece(root(small, 7), 0.026, -0.050, -20, (0, 0), 0.56)]


def citrus(peel_light, peel_dark, flesh, pith, s, shape, segments=10):
    def whole(size, seed):
        pts = [(r * size, z * size) for r, z in shape]
        body = solid(pts, lambda t, a, p: mix(mix(peel_light, peel_dark, fbm(p, 35, seed)), (0.30, 0.36, 0.06), step(t, 0.965, 1) * 0.6), skin(0.30, coat=0.35, sss=0.16, pores=(330, -0.0007), grain=(90, 0.0007)), m=90, n=120, lumps=(0.03, 28, seed))
        return body
    def face(u, a, p):
        seg = np.abs(np.mod(a / TAU * segments + 0.04 * np.sin(u * 9), 1) - 0.5) * 2  # 1 at the walls
        wall = step(seg, 1 - 0.07 / np.clip(u, 0.12, 1), 1 - 0.02 / np.clip(u, 0.12, 1))
        pulp = noise(np.stack([np.cos(a) * 14, np.sin(a) * 14, u * 4], -1), 2.6)
        c = mix(np.asarray(flesh), np.asarray(flesh) * [0.92, 0.70, 0.6], pulp)
        c = mix(c, np.asarray(flesh) * 0.4 + np.asarray(pith) * 0.6, np.maximum(wall * 0.85, 1 - step(u, 0.07, 0.13)))
        c = mix(c, pith, step(u, 0.83, 0.875))
        return mix(c, peel_light, step(u, 0.945, 0.97))
    def relief(u, a):
        seg = np.abs(np.mod(a / TAU * segments + 0.04 * np.sin(u * 9), 1) - 0.5) * 2
        return (0.0011 * (1 - step(seg, 0.72, 0.99)) + 0.0006 * noise(np.stack([np.cos(a) * 14, np.sin(a) * 14, u * 4], -1), 2.6)) * step(u, 0.1, 0.2) * (1 - step(u, 0.76, 0.85))
    cut = lambda size: half(s * size, s * size * 0.95, face, lambda p: mix(peel_light, peel_dark, fbm(p, 35)), skin(0.10, coat=0.9, sss=0.4, clear=0.08), skin(0.30, coat=0.35, pores=(330, -0.0007)), relief)
    return whole, cut


def lemon():
    whole, cut = citrus((0.93, 0.66, 0.020), (0.84, 0.50, 0.010), (0.95, 0.80, 0.20), (0.97, 0.93, 0.74), 0.028,
                        [(0, -0.046), (0.0035, -0.045), (0.0075, -0.040), (0.021, -0.029), (0.030, -0.008), (0.0295, 0.010), (0.020, 0.030), (0.0085, 0.040), (0.0045, 0.043), (0, 0.0425)])
    green = leaf((0, 0, 0), (1, 0.2, 0.25), 0.046, 0.022, (0.14, 0.40, 0.04), (0.04, 0.22, 0.015), skin(0.3, coat=0.4), droop=0.3, thick=0.0006)
    return [Piece(whole(1.12, 1), -0.028, 0.028, 62, (90, 0), 0.34), Piece(whole(0.96, 5), 0.044, 0.034, -30, (90, 0), 0.48), Piece(cut(1.06), 0.026, -0.036, 20, (40, 0), 0.62), Piece(green, -0.062, -0.030, -20, (0, 0), 0.74)]


def orange():
    whole, cut = citrus((0.94, 0.31, 0.012), (0.86, 0.21, 0.006), (0.96, 0.38, 0.020), (0.97, 0.80, 0.52), 0.036,
                        [(0, -0.035), (0.010, -0.0345), (0.028, -0.022), (0.0365, 0), (0.028, 0.023), (0.010, 0.0335), (0.003, 0.0325), (0, 0.032)])
    return [Piece(whole(1.12, 2), -0.026, 0.028, 0, (14, -10), 0.34), Piece(whole(0.94, 6), 0.050, 0.030, 60, (-20, 20), 0.50), Piece(cut(0.98), 0.018, -0.040, 10, (42, 0), 0.64)]


def chillies():
    def one(s, seed):
        bow = rng.uniform(2.2, 5.0)
        colour = lambda t, a, p: mix(mix((0.11, 0.36, 0.022), (0.045, 0.20, 0.010), fbm(p, 60, seed)), (0.30, 0.52, 0.06), step(t, 0.75, 1) * 0.4)
        z1 = 0.034 * s
        body = solid([(0, -0.075 * s), (0.0016 * s, -0.066 * s), (0.0048 * s, -0.036 * s), (0.0074 * s, 0.002 * s), (0.0080 * s, 0.022 * s), (0.0056 * s, z1), (0, z1 + 0.001)], colour, skin(0.14, coat=0.9, sss=0.10), m=110, n=48, lumps=(0.05, 60, seed), bend=lambda z: (bow * z ** 2, 0.8 * z ** 2))
        x, y = bow * z1 ** 2, 0.8 * z1 ** 2
        cap = solid([(0, z1 - 0.003 * s), (0.0062 * s, z1 - 0.004 * s), (0.0060 * s, z1 + 0.001 * s), (0.0026 * s, z1 + 0.004 * s), (0.0017 * s, z1 + 0.010 * s)], (0.22, 0.42, 0.07), skin(0.5), m=24, n=40, swell=lambda t, a: 1 + 0.06 * np.cos(a * 5), bend=lambda z: (x + 0 * z, y + 0 * z))
        return [body, cap, stalk([(x, y, z1 + 0.008 * s), (x + 0.001, y, z1 + 0.016 * s), (x + 0.007, y + 0.002, z1 + 0.028 * s)], (0.0016, 0.0013, 0.0019))]
    spots = [(-0.026, 0.036, 64, 0), (0.016, 0.030, 98, 50), (0.044, 0.010, 52, 200), (-0.034, -0.010, 110, 30), (0.004, -0.026, 80, 170), (0.018, -0.050, 100, 10)]
    return [Piece(one(rng.uniform(0.98, 1.15), k), x, y, yaw, (90, r), 0.30 + 0.08 * k, wobble=0.12) for k, (x, y, yaw, r) in enumerate(spots)]


def pepper():
    def one(s, seed, light, dark):
        colour = lambda t, a, p: mix(mix(light, dark, fbm(p, 30, seed)), (0.20, 0.42, 0.05), step(t, 0.93, 1) * 0.5)
        body = solid([(0, -0.028 * s), (0.005 * s, -0.030 * s), (0.016 * s, -0.036 * s), (0.026 * s, -0.026 * s), (0.032 * s, 0.002 * s), (0.034 * s, 0.022 * s), (0.026 * s, 0.037 * s), (0.013 * s, 0.037 * s), (0.005 * s, 0.028 * s), (0, 0.026 * s)], colour,
                     skin(0.10, coat=1.0, sss=0.08), m=110, n=160, swell=lambda t, a: 1 - 0.16 * np.abs(np.cos(a * 2 + seed * 0.3)) ** 5, lumps=(0.05, 26, seed))
        return [body, solid([(0, 0.026 * s), (0.010 * s, 0.028 * s), (0.0105 * s, 0.030 * s), (0.004 * s, 0.033 * s), (0.0034 * s, 0.045 * s), (0.0045 * s, 0.056 * s), (0, 0.0565 * s)], (0.16, 0.36, 0.045), skin(0.5, grain=(260, 0.0006)), m=40, n=60, swell=lambda t, a: 1 + 0.12 * np.cos(a * 5), bend=lambda z: (9 * np.maximum(z - 0.035 * s, 0) ** 1.6, 0 * z))]
    return [Piece(one(1.14, 1, (0.085, 0.34, 0.015), (0.030, 0.18, 0.006)), -0.030, 0.020, 0, (10, -8), 0.34), Piece(one(0.96, 4, (0.80, 0.030, 0.008), (0.56, 0.012, 0.004)), 0.046, 0.026, 50, (14, 16), 0.48), Piece(one(0.80, 7, (0.96, 0.52, 0.010), (0.88, 0.38, 0.005)), 0.020, -0.046, 100, (84, 30), 0.62)]


def coriander():
    mat, parts = skin(0.45, sss=0.18, coat=0.1), []
    for k in range(46):
        a, r = rng.uniform(0, TAU), 0.0075 * math.sqrt(rng.random())
        root = np.array([r * math.cos(a), r * math.sin(a), 0.0])
        spread = np.array([math.cos(a), math.sin(a) * 0.8, 0]) * rng.uniform(0.008, 0.040)
        tall = rng.uniform(0.070, 0.112)
        low = root * 1.5 + [0, 0, -rng.uniform(0.030, 0.046)]
        top = root + spread + [0, 0, tall]
        parts.append(tube([low, root, root + spread * 0.3 + [0, 0, tall * 0.5], top], (0.0011, 0.0011, 0.0009, 0.0005), (0.30, 0.52, 0.11), mat, m=14, n=6))
        for j in range(4):
            q = top if j == 0 else root + spread * (0.3 + 0.17 * j) + [0, 0, tall * (0.45 + 0.13 * j)]
            facing = rng.uniform(0, TAU)
            for w in (-0.95, 0, 0.95):
                d = np.array([math.cos(facing + w), math.sin(facing + w), rng.uniform(0.5, 1.0)])
                size = rng.uniform(0.013, 0.019)
                parts.append(leaf(q + d * 0.002, d, size, size * 1.05, (0.22, 0.52, 0.05), (0.08, 0.31, 0.022), mat, droop=rng.uniform(0.1, 0.6), teeth=0.32, fold=0.25, shape=2.1, seed=k + j, roll=rng.uniform(-0.6, 0.6)))
    turn = np.linspace(0, TAU * 3, 60)
    parts.append(tube(np.stack([0.0105 * np.cos(turn), 0.0105 * np.sin(turn), np.linspace(-0.004, 0.004, 60)], -1), (0.0013, 0.0013), (0.72, 0.14, 0.06), skin(0.7), m=160, n=7))
    return [Piece(parts, -0.040, -0.006, 72, (80, 0), 0.36, sink=0.008, wobble=0.08)]


def mushrooms():
    def one(s, seed):
        cap = lambda t, a, p: mix(mix((0.90, 0.79, 0.62), (0.70, 0.52, 0.34), fbm(p, 60, seed, 4)), (0.50, 0.33, 0.20), step(noise(p, 150, seed), 0.66, 0.85) * 0.5)
        gills = lambda t, a, p: mix((0.36, 0.22, 0.15), (0.60, 0.42, 0.30), np.cos(a * 60) * 0.5 + 0.5)
        stem = lambda t, a, p: mix((0.93, 0.85, 0.72), (0.76, 0.63, 0.46), fbm(p * [1, 1, 0.2], 110, seed))
        return [solid([(0.0295 * s, -0.004 * s), (0.0325 * s, -0.001 * s), (0.033 * s, 0.006 * s), (0.028 * s, 0.018 * s), (0.016 * s, 0.027 * s), (0, 0.029 * s)], cap, skin(0.5, sss=0.25, grain=(160, 0.0006)), m=60, n=100, lumps=(0.05, 34, seed)),
                solid([(0.008 * s, 0.003 * s), (0.020 * s, -0.001 * s), (0.0297 * s, -0.004 * s)], gills, skin(0.7), m=12, n=240, swell=lambda t, a: 1 + 0.015 * np.cos(a * 60)),
                solid([(0, -0.030 * s), (0.0095 * s, -0.030 * s), (0.0115 * s, -0.024 * s), (0.0092 * s, -0.012 * s), (0.0100 * s, 0.005 * s)], stem, skin(0.5, sss=0.25, grain=(200, 0.0006)), m=40, n=60, lumps=(0.06, 60, seed))]
    return [Piece(one(1.22, 1), -0.028, 0.026, 0, (10, -8), 0.34), Piece(one(0.98, 5), 0.044, 0.030, 40, (-6, 12), 0.48), Piece(one(0.96, 9), 0.018, -0.042, 24, (112, 0), 0.62)]


def corn():
    def cob(s):
        rows, count = 16, 40
        z = np.repeat(np.linspace(-0.060, 0.066, count)[None], rows, 0) + (np.arange(rows) % 2)[:, None] * 0.0016
        f = (z + 0.060) / 0.126
        r = 0.0215 * np.sqrt(np.clip(1 - np.clip((f - 0.35) / 0.67, 0, 1) ** 2.4, 0.03, 1)) * (0.90 + 0.1 * step(f, 0, 0.15))
        a = np.repeat((np.arange(rows) / rows * TAU)[:, None], count, 1) + 0.05 * np.sin(f * 7)
        way = np.stack([np.cos(a), np.sin(a), 0.6 * step(f, 0.8, 1.05)], -1).reshape(-1, 3)
        at = np.stack([r * np.cos(a), r * np.sin(a), z], -1).reshape(-1, 3) * s
        size = (0.0048 * np.clip(r / 0.0215, 0.35, 1)).reshape(-1) * s * rng.uniform(0.95, 1.06, rows * count)
        kernels = berry(at, size, (0.98, 0.68, 0.055), (0.94, 0.50, 0.018), skin(0.14, coat=0.8, sss=0.35), stretch=(0.92, 0.40, 1.0), normal=way, u=14, v=10)
        core = solid([(0, -0.062 * s), (0.019 * s, -0.060 * s), (0.020 * s, 0), (0.012 * s, 0.050 * s), (0, 0.066 * s)], (0.86, 0.62, 0.20), skin(0.6), m=30, n=40)
        return [kernels, core]
    def husk(s, count):
        mat = skin(0.5, sss=0.25, grain=(240, 0.0005))
        parts = []
        for k in range(count):
            a = -0.35 + (math.pi + 0.7) * k / (count - 1)
            parts.append(leaf((0.011 * math.cos(a), 0.011 * math.sin(a), -0.068 * s), (math.cos(a) * 0.36, math.sin(a) * 0.30, 1), rng.uniform(0.050, 0.074) * s, 0.027 * s, (0.46, 0.62, 0.16), (0.20, 0.42, 0.05), mat, droop=rng.uniform(-0.05, 0.45), fold=-0.5, up=(-math.cos(a), -math.sin(a), 0.2), seed=k, thick=0.0006))
        for part in parts:
            part["soft"] = True
        parts.append(stalk([(0, 0, -0.064 * s), (0, 0, -0.076 * s), (0.002, 0, -0.088 * s)], (0.011, 0.007, 0.0065)))
        return parts
    return [Piece([*cob(1.12), *husk(1.12, 6)], -0.004, 0.028, 108, (90, 0), 0.34, wobble=0.10), Piece([*cob(1.0), *husk(1.0, 5)], 0.002, -0.032, 76, (90, 0), 0.52, wobble=0.10)]


def pumpkin():
    def one(s, seed):
        ribs = lambda t, a: 1 - 0.17 * np.abs(np.cos(a * 5.5 + seed)) ** 6
        def colour(t, a, p):
            groove = np.abs(np.cos(a * 5.5 + seed)) ** 8
            c = mix(mix((0.92, 0.30, 0.020), (0.80, 0.185, 0.008), fbm(p, 32, seed, 4)), (0.55, 0.12, 0.008), groove * 0.6)
            return mix(c, (0.93, 0.50, 0.12), step(noise(p, 100, seed), 0.66, 0.85) * 0.4)
        body = solid([(0, 0.003 * s), (0.014 * s, 0), (0.040 * s, 0.010 * s), (0.052 * s, 0.030 * s), (0.044 * s, 0.053 * s), (0.020 * s, 0.064 * s), (0.008 * s, 0.059 * s), (0, 0.057 * s)], colour, skin(0.36, coat=0.35, sss=0.1, grain=(130, 0.0007)), m=100, n=220, swell=ribs, lumps=(0.03, 22, seed))
        stem = solid([(0.0115 * s, 0.056 * s), (0.0070 * s, 0.062 * s), (0.0052 * s, 0.072 * s), (0.0058 * s, 0.084 * s), (0, 0.085 * s)], lambda t, a, p: mix((0.34, 0.33, 0.11), (0.50, 0.40, 0.20), t), skin(0.7, grain=(260, 0.0010)), m=40, n=60, swell=lambda t, a: 1 + 0.16 * np.cos(a * 5), bend=lambda z: (12 * np.maximum(z - 0.060 * s, 0) ** 1.6, 0 * z))
        return [body, stem]
    return [Piece(one(1.16, 1), -0.016, 0.018, 0, (4, -5), 0.36, wobble=0.10), Piece(one(0.56, 4), 0.052, -0.036, 60, (0, 8), 0.58)]


def beetroot():
    def one(s, seed):
        def colour(t, a, p):
            rings = np.exp(-((np.mod(p[..., 2] * 210, 1) - 0.5) / 0.12) ** 2) * step(t, 0.65, 0.9)
            return mix(mix((0.30, 0.022, 0.070), (0.13, 0.010, 0.030), fbm(p, 45, seed, 4)), (0.36, 0.14, 0.10), rings * 0.5)
        body = solid([(0.0004, -0.062 * s), (0.0012 * s, -0.048 * s), (0.0035 * s, -0.034 * s), (0.016 * s, -0.024 * s), (0.029 * s, -0.004 * s), (0.028 * s, 0.013 * s), (0.016 * s, 0.026 * s), (0.008 * s, 0.030 * s), (0, 0.030 * s)], colour, skin(0.46, coat=0.1, sss=0.06, grain=(200, 0.0009)), m=100, n=100, lumps=(0.05, 34, seed), bend=lambda z: (8 * np.minimum(z + 0.03, 0) ** 2, 0 * z))
        parts, mat = [body], skin(0.4, coat=0.2, sss=0.12)
        for k in range(6):
            a = TAU * k / 6 + rng.uniform(-0.2, 0.2)
            d = np.array([math.cos(a) * 0.36, math.sin(a) * 0.36, 1])
            tall = rng.uniform(0.024, 0.034) * s
            end = np.array([0, 0, 0.028 * s]) + d * tall
            parts.append(tube([(0.003 * math.cos(a), 0.003 * math.sin(a), 0.027 * s), end * [0.6, 0.6, 0.8], end], (0.0020, 0.0016, 0.0013), (0.58, 0.030, 0.12), mat, m=10, n=8))
            parts.append(leaf(end - d * 0.004, d, 0.050 * s, 0.026 * s, (0.16, 0.38, 0.05), (0.05, 0.20, 0.020), mat, droop=0.35, wave=0.13, fold=0.2, seed=k, up=(-math.cos(a), -math.sin(a), 0.3)))
        return parts
    def face(u, a, p):
        ring = np.cos(u * 6.5 * TAU + 0.3 * np.sin(a * 3)) * 0.5 + 0.5
        return mix(mix((0.42, 0.010, 0.085), (0.72, 0.07, 0.22), ring ** 3 * 0.8), (0.18, 0.012, 0.035), step(u, 0.95, 0.985))
    cut = half(0.027, 0.026, face, (0.20, 0.016, 0.045), skin(0.14, coat=0.8, sss=0.2), skin(0.45))
    return [Piece(one(1.14, 1), -0.004, 0.030, 78, (84, 0), 0.34, wobble=0.10), Piece(one(0.84, 6), 0.004, -0.012, 108, (84, 60), 0.50, wobble=0.10), Piece(cut, -0.034, -0.048, 0, (40, 0), 0.66)]


def peas():
    green, deep = (0.24, 0.50, 0.050), (0.10, 0.32, 0.018)
    def pod(s, seed, opened):
        m, n = 90, 40
        t = np.linspace(0, 1, m)[:, None]
        length, wide = 0.112 * s, 0.0112 * s * np.sin(math.pi * np.clip(np.linspace(0, 1, m)[:, None], 0.015, 0.985)) ** 0.42
        bumps = 1 + (0 if opened else 0.13) * np.cos(t * 8 * TAU) * step(t, 0.08, 0.18) * (1 - step(t, 0.82, 0.92))
        gap = 0.95 if opened else 0.02
        a = np.linspace(math.pi / 2 + gap, math.pi / 2 + TAU - gap, n)[None]
        r = wide * bumps
        p = np.stack(np.broadcast_arrays((t - 0.5) * length, r * np.cos(a) * (1.12 if opened else 0.74), r * np.sin(a) + 2.4 * ((t - 0.5) * length) ** 2), -1)
        edge = np.abs(np.linspace(-1, 1, n))[None] + 0 * t
        shell = mesh(p, sheet(m, n, False), mix(mix(green, deep, fbm(p, 70, seed)), (0.52, 0.72, 0.20), step(edge, 0.90, 1.0)), skin(0.24, coat=0.5, sss=0.22))
        shell.modifiers.new("thick", "SOLIDIFY").thickness = 0.0009
        parts = [shell, stalk([(-0.5 * length, 0, 2.4 * (0.5 * length) ** 2), (-0.54 * length, 0, 0.011 * s), (-0.60 * length, 0.002, 0.017 * s)], (0.0020, 0.0015, 0.0018))]
        if opened:
            x = np.linspace(-0.36, 0.36, 8) * length
            sizes = 0.0066 * s * np.array([0.72, 0.9, 1, 1.04, 1.04, 1, 0.9, 0.74])
            parts.append(berry(np.stack([x, 0 * x, 2.4 * x ** 2 - 0.0012], -1), sizes, (0.36, 0.64, 0.07), (0.24, 0.50, 0.035), skin(0.18, coat=0.6, sss=0.3), u=32, v=24))
        return parts
    loose = [Piece(berry(np.zeros((1, 3)), 0.0074, (0.36, 0.64, 0.07), (0.24, 0.50, 0.035), skin(0.18, coat=0.6, sss=0.3), u=32, v=24), x, y, 0, (0, 0), 0.70 + 0.06 * k) for k, (x, y) in enumerate([(-0.048, -0.046), (-0.026, -0.054), (0.054, -0.040)])]
    return [Piece(pod(1.22, 1, True), 0.000, -0.010, -14, (26, 0), 0.34, wobble=0.10), Piece(pod(1.12, 4, False), -0.006, 0.042, 12, (70, 0), 0.46, wobble=0.10), Piece(pod(0.96, 7, False), 0.020, 0.020, -34, (60, 0), 0.56, wobble=0.10), *loose]


def radish():
    def one(s, seed):
        colour = lambda t, a, p: mix(mix((0.72, 0.025, 0.11), (0.52, 0.010, 0.060), fbm(p, 40, seed)), (0.95, 0.86, 0.84), 1 - step(t + 0.06 * noise(p, 80, seed), 0.30, 0.46))
        body = solid([(0.0003, -0.052 * s), (0.0010 * s, -0.040 * s), (0.0028 * s, -0.028 * s), (0.011 * s, -0.021 * s), (0.0215 * s, -0.004 * s), (0.0215 * s, 0.009 * s), (0.013 * s, 0.020 * s), (0.005 * s, 0.023 * s), (0, 0.023 * s)], colour, skin(0.22, coat=0.5, sss=0.15, grain=(180, 0.0004)), m=90, n=90, lumps=(0.05, 40, seed), bend=lambda z: (14 * np.minimum(z + 0.02, 0) ** 2, 0 * z))
        parts, mat = [body], skin(0.45, sss=0.15)
        for k in range(5):
            a = TAU * k / 5 + rng.uniform(-0.2, 0.2)
            d = np.array([math.cos(a) * 0.34, math.sin(a) * 0.34, 1])
            end = np.array([0, 0, 0.022 * s]) + d * 0.020 * s
            parts.append(tube([(0, 0, 0.021 * s), end * 0.9, end], (0.0018, 0.0015, 0.0012), (0.42, 0.58, 0.20), mat, m=8, n=7))
            parts.append(leaf(end - d * 0.005, d, rng.uniform(0.040, 0.052) * s, 0.021 * s, (0.17, 0.42, 0.045), (0.06, 0.24, 0.018), mat, droop=0.3, wave=0.10, lobes=0.18, seed=k, up=(-math.cos(a), -math.sin(a), 0.3)))
        return parts
    return [Piece(one(1.16, 1), -0.018, 0.034, 66, (86, 0), 0.32, wobble=0.10), Piece(one(1.08, 4), 0.004, 0.000, 86, (86, 80), 0.46, wobble=0.10), Piece(one(1.00, 8), -0.016, -0.038, 104, (86, 30), 0.60, wobble=0.10)]


def sweet_potato():
    def colour(seed):
        def inner(t, a, p):
            lines = np.exp(-((np.mod(p[..., 2] * 75 + 2 * noise(p, 50, seed), 1) - 0.5) / 0.06) ** 2) * step(noise(p, 70, seed), 0.45, 0.65)
            return mix(mix((0.56, 0.135, 0.085), (0.37, 0.065, 0.050), fbm(p, 50, seed, 4)), (0.22, 0.05, 0.035), lines * 0.6)
        return inner
    def one(s, seed, long=1.0):
        return solid([(0.0008, -0.068 * long * s), (0.004 * s, -0.058 * long * s), (0.016 * s, -0.034 * long * s), (0.0235 * s, -0.004 * s), (0.021 * s, 0.024 * long * s), (0.010 * s, 0.050 * long * s), (0.003 * s, 0.062 * long * s), (0, 0.066 * long * s)], colour(seed), skin(0.55, sss=0.06, grain=(170, 0.0010)), m=110, n=90, lumps=(0.13, 26, seed), bend=lambda z: (2.2 * z ** 2, 0 * z))
    def face(u, a, p):
        c = mix((0.95, 0.42, 0.065), (0.88, 0.29, 0.030), fbm(p, 90) * 0.7 + 0.3 * noise(p, 260))
        return mix(mix(c, (0.97, 0.58, 0.20), np.exp(-((u - 0.86) / 0.03) ** 2) * 0.6), (0.45, 0.09, 0.06), step(u, 0.955, 0.985))
    cut = half(lambda a: 0.0235 * (1 + 0.06 * np.cos(2 * a + 1)), 0.040, face, lambda p: colour(3)(0, 0, p), skin(0.32, coat=0.25, sss=0.3, grain=(260, 0.0004)), skin(0.55, grain=(170, 0.0010)))
    return [Piece(one(1.16, 1), -0.004, 0.034, 80, (90, 0), 0.34, wobble=0.10), Piece(one(0.96, 5, 0.95), 0.010, -0.006, 112, (90, 70), 0.48, wobble=0.10), Piece(cut, -0.020, -0.050, 0, (62, 0), 0.64)]


def spring_onion():
    mat, parts = skin(0.28, coat=0.35, sss=0.3), []
    for k in range(7):
        x, y = 0.0092 * (k - 3), 0.004 * (k % 2)
        tall = rng.uniform(0.078, 0.092)
        drift = rng.uniform(-0.006, 0.006) + 0.0016 * (k - 3)
        def stem(t, a, p):
            z = p[..., 2]
            c = mix((0.96, 0.94, 0.84), (0.72, 0.84, 0.42), step(z, -0.030, 0.000))
            return mix(c, (0.17, 0.46, 0.065), step(z, 0.000, 0.032)) * (1 - 0.10 * (np.cos(a * 14) > 0.6))[..., None]
        parts.append(solid([(0.0008, -0.074), (0.0052, -0.072), (0.0078, -0.064), (0.0056, -0.052), (0.0046, -0.03), (0.0046, 0.0), (0.0048, 0.018)], stem, mat, m=60, n=30, bend=lambda z, x=x, y=y, d=drift: (x + d * (z + 0.07) / 0.15 * 1.0, y + 0 * z)))
        top = np.array([x + drift * 0.6, y, 0.014])
        for j in range(3):
            end = top + [drift + rng.uniform(-0.011, 0.011) + (j - 1) * 0.006, rng.uniform(-0.004, 0.004), tall * rng.uniform(0.72, 0.95)]
            mid = (top + end) / 2 + [rng.uniform(-0.003, 0.003), 0.002, 0]
            parts.append(tube([top, mid, end], (0.0034, 0.0036, 0.0007), lambda t, a, p: mix((0.19, 0.48, 0.07), (0.055, 0.28, 0.025), t), mat, m=24, n=12))
        for b in rng.uniform(0, TAU, 12):
            parts.append(tube([(x, y, -0.073), (x + 0.004 * math.cos(b), y + 0.004 * math.sin(b), -0.079), (x + 0.007 * math.cos(b + 0.4), y + 0.006 * math.sin(b + 0.4), -0.088 + rng.uniform(0, 0.005))], (0.0005, 0.0004, 0.0002), (0.86, 0.78, 0.58), mat, m=8, n=4))
    for z in (-0.024, -0.0215):
        turn = np.linspace(0, TAU, 40)
        parts.append(tube(np.stack([0.0345 * np.cos(turn), 0.0020 + 0.0078 * np.sin(turn), np.full(40, z)], -1), (0.0011, 0.0011), (0.70, 0.12, 0.05), skin(0.7), m=80, n=7))
    return [Piece(parts, -0.004, 0.000, 60, (90, 0), 0.36, wobble=0.10)]


def apple():
    def colour(seed):
        def inner(t, a, p):
            streak = noise(np.stack([np.cos(a) * 9, np.sin(a) * 9, t * 1.2], -1), 2.4, seed)
            red = mix((0.66, 0.020, 0.018), (0.42, 0.008, 0.012), streak)
            return mix(red, (0.90, 0.50, 0.07), np.clip(step(t, 0.80, 1.0) * 0.9 + step(streak, 0.68, 0.9) * 0.35 + (1 - step(t, 0, 0.14)) * 0.5, 0, 1))
        return inner
    def one(s, seed):
        body = solid([(0, 0.006 * s), (0.006 * s, 0.003 * s), (0.015 * s, 0), (0.028 * s, 0.013 * s), (0.036 * s, 0.034 * s), (0.032 * s, 0.054 * s), (0.018 * s, 0.063 * s), (0.007 * s, 0.056 * s), (0, 0.050 * s)], colour(seed), skin(0.16, coat=0.8, sss=0.08, specks=(330, 0.13, (0.90, 0.62, 0.34))), m=100, n=120, swell=lambda t, a: 1 + 0.030 * np.cos(a * 5 + seed) * (1 - step(t, 0.1, 0.6)) + 0.015 * np.cos(a * 2), lumps=(0.03, 25, seed))
        return [body, tube([(0, 0, 0.050 * s), (0.001, 0, 0.062 * s), (0.005, 0.001, 0.074 * s)], (0.0012, 0.0012, 0.0020), (0.24, 0.13, 0.05), skin(0.7), m=16, n=10)]
    hero = one(1.12, 1)
    hero.append(leaf((0.001, 0, 0.066), (1, -0.5, 0.35), 0.032, 0.016, (0.17, 0.44, 0.05), (0.06, 0.26, 0.02), skin(0.35, coat=0.3), droop=0.35, thick=0.0005))
    outline = lambda a: 0.031 * (1 - 0.16 * np.exp(-((np.abs(np.angle(np.exp(1j * (a - math.pi / 2))))) / 0.30) ** 2) - 0.07 * np.exp(-((np.abs(np.angle(np.exp(1j * (a + math.pi / 2))))) / 0.22) ** 2) + 0.03 * np.cos(2 * a))
    def face(u, a, p):
        x, y = p[..., 0] / 0.031, p[..., 1] / 0.031
        c = mix((0.96, 0.90, 0.66), (0.93, 0.83, 0.52), fbm(p, 70))
        core = np.exp(-((np.hypot(x / 0.34, (y + 0.02) / 0.44) - 1) / 0.07) ** 2)
        return mix(mix(c, (0.72, 0.60, 0.28), core * 0.6), (0.55, 0.015, 0.02), step(u, 0.965, 0.99))
    cut = half(outline, 0.028, face, lambda p: mix((0.66, 0.020, 0.018), (0.42, 0.008, 0.012), fbm(p, 50)), skin(0.22, coat=0.4, sss=0.4), skin(0.16, coat=0.8))
    cut.append(berry(np.array([[-0.0055, -0.001, 0.0006], [0.0055, -0.001, 0.0006]]), 0.0034, (0.16, 0.055, 0.020), (0.09, 0.030, 0.012), skin(0.2, coat=0.6), stretch=(0.5, 1.0, 0.4)))
    return [Piece(hero, -0.026, 0.024, 0, (6, -6), 0.34), Piece(one(0.96, 5), 0.048, 0.028, 80, (-6, 14), 0.48), Piece(cut, 0.020, -0.042, 0, (44, 0), 0.62)]


def banana():
    mat = skin(0.34, coat=0.15, sss=0.14, grain=(200, 0.0003), specks=(120, 0.06, (0.30, 0.14, 0.03)))
    parts = []
    for k, (lift, turn) in enumerate([(0.0, -0.50), (0.004, -0.14), (0.004, 0.22), (0.0, 0.56)]):
        angles = np.linspace(0.0, 1.95, 110)
        big = 0.058 + 0.003 * (k % 2)
        x, z = big * np.sin(angles) * 1.15, -big * np.cos(angles) * 1.0 + big
        line = np.stack([x, 0 * x, z], -1)
        along = np.gradient(line, axis=0)
        along /= np.linalg.norm(along, axis=1)[:, None]
        up = np.stack([-along[:, 2], 0 * x, along[:, 0]], -1)
        t = np.linspace(0, 1, 110)
        r = np.interp(t, [0, 0.07, 0.15, 0.30, 0.60, 0.85, 0.94, 0.965, 1.0], [0.0040, 0.0042, 0.0080, 0.0136, 0.0142, 0.0108, 0.0056, 0.0036, 0.0034])
        a = np.arange(60) / 60 * TAU
        ring = r[:, None] * (1 + 0.065 * np.cos(5 * a + 0.4))
        p = line[:, None] + (ring * np.cos(a))[..., None] * np.array([0, 1.0, 0]) + (ring * np.sin(a))[..., None] * up[:, None]
        tt = np.repeat(t[:, None], 60, 1)
        c = mix(mix((0.95, 0.62, 0.030), (0.90, 0.50, 0.015), fbm(p, 60, k)), (0.50, 0.55, 0.07), (1 - step(tt, 0.05, 0.24)) * 0.75 + step(tt, 0.86, 0.95) * 0.35)
        c = mix(c, (0.35, 0.16, 0.03), np.exp(-((np.mod(a / TAU * 5 + 0.06, 1) - 0.5) / 0.05) ** 2)[None] * 0.25 * step(noise(p, 120, k), 0.4, 0.7))
        c = mix(c, (0.10, 0.055, 0.025), step(tt, 0.955, 0.975))
        c = mix(c, (0.20, 0.11, 0.04), step(noise(p, 210, k + 5), 0.80, 0.88) * 0.75)
        q = p.copy()
        q[..., 0], q[..., 1] = p[..., 0] * math.cos(turn) - p[..., 1] * math.sin(turn), p[..., 0] * math.sin(turn) + p[..., 1] * math.cos(turn)
        q[..., 2] += lift
        parts.append(mesh(q, sheet(110, 60) + [tuple(109 * 60 + i for i in range(60))], c, mat))
    parts.append(solid([(0, 0.0085), (0.0050, 0.0075), (0.0078, 0.001), (0.0070, -0.004), (0, -0.005)], (0.30, 0.22, 0.06), skin(0.6, grain=(220, 0.0010)), m=24, n=40, lumps=(0.12, 90, 1)))
    return [Piece(parts, -0.046, 0.008, 4, (12, 22), 0.36, wobble=0.12)]


def mango():
    def one(s, seed):
        def colour(t, a, p):
            blush = step(np.cos(a - 0.6) * 0.5 + 0.5 + 0.35 * (fbm(p, 30, seed) - 0.5) + 0.35 * (t - 0.5), 0.55, 1.02)
            c = mix((0.94, 0.50, 0.015), (0.90, 0.38, 0.010), fbm(p, 45, seed))
            return mix(mix(c, (0.72, 0.075, 0.015), blush * 0.85), (0.38, 0.44, 0.05), step(1 - np.cos(a - 0.6), 1.5, 2.0) * 0.35)
        body = solid([(0, -0.046 * s), (0.010 * s, -0.044 * s), (0.023 * s, -0.030 * s), (0.032 * s, -0.004 * s), (0.032 * s, 0.018 * s), (0.023 * s, 0.037 * s), (0.008 * s, 0.045 * s), (0.002 * s, 0.043 * s), (0, 0.042 * s)], colour, skin(0.24, coat=0.45, sss=0.16, specks=(360, 0.12, (0.96, 0.72, 0.26))), m=90, n=110, squash=0.82, lumps=(0.03, 22, seed), bend=lambda z: (-3.2 * z ** 2, 0 * z))
        return [body, stalk([(-3.2 * 0.0018, 0, 0.042 * s), (-0.005, 0, 0.050 * s), (-0.003, 0.001, 0.058 * s)], (0.0018, 0.0015, 0.0020))]
    hero = one(1.22, 1)
    def face(u, a, p):
        c = mix((0.96, 0.46, 0.020), (0.92, 0.34, 0.010), fbm(p, 90))
        grid = np.maximum(np.exp(-((np.mod(p[..., 0] / 0.0115 + 0.5, 1) - 0.5) / 0.055) ** 2), np.exp(-((np.mod(p[..., 1] / 0.0115 + 0.5, 1) - 0.5) / 0.055) ** 2)) * (1 - step(u, 0.84, 0.90))
        return mix(mix(c, (0.66, 0.16, 0.004), grid * 0.85), (0.88, 0.30, 0.02), step(u, 0.96, 0.99))
    def relief(u, a):
        r = 0.035 * u
        x, y = r * np.cos(a), r * np.sin(a) * 0.74
        grid = np.maximum(np.exp(-((np.mod(x / 0.0115 + 0.5, 1) - 0.5) / 0.07) ** 2), np.exp(-((np.mod(y / 0.0115 + 0.5, 1) - 0.5) / 0.07) ** 2)) * (1 - step(u, 0.84, 0.90))
        return 0.005 * (1 - u ** 2) - 0.0022 * grid
    cut = half(lambda a: 0.035 * 0.74 / np.sqrt((0.74 * np.cos(a)) ** 2 + np.sin(a) ** 2), 0.017, face, (0.90, 0.36, 0.015), skin(0.16, coat=0.7, sss=0.35), skin(0.24, coat=0.45), relief, n=260, m=130)
    green = leaf((0, 0, 0), (1, 0, 0.2), 0.062, 0.019, (0.13, 0.38, 0.035), (0.04, 0.20, 0.014), skin(0.3, coat=0.4), droop=0.22, thick=0.0006)
    return [Piece(hero, -0.018, 0.028, 68, (90, 0), 0.34), Piece(one(0.98, 5), 0.054, 0.018, 20, (90, 30), 0.48), Piece(cut, 0.004, -0.044, 8, (36, 0), 0.62), Piece(green, -0.074, -0.018, -50, (0, 0), 0.72)]


def grapes():
    points = []
    for layer in range(8):
        f = layer / 7
        wide = 0.029 * math.sin(math.pi * (0.14 + 0.74 * (1 - f))) ** 0.8
        for ring in range(2 if wide > 0.018 else 1):
            r = wide * (1 if ring == 0 else 0.45)
            count = max(1, int(TAU * r / 0.0195))
            for k in range(count):
                a = TAU * (k + 0.5 * (layer % 2)) / count + ring
                points.append((r * math.cos(a) + rng.normal(0, 0.001), r * 0.86 * math.sin(a) + rng.normal(0, 0.001), 0.044 - 0.098 * f + rng.normal(0, 0.0014)))
    pts = np.array(points)
    body = berry(pts, rng.uniform(0.0098, 0.0112, len(pts)), (0.50, 0.62, 0.10), (0.34, 0.50, 0.055), skin(0.16, coat=0.5, sss=0.35, radius=(0.7, 1.0, 0.2), clear=0.18, specks=(260, 0.10, (0.36, 0.34, 0.08))), stretch=(1, 1, 1.24), u=30, v=22)
    woody = skin(0.65, grain=(300, 0.0006))
    stem = [tube([(0, 0, -0.03), (0, 0, 0.04), (0.002, 0, 0.056), (0.010, 0.002, 0.070)], (0.0014, 0.0020, 0.0022, 0.0030), lambda t, a, p: mix((0.34, 0.42, 0.12), (0.36, 0.23, 0.10), t), woody), tube([(-0.012, 0.001, 0.073), (0.010, 0.002, 0.070), (0.028, 0, 0.074)], (0.0024, 0.0030, 0.0022), (0.34, 0.21, 0.09), woody)]
    green = leaf((0.006, 0, 0.066), (-1, 0.35, 0.2), 0.046, 0.048, (0.24, 0.48, 0.07), (0.10, 0.30, 0.025), skin(0.45, sss=0.2), droop=0.5, lobes=0.28, teeth=0.16, fold=0.2, shape=0.55, up=(0, -1, 0.5), thick=0.0005)
    return [Piece([body, *stem, green], 0.002, 0.006, 58, (80, 0), 0.36, sink=0.002, wobble=0.14)]


def pineapple():
    s = 0.92
    m, n = 260, 320
    line = curve([(0.012, 0), (0.027, 0.004), (0.036, 0.026), (0.036, 0.050), (0.029, 0.072), (0.016, 0.083), (0.006, 0.085)], m) * s
    t, a = np.linspace(0, 1, m)[:, None], (np.arange(n) / n * TAU)[None]
    u, v = a / TAU * 8 + t * 5.5, a / TAU * 8 - t * 5.5
    du, dv = np.mod(u, 1) - 0.5, np.mod(v, 1) - 0.5
    edge = np.maximum(np.abs(du), np.abs(dv)) * 2
    cell = np.sin(np.floor(u) * 12.9 + np.floor(v) * 78.2) * 0.5 + 0.5
    eye = np.exp(-(np.hypot(du, dv) / 0.13) ** 2)
    r = line[:, [0]] * (1 + 0.10 * (1 - step(edge, 0.55, 1.0)) + 0.055 * eye)
    p = np.stack(np.broadcast_arrays(r * np.cos(a), r * np.sin(a), line[:, [1]] + 0 * a), -1)
    c = mix(mix((0.84, 0.43, 0.035), (0.62, 0.27, 0.025), cell * 0.6 + 0.4 * noise(p, 160)), (0.30, 0.34, 0.05), step(t, 0.45, 1.0) * 0.5 * (0.5 + 0.5 * cell))
    c = mix(mix(c, (0.20, 0.10, 0.025), step(edge, 0.80, 0.97)), (0.34, 0.17, 0.05), eye * 0.8)
    body = mesh(p, sheet(m, n) + [tuple(range(n))[::-1]], c, skin(0.42, coat=0.15, sss=0.1, grain=(260, 0.0006)))
    parts, mat = [body], skin(0.42, coat=0.15, sss=0.1)
    for k in range(44):
        f = k / 44
        b = k * 2.39996
        lean = 1.05 * (1 - f) ** 0.9 + 0.10
        size = (0.030 + 0.022 * math.sin(math.pi * min(f + 0.22, 1))) * s
        parts.append(leaf((0.006 * (1 - f) * math.cos(b), 0.006 * (1 - f) * math.sin(b), (0.080 + 0.014 * f) * s), (math.cos(b) * lean, math.sin(b) * lean, 1), size, 0.0105 * (1.15 - 0.4 * f), (0.28, 0.44, 0.15), (0.075, 0.23, 0.06), mat, droop=0.42 * (1 - f) + 0.05, fold=0.55, up=(-math.cos(b), -math.sin(b), 0.2), seed=k, shape=0.55, thick=0.0006))
    def face(u, a, p):
        c = mix((0.97, 0.68, 0.09), (0.93, 0.52, 0.03), noise(np.stack([np.cos(a) * 12, np.sin(a) * 12, u * 2], -1), 2.2))
        c = mix(c, (0.95, 0.82, 0.36), 1 - step(u, 0.20, 0.28))
        return mix(c, (0.46, 0.24, 0.04), step(u, 0.90, 0.96))
    ring = half(lambda a: 0.0260 * (1 + 0.015 * np.cos(a * 16)), 0.009, face, (0.40, 0.22, 0.04), skin(0.15, coat=0.7, sss=0.35), skin(0.5, grain=(200, 0.0012)), relief=lambda u, a: 0.0012 * noise(np.stack([np.cos(a) * 12, np.sin(a) * 12, u * 2], -1), 2.2) * (1 - step(u, 0.86, 0.95)) - 0.0010 * (1 - step(u, 0.20, 0.28)))
    return [Piece(parts, -0.014, 0.022, 10, (3, -4), 0.36, wobble=0.08), Piece(ring, 0.048, -0.030, 0, (14, -8), 0.58)]


def strawberry():
    def one(s, seed):
        shape = [(0, -0.032 * s), (0.006 * s, -0.0305 * s), (0.016 * s, -0.016 * s), (0.0235 * s, 0.003 * s), (0.0235 * s, 0.015 * s), (0.015 * s, 0.024 * s), (0.006 * s, 0.023 * s), (0, 0.021 * s)]
        line = curve(shape, 400)
        count = 110
        k = np.arange(count) + 0.5
        area = np.cumsum(line[:, 0] * np.linalg.norm(np.gradient(line, axis=0), axis=1))
        i = np.searchsorted(area / area[-1], k / count * 0.90)
        b = k * 2.39996
        at = np.stack([line[i, 0] * np.cos(b), line[i, 0] * np.sin(b), line[i, 1]], -1)
        g = np.gradient(line, axis=0)[i]
        way = np.stack([g[:, 1] * np.cos(b), g[:, 1] * np.sin(b), -g[:, 0]], -1)
        way /= np.linalg.norm(way, axis=1)[:, None] + 1e-12
        colour = lambda t, a, p: mix(mix((0.76, 0.016, 0.014), (0.56, 0.006, 0.008), fbm(p, 50, seed)), (0.93, 0.52, 0.32), step(t, 0.88, 1.0) * 0.8)
        body = solid(shape, colour, skin(0.16, coat=0.9, sss=0.2), m=170, n=220)
        co = np.empty(len(body.data.vertices) * 3, np.float32)
        body.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        for q, d in zip(at, way):
            co -= (0.0011 * s * np.exp(-(np.linalg.norm(co - q, axis=1) / (0.0017 * s)) ** 2))[:, None] * d
        body.data.vertices.foreach_set("co", co.astype(np.float32).ravel())
        seeds = berry(at - way * 0.0008 * s, 0.00085 * s, (0.85, 0.50, 0.10), (0.70, 0.34, 0.05), skin(0.3, coat=0.4), stretch=(0.62, 1.0, 0.6), normal=way, u=10, v=8)
        return [body, seeds, *star(0.0235 * s, 9, 0.020 * s, 0.0085 * s, 0.45, (0.20, 0.46, 0.05), (0.07, 0.27, 0.02), rise=0.30), stalk([(0, 0, 0.023 * s), (0.001, 0, 0.030 * s), (0.005, 0.001, 0.040 * s)], (0.0011, 0.0010, 0.0014))]
    return [Piece(one(1.42, 1), -0.034, 0.026, 40, (104, 0), 0.32), Piece(one(1.30, 4), 0.030, 0.034, -50, (102, 0), 0.44), Piece(one(1.34, 7), -0.008, -0.036, 10, (112, 0), 0.56), Piece(one(1.05, 9), 0.056, -0.024, 60, (104, 0), 0.68)]


def pomegranate():
    colour = lambda t, a, p: mix(mix((0.62, 0.030, 0.035), (0.42, 0.012, 0.020), fbm(p, 40, 1, 4)), (0.84, 0.40, 0.14), step(fbm(p, 55, 4), 0.56, 0.75) * 0.55)
    s = 1.12
    body = solid([(0, 0.001), (0.013 * s, 0), (0.033 * s, 0.015 * s), (0.039 * s, 0.034 * s), (0.030 * s, 0.056 * s), (0.013 * s, 0.065 * s), (0.0085 * s, 0.069 * s), (0.0095 * s, 0.076 * s)], colour, skin(0.30, coat=0.35, sss=0.06, grain=(150, 0.0006)), m=100, n=130, swell=lambda t, a: 1 + 0.022 * np.cos(a * 6), lumps=(0.04, 24, 2))
    crown = [leaf((0.0088 * s * math.cos(a), 0.0088 * s * math.sin(a), 0.073 * s), (math.cos(a) * 0.5, math.sin(a) * 0.5, 1), 0.018, 0.0105, (0.80, 0.30, 0.12), (0.52, 0.06, 0.04), skin(0.45), droop=0.5, up=(-math.cos(a), -math.sin(a), 0.3), thick=0.0010, shape=0.55, seed=k) for k, a in enumerate(np.arange(6) / 6 * TAU)]
    def face(u, a, p):
        return mix(mix((0.93, 0.80, 0.56), (0.86, 0.64, 0.38), fbm(p, 90)), (0.55, 0.03, 0.035), step(u, 0.95, 0.985))
    R = 0.037
    cut = half(lambda a: R * (1 + 0.02 * np.cos(a * 6)), 0.033, face, lambda p: mix((0.62, 0.030, 0.035), (0.42, 0.012, 0.020), fbm(p, 40)), skin(0.4, sss=0.3), skin(0.30, coat=0.35), relief=lambda u, a: -0.003 * (1 - step(u, 0.78, 0.88)))
    pts = []
    for _ in range(9000):
        a, r = rng.uniform(0, TAU), R * 0.87 * math.sqrt(rng.random())
        wall = abs((a / TAU * 6) % 1 - 0.5) * 2
        q = np.array([r * math.cos(a), r * math.sin(a)])
        if (1 - wall) * r * 0.52 > 0.0020 and r > 0.004 and all(np.hypot(*(q - o[:2])) > 0.0046 for o in pts):
            pts.append((*q, rng.uniform(-0.0022, -0.0004)))
    pts = np.array(pts)
    ruby = skin(0.07, coat=1.0, sss=0.25, clear=0.35)
    cut.append(berry(pts, rng.uniform(0.0036, 0.0043, len(pts)), (0.74, 0.012, 0.045), (0.50, 0.004, 0.020), ruby, stretch=(1, 0.86, 1.2), normal=rng.normal(0, 0.3, (len(pts), 3)) + [0, 0, 1], u=12, v=9))
    spill = [Piece(berry(np.zeros((1, 3)), 0.0040, (0.74, 0.012, 0.045), (0.50, 0.004, 0.020), ruby, stretch=(1, 0.85, 1.3), u=16, v=12), x, y, 30 * k, (80, 0), 0.72 + 0.04 * k) for k, (x, y) in enumerate([(-0.040, -0.044), (-0.052, -0.032), (-0.030, -0.054), (0.072, -0.018)])]
    return [Piece([body, *crown], -0.028, 0.024, 0, (4, -8), 0.34), Piece(cut, 0.032, -0.022, 0, (40, 10), 0.56), *spill]


def coconut():
    husk = lambda p: mix(mix((0.30, 0.155, 0.065), (0.15, 0.065, 0.026), fbm(p * [1, 1, 0.25], 130, 2, 4)), (0.44, 0.26, 0.12), step(noise(p * [1, 1, 0.12], 420), 0.66, 0.86) * 0.7)
    rough = skin(0.85, sss=0, grain=(420, 0.0018))
    def hair(radius, count, low):
        parts = []
        for _ in range(count):
            a, e = rng.uniform(0, TAU), rng.uniform(*low)
            d = np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])
            side = np.cross(d, rng.normal(0, 1, 3))
            side /= np.linalg.norm(side)
            parts.append(tube([d * radius, d * radius * 1.03 + side * 0.005, d * radius * 1.01 + side * 0.011], (0.0003, 0.0003, 0.0001), (0.42, 0.25, 0.12), rough, m=6, n=4))
        return parts
    R = 0.044
    a = np.arange(170) / 170 * TAU
    line = curve([(0, -R), (R * 0.5, -R * 0.87), (R * 0.87, -R * 0.5), (R, 0)], 50)
    shell = solid(line[::1].tolist(), lambda t, a, p: husk(p), rough, m=60, n=150, lumps=(0.02, 60, 1))
    rim = np.array([[R, 0], [R * 0.95, 0.0004], [R * 0.935, 0.0002], [R * 0.79, 0.0003], [R * 0.765, -0.0012]])
    def top(t, a, p):
        u = np.hypot(p[..., 0], p[..., 1]) / R
        return mix(mix((0.97, 0.95, 0.90), (0.92, 0.88, 0.80), fbm(p, 120)), (0.17, 0.08, 0.035), step(u, 0.90, 0.915))
    white = skin(0.28, coat=0.3, sss=0.35, grain=(240, 0.0003))
    ring = solid(rim.tolist(), top, white, m=60, n=170)
    e = np.linspace(0, math.pi / 2, 16)
    inner = solid([(R * 0.765 * math.cos(x), -0.0012 - R * 0.70 * math.sin(x)) for x in e], lambda t, a, p: mix((0.93, 0.90, 0.82), (0.34, 0.28, 0.20), step(-p[..., 2], 0, R * 0.80)), white, m=50, n=150)
    whole = solid([(0, -0.036), (0.016, -0.033), (0.033, -0.014), (0.0355, 0.006), (0.024, 0.029), (0.008, 0.039), (0, 0.040)], lambda t, a, p: mix(husk(p), (0.05, 0.022, 0.010), sum(np.exp(-(np.linalg.norm(p - np.array([0.010 * math.cos(b), 0.010 * math.sin(b), 0.0375]), axis=-1) / 0.0034) ** 2) for b in (0, 2.1, 4.2))), rough, m=80, n=110, lumps=(0.04, 30, 4))
    return [Piece([whole, *hair(0.034, 160, (-1.2, 1.4))], 0.034, 0.036, 30, (44, 10), 0.34), Piece([shell, ring, inner, *hair(R, 130, (-1.3, -0.08))], -0.018, -0.016, 0, (34, -6), 0.52)]


def avocado():
    colour = lambda t, a, p: mix(mix((0.075, 0.150, 0.025), (0.026, 0.055, 0.012), fbm(p, 60, 1, 4)), (0.20, 0.30, 0.06), step(noise(p, 190), 0.64, 0.85) * 0.6)
    body = solid([(0, -0.040), (0.014, -0.0385), (0.029, -0.024), (0.0325, -0.006), (0.026, 0.016), (0.0165, 0.036), (0.008, 0.046), (0, 0.048)], colour, skin(0.34, coat=0.35, sss=0.03, pores=(210, -0.0016)), m=100, n=120, lumps=(0.03, 30, 2))
    def outline(a):
        y = np.sin(a)
        return 0.0335 * (1 + 0.40 * np.clip(y, 0, 1) ** 2.2 - 0.10 * np.sin(2 * np.abs(np.angle(np.exp(1j * (a - math.pi / 2))))).clip(0, 1) * (y > 0) )
    def face(u, a, p):
        c = mix((0.95, 0.83, 0.34), (0.80, 0.80, 0.25), step(u, 0.35, 0.78))
        c = mix(c, (0.38, 0.56, 0.10), step(u, 0.80, 0.95))
        return mix(mix(c, np.array([0.93, 0.80, 0.32]), noise(p, 70) * 0.25), (0.045, 0.085, 0.018), step(u, 0.965, 0.988))
    def cut(stone):
        parts = half(outline, 0.027, face, lambda p: colour(0, 0, p), skin(0.24, coat=0.4, sss=0.35), skin(0.34, coat=0.35, pores=(210, -0.0016)), relief=lambda u, a: 0.0012 * step(u, 1.0, 0.9) - (0 if stone else 0.011) * np.sqrt(np.clip(1 - (u / 0.46) ** 2, 0, 1)), m=120)
        if stone:
            parts.append(solid([(0, -0.015), (0.011, -0.011), (0.0158, 0.000), (0.0125, 0.0105), (0.005, 0.0150), (0, 0.0155)], lambda t, a, p: mix((0.42, 0.20, 0.075), (0.25, 0.10, 0.035), fbm(p * [1, 1, 0.4], 90, 3, 4)), skin(0.28, coat=0.45, sss=0.05, grain=(140, 0.0005)), m=50, n=70, lumps=(0.04, 60, 1)))
        return parts
    return [Piece(body, 0.030, 0.038, 58, (90, 0), 0.34), Piece(cut(True), -0.030, 0.000, 12, (36, 0), 0.50), Piece(cut(False), 0.040, -0.030, -16, (38, 0), 0.64)]


MAKE = {"tomato": tomato, "onion": onion, "potato": potato, "whole-carrot": carrot, "brinjal": brinjal, "okra": okra, "cauliflower": cauliflower, "cabbage": cabbage, "cucumber": cucumber, "garlic": garlic, "whole-ginger": ginger, "lemon": lemon,
        "green-chillies": chillies, "bell-pepper": pepper, "coriander-bunch": coriander, "mushrooms": mushrooms, "corn-cob": corn, "pumpkin": pumpkin, "beetroot": beetroot, "pea-pods": peas, "radish": radish, "broccoli": broccoli,
        "sweet-potato": sweet_potato, "spring-onion": spring_onion, "apple": apple, "banana": banana, "mango": mango, "orange": orange, "grapes": grapes, "pineapple": pineapple, "strawberry": strawberry, "pomegranate": pomegranate,
        "coconut-half": coconut, "avocado": avocado}
# how much larger or smaller than modelled
SIZE = {"potato": 1.14, "whole-carrot": 1.08, "okra": 1.10, "cauliflower": 1.12, "cabbage": 0.92, "cucumber": 1.14, "garlic": 1.10, "whole-ginger": 1.32, "mushrooms": 1.12, "corn-cob": 0.94, "coriander-bunch": 1.08, "pea-pods": 1.12, "broccoli": 1.18,
        "sweet-potato": 1.10, "spring-onion": 1.10, "banana": 1.22, "grapes": 1.18, "pineapple": 1.12, "coconut-half": 1.10, "avocado": 1.08, "green-chillies": 0.97}
# how far the camera stands, and how high it looks, where the usual does not fit
VIEW = {"pineapple": (0.70, 0.066), "cabbage": (0.62, 0.052), "cauliflower": (0.62, 0.050), "pumpkin": (0.62, 0.050), "coriander-bunch": (0.62, 0.042), "spring-onion": (0.62, 0.036)}
# tall things start lower, so that nothing is cut off at the top
FALL = {"banana": 0.036, "cabbage": 0.034, "cauliflower": 0.036, "pineapple": 0.036, "pumpkin": 0.046, "garlic": 0.044}


def build(name):
    global rng
    scene = kit.setup(kit.SIDE, kit.SIDE, 64, hdr, look="AgX - Punchy")
    scene.cycles.max_bounces = 6
    rng = np.random.default_rng(sum(map(ord, name)))
    kit.area_light((-0.46, -0.34, 0.56), 0.34, 5.2, (1, 0.96, 0.90), (0, 0, 0.03))
    kit.area_light((0.42, 0.36, 0.32), 0.24, 4.2, (1, 0.82, 0.60), (0, 0, 0.03))
    kit.area_light((0.10, -0.60, 0.26), 0.40, 1.2, (0.94, 0.97, 1.0), (0, 0, 0.03))
    kit.lathe([(0.0001, 0.0), (0.086, 0.0), (0.0955, 0.005), (0.1010, 0.0135), (0.1030, 0.0150), (0.1043, 0.0158), (0.1030, 0.0164), (0.1003, 0.0150), (0.0940, 0.0070), (0.0850, 0.0046), (0.0500, 0.0042), (0.0001, 0.0042)], kit.brass(scale=95, depth=0.0007))
    distance, height = VIEW.get(name, (0.585, 0.044))
    kit.aim(kit.camera(85, 14), (0, 0, height), distance, 36, -14)
    pieces = MAKE[name]()
    for piece in pieces:
        piece.land += 0.02
        piece.size, piece.fall = SIZE.get(name, 1.0), FALL.get(name, 0.056)

    def frame(index):
        for piece in pieces:
            piece.place(index / kit.FPS if index < kit.FRAMES - 1 else 99)

    kit.shoot(scene, out, name, frame)


for thing in wanted or MAKE:
    build(thing)
