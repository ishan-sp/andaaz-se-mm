"""What is done in a kitchen, one short animation per action: flames, stirring, boiling, rolling, grinding and so on.

blender -b -P kitchen.py -- OUT HDR SPOON [name ...]

Names and the words that call for them are in names-kitchen.json. Actions that repeat in life loop without a seam.
"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
import kit  # noqa: E402

out, hdr, spoon_file, *wanted = sys.argv[sys.argv.index("--") + 1:]
TAU = math.tau
# How far to zoom in, and where the middle of the action is, so each one fills the picture and nothing is cut off.
FIT = {
    "boil": (1.287, 0.0254, 0.0254),
    "chop": (1.12, -0.0156, -0.0254),
    "deep-fry": (1.084, -0.0254, -0.0488),
    "dosa": (0.946, 0.0527, 0.1172),
    "flame-high": (1.004, 0.0117, -0.0176),
    "flame-low": (1.004, 0.0117, -0.0176),
    "flame-medium": (1.004, 0.0117, -0.0176),
    "flip": (1.094, 0.0605, 0.0),
    "fry-onions": (0.985, 0.0703, 0.0176),
    "grate": (1.664, 0.0195, -0.0469),
    "grind": (1.585, -0.0254, -0.0059),
    "kettle-chai": (1.91, 0.0215, 0.0312),
    "knead": (1.266, 0.0, -0.0527),
    "lid": (1.04, 0.0547, 0.0449),
    "marinate": (1.429, -0.0098, 0.0195),
    "microwave": (1.136, 0.002, -0.0137),
    "mixer-grinder": (1.752, 0.0059, -0.0176),
    "oven": (1.37, 0.0117, -0.0215),
    "pressure-cooker": (1.207, 0.0332, -0.0156),
    "rest": (1.324, -0.0391, -0.0762),
    "roll": (1.309, -0.0078, -0.0254),
    "roti": (0.95, 0.0547, 0.0078),
    "serve": (1.266, 0.0, 0.0605),
    "simmer": (1.177, 0.0, 0.0371),
    "stir-carrot": (0.895, 0.0273, 0.0605),
    "stir-curry": (0.895, 0.0273, 0.0703),
    "stir-rice": (0.895, 0.0273, 0.0605),
    "stir-dry": (0.895, 0.0273, 0.0605),
    "stir-green": (0.895, 0.0273, 0.0703),
    "stir-white": (0.895, 0.0273, 0.0703),
    "strain": (1.387, 0.0195, 0.0195),
    "temper": (0.802, 0.0608, 0.0501),
    "toaster": (1.378, 0.002, 0.0254),
    "toss": (0.996, 0.0312, -0.0527),
    "whisk": (1.553, -0.0195, 0.0059),
}
LAST = kit.FRAMES - 1


# --- shared ---------------------------------------------------------------------------------------

def stage(target, distance, elevation=30, azimuth=-14, light=1.0):
    scene = kit.setup(kit.SIDE, kit.SIDE, 64, hdr, look="AgX - Punchy")
    scene.cycles.transparent_max_bounces = 64  # steam is many clear layers
    s = distance  # the lights keep their angle and strength whatever the size of the thing
    kit.area_light((-0.55 * s, -0.40 * s, 0.75 * s), 0.40 * s, 6.2 * s * s * light, (1, 0.95, 0.88), target)
    kit.area_light((0.55 * s, 0.45 * s, 0.45 * s), 0.28 * s, 4.6 * s * s * light, (1, 0.78, 0.52), target)
    kit.aim(kit.camera(85, 22), target, distance, elevation, azimuth)
    return scene


def shoot(scene, folder, name, frame):
    zoom, x, y = FIT.get(name, (1, 0, 0))
    lens = scene.camera.data
    lens.lens, lens.shift_x, lens.shift_y = 85 * zoom, x * zoom, y * zoom
    kit.shoot(scene, folder, name, frame)


def see_through(mat, power, color, alpha):
    """Emission over a clear background without any grain: what is behind is dimmed, not hit or missed."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    left, clear, shine, both, end = (nodes.new(n) for n in ("ShaderNodeMath", "ShaderNodeBsdfTransparent", "ShaderNodeEmission", "ShaderNodeAddShader", "ShaderNodeOutputMaterial"))
    strength = nodes.new("ShaderNodeMath")
    left.operation, left.inputs[0].default_value, left.use_clamp = "SUBTRACT", 1.0, True
    strength.operation, strength.inputs[1].default_value = "MULTIPLY", power
    links.new(alpha, left.inputs[1])
    links.new(left.outputs[0], clear.inputs[0])
    links.new(alpha, strength.inputs[0])
    links.new(strength.outputs[0], shine.inputs[1])
    if isinstance(color, tuple):
        shine.inputs[0].default_value = (*color, 1)
    else:
        links.new(color, shine.inputs[0])
    links.new(clear.outputs[0], both.inputs[0])
    links.new(shine.outputs[0], both.inputs[1])
    links.new(both.outputs[0], end.inputs[0])


def thin_glass(tint=(0.90, 0.95, 0.95), shine=0.55, least=0.035):
    """A wall of glass: clear from the front, bright towards its edges."""
    mat = bpy.data.materials.new("thin glass")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    face, curve_, level, clear, gloss, mix, end = (nodes.new(n) for n in ("ShaderNodeLayerWeight", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeBsdfTransparent", "ShaderNodeBsdfGlossy", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    face.inputs[0].default_value = 0.5
    curve_.operation, curve_.inputs[1].default_value = "POWER", 3.0
    level.operation, level.inputs[1].default_value = "MULTIPLY_ADD", shine
    level.inputs[2].default_value = least
    clear.inputs[0].default_value = (*tint, 1)
    gloss.inputs["Roughness"].default_value = 0.10
    links.new(face.outputs["Facing"], curve_.inputs[0])
    links.new(curve_.outputs[0], level.inputs[0])
    links.new(level.outputs[0], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(gloss.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], end.inputs[0])
    return mat


def brass(scale=70, **more):
    return kit.brass(scale=scale, **more)


def smooth_brass():
    return kit.material("trim", (0.86, 0.56, 0.21), Metallic=1.0, Roughness=0.16)


def steel(rough=0.2):
    return kit.material("steel", (0.90, 0.90, 0.89), Metallic=1.0, Roughness=rough)


def iron():
    return kit.material("iron", (0.030, 0.029, 0.031), Roughness=0.34, Metallic=0.5, Coat_Weight=0.25, Coat_Roughness=0.25)


def wood(light=(0.44, 0.22, 0.085), dark=(0.20, 0.085, 0.028), along=(1, 14, 14)):
    mat = kit.material("wood", light, Roughness=0.42, Coat_Weight=0.15)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord, scale, noise, mix = (nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeTexNoise", "ShaderNodeMix"))
    scale.inputs["Scale"].default_value = along
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 14, 7
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*dark, 1), (*light, 1)
    sharp = nodes.new("ShaderNodeMapRange")
    sharp.inputs[1].default_value, sharp.inputs[2].default_value = 0.36, 0.62
    links.new(coord.outputs["Object"], scale.inputs[0])
    links.new(scale.outputs[0], noise.inputs["Vector"])
    links.new(noise.outputs[0], sharp.inputs[0])
    links.new(sharp.outputs[0], mix.inputs[0])
    links.new(mix.outputs[2], nodes["Principled BSDF"].inputs["Base Color"])
    return mat


def glow(color, power):
    mat = kit.material("glow", (0, 0, 0))
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (*color, 1), power
    return mat


def move(obj, points):
    obj.data.vertices.foreach_set("co", np.asarray(points, np.float32).ravel())
    obj.data.update()


def tube(path, radii, mat, sides=20, flat=1.0):
    """A swept rod. `radii` can change along the way; `flat` squashes it vertically."""
    path = np.asarray(path, float)
    radii = np.broadcast_to(radii, len(path))
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1)[:, None]
    up = np.array([0, 0, 1.0]) if abs(along[:, 2]).max() < 0.95 else np.array([0, 1.0, 0.05])
    side = np.cross(along, up)
    side /= np.linalg.norm(side, axis=1)[:, None]
    normal = np.cross(side, along)
    a = np.arange(sides) / sides * TAU
    verts = (path[:, None] + radii[:, None, None] * (np.cos(a)[None, :, None] * side[:, None] + flat * np.sin(a)[None, :, None] * normal[:, None])).reshape(-1, 3)
    n = len(path)
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(n - 1) for k in range(sides)]
    faces += [tuple(range(sides))[::-1], tuple((n - 1) * sides + k for k in range(sides))]
    return kit.mesh_object("tube", verts, faces, mat)


def curve(*points, n=40):
    """A smooth path through a few points."""
    p = np.array([points[0], *points, points[-1]], float)
    out = []
    parts = len(points) - 1
    for i in range(parts):
        a, b, c, d = p[i], p[i + 1], p[i + 2], p[i + 3]
        for t in np.linspace(0, 1, n // parts, endpoint=i == parts - 1):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def turned(profile, mat, segments=192):
    """Like `lathe`, with a flowing line instead of straight stretches."""
    line = curve(*[(x, 0, z) for x, z in profile], n=8 * (len(profile) - 1))
    return kit.lathe([(max(x, 0.0001), z) for x, _, z in line], mat, segments)


def box(center, size, mat, round_=0.006, segments=5):
    x, y, z = np.array(size) / 2
    verts = [(sx * x, sy * y, sz * z) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    obj = kit.mesh_object("box", verts, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat)
    obj.location = center
    if round_:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method = round_, segments, "NONE"
        obj.modifiers.new("normal", "WEIGHTED_NORMAL")
    return obj


def ball(center, radius, mat, squash=1.0):
    obj = kit.lathe([(max(radius * math.sin(a), 1e-5), -radius * squash * math.cos(a)) for a in np.linspace(0, math.pi, 24)], mat, 40)
    obj.location = center
    return obj


def noise(x, y, seed=0, scale=1.0):
    """Smooth, from -1 to 1 or so."""
    rng = np.random.default_rng(seed)
    total = 0
    for _ in range(9):
        a, f, p = rng.uniform(0, TAU), rng.uniform(0.5, 1.7) * scale, rng.uniform(0, TAU)
        total = total + np.sin((x * math.cos(a) + y * math.sin(a)) * f + p)
    return total / 4


def group(*objects):
    root = kit.link(bpy.data.objects.new("group", None))
    for obj in objects:
        obj.parent = root
    return root


def engrave(radius, z, mat, count=48, size=0.0026):
    """A row of beads, as on the rim of a good thali."""
    shape = kit.blobs(count, np.random.default_rng(0), (size, size, size * 0.8), jitter=0, u=10, v=8)
    a = np.arange(count) / count * TAU
    verts = shape[0] + np.stack([radius * np.cos(a), radius * np.sin(a), np.full(count, z)], -1)[:, None]
    per = shape[0].shape[1]
    return kit.mesh_object("beads", verts.reshape(-1, 3), [tuple(i * per + f for f in face) for i in range(count) for face in shape[1]], mat)


class Steam:
    """Soft puffs that rise, widen and thin out. They are see-through in the middle of nothing, so they read on any page."""

    def __init__(self, at, count=13, height=0.16, width=0.03, spread=0.03, strength=0.26, seed=4, cycles=2, push=(0, 0)):
        rng = np.random.default_rng(seed)
        self.at, self.height, self.width, self.cycles, self.push = np.array(at), height, width, cycles, push
        self.phase = (np.arange(count) + rng.uniform(0, 0.6, count)) / count
        self.off, self.turn = rng.normal(0, spread, (count, 2)), rng.uniform(0, TAU, count)
        self.puffs = []
        for _ in range(count):
            mat = bpy.data.materials.new("steam")
            mat.use_nodes = True
            nodes, links = mat.node_tree.nodes, mat.node_tree.links
            nodes.clear()
            face, curve_, level = nodes.new("ShaderNodeLayerWeight"), nodes.new("ShaderNodeMath"), nodes.new("ShaderNodeMath")
            face.inputs[0].default_value = 0.5
            flip = nodes.new("ShaderNodeMath")
            flip.operation, flip.inputs[0].default_value = "SUBTRACT", 1.0
            curve_.operation, curve_.inputs[1].default_value = "POWER", 2.6
            level.operation = "MULTIPLY"
            links.new(face.outputs["Facing"], flip.inputs[1])
            links.new(flip.outputs[0], curve_.inputs[0])
            links.new(curve_.outputs[0], level.inputs[0])
            see_through(mat, 1.7, (0.86, 0.90, 0.96), level.outputs[0])
            puff = ball((0, 0, 0), 1.0, mat)
            puff.visible_shadow = puff.visible_glossy = puff.visible_diffuse = False
            self.puffs.append((puff, level.inputs[1]))
        self.strength = strength

    def place(self, t, amount=1.0):
        for n, (puff, level) in enumerate(self.puffs):
            f = (self.phase[n] + t * self.cycles) % 1
            rise = f ** 0.85
            x = self.at[0] + self.off[n, 0] * (0.6 + f) + self.width * 0.7 * math.sin(self.turn[n] + f * 5) * f + self.push[0] * f
            y = self.at[1] + self.off[n, 1] * (0.6 + f) + self.push[1] * f
            size = self.width * (0.45 + 1.0 * f)
            puff.location = (x, y, self.at[2] + self.height * rise)
            puff.scale = (size, size, size * 1.45)
            level.default_value = self.strength * amount * math.sin(math.pi * min(f * 1.02, 1)) ** 1.2


class Pool:
    """A round surface of liquid whose height is any function of x and y."""

    def __init__(self, bowl, mat, level):
        self.surface = kit.Surface(bowl, mat, 110, 150)
        self.level = level
        r = self.surface.u * bowl.inner(level)
        self.x, self.y = r * np.cos(self.surface.a), r * np.sin(self.surface.a)

    def place(self, extra=0.0, level=None):
        z = np.broadcast_to((self.level if level is None else level) + extra, self.x.shape)
        move(self.surface.object, np.stack([self.x, self.y, z], -1))


class Bubbles:
    """Domes that swell on a surface, pop, and come up elsewhere. The cycle closes."""

    def __init__(self, count, reach, mat, rng, size=(0.004, 0.011), cycles=2, height=0.62):
        self.at = reach * np.sqrt(rng.random(count))[:, None] * np.stack([np.cos(a := rng.uniform(0, TAU, count)), np.sin(a)], -1)
        self.phase, self.size, self.cycles = rng.random(count), rng.uniform(*size, count), cycles
        self.pieces = kit.Pieces(kit.blobs(count, rng, (2, 2, 2 * height), jitter=0.05, u=20, v=14), mat, rng, np.zeros((count, 3)), flat=0)
        self.pieces.angles[:] = 0
        self.pieces.spin[:] = 0

    def place(self, t, level):
        f = (self.phase + t * self.cycles) % 1
        grown = np.where(f < 0.86, np.minimum(f / 0.5, 1) ** 0.6, np.maximum(1 - (f - 0.86) / 0.05, 0))
        points = np.column_stack([self.at, np.full(len(f), level) - self.size * 0.1 + 0 * f])
        self.pieces.place(points, None, self.size * grown + 1e-6)


def spoon(flat=False):
    """The wooden spoon. `put(tip, direction)` moves it."""
    bpy.ops.import_scene.gltf(filepath=spoon_file)
    obj = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    points = np.array([obj.matrix_world @ v.co for v in obj.data.vertices])
    longest = int(np.argmax(np.ptp(points, axis=0)))
    tip = points.mean(0)
    tip[longest] = points[:, longest].min() + 0.03
    local = points - tip
    axis = np.zeros(3)
    axis[longest] = 1
    local[:, longest] = np.where(local[:, longest] > 0, local[:, longest] * 0.80, local[:, longest])
    obj.parent = None
    move(obj, local)
    obj.data.materials.clear()
    obj.data.materials.append(wood((0.50, 0.23, 0.075), (0.25, 0.095, 0.028), tuple(1 if k == longest else 14 for k in range(3))))

    def put(at, towards):
        obj.matrix_world = Matrix.Translation(at) @ Vector(axis).rotation_difference(Vector(towards).normalized()).to_matrix().to_4x4()
    put.object = obj
    return put


def kadhai(radius=0.130, depth=0.078):
    metal = brass()
    bowl = kit.Bowl(radius, depth, 0.0024, metal)
    kit.handles(bowl, metal)
    trim = smooth_brass()
    for side in (-1, 1):
        for y in (-1, 1):
            ball((side * (radius + 0.0025), y * 0.036, depth - 0.008), 0.0042, trim, 0.8)
    return bowl


def frying_pan(radius=0.125, depth=0.034, body=None, grip=None, angle=-0.22, length=0.17):
    """A non-stick pan with a wooden grip on brass rivets. Returns the bowl and the handle."""
    bowl = kit.Bowl(radius, depth, 0.0032, body or iron(), belly=0.62)
    c, s = math.cos(angle), math.sin(angle)

    def at(r, z):
        return (r * c, r * s, z)
    neck = tube(curve(at(radius - 0.002, depth * 0.72), at(radius + 0.03, depth + 0.004), at(radius + 0.06, depth + 0.013)), 0.0085, smooth_brass(), flat=0.45)
    z = depth + 0.011
    handle = tube(curve(at(radius + 0.045, z), at(radius + 0.09, z + 0.010), at(radius + length, z + 0.022)), np.interp(np.linspace(0, 1, 40), [0, 0.06, 0.5, 0.9, 1], [0.008, 0.0105, 0.0125, 0.0130, 0.0085]), grip or wood(), flat=0.72)
    rivets = [ball(at(radius - 0.004, depth * (0.62 + 0.16 * k)), 0.0034, smooth_brass()) for k in (0, 1)]
    return bowl, [neck, handle, *rivets]


def chunks(count, size, light, dark, rng, rest, gloss=0.28, clear=0.0, scatter=0.10, flat=0.3, name="food", **shape):
    mat = kit.toned(name, light, dark, Roughness=gloss, Subsurface_Weight=scatter, Subsurface_Scale=0.003, Transmission_Weight=clear, Coat_Weight=0.3, Coat_Roughness=0.15)
    shape.setdefault("u", 16)
    shape.setdefault("v", 12)
    return kit.Pieces(kit.blobs(count, rng, size, **shape), mat, rng, rest, flat=flat)


def herbs(count, rng, rest, size=0.009):
    return chunks(count, (size, size * 0.75, size * 0.09), (0.13, 0.40, 0.03), (0.05, 0.22, 0.015), rng, rest, 0.4, name="herb", bend=0.5, jitter=0.4, flat=0.5, u=8, v=6)


def afloat(count, reach, level, rng, apart=0.0, up=0.0):
    """Places on a surface, not on top of each other."""
    points = []
    tries = 0
    while len(points) < count:
        r, a = reach * math.sqrt(rng.random()), rng.uniform(0, TAU)
        p = (r * math.cos(a), r * math.sin(a))
        tries += 1
        if tries > 4000 or all(math.hypot(p[0] - q[0], p[1] - q[1]) > apart for q in points):
            points.append((*p, level + up * rng.uniform(-1, 1)))
    return np.array(points)


def swirl(points, a, at, near=0.032, lift=0.012, push=0.018):
    """What a spoon at `at`, moving round, does to what is in its way."""
    d = np.exp(-(np.hypot(points[:, 0] - at[0], points[:, 1] - at[1]) / near) ** 2)
    moved = points.copy()
    moved[:, 2] += lift * d
    moved[:, :2] += push * d[:, None] * np.array([-math.sin(a), math.cos(a)])
    return moved, d


def stirring(scene, name, step, reach=0.056, depth=0.044, lean=(0.62, 0.10), tall=0.80):
    """One turn of the spoon. `step(t, a, at)` moves the food."""
    put = spoon()

    def frame(index):
        t = index / LAST
        a = TAU * t - 0.6
        at = np.array([reach * math.cos(a), reach * math.sin(a), depth])
        put(at, (lean[0] + 0.12 * math.cos(a), lean[1] + 0.16 * math.sin(a), tall))
        step(t, a, at)
    shoot(scene, out, name, frame)


# --- fire -----------------------------------------------------------------------------------------

def flame(name):
    height = {"low": 0.017, "medium": 0.030, "high": 0.046}[name.split("-")[1]]
    scene = stage((0, 0, 0.020), 0.46, 27)
    metal, black = brass(scale=150, depth=0.0005, color=(0.90, 0.46, 0.10)), kit.material("iron", (0.022, 0.022, 0.024), Roughness=0.42, Metallic=0.7)
    kit.lathe([(0.0001, 0.0195), (0.016, 0.0195), (0.026, 0.0180), (0.032, 0.0145), (0.0330, 0.0120), (0.0001, 0.0120)], metal)
    kit.lathe([(0.0001, 0.012), (0.0345, 0.012), (0.0365, 0.0100), (0.0365, 0.0045), (0.0001, 0.0045)], smooth_brass())
    kit.lathe([(0.0001, 0.0045), (0.050, 0.0045), (0.074, 0.0030), (0.080, 0.0062), (0.083, 0.0060), (0.084, 0.0), (0.0001, 0)], steel(0.28))
    kit.lathe([(0.0820 + 0.0032 * math.cos(a), 0.0062 + 0.0032 * math.sin(a)) for a in np.linspace(0, TAU, 20)], black)
    for k in range(4):
        a = TAU * (k + 0.5) / 4 + 0.12
        path = [(r * math.cos(a), r * math.sin(a), z) for r, z in ((0.086, 0.004), (0.087, 0.022), (0.085, 0.036), (0.078, 0.0420), (0.060, 0.0430), (0.034, 0.0430))]
        tube(curve(*path, n=50), np.interp(np.linspace(0, 1, 50), [0, 0.9, 1], [0.0042, 0.0036, 0.0024]), black)
    kit.area_light((0, 0, 0.05), 0.05, 0.030 * height / 0.03, (0.15, 0.40, 1.0), (0, 0, 0))
    jets, rings, sides = 24, 22, 16
    phase = np.random.default_rng(3).uniform(0, TAU, (jets, 3))
    layers = []
    for scale, low, high, power, solid in ((1.0, (0.004, 0.035, 0.80), (0.010, 0.11, 1.0), 1.25, 0.95), (0.50, (0.02, 0.22, 1.0), (0.16, 0.60, 1.0), 2.0, 0.9)):
        mat = bpy.data.materials.new("flame")
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        tone, mix = nodes.new("ShaderNodeAttribute"), nodes.new("ShaderNodeMix")
        tone.attribute_name, mix.data_type = "tone", "RGBA"
        mix.inputs[6].default_value, mix.inputs[7].default_value = (*low, 1), (*high, 1)
        face, fade, alpha = (nodes.new(n) for n in ("ShaderNodeLayerWeight", "ShaderNodeMapRange", "ShaderNodeMath"))
        face.inputs[0].default_value = 0.42
        fade.inputs[3].default_value, fade.inputs[4].default_value = (0.30 if scale == 1 else 0.55) * solid, solid
        thin = nodes.new("ShaderNodeMapRange")  # nothing left at the tip
        thin.inputs[1].default_value, thin.inputs[2].default_value, thin.inputs[3].default_value, thin.inputs[4].default_value = 0.45, 1.0, 1.0, 0.0
        alpha.operation = "MULTIPLY"
        links.new(tone.outputs["Fac"], mix.inputs[0])
        links.new(face.outputs["Facing"], fade.inputs[0])
        links.new(fade.outputs[0], alpha.inputs[0])
        links.new(tone.outputs["Fac"], thin.inputs[0])
        links.new(thin.outputs[0], alpha.inputs[1])
        see_through(mat, power, mix.outputs[2], alpha.outputs[0])
        faces = [(o + i * sides + k, o + i * sides + (k + 1) % sides, o + (i + 1) * sides + (k + 1) % sides, o + (i + 1) * sides + k)
                 for o in range(0, jets * rings * sides, rings * sides) for i in range(rings - 1) for k in range(sides)]
        obj = kit.mesh_object("jets", np.zeros((jets * rings * sides, 3)), faces, mat)
        tones = obj.data.attributes.new("tone", "FLOAT", "POINT")
        tones.data.foreach_set("value", np.tile(np.repeat(np.linspace(0, 1, rings), sides), jets).astype(np.float32))
        layers.append((scale, obj))
    j, f, b = np.meshgrid(np.arange(jets), np.linspace(0, 1, rings), np.arange(sides) / sides * TAU, indexing="ij")

    def frame(index):
        turn = TAU * index / LAST
        for scale, obj in layers:
            tall = height * scale * (1 + 0.13 * np.sin(turn * 3 + phase[:, 0]) + 0.09 * np.sin(turn * 5 + phase[:, 1]))[j]
            wide = 0.0044 * (height / 0.03) ** 0.3 * scale * np.sin(math.pi * np.minimum(f * 0.80 + 0.17, 1)) ** 0.9 * (1 - 0.25 * f)
            r = 0.036 + 0.019 * np.sin(f * 1.7) * (height / 0.03) ** 0.45 * (0.55 + 0.45 * scale) + 0.0014 * np.sin(turn * 4 + phase[j, 2] + f * 4) * f
            a = TAU * j / jets + 0.028 * f * np.sin(turn * 2 + phase[j, 1] + 3 * f)
            rr, aa = r + wide * np.cos(b), a + wide * np.sin(b) / r
            move(obj, np.stack([rr * np.cos(aa), rr * np.sin(aa), 0.0088 + tall * f], -1))
    shoot(scene, out, name, frame)


# --- stirring -------------------------------------------------------------------------------------

KADHAI = ((0.006, 0, 0.078), 0.93, 35)


def stir_dry(name):
    scene = stage(*KADHAI)
    rng, bowl = np.random.default_rng(5), kadhai()
    foods = []
    for count, size, light, dark, shape in (
            (150, (0.028, 0.024, 0.021), (0.88, 0.44, 0.035), (0.58, 0.19, 0.012), dict(power=0.55, dent=0.06, jitter=0.25)),
            (46, (0.030, 0.024, 0.022), (0.95, 0.70, 0.30), (0.80, 0.42, 0.06), dict(power=0.9, dent=0.30, jitter=0.35, u=30, v=22)),
            (120, (0.0125, 0.0125, 0.0125), (0.13, 0.40, 0.015), (0.06, 0.24, 0.008), dict(jitter=0.1)),
            (80, (0.026, 0.0075, 0.0042), (0.74, 0.07, 0.02), (0.52, 0.03, 0.01), dict(power=0.6, bend=0.4))):
        foods.append(chunks(count, size, light, dark, rng, kit.heap(count, bowl, 0.038, 0.016, rng, floor=0.012, margin=0.013), **shape))
    foods.append(herbs(90, rng, afloat(90, 0.095, 0.054, rng, up=0.004)))
    foods[-1].rest[:, 2] -= 0.9 * foods[-1].rest[:, 0] ** 2 + 0.9 * foods[-1].rest[:, 1] ** 2

    def step(t, a, at):
        for food in foods:
            moved, d = swirl(food.rest, a, at)
            food.place(moved, 0.10 * d, 1.0, bowl)
    stirring(scene, name, step)


def stir_strands(name):
    """Grated carrot, or long-grained rice with a few peas: thousands of thin pieces that ride up over the spoon."""
    scene = stage(*KADHAI)
    rng, bowl = np.random.default_rng(8), kadhai()
    carrot = name == "stir-carrot"
    count = 3800 if carrot else 4600
    shape = kit.shreds(count, rng) if carrot else kit.blobs(count, rng, (0.0125, 0.0027, 0.0025), jitter=0.12, point=0.35, u=10, v=8)
    tones = ((0.93, 0.22, 0.016), (0.68, 0.085, 0.008)) if carrot else ((0.98, 0.90, 0.72), (0.95, 0.72, 0.30))
    mat = kit.toned("strand", *tones, Roughness=0.34, Subsurface_Weight=0.2, Subsurface_Scale=0.002, Coat_Weight=0.4, Coat_Roughness=0.15)
    foods = [kit.Pieces(shape, mat, rng, kit.heap(count, bowl, 0.040, 0.016, rng, floor=0.018, margin=0.008), flat=0.35)]
    if not carrot:
        foods.append(chunks(70, (0.011, 0.011, 0.011), (0.16, 0.44, 0.02), (0.08, 0.28, 0.01), rng, kit.heap(70, bowl, 0.044, 0.016, rng, floor=0.036, margin=0.013), jitter=0.1))

    def step(t, a, at):
        for food in foods:
            moved, d = swirl(food.rest, a, at, 0.030, 0.016, 0.018)
            food.place(moved, 0.5 * d, 1.0, bowl)
    stirring(scene, name, step)


def gravy(name, color, deep, sheen, things, herbs_count=0, gloss=0.12, bubbles=14):
    scene = stage(*KADHAI)
    rng, bowl = np.random.default_rng(len(name)), kadhai()
    level = 0.050
    mat = kit.material("gravy", color, Roughness=gloss, Subsurface_Weight=0.25, Subsurface_Scale=0.004, Coat_Weight=0.7, Coat_Roughness=0.06)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord, grain, mix = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeMix")
    grain.inputs["Scale"].default_value, grain.inputs["Detail"].default_value = 34, 8
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*deep, 1), (*color, 1)
    links.new(coord.outputs["Object"], grain.inputs["Vector"])
    links.new(grain.outputs[0], mix.inputs[0])
    links.new(mix.outputs[2], nodes["Principled BSDF"].inputs["Base Color"])
    pool = Pool(bowl, mat, level)
    foods = [chunks(count, size, light, dark, rng, afloat(count, 0.100, level + sink, rng, apart), name="float", **shape)
             for count, size, light, dark, apart, sink, shape in things]
    if sheen:
        foods.append(chunks(70, (0.012, 0.012, 0.0008), sheen, sheen, rng, afloat(70, 0.112, level + 0.0006, rng, 0.010), 0.04, 0.3, jitter=0.5, flat=0.02, name="oil"))
    if herbs_count:
        foods.append(herbs(herbs_count, rng, afloat(herbs_count, 0.10, level + 0.0035, rng, 0.006)))
    simmer = Bubbles(bubbles, 0.10, mat, rng, (0.003, 0.0075))

    def step(t, a, at):
        d = np.hypot(pool.x - at[0], pool.y - at[1])
        behind = np.arctan2(pool.y, pool.x) - a
        behind = (behind + math.pi) % TAU - math.pi
        r = np.hypot(pool.x, pool.y)
        wake = np.exp(-((r - 0.056) / 0.016) ** 2) * np.where(behind < 0, np.exp(behind * 1.5), np.exp(-behind * 9))
        pool.place(0.006 * np.exp(-(d / 0.022) ** 2) - 0.0055 * wake + 0.0016 * np.sin(r * 210 + behind * 2 - TAU * 2 * t) * np.exp(-((r - 0.056) / 0.04) ** 2) + 0.0009 * noise(pool.x, pool.y, 2, 90))
        for food in foods:
            moved, near = swirl(food.rest, a, at, 0.028, 0.004, 0.014)
            food.place(moved, 0.06 * near, 1.0, None)
        simmer.place(t, level)
    stirring(scene, name, step, depth=0.052)


def stir_curry(name):
    gravy(name, (0.66, 0.075, 0.006), (0.36, 0.022, 0.003), (0.90, 0.16, 0.006), [
        (26, (0.030, 0.026, 0.020), (0.90, 0.34, 0.045), (0.64, 0.12, 0.010), 0.030, 0.001, dict(power=0.5, dent=0.08, jitter=0.2)),
        (9, (0.026, 0.007, 0.006), (0.16, 0.44, 0.04), (0.10, 0.30, 0.02), 0.03, 0.004, dict(point=0.6, bend=0.3))], herbs_count=44)


def stir_green(name):
    gravy(name, (0.065, 0.20, 0.010), (0.020, 0.085, 0.004), (0.45, 0.50, 0.05), [
        (24, (0.026, 0.026, 0.020), (0.98, 0.84, 0.58), (0.90, 0.60, 0.24), 0.034, 0.002, dict(power=0.28, jitter=0.12, dent=0.03)),
        (5, (0.030, 0.0068, 0.0060), (0.70, 0.05, 0.015), (0.48, 0.02, 0.01), 0.05, 0.005, dict(point=0.6, bend=0.35))], gloss=0.2)


def stir_white(name):
    gravy(name, (0.97, 0.87, 0.64), (0.92, 0.76, 0.48), None, [
        (26, (0.020, 0.0115, 0.0060), (0.96, 0.80, 0.52), (0.84, 0.56, 0.26), 0.020, 0.002, dict(point=0.45, jitter=0.2)),
        (30, (0.013, 0.0070, 0.0055), (0.42, 0.56, 0.10), (0.26, 0.36, 0.06), 0.016, 0.002, dict(dent=0.06)),
        (14, (0.013, 0.010, 0.009), (0.42, 0.12, 0.03), (0.24, 0.05, 0.015), 0.022, 0.002, dict(dent=0.12)),
        (70, (0.013, 0.0009, 0.0009), (0.86, 0.12, 0.01), (0.66, 0.05, 0.01), 0.008, 0.0012, dict(bend=0.5, u=8, v=6))], gloss=0.14)


def fry_onions(name):
    scene = stage((0.048, 0, 0.076), 1.22, 35)
    rng = np.random.default_rng(6)
    bowl, _ = frying_pan(0.132, 0.036)
    foods = [chunks(n, (0.034, 0.0064, 0.0040), light, dark, rng, kit.heap(n, bowl, 0.011, 0.012, rng, floor=0.006, margin=0.018), 0.18, 0.15, name="onion", power=0.8, bend=b, jitter=0.35, flat=0.35)
             for n, light, dark, b in ((190, (0.88, 0.42, 0.065), (0.55, 0.16, 0.012), 0.7), (80, (0.95, 0.66, 0.26), (0.80, 0.36, 0.06), -0.6), (40, (0.50, 0.17, 0.03), (0.32, 0.08, 0.015), 0.8))]
    foam = Bubbles(60, 0.092, kit.material("oil", (0.98, 0.70, 0.22), Roughness=0.03, Transmission_Weight=0.8), rng, (0.0016, 0.0036), 3)
    steam = Steam((0, 0, 0.05), 9, 0.10, 0.028, 0.03, 0.16)

    def step(t, a, at):
        for food in foods:
            moved, d = swirl(food.rest, a, at, 0.036, 0.013, 0.02)
            food.place(moved, 0.10 * d, 1.0, bowl)
        foam.place(t, 0.0065)
        steam.place(t)
    stirring(scene, name, step, reach=0.050, depth=0.022, lean=(0.40, 0.42), tall=0.80)


def toss(name):
    scene = stage((0.066, 0, 0.098), 1.20, 24)
    rng = np.random.default_rng(6)
    bowl, rest_ = frying_pan(0.130, 0.036)
    pan = group(bowl.object, *rest_)
    foods = []
    for n, size, light, dark, shape in (
            (34, (0.030, 0.014, 0.0055), (0.88, 0.06, 0.018), (0.66, 0.025, 0.01), dict(power=0.6, bend=0.35)),
            (30, (0.030, 0.014, 0.0055), (0.98, 0.64, 0.03), (0.92, 0.46, 0.01), dict(power=0.6, bend=0.35)),
            (36, (0.024, 0.023, 0.020), (0.16, 0.42, 0.035), (0.08, 0.26, 0.015), dict(dent=0.34, jitter=0.2, u=24, v=18)),
            (30, (0.022, 0.022, 0.0060), (0.96, 0.40, 0.035), (0.90, 0.28, 0.015), dict(power=0.7, jitter=0.12)),
            (24, (0.022, 0.020, 0.016), (0.98, 0.82, 0.54), (0.90, 0.56, 0.20), dict(power=0.3, jitter=0.12))):
        rest = kit.heap(n, bowl, 0.018, 0.016, rng, floor=0.010, margin=0.016)
        foods.append((chunks(n, size, light, dark, rng, rest, 0.2, **shape), rng.uniform(0.055, 0.145, n), rng.uniform(0, 0.16, n)))

    def frame(index):
        t = index / LAST
        tilt = 0.20 * math.sin(math.pi * kit.ease(t, 0.0, 0.36)) - 0.05 * math.sin(math.pi * kit.ease(t, 0.72, 1.0))
        pan.rotation_euler = (0, -tilt, 0)
        pan.location = (0.016 * math.sin(TAU * t), 0, 0.020 * math.sin(math.pi * kit.ease(t, 0.0, 0.5)))
        for food, high, late in foods:
            u = np.clip((t - 0.10 - late) / 0.66, 0, 1)
            moved = food.rest.copy()
            moved[:, 2] += high * 4 * u * (1 - u) + 0.018 * math.sin(math.pi * kit.ease(t, 0.0, 0.5)) * (u <= 0) - moved[:, 0] * -math.sin(tilt) * (u <= 0)
            moved[:, 0] -= 0.050 * np.sin(math.pi * u) * (food.rest[:, 0] / 0.12 + 0.3)
            moved[:, :2] *= (1 + 0.30 * np.sin(math.pi * u))[:, None]
            food.place(moved, np.where((u > 0) & (u < 1), np.sin(math.pi * u) * 0.35, 0), 1.0, None)
    shoot(scene, out, name, frame)


# --- pots -----------------------------------------------------------------------------------------

def water():
    return kit.material("water", (0.40, 0.70, 0.84), Roughness=0.04, Transmission_Weight=0.35, IOR=1.33, Coat_Weight=1.0)


def boil(name):
    scene = stage((0, 0, 0.108), 1.00, 31)
    rng, metal, trim = np.random.default_rng(2), brass(), smooth_brass()
    radius, depth = 0.100, 0.105
    wall = [(0.0001, 0), (0.070, 0), (0.094, 0.008), (0.104, 0.030), (0.103, 0.070), (0.0965, 0.092), (0.098, 0.100), (0.112, 0.106), (0.1135, 0.1085), (0.112, 0.110), (0.098, 0.1055), (0.0935, 0.098), (0.094, 0.092), (0.1005, 0.070), (0.1015, 0.030), (0.092, 0.011), (0.0001, 0.004)]
    turned(wall, metal)
    engrave(0.1045, 0.050, trim, 56, 0.0042)
    for side in (-1, 1):
        ring = [(side * (0.103 + 0.026 * math.sin(a)), 0.026 * math.cos(a), 0.078 + 0.010 * math.sin(a)) for a in np.linspace(0, math.pi, 30)]
        tube(ring, 0.0046, trim)
    vessel = type("Pot", (), {"inner": staticmethod(lambda z: 0.0955)})
    pool = Pool(vessel, water(), 0.086)
    clear = kit.material("bubble", (0.86, 0.95, 0.98), Roughness=0.02, Transmission_Weight=0.65, Coat_Weight=1.0)
    big, small = Bubbles(54, 0.083, clear, rng, (0.006, 0.0135), 2), Bubbles(90, 0.090, clear, rng, (0.002, 0.005), 3)
    steam = Steam((0, 0, 0.098), 16, 0.125, 0.036, 0.034, 0.30)

    def frame(index):
        t = index / LAST
        z = sum(0.0026 * np.sin(pool.x * fx + pool.y * fy + p) * math.sin(TAU * k * t + p * 2) for fx, fy, p, k in ((90, 30, 0.3, 3), (-40, 110, 2, 4), (130, -70, 4, 5), (60, 140, 1, 3)))
        pool.place(z)
        big.place(t, 0.087)
        small.place(t, 0.087)
        steam.place(t)
    shoot(scene, out, name, frame)


def simmer(name):
    scene = stage((0.004, 0, 0.088), 1.06, 32)
    rng, bowl = np.random.default_rng(9), kadhai()
    color = (0.84, 0.30, 0.010)
    mat = kit.material("dal", color, Roughness=0.16, Subsurface_Weight=0.3, Subsurface_Scale=0.004, Coat_Weight=0.6, Coat_Roughness=0.06)
    pool = Pool(bowl, mat, 0.052)
    bubbles = Bubbles(46, 0.104, mat, rng, (0.003, 0.0095), 2)
    floats = [chunks(90, (0.0085, 0.0082, 0.0046), (0.95, 0.46, 0.03), (0.78, 0.28, 0.01), rng, afloat(90, 0.11, 0.0525, rng, 0.006), jitter=0.15),
              chunks(8, (0.036, 0.0080, 0.0070), (0.66, 0.035, 0.012), (0.42, 0.015, 0.008), rng, afloat(8, 0.085, 0.055, rng, 0.05), 0.15, point=0.6, bend=0.35, jitter=0.1),
              herbs(46, rng, afloat(46, 0.10, 0.0555, rng, 0.008))]
    steam = Steam((0, 0, 0.066), 13, 0.115, 0.036, 0.036, 0.24)

    def frame(index):
        t = index / LAST
        pool.place(0.0011 * np.sin(pool.x * 80 + 1) * math.sin(TAU * 2 * t) + 0.0011 * np.sin(pool.y * 95) * math.sin(TAU * 3 * t + 1) + 0.0007 * noise(pool.x, pool.y, 4, 90))
        bubbles.place(t, 0.0525)
        for n, food in enumerate(floats):
            moved = food.rest.copy()
            moved[:, 2] += 0.0013 * np.sin(TAU * 2 * t + np.arange(len(moved)))
            food.place(moved)
        steam.place(t)
    shoot(scene, out, name, frame)


def samosa(mat, size=0.040):
    """Three fat sides, with a pinched seam."""
    corners = [Vector((math.cos(a) * size * 0.60, math.sin(a) * size * 0.60, 0)) for a in (math.pi / 2, math.pi * 7 / 6, math.pi * 11 / 6)] + [Vector((0, 0, size * 0.80))]
    obj = kit.mesh_object("samosa", corners, [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)], mat)
    edge = obj.modifiers.new("edge", "BEVEL")
    edge.width, edge.segments, edge.limit_method = size * 0.10, 6, "NONE"
    fine = obj.modifiers.new("fine", "REMESH")
    fine.mode, fine.voxel_size, fine.use_smooth_shade = "VOXEL", size * 0.018, True
    soft = obj.modifiers.new("soft", "SMOOTH")
    soft.factor, soft.iterations = 0.5, 6
    crisp = bpy.data.textures.new("crisp", "CLOUDS")
    crisp.noise_scale = 0.011
    rough = obj.modifiers.new("rough", "DISPLACE")
    rough.texture, rough.strength = crisp, 0.0030
    return obj


def crust(light, dark, scale=60, gloss=0.38):
    mat = kit.material("crust", light, Roughness=gloss, Coat_Weight=0.2)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord, spots, ramp, mix = (nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeTexNoise", "ShaderNodeMapRange", "ShaderNodeMix"))
    spots.inputs["Scale"].default_value, spots.inputs["Detail"].default_value = scale, 6
    ramp.inputs[1].default_value, ramp.inputs[2].default_value = 0.40, 0.68
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*light, 1), (*dark, 1)
    links.new(coord.outputs["Object"], spots.inputs["Vector"])
    links.new(spots.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], mix.inputs[0])
    links.new(mix.outputs[2], nodes["Principled BSDF"].inputs["Base Color"])
    return mat


def deep_fry(name):
    scene = stage(*KADHAI)
    rng, bowl = np.random.default_rng(12), kadhai()
    oil = kit.material("oil", (0.88, 0.34, 0.012), Roughness=0.04, Transmission_Weight=0.25, Coat_Weight=1.0, IOR=1.47)
    pool = Pool(bowl, oil, 0.054)
    golden = crust((0.68, 0.235, 0.012), (0.30, 0.070, 0.004))
    places = [(0.0, 0.052, 0.2), (-0.060, 0.012, 1.4), (0.058, 0.012, 2.9), (-0.030, -0.050, 4.0), (0.034, -0.052, 5.2)]
    pieces = [samosa(golden, 0.070) for _ in places]
    foam = kit.material("foam", (1.0, 0.62, 0.12), Roughness=0.06, Transmission_Weight=0.15, Coat_Weight=1.0)
    around = []
    for x, y, _ in places:
        fizz = Bubbles(52, 1, foam, rng, (0.0015, 0.0046), 3)
        a, r = rng.uniform(0, TAU, 52), rng.normal(0.033, 0.0045, 52)
        fizz.at = np.stack([x + r * np.cos(a), y + r * np.sin(a)], -1)
        around.append(fizz)
    around.append(Bubbles(50, 0.11, foam, rng, (0.0012, 0.0035), 3))

    def frame(index):
        t = index / LAST
        pool.place(0.0009 * np.sin(pool.x * 120) * math.sin(TAU * 4 * t) + 0.0009 * np.sin(pool.y * 100 + 1) * math.sin(TAU * 3 * t + 1))
        for (x, y, turn), piece in zip(places, pieces):
            piece.location = (x + 0.002 * math.sin(TAU * t + turn), y, 0.0450 + 0.0032 * math.sin(TAU * 2 * t + turn))
            piece.rotation_euler = (0.16 * math.sin(TAU * 2 * t + turn), 0.14 * math.cos(TAU * t + turn), turn)
        for fizz in around:
            fizz.place(t, 0.0545)
    shoot(scene, out, name, frame)


def temper(name):
    scene = stage((0.058, -0.010, 0.048), 0.66, 34)
    rng = np.random.default_rng(1)
    metal = brass(scale=120, depth=0.0007)
    bowl = kit.Bowl(0.066, 0.034, 0.0022, metal, belly=0.8)
    trim = smooth_brass()
    tube(curve((0.064, -0.010, 0.028), (0.090, -0.018, 0.038), (0.150, -0.036, 0.056), (0.196, -0.050, 0.068)), np.interp(np.linspace(0, 1, 39), [0, 0.1, 0.8, 1], [0.0060, 0.0036, 0.0046, 0.0052]), trim, flat=0.6)
    tube([(0.205 + 0.010 * math.cos(a), -0.053 + 0.001 * math.cos(a), 0.071 + 0.010 * math.sin(a)) for a in np.linspace(0, TAU, 30)], 0.0020, trim)
    pool = Pool(bowl, kit.material("oil", (0.88, 0.36, 0.015), Roughness=0.03, Transmission_Weight=0.1, Coat_Weight=1.0), 0.019)
    seeds = chunks(260, (0.0062, 0.0021, 0.0021), (0.46, 0.25, 0.08), (0.22, 0.10, 0.03), rng, afloat(260, 0.052, 0.0205, rng, 0.0025), jitter=0.2, point=0.3, flat=0.2)
    mustard = chunks(120, (0.0030,) * 3, (0.10, 0.05, 0.03), (0.04, 0.02, 0.015), rng, afloat(120, 0.052, 0.0215, rng, 0.003), jitter=0.1)
    chilli = chunks(4, (0.042, 0.0100, 0.0088), (0.66, 0.030, 0.010), (0.44, 0.012, 0.006), rng, afloat(4, 0.034, 0.0245, rng, 0.032), 0.14, point=0.65, bend=0.35, jitter=0.08, flat=0.12)
    leaves = chunks(11, (0.021, 0.0105, 0.0009), (0.10, 0.34, 0.03), (0.04, 0.20, 0.015), rng, afloat(11, 0.046, 0.0250, rng, 0.015), 0.3, point=0.5, bend=0.3, flat=0.25)
    foam = Bubbles(90, 0.054, kit.material("foam", (1, 0.60, 0.12), Roughness=0.05, Transmission_Weight=0.15), rng, (0.0010, 0.0030), 3)
    steam = Steam((0, 0, 0.04), 10, 0.080, 0.020, 0.018, 0.20)
    hop = [(food, rng.random(food.n), np.where(rng.random(food.n) < share, rng.uniform(0.012, 0.042, food.n), 0), rng.normal(0, 0.012, (food.n, 2)))
           for food, share in ((seeds, 0.13), (mustard, 0.28), (chilli, 0), (leaves, 0))]

    def frame(index):
        t = index / LAST
        pool.place(0.0006 * np.sin(pool.x * 200) * math.sin(TAU * 4 * t))
        for food, phase, high, off in hop:
            u = np.clip(((phase + 2 * t) % 1) / 0.42, 0, 1)
            moved = food.rest.copy()
            up = 4 * u * (1 - u)
            moved[:, 2] += high * up + 0.0006 * np.sin(TAU * (3 * t + phase))
            moved[:, :2] += off * (up * (high > 0))[:, None] * 0.6
            food.place(moved, up * 0.2 * (high > 0))
        foam.place(t, 0.0195)
        steam.place(t)
    shoot(scene, out, name, frame)


def lid(name):
    scene = stage((0.008, 0, 0.096), 1.08, 28)
    rng, bowl = np.random.default_rng(8), kadhai()
    foods = [chunks(170, (0.025, 0.021, 0.018), (0.92, 0.52, 0.10), (0.62, 0.22, 0.03), rng, kit.heap(170, bowl, 0.040, 0.014, rng, floor=0.012, margin=0.014), power=0.55, dent=0.08),
             chunks(90, (0.0115,) * 3, (0.24, 0.52, 0.04), (0.14, 0.36, 0.02), rng, kit.heap(90, bowl, 0.042, 0.014, rng, floor=0.02, margin=0.012))]
    for food in foods:
        food.place(food.rest, inside=bowl)
    cover = [kit.lathe([(0.0001, 0.0)] + [(0.1365, 0.0), (0.1385, 0.0022), (0.1365, 0.0050), (0.129, 0.0065)] + [(0.129 * math.cos(a), 0.0065 + 0.034 * math.sin(a)) for a in np.linspace(0.05, 1.50, 34)] + [(0.0001, 0.0405)], brass(color=(0.86, 0.60, 0.26))),
             kit.lathe([(0.0001, 0.040), (0.020, 0.040), (0.021, 0.042), (0.012, 0.0440), (0.0075, 0.048), (0.0130, 0.054), (0.0165, 0.061), (0.0135, 0.068), (0.006, 0.0715), (0.0045, 0.075), (0.0001, 0.077)], smooth_brass()),
             engrave(0.094, 0.0300, smooth_brass(), 40, 0.0046)]
    root = group(*cover)
    steam = Steam((0, 0, 0.07), 10, 0.10, 0.034, 0.034, 0.22, cycles=1)

    def frame(index):
        t = index / LAST
        down = kit.ease(t, 0.10, 0.66)
        knock = 0.004 * math.exp(-max(t - 0.66, 0) * 14) * abs(math.sin(max(t - 0.66, 0) * 30))
        root.location = (0.115 * (1 - down), 0, 0.082 + 0.085 * (1 - down) ** 0.8 + (knock if t > 0.66 else 0))
        root.rotation_euler = (0, 0.55 * (1 - down), 0)
        steam.place(t, 1 - kit.ease(t, 0.35, 0.66))
    shoot(scene, out, name, frame)


def pressure_cooker(name):
    scene = stage((0.034, -0.004, 0.102), 1.12, 24)
    shine, black, trim = steel(0.26), kit.material("bakelite", (0.022, 0.020, 0.020), Roughness=0.26, Coat_Weight=0.5), smooth_brass()
    kit.lathe([(0.0001, 0), (0.082, 0), (0.092, 0.004), (0.096, 0.014), (0.097, 0.085), (0.0985, 0.092), (0.104, 0.095), (0.104, 0.099), (0.098, 0.1015), (0.0001, 0.1015)], shine)
    kit.lathe([(0.0972, 0.018), (0.0986, 0.0195), (0.0986, 0.0235), (0.0972, 0.025)], trim)
    kit.lathe([(0.1005, 0.0995), (0.1035, 0.1020), (0.1030, 0.1060), (0.096, 0.1085), (0.082, 0.1130), (0.050, 0.1215), (0.030, 0.1245), (0.0001, 0.1250)], shine)
    # two handles, one on the body and one on the lid
    for z, gap in ((0.090, 0.0), (0.106, 0.0)):
        tube(curve((0.090, -0.012, z), (0.125, -0.020, z + 0.002), (0.175, -0.034, z + 0.004), (0.222, -0.046, z + 0.003)), np.interp(np.linspace(0, 1, 39), [0, 0.15, 0.7, 0.95, 1], [0.0085, 0.0100, 0.0115, 0.0105, 0.006]), black, flat=0.62)
    tube(np.linspace((-0.092, 0, 0.086), (-0.128, 0, 0.088), 20), np.interp(np.linspace(0, 1, 20), [0, 0.8, 1], [0.015, 0.014, 0.007]), black, flat=0.5)
    ball((0.130, -0.026, 0.1140), 0.004, trim)
    kit.lathe([(0.0001, 0.124), (0.0120, 0.124), (0.0125, 0.127), (0.0060, 0.129), (0.0052, 0.139), (0.0001, 0.139)], trim)
    weight = kit.lathe([(0.0001, 0.0), (0.0105, 0.0), (0.0125, 0.002), (0.0125, 0.017), (0.0105, 0.0195), (0.0070, 0.0205), (0.0062, 0.0245), (0.0085, 0.0275), (0.0065, 0.0315), (0.0001, 0.0325)], kit.material("weight", (0.50, 0.49, 0.48), Metallic=1.0, Roughness=0.26))
    ball((-0.042, -0.030, 0.1195), 0.0070, kit.material("safety", (0.62, 0.02, 0.012), Roughness=0.3), 0.6)
    jets = [Steam((0, 0, 0.143), 13, 0.052, 0.018, 0.003, 0.34, 4, 3, (side * 0.058, 0)) for side in (-1, 1)]

    def frame(index):
        t = index / LAST
        weight.location = (0.0012 * math.sin(TAU * 9 * t), 0, 0.1335 + 0.0030 * abs(math.sin(TAU * 4 * t)))
        weight.rotation_euler = (0.07 * math.sin(TAU * 7 * t), 0.10 * math.sin(TAU * 5 * t), TAU * t)
        for jet in jets:
            jet.place(t)
    shoot(scene, out, name, frame)


# --- breads ---------------------------------------------------------------------------------------

class Disc:
    """Something flat and cooked: its outline, height and browning can all change."""

    def __init__(self, light, dark, gloss=0.5, rings=70, segments=160):
        u, a = np.meshgrid(np.linspace(0, 1, rings), np.arange(segments) / segments * TAU, indexing="ij")
        self.u, self.a = u.ravel(), a.ravel()
        n = rings * segments
        flat = [(i * segments + k, i * segments + (k + 1) % segments, (i + 1) * segments + (k + 1) % segments, (i + 1) * segments + k) for i in range(rings - 1) for k in range(segments)]
        faces = [f[::-1] for f in flat] + [tuple(v + n for v in f) for f in flat]
        edge = (rings - 1) * segments
        faces += [(edge + k, edge + (k + 1) % segments, n + edge + (k + 1) % segments, n + edge + k) for k in range(segments)]
        mat = kit.toned("bread", light, dark, Roughness=gloss, Subsurface_Weight=0.1, Subsurface_Scale=0.003, Coat_Weight=0.12)
        self.object = kit.mesh_object("disc", np.zeros((2 * n, 3)), faces, mat)
        self.tone = self.object.data.attributes.new("tone", "FLOAT", "POINT")

    def place(self, radius, top, bottom, tone):
        x, y = self.u * radius * np.cos(self.a), self.u * radius * np.sin(self.a)
        pinch = np.clip((1 - self.u) / 0.05, 0, 1) ** 0.5
        middle = (top + bottom) / 2
        upper, lower = middle + (top - middle) * pinch, middle + (bottom - middle) * pinch
        move(self.object, np.concatenate([np.stack([x, y, np.broadcast_to(upper, x.shape)], -1), np.stack([x, y, np.broadcast_to(lower, x.shape)], -1)]))
        self.object.data.attributes["tone"].data.foreach_set("value", np.clip(np.concatenate([tone, tone]), 0, 1).astype(np.float32))


def tawa(radius=0.135, angle=-0.22):
    return frying_pan(radius, 0.010, body=iron(), angle=angle, length=0.165)


def dosa(name):
    scene = stage((0.052, 0, 0.030), 1.20, 42)
    tawa(0.142)
    disc = Disc((0.98, 0.78, 0.44), (0.62, 0.19, 0.014), 0.42)
    x, y = disc.u * np.cos(disc.a), disc.u * np.sin(disc.a)
    blotch = 0.5 + 0.5 * noise(x, y, 3, 8)
    lace = np.clip(noise(x, y, 8, 40), 0, 1)
    ladle = [kit.lathe([(0.0001, 0.0)] + [(0.026 * math.sin(a), 0.026 - 0.026 * math.cos(a)) for a in np.linspace(0.1, math.pi / 2, 18)] + [(0.0245, 0.026)] + [(0.0245 * math.sin(a), 0.0262 - 0.0240 * math.cos(a)) for a in np.linspace(math.pi / 2, 0.1, 18)] + [(0.0001, 0.0024)], steel(0.15)),
             tube(curve((0.022, 0.006, 0.026), (0.034, 0.014, 0.060), (0.055, 0.032, 0.125), (0.072, 0.046, 0.170)), 0.0034, steel(0.15)),
             kit.lathe([(0.0001, 0.018), (0.0222, 0.0182)], kit.material("batter", (0.98, 0.82, 0.52), Roughness=0.2))]
    ladle[2].location = (0, 0, 0.004)
    root = group(*ladle)
    steam = Steam((0, 0, 0.02), 9, 0.08, 0.026, 0.05, 0.16, cycles=1)

    def frame(index):
        t = index / LAST
        spread, cooked = kit.ease(t, 0.02, 0.52), kit.ease(t, 0.46, 0.98)
        radius = 0.030 + 0.086 * spread
        ridge = np.sin(disc.u * 44 - disc.a) * (0.0007 + 0.0004 * cooked) * np.clip(disc.u * 8, 0, 1)
        curl = 0.010 * cooked * np.clip((disc.u - 0.90) / 0.10, 0, 1) ** 2 * (0.5 + 0.5 * np.sin(disc.a * 2 + 1))
        disc.place(radius, 0.0070 + ridge + curl + 0.0030 * (1 - spread), 0.0040 + curl,
                   cooked * (0.30 + 0.85 * blotch * (0.35 + 0.65 * disc.u) + 0.45 * np.clip((disc.u - 0.93) / 0.07, 0, 1) + 0.5 * np.maximum(0, np.sin(disc.u * 44 - disc.a)) * 0.5 - 0.25 * lace))
        a, r = TAU * 2.6 * spread, max(radius - 0.026, 0) * min(spread * 1.2, 1)
        gone = kit.ease(t, 0.52, 0.78)
        root.location = (r * math.cos(a) + 0.02 * gone, r * math.sin(a) + 0.05 * gone, 0.0085 + 0.42 * gone)
        for part in ladle:
            part.hide_render = gone > 0.98
        steam.place(t, cooked)
    shoot(scene, out, name, frame)


def roti(name):
    scene = stage((0.052, 0, 0.042), 1.18, 34)
    tawa(0.138)
    disc = Disc((0.94, 0.66, 0.31), (0.26, 0.080, 0.014), 0.62)
    x, y = disc.u * np.cos(disc.a), disc.u * np.sin(disc.a)
    rng = np.random.default_rng(7)
    spots = sum(np.exp(-((np.hypot(x - cx, y - cy)) / s) ** 2) * k for cx, cy, s, k in zip(*(rng.uniform(-0.8, 0.8, (2, 34))), rng.uniform(0.03, 0.10, 34), rng.uniform(0.4, 1.0, 34)))
    steam = Steam((0.03, 0, 0.04), 9, 0.10, 0.026, 0.04, 0.20, cycles=1)

    def frame(index):
        t = index / LAST
        puff, cooked = kit.ease(t, 0.28, 0.80), kit.ease(t, 0.05, 0.85)
        wobble = 0.0016 * math.sin(t * 40) * puff * (1 - kit.ease(t, 0.85, 1))
        lump = noise(x, y, 5, 5) * 0.10 * (1 - 0.6 * puff) + 1
        high = (0.044 * puff + wobble) * np.sqrt(np.clip(1 - disc.u ** 2.6, 0, 1)) * lump
        early = 0.012 * math.sin(math.pi * kit.ease(t, 0.12, 0.42)) * np.exp(-(np.hypot(x - 0.35, y + 0.2) / 0.28) ** 2)
        disc.place(0.112 - 0.005 * puff, 0.0078 + high + early + 0.0004 * noise(x, y, 6, 34), 0.0044 + 0.0035 * puff * disc.u ** 6, cooked * (spots * 1.15 + 0.12 * (0.5 + noise(x, y, 1, 10))))
        steam.place(t, puff)
    shoot(scene, out, name, frame)


def flip(name):
    scene = stage((0.050, 0, 0.098), 1.26, 26)
    bowl, rest = frying_pan(0.132, 0.026)
    pan = group(bowl.object, *rest)
    disc = Disc((0.97, 0.66, 0.25), (0.50, 0.15, 0.012), 0.4)
    x, y = disc.u * np.cos(disc.a), disc.u * np.sin(disc.a)
    disc.place(0.092, 0.0062 + 0.0005 * noise(x, y, 2, 18), -0.0062, 0.20 + 0.80 * np.clip(0.45 + 0.6 * noise(x, y, 3, 9) + 0.8 * noise(x, y, 5, 26), 0, 1) * np.clip(1.15 - disc.u ** 9 * 1.3, 0, 1))
    pat = box((0, 0, 0), (0.024, 0.022, 0.009), kit.material("butter", (1.0, 0.66, 0.10), Roughness=0.2, Subsurface_Weight=0.4, Subsurface_Scale=0.004), 0.003)

    def frame(index):
        t = index / LAST
        tilt = 0.16 * math.sin(math.pi * kit.ease(t, 0, 0.3))
        pan.rotation_euler, pan.location = (0, -tilt, 0), (0, 0, 0.016 * math.sin(math.pi * kit.ease(t, 0, 0.34)))
        u = min(max((t - 0.10) / 0.56, 0), 1)
        disc.object.location = (-0.012 * math.sin(math.pi * u), 0, 0.0125 + 0.15 * 4 * u * (1 - u) + (pan.location.z if u <= 0 else 0) + 0.006 * math.exp(-max(t - 0.66, 0) * 18) * abs(math.sin(max(t - 0.66, 0) * 36)))
        disc.object.rotation_euler = (0, -math.pi * kit.ease(u, 0.0, 1.0) - (tilt if u <= 0 else 0), 0)
        fall = kit.bounce(t, 0.86, 0.02)
        pat.location, pat.rotation_euler = (0.006, -0.004, 0.0232 + fall), (0.04, 0.03, 0.5)
        pat.hide_render = t < 0.70
    shoot(scene, out, name, frame)


def roll(name):
    scene = stage((0, 0, 0.032), 0.98, 36)
    grain, trim = wood((0.62, 0.36, 0.15), (0.40, 0.19, 0.065), (1, 10, 10)), smooth_brass()
    kit.lathe([(0.0001, 0.016), (0.122, 0.016), (0.128, 0.019), (0.133, 0.019), (0.135, 0.016), (0.135, 0.008), (0.131, 0.005), (0.0001, 0.005)], grain)
    engrave(0.1355, 0.0120, trim, 72, 0.0032)
    for k in range(3):
        a = TAU * k / 3 + 0.4
        ball((0.095 * math.cos(a), 0.095 * math.sin(a), 0.003), 0.011, grain, 0.7)
    disc = Disc((0.96, 0.72, 0.39), (0.88, 0.58, 0.26), 0.6)
    x, y = disc.u * np.cos(disc.a), disc.u * np.sin(disc.a)
    pin = turned([(0.0001, -0.150), (0.006, -0.149), (0.0085, -0.142), (0.0070, -0.128), (0.0060, -0.112), (0.0110, -0.104), (0.0150, -0.095), (0.0175, -0.05), (0.0182, 0), (0.0175, 0.05), (0.0150, 0.095), (0.0110, 0.104), (0.0060, 0.112), (0.0070, 0.128), (0.0085, 0.142), (0.006, 0.149), (0.0001, 0.150)], wood((0.26, 0.070, 0.022), (0.095, 0.022, 0.010), (12, 12, 1)), 64)
    bands = [kit.lathe([(0.0152, z - 0.003), (0.0166, z), (0.0152, z + 0.003)], trim, 64) for z in (-0.094, 0.094)]
    root = group(pin, *bands)
    rng = np.random.default_rng(2)
    dust = chunks(260, (0.0024, 0.0024, 0.0010), (1, 0.97, 0.90), (0.95, 0.90, 0.80), rng, afloat(260, 0.120, 0.0166, rng, 0.003), 0.9, u=6, v=5)
    dust.place(dust.rest)

    def frame(index):
        t = index / LAST
        thin = kit.ease(t, 0.0, 0.92)
        thick = 0.016 * (1 - thin) + 0.0030
        travel = math.sin(TAU * 2 * t)
        where = 0.052 * travel
        dent = -0.0022 * (1 - 0.7 * thin) * np.exp(-((y * (0.052 + 0.044 * thin) - where) / 0.012) ** 2)
        disc.place(0.055 + 0.047 * thin, 0.0162 + thick + dent + 0.0004 * noise(x, y, 3, 9), 0.0158, 0.4 + 0.5 * noise(x, y, 4, 12))
        root.matrix_world = Matrix.Translation((0, where, 0.0162 + thick + 0.0172)) @ Matrix.Rotation(0.30, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y") @ Matrix.Rotation(where / 0.018, 4, "Z")
    shoot(scene, out, name, frame)


def knead(name):
    scene = stage((0, 0, 0.044), 0.92, 32)
    metal, trim = brass(), smooth_brass()
    # a parat: the wide, shallow brass tray for dough
    kit.lathe([(0.0001, 0), (0.098, 0), (0.112, 0.006), (0.130, 0.030), (0.136, 0.032), (0.1375, 0.0345), (0.1345, 0.0360), (0.128, 0.0340), (0.109, 0.0100), (0.096, 0.0040), (0.0001, 0.0040)], metal)
    engrave(0.1365, 0.0360, trim, 76, 0.0034)
    n, m = 90, 140
    th, ph = np.meshgrid(np.linspace(0, math.pi, n), np.arange(m) / m * TAU, indexing="ij")
    base = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), -np.cos(th)], -1).reshape(-1, 3)
    faces = [(i * m + k, i * m + (k + 1) % m, (i + 1) * m + (k + 1) % m, (i + 1) * m + k) for i in range(n - 1) for k in range(m)]
    dough = kit.mesh_object("dough", base, faces, kit.material("dough", (0.95, 0.66, 0.31), Roughness=0.5, Subsurface_Weight=0.25, Subsurface_Scale=0.006, Coat_Weight=0.12, Coat_Roughness=0.4))
    rng = np.random.default_rng(3)
    flour = chunks(600, (0.0030, 0.0028, 0.0012), (1, 0.98, 0.93), (0.96, 0.91, 0.82), rng, afloat(600, 0.098, 0.0048, rng, 0.001), 0.95, u=6, v=5)
    flour.place(flour.rest)

    def frame(index):
        t = index / LAST
        a = TAU * t
        press = 0.5 - 0.5 * math.cos(a * 2)  # two pushes a turn
        side = math.copysign(1, math.sin(a) + 1e-9)
        p = base.copy()
        p[:, 2] = np.sign(p[:, 2]) * np.abs(p[:, 2]) ** 0.9
        flat = np.array([0.066 * (1 + 0.20 * press), 0.060 * (1 + 0.06 * press), 0.037 * (1 - 0.24 * press)])
        q = p * flat
        heel = np.exp(-((p[:, 0] - side * 0.42) / 0.34) ** 2 - ((p[:, 1] + 0.10) / 0.42) ** 2)  # where it is pushed
        roll_ = np.exp(-((p[:, 0] + side * 0.30) / 0.20) ** 2) * np.clip(p[:, 2] + 0.2, 0, 1)  # what folds over
        q[:, 2] += press * (-0.020 * heel * (p[:, 2] > 0) + 0.011 * roll_)
        crease = np.exp(-((p[:, 0] + side * 0.02 + 0.12 * np.sin(p[:, 1] * 4)) / 0.055) ** 2) * (p[:, 2] > 0)
        q[:, 2] -= 0.0060 * crease * (0.35 + 0.65 * press)
        q += p * (0.0012 * noise(p[:, 0] * 1.0 + p[:, 2], p[:, 1], 5, 6))[:, None]
        q[:, 2] = np.maximum(q[:, 2] + flat[2] * 0.86, 0) + 0.0046
        move(dough, q)
    shoot(scene, out, name, frame)


# --- machines -------------------------------------------------------------------------------------

def screen_(text, at, size, color, power, turn=(math.pi / 2, 0, 0)):
    data = bpy.data.curves.new("digits", "FONT")
    data.body, data.size, data.align_x, data.align_y, data.extrude = text, size, "CENTER", "CENTER", 0.0002
    obj = kit.link(bpy.data.objects.new("digits", data))
    obj.location, obj.rotation_euler = at, turn
    obj.data.materials.append(glow(color, power))
    return obj


def oven_shell(w, d, h, side_panel, shell, inner, depth=0.012):
    """An open box with a front frame. Returns the middle and size of its window."""
    t = depth
    box((0, 0, t / 2), (w, d, t), shell, 0.004)
    box((0, 0, h - t / 2), (w, d, t), shell, 0.004)
    box((-w / 2 + t / 2, 0, h / 2), (t, d - 0.001, h - 0.001), shell, 0.004)
    right = side_panel + t
    box((w / 2 - right / 2, 0, h / 2), (right, d - 0.001, h - 0.001), shell, 0.004)
    box((0, d / 2 - t / 2, h / 2), (w, t, h), shell, 0.004)
    iw = w - t - right
    cx = -w / 2 + t + iw / 2
    for center, size in (((cx, d / 2 - t - 0.001, h / 2), (iw, 0.002, h)), ((cx, 0, t + 0.001), (iw, d - 0.02, 0.002)), ((cx, 0, h - t - 0.001), (iw, d - 0.02, 0.002)),
                         ((cx - iw / 2 + 0.001, 0, h / 2), (0.002, d - 0.02, h - 0.02)), ((cx + iw / 2 - 0.001, 0, h / 2), (0.002, d - 0.02, h - 0.02))):
        box(center, size, inner, 0)
    return cx, iw


def window(cx, y, z, w, h, tint):
    pane = box((cx, y, z), (w, 0.002, h), tint, 0)
    pane.visible_shadow = False
    return pane


def microwave(name):
    scene = stage((0, -0.02, 0.083), 1.02, 16, -18)
    w, d, h = 0.30, 0.19, 0.166
    shell = kit.material("enamel", (0.60, 0.045, 0.022), Roughness=0.22, Coat_Weight=0.8, Coat_Roughness=0.06)
    trim, black = smooth_brass(), kit.material("panel", (0.018, 0.016, 0.016), Roughness=0.16, Coat_Weight=0.6)
    cx, iw = oven_shell(w, d, h, 0.062, shell, kit.material("inside", (0.74, 0.58, 0.38), Roughness=0.4), 0.014)
    front = -d / 2
    for center, size in (((cx, front - 0.004, h - 0.021), (iw + 0.022, 0.012, 0.020)), ((cx, front - 0.004, 0.021), (iw + 0.022, 0.012, 0.020)),
                         ((cx - iw / 2 + 0.002, front - 0.004, h / 2), (0.020, 0.012, h - 0.024)), ((cx + iw / 2 - 0.002, front - 0.004, h / 2), (0.020, 0.012, h - 0.024))):
        box(center, size, black, 0.003)
    window(cx, front - 0.006, h / 2, iw - 0.02, h - 0.06, thin_glass((0.96, 0.90, 0.80), 0.2, 0.006))
    tube(np.linspace((cx + iw / 2 - 0.001, front - 0.024, 0.036), (cx + iw / 2 - 0.001, front - 0.024, h - 0.036), 20), 0.0046, trim)
    for z in (0.044, h - 0.044):
        tube(np.linspace((cx + iw / 2 - 0.001, front - 0.008, z), (cx + iw / 2 - 0.001, front - 0.024, z), 6), 0.0034, trim)
    px = w / 2 - 0.033
    box((px, front - 0.001, h / 2), (0.052, 0.008, h - 0.026), black, 0.003)
    screen_("1:30", (px, front - 0.0060, h - 0.036), 0.018, (1.0, 0.62, 0.12), 5)
    for r in range(3):
        for c in range(3):
            ball((px + (c - 1) * 0.0135, front - 0.0055, h - 0.062 - r * 0.0135), 0.0042, kit.material("key", (0.80, 0.74, 0.64), Roughness=0.4), 1)
    knob = kit.lathe([(0.0001, 0), (0.0130, 0), (0.0130, 0.006), (0.0115, 0.009), (0.0001, 0.009)], trim, 60)
    knob.location, knob.rotation_euler = (px, front - 0.005, 0.034), (math.pi / 2, 0, 0)
    for x in (-0.12, 0.12):
        for y in (-0.07, 0.07):
            ball((x, y, -0.002), 0.010, black, 0.6)
    kit.area_light((cx, -0.01, h - 0.018), 0.10, 0.42, (1, 0.66, 0.30), (cx, 0, 0))
    plate = kit.lathe([(0.0001, 0.017), (0.062, 0.017), (0.074, 0.021), (0.075, 0.0225), (0.062, 0.0195), (0.0001, 0.0195)], kit.material("plate", (0.70, 0.78, 0.80), Roughness=0.08, Coat_Weight=0.6))
    rng = np.random.default_rng(1)
    bowl = kit.Bowl(0.047, 0.034, 0.0020, kit.material("bowl", (0.05, 0.16, 0.34), Roughness=0.15, Coat_Weight=0.6), belly=0.8)
    soup = chunks(70, (0.015, 0.013, 0.011), (0.92, 0.30, 0.02), (0.66, 0.10, 0.008), rng, kit.heap(70, bowl, 0.028, 0.010, rng, floor=0.012, margin=0.008), power=0.6)
    greens = herbs(26, rng, afloat(26, 0.034, 0.039, rng, 0.005), 0.0075)
    soup.place(soup.rest, inside=bowl)
    greens.place(greens.rest)
    turning = group(bowl.object, soup.object, greens.object)
    turning.location = (0.012, 0, 0.020)
    table = group(plate, turning)
    table.location = (cx, -0.004, 0)
    steam = Steam((cx, -0.02, 0.066), 8, 0.055, 0.018, 0.016, 0.26)

    def frame(index):
        t = index / LAST
        table.rotation_euler = (0, 0, TAU * t)
        steam.place(t)
    shoot(scene, out, name, frame)


def oven(name):
    scene = stage((0, -0.02, 0.118), 1.20, 13, -16)
    w, d, h = 0.28, 0.22, 0.236
    shell = kit.material("enamel", (0.030, 0.10, 0.095), Roughness=0.2, Coat_Weight=0.8, Coat_Roughness=0.06)
    trim, dark = smooth_brass(), kit.material("inside", (0.075, 0.055, 0.045), Roughness=0.5)
    cx, iw = oven_shell(w, d, h, 0.0, shell, dark, 0.016)
    front = -d / 2
    box((0, front - 0.004, h - 0.024), (w, 0.014, 0.048), shell, 0.004)
    for center, size in (((0, front - 0.004, 0.020), (w, 0.014, 0.038)), ((0, front - 0.004, h - 0.062), (w, 0.014, 0.026)), ((-w / 2 + 0.018, front - 0.0034, h / 2 - 0.02), (0.0355, 0.014, h - 0.060)), ((w / 2 - 0.018, front - 0.0034, h / 2 - 0.02), (0.0355, 0.014, h - 0.060))):
        box(center, size, shell, 0.004)
    window(0, front - 0.006, 0.100, w - 0.07, 0.126, thin_glass((1.0, 0.92, 0.82), 0.2, 0.006))
    tube(np.linspace((-0.095, front - 0.032, h - 0.060), (0.095, front - 0.032, h - 0.060), 24), 0.0056, trim)
    for x in (-0.080, 0.080):
        tube(np.linspace((x, front - 0.008, h - 0.060), (x, front - 0.032, h - 0.060), 6), 0.0042, trim)
    for x in (-0.090, -0.045, 0.045, 0.090):
        knob = kit.lathe([(0.0001, 0), (0.0120, 0), (0.0120, 0.008), (0.0100, 0.012), (0.0001, 0.012)], trim, 60)
        knob.location, knob.rotation_euler = (x, front - 0.011, h - 0.022), (math.pi / 2, 0, 0)
    screen_("180°", (0, front - 0.0118, h - 0.022), 0.017, (1.0, 0.55, 0.10), 5)
    for z in (0.196 - 0.026, 0.026):
        zig = [(-0.095 + 0.19 * k / 7, y, z) for k in range(8) for y in ((-0.06, 0.07) if k % 2 else (0.07, -0.06))]
        tube(zig, 0.0034, glow((1.0, 0.13, 0.004), 1.1), sides=10)
    for k in range(15):
        x = -0.105 + 0.015 * k
        tube(np.linspace((x, front + 0.016, 0.058), (x, d / 2 - 0.02, 0.058), 4), 0.0012, steel())
    for power, at in ((0.36, (0, -0.02, 0.164)), (0.08, (0, -0.06, 0.034))):
        kit.area_light(at, 0.14, power, (1, 0.60, 0.28), (0, 0, 0.08))
    dish = kit.lathe([(0.0001, 0.060), (0.066, 0.060), (0.080, 0.084), (0.084, 0.086), (0.084, 0.0885), (0.078, 0.0870), (0.064, 0.064), (0.0001, 0.064)], kit.material("dish", (0.60, 0.050, 0.020), Roughness=0.14, Coat_Weight=0.7))
    dish.location = (0, -0.018, 0)
    cake = Disc((0.92, 0.50, 0.085), (0.42, 0.105, 0.006), 0.5)
    cake.object.location = (0, -0.018, 0)
    x, y = cake.u * np.cos(cake.a), cake.u * np.sin(cake.a)

    def frame(index):
        t = index / LAST
        up = kit.ease(t, 0.05, 0.90)
        crack = np.exp(-(np.abs(x * 0.5 + 0.12 * np.sin(y * 5)) / 0.05) ** 2) * np.clip(1 - cake.u, 0, 1)
        cake.place(0.072 + 0.005 * up, 0.080 + 0.031 * up * np.sqrt(np.clip(1 - cake.u ** 3, 0, 1)) + 0.0015 * noise(x, y, 4, 12) - 0.007 * up * crack, 0.066, up * (0.35 + 0.6 * np.clip(0.5 + noise(x, y, 6, 6), 0, 1) - 0.4 * crack))
    shoot(scene, out, name, frame)


def bread_slice(scale=1.0, toast=True):
    """The outline everyone knows: square below, two shoulders on top."""
    pts = [(-0.040, 0.004), (-0.036, 0), (0.036, 0), (0.040, 0.004), (0.0405, 0.044), (0.047, 0.054), (0.0475, 0.066), (0.039, 0.0765), (0.022, 0.081), (0, 0.0825), (-0.022, 0.081), (-0.039, 0.0765), (-0.0475, 0.066), (-0.047, 0.054), (-0.0405, 0.044)]
    loop = curve(*[(x, 0, z) for x, z in pts], (*[pts[0][0], 0, pts[0][1]],), n=120)[:-1]
    n, centre = len(loop), np.array([0, 0, 0.041])
    verts, faces = [], []
    layers = [(0.0001, -0.0062), (0.5, -0.0062), (0.93, -0.0060), (0.985, -0.0045), (1.0, 0), (0.985, 0.0045), (0.93, 0.0060), (0.5, 0.0062), (0.0001, 0.0062)]
    for s, y in layers:
        verts.extend((centre + (p - centre) * s + np.array([0, y, 0])) * scale for p in loop)
    for i in range(len(layers) - 1):
        faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
    face_mat = crust((0.93, 0.54, 0.15), (0.62, 0.23, 0.030), 45, 0.7) if toast else kit.material("crumb", (0.98, 0.91, 0.76), Roughness=0.8)
    obj = kit.mesh_object("bread", verts, faces, [face_mat, kit.material("crust", (0.50, 0.21, 0.050), Roughness=0.5)])
    for i, poly in enumerate(obj.data.polygons):
        poly.material_index = 1 if 2 <= i // n <= 5 else 0
    return obj


def toaster(name):
    scene = stage((0, 0, 0.098), 1.00, 22, -24)
    shine, trim, black = steel(0.13), smooth_brass(), kit.material("base", (0.030, 0.024, 0.022), Roughness=0.3, Coat_Weight=0.4)
    cream = kit.material("enamel", (0.012, 0.085, 0.20), Roughness=0.2, Coat_Weight=0.8, Coat_Roughness=0.06)
    box((0, 0, 0.011), (0.206, 0.122, 0.018), black, 0.008)
    box((0, 0, 0.064), (0.210, 0.126, 0.092), cream, 0.026, 8)
    box((0, 0, 0.1085), (0.150, 0.090, 0.006), shine, 0.0028)
    hole = kit.material("slot", (0.006, 0.004, 0.004), Roughness=0.9)
    for y in (-0.022, 0.022):
        box((0, y, 0.1105), (0.116, 0.0215, 0.0035), hole, 0.0015)
        box((0, y, 0.1128), (0.104, 0.004, 0.0004), glow((1.0, 0.22, 0.02), 2.2), 0)
    lever = box((0.1105, 0, 0.07), (0.018, 0.034, 0.011), trim, 0.004)
    box((0.1035, 0, 0.066), (0.004, 0.008, 0.064), hole, 0.001)
    knob = kit.lathe([(0.0001, 0), (0.0130, 0), (0.0130, 0.006), (0.0110, 0.010), (0.0001, 0.010)], trim, 60)
    knob.location, knob.rotation_euler = (0.048, -0.063, 0.045), (math.pi / 2, 0, 0)
    for x in (-0.082, 0.082):
        tube(np.linspace((x, -0.0625, 0.032), (x, -0.0625, 0.092), 12), 0.0016, trim)
    slices = [bread_slice() for _ in range(2)]
    steam = Steam((0, 0, 0.165), 9, 0.06, 0.022, 0.028, 0.20, cycles=1)

    def frame(index):
        t = index / LAST
        for n, (bread, y) in enumerate(zip(slices, (-0.022, 0.022))):
            u = max(t - 0.28 - 0.02 * n, 0)
            up = 0 if not u else 0.056 + 0.052 * math.exp(-u * 5.0) * math.sin(min(u * 10, math.pi) if u * 10 < math.pi else u * 10) - 0.056 * math.exp(-u * 22)
            bread.location = (0, y, 0.034 + max(up, 0))
            bread.rotation_euler = (0, 0.05 * (1 - 2 * n) * kit.ease(t, 0.3, 0.6), 0)
        lever.location = (0.1105, 0, 0.044 + 0.046 * kit.ease(t, 0.26, 0.33))
        steam.place(t, kit.ease(t, 0.35, 0.6) * (1 - 0.3 * t))
    shoot(scene, out, name, frame)


def mixer_grinder(name):
    scene = stage((0.006, 0, 0.128), 1.28, 15, -20)
    trim, white = smooth_brass(), kit.material("body", (0.56, 0.035, 0.022), Roughness=0.2, Coat_Weight=0.8, Coat_Roughness=0.06)
    black = kit.material("base", (0.022, 0.020, 0.020), Roughness=0.3, Coat_Weight=0.4)
    body = turned([(0.0001, 0.004), (0.078, 0.004), (0.084, 0.010), (0.083, 0.030), (0.074, 0.060), (0.061, 0.082), (0.056, 0.090), (0.052, 0.094), (0.0001, 0.094)], white)
    body.scale = (1.08, 0.94, 1)
    kit.lathe([(0.0001, 0), (0.080, 0), (0.083, 0.004), (0.0001, 0.006)], black).scale = (1.08, 0.94, 1)
    kit.lathe([(0.0545, 0.088), (0.0590, 0.0905), (0.0590, 0.0945), (0.0540, 0.097)], trim)
    knob = kit.lathe([(0.0001, 0), (0.0175, 0), (0.0175, 0.004), (0.0150, 0.011), (0.0001, 0.012)], trim, 60)
    knob.location, knob.rotation_euler = (0, -0.0735, 0.038), (math.pi / 2 - 0.22, 0, 0)
    mark = box((0, -0.0868, 0.0465), (0.0022, 0.002, 0.010), black, 0)
    mark.rotation_euler = (-0.22, 0, 0.0)
    # the jar: a steel foot, clear walls and a lid with a knob
    kit.lathe([(0.0001, 0.095), (0.047, 0.095), (0.050, 0.099), (0.050, 0.112), (0.047, 0.116), (0.0001, 0.116)], steel(0.14))
    clear = thin_glass()
    wall = kit.lathe([(0.0470, 0.116), (0.0520, 0.140), (0.0590, 0.180), (0.0640, 0.222)], clear)
    wall.visible_shadow = False
    kit.lathe([(0.0640, 0.2215), (0.0665, 0.2225), (0.0665, 0.2290), (0.0600, 0.2340), (0.030, 0.2400), (0.0001, 0.2410)], steel(0.14))
    kit.lathe([(0.0001, 0.240), (0.010, 0.240), (0.008, 0.245), (0.0130, 0.252), (0.0110, 0.258), (0.0001, 0.260)], black)
    tube(curve((0.052, -0.012, 0.132), (0.086, -0.021, 0.136), (0.096, -0.024, 0.170), (0.088, -0.022, 0.204), (0.061, -0.014, 0.212)), 0.0075, black)
    for z in (0.134, 0.211):
        kit.lathe([(0.0500 + (z - 0.134) * 0.162, z - 0.004), (0.0520 + (z - 0.134) * 0.162, z), (0.0503 + (z - 0.134) * 0.162, z + 0.004)], steel())
    paste = kit.material("chutney", (0.10, 0.36, 0.010), Roughness=0.2, Subsurface_Weight=0.2, Subsurface_Scale=0.004, Coat_Weight=0.6)
    rings, seg = 70, 120
    u, a = np.meshgrid(np.linspace(0, 1, rings), np.arange(seg) / seg * TAU, indexing="ij")
    u, a = u.ravel(), a.ravel()
    faces = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(rings - 1) for k in range(seg)]
    mass = kit.mesh_object("paste", np.zeros((rings * seg, 3)), faces, paste)
    rng = np.random.default_rng(3)
    bits = chunks(90, (0.0065, 0.0055, 0.0040), (0.30, 0.62, 0.06), (0.10, 0.30, 0.02), rng, np.zeros((90, 3)), u=8, v=6, jitter=0.5)
    where = rng.uniform(0, TAU, 90), rng.uniform(0.25, 0.95, 90)

    def top(u_, a_, t):
        whirl = a_ - 3.4 * u_ + TAU * 3 * t
        return 0.158 + 0.030 * u_ ** 1.6 + 0.0032 * np.sin(2 * whirl) * u_ + 0.0020 * np.sin(5 * whirl + 1) * u_ - 0.012 * np.exp(-(u_ / 0.16) ** 2)

    def frame(index):
        t = index / LAST
        side = u > 0.72  # the last rings go down the wall, so the paste looks like a solid
        uu = np.minimum(u / 0.72, 1)
        z = top(uu, a, t)
        z = np.where(side, z - (u - 0.72) / 0.28 * (z - 0.1165), z)
        r = uu * (0.0475 + (z - 0.1165) * 0.160 - 0.0012)
        move(mass, np.stack([r * np.cos(a), r * np.sin(a), z], -1))
        turn = where[0] - TAU * 2 * t
        rr = where[1] * 0.055
        bits.place(np.stack([rr * np.cos(turn), rr * np.sin(turn), top(where[1], turn, t) + 0.0005], -1))
    shoot(scene, out, name, frame)


# --- by hand --------------------------------------------------------------------------------------

def whisk(name):
    scene = stage((0.016, 0.012, 0.094), 1.06, 32)
    bowl = kit.Bowl(0.120, 0.078, 0.0024, brass(), belly=0.9)
    engrave(0.1215, 0.0806, smooth_brass(), 70, 0.0034)
    mat = kit.material("batter", (0.98, 0.69, 0.26), Roughness=0.2, Subsurface_Weight=0.35, Subsurface_Scale=0.006, Coat_Weight=0.5, Coat_Roughness=0.1)
    pool = Pool(bowl, mat, 0.050)
    shine = steel(0.12)
    parts = []
    for k in range(6):
        a = math.pi * k / 6
        loop = [(0.026 * math.sin(b) ** 0.85 * math.copysign(1, 1) * s * math.cos(a), 0.026 * math.sin(b) ** 0.85 * s * math.sin(a), 0.052 - 0.052 * math.cos(b)) for s, span in ((1, np.linspace(math.pi * 0.97, 0.0, 30)), (-1, np.linspace(0.0, math.pi * 0.97, 30))) for b in span]
        loop = [p for i, p in enumerate(loop) if i != 30]
        parts.append(tube(loop, 0.0011, shine, sides=8))
    parts.append(kit.lathe([(0.0001, 0.098), (0.0050, 0.098), (0.0065, 0.104), (0.0072, 0.112), (0.0060, 0.116), (0.0001, 0.116)], smooth_brass(), 40))
    parts.append(kit.lathe([(0.0001, 0.114), (0.0062, 0.114), (0.0082, 0.130), (0.0090, 0.160), (0.0082, 0.192), (0.0060, 0.200), (0.0001, 0.202)], wood(along=(14, 14, 1)), 40))
    root = group(*parts)

    def frame(index):
        t = index / LAST
        a = TAU * 2 * t
        at = np.array([0.040 * math.cos(a), 0.034 * math.sin(a)])
        root.location = (*at, 0.016)
        root.rotation_mode = "QUATERNION"
        root.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector((0.44 + 0.10 * math.cos(a), 0.22 + 0.10 * math.sin(a), 0.86)).normalized())
        r = np.hypot(pool.x, pool.y)
        behind = ((np.arctan2(pool.y, pool.x) - a + math.pi) % TAU) - math.pi
        d = np.hypot(pool.x - at[0], pool.y - at[1])
        fold = np.exp(-((r - 0.040) / 0.028) ** 2)
        pool.place(0.0040 * np.sin(r * 260 + 2 * behind) * fold * np.where(behind < 0, np.exp(behind * 0.6), np.exp(-behind * 4)) + 0.0055 * np.exp(-((d - 0.020) / 0.008) ** 2) - 0.006 * np.exp(-(d / 0.016) ** 2) + 0.0035 * (r / 0.11) ** 3)
    shoot(scene, out, name, frame)


def chop(name):
    scene = stage((0.010, -0.004, 0.046), 0.94, 34, -18)
    box((0, 0, 0.010), (0.290, 0.176, 0.020), wood((0.60, 0.34, 0.14), (0.40, 0.19, 0.065), (1, 9, 9)), 0.007)
    trim = smooth_brass()
    ring = kit.lathe([(0.0110 + 0.0022 * math.cos(a), 0.0022 * math.sin(a)) for a in np.linspace(0, TAU, 14)], trim, 40)
    ring.location = (-0.128, 0.070, 0.0202)
    skin, flesh, core = kit.material("skin", (0.86, 0.16, 0.004), Roughness=0.35, Coat_Weight=0.3), kit.material("flesh", (0.95, 0.24, 0.008), Roughness=0.25, Subsurface_Weight=0.2, Subsurface_Scale=0.004, Coat_Weight=0.4), kit.material("core", (0.98, 0.42, 0.030), Roughness=0.25)

    def radius(x):  # of the carrot, which lies along x with its tip on the left
        return 0.0215 * np.clip((x + 0.125) / 0.19, 0.12, 1) ** 0.42

    def disc(x0, x1):
        """A cut piece. It stands at the origin, facing x."""
        n = 48
        a = np.arange(n) / n * TAU
        wave = 1 + 0.02 * np.sin(5 * a) + 0.015 * np.sin(9 * a + 1)
        w = x1 - x0
        verts = []
        for x, s in ((-w / 2, 0.0), (-w / 2, 0.42), (-w / 2, 0.965), (-w / 2 + 0.0006, 1), (w / 2 - 0.0006, 1), (w / 2, 0.965), (w / 2, 0.42), (w / 2, 0.0)):
            r = radius(x0 + w / 2 + x) * s
            verts += [(x, r * wave[k] * math.cos(a[k]), r * wave[k] * math.sin(a[k])) for k in range(n)]
        faces = [(i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n, i * n + (k + 1) % n) for i in range(7) for k in range(n)]
        obj = kit.mesh_object("slice", verts, faces, [skin, flesh, core], smooth=False)
        for i, poly in enumerate(obj.data.polygons):
            poly.material_index = (2, 1, 1, 0, 1, 1, 2)[i // n]
            poly.use_smooth = i // n == 3
        return obj
    cuts, wide, first = 6, 0.0095, 0.088
    z = 0.0202
    slices = [(disc(first - wide * (k + 1), first - wide * k), first - wide * (k + 0.5)) for k in range(cuts)]
    rest = disc(-0.112, first - wide * cuts)
    rest_at = (-0.112 + first - wide * cuts) / 2
    rest.location = (rest_at, 0, z + float(radius(0.06)) - 0.001)
    for k in (-1, 0, 1):
        tube(curve((-0.112, 0, z + 0.010), (-0.126, 0.006 * k, z + 0.014 + 0.004 * abs(k)), (-0.140, 0.013 * k, z + 0.010)), np.linspace(0.0030, 0.0010, 40), kit.material("stalk", (0.16, 0.40, 0.04), Roughness=0.5))
    blade_mat = kit.material("blade", (0.72, 0.73, 0.75), Metallic=1.0, Roughness=0.19)
    outline = [(0.0, 0.0), (0.040, 0.0005), (0.085, 0.0035), (0.118, 0.0115), (0.138, 0.0235), (0.120, 0.030), (0.080, 0.0345), (0.0, 0.036)]
    edge = curve(*[(x, 0, h) for x, h in outline], n=56)
    m = len(edge)
    verts = [(p[0], y * (0.12 + 0.88 * min(p[2] / 0.03, 1)), p[2]) for y in (-0.0011, 0.0011) for p in edge]
    blade = kit.mesh_object("blade", verts, [tuple(range(m)), tuple(range(2 * m - 1, m - 1, -1))] + [(k, k + m, (k + 1) % m + m, (k + 1) % m) for k in range(m)], blade_mat, smooth=False)
    grip = tube(curve((0.002, 0, 0.0235), (-0.030, 0, 0.0230), (-0.070, 0, 0.0220), (-0.100, 0, 0.0165)), np.interp(np.linspace(0, 1, 39), [0, 0.08, 0.6, 0.92, 1], [0.0105, 0.0122, 0.0118, 0.0128, 0.0085]), wood(), flat=1.0)
    grip.scale = (1, 0.72, 1)
    bolster = kit.lathe([(0.0001, -0.004), (0.0108, -0.004), (0.0128, 0), (0.0108, 0.004), (0.0001, 0.004)], trim, 50)
    bolster.rotation_euler, bolster.location, bolster.scale = (0, math.pi / 2, 0), (0.001, 0, 0.0235), (1.0, 0.75, 1)
    rivets = [ball((x, -0.0086, 0.0225), 0.0026, trim) for x in (-0.030, -0.060)]
    knife = group(blade, grip, bolster, *rivets)

    def frame(index):
        t = index / LAST
        work = min(t / 0.82, 1) * cuts
        k = min(int(work), cuts - 1)
        f = work - k
        done = t > 0.82
        x = first - wide * (k + 1)
        lift = math.sin(math.pi * min(max((f - 0.55) / 0.45, 0), 1)) if not done else kit.ease(t, 0.82, 0.96)
        drop = 1 - min(f / 0.38, 1) if not done else 0
        rise = 0.032 * max(lift, drop) if not done else 0.012 * lift
        # the knife runs across the board, its tip away from us, and steps along the carrot
        knife.matrix_world = Matrix.Translation((x - (wide * max((f - 0.55) / 0.45, 0) if not done else 0.030 * lift), 0.050, z + 0.0006 + rise * 1.35)) @ Matrix.Rotation(math.pi * -0.5, 4, "Z") @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Translation((-0.115, 0, 0)) @ Matrix.Rotation(-rise * 3.4, 4, "Y")
        for n, (piece, home) in enumerate(slices):
            r = float(radius(home))
            fall = kit.ease(work if not done else cuts + (t - 0.82) * 12, n + 0.36, n + 1.15)
            lean = fall * (math.pi / 2 - (0.10 if n % 2 else 0.16))
            piece.location = (home + 0.024 * fall + 0.0065 * fall * (cuts - n), (0.013 * math.sin(n * 2.1)) * fall, z + r * math.cos(lean) + wide / 2 * math.sin(lean) + 0.0012 * fall * (n % 3))
            piece.rotation_euler = (n * 0.5 * fall, lean, 0.35 * math.sin(n) * fall)
    shoot(scene, out, name, frame)


def grate(name):
    scene = stage((0.012, 0, 0.082), 1.02, 25, -20)
    shine, trim = steel(0.17), smooth_brass()
    rng = np.random.default_rng(5)
    top, bottom, high = (0.030, 0.021), (0.050, 0.036), 0.142
    lift = 0.006
    quad = [(s * w, u * d, z) for z, (w, d) in ((lift, bottom), (lift + high, top)) for s, u in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    body = kit.mesh_object("grater", quad, [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)], shine, smooth=False)
    mod = body.modifiers.new("thick", "SOLIDIFY")
    mod.thickness = 0.0016
    mod = body.modifiers.new("bevel", "BEVEL")
    mod.width, mod.segments = 0.005, 5
    for z, (w, d), r in ((lift, bottom, 0.0028), (lift + high, top, 0.0024)):
        corner = [(s * (w + 0.001), u * (d + 0.001), z) for s, u in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
        for a, b in zip(corner, corner[1:]):
            tube(np.linspace(a, b, 6), r, trim, 12)
        for c in corner[:4]:
            ball(c, r * 1.25, trim)
    tube(curve((-0.026, 0, lift + high), (-0.024, 0, lift + high + 0.024), (0, 0, lift + high + 0.031), (0.024, 0, lift + high + 0.024), (0.026, 0, lift + high)), 0.0052, wood())
    dark = kit.material("hole", (0.015, 0.013, 0.012), Roughness=0.6)
    lean_front = math.atan2(bottom[1] - top[1], high)
    for row in range(9):
        f = (row + 1) / 10.5
        w = bottom[0] + (top[0] - bottom[0]) * f
        y = -(bottom[1] + (top[1] - bottom[1]) * f)
        for c in range(6 if row % 2 else 5):
            x = (c - (2.5 if row % 2 else 2)) * (w * 1.62 / 6)
            hole = ball((x, y - 0.0012, lift + high * f), 0.0040, dark, 0.55)
            hole.scale, hole.rotation_euler = (1, 0.35, 1.0), (-lean_front, 0, 0)
            lip = kit.lathe([(0.0040 + 0.0009 * math.cos(a), 0.0009 * math.sin(a)) for a in np.linspace(0, TAU, 10)], shine, 24)
            lip.location, lip.rotation_euler = (x, y - 0.0020, lift + high * f), (math.pi / 2 - lean_front - 0.35, 0, 0)
    cheese = box((0, 0, 0), (0.046, 0.030, 0.034), kit.material("cheese", (0.97, 0.48, 0.030), Roughness=0.35, Subsurface_Weight=0.3, Subsurface_Scale=0.006), 0.004)
    count = 620
    shape = kit.shreds(count, rng, length=(0.012, 0.026), width=0.0013, thick=0.0009)
    a, r = rng.uniform(0, TAU, count), 0.052 * np.sqrt(rng.random(count))
    rest = np.stack([r * 1.5 * np.cos(a) * 0.85, -0.074 + r * 0.72 * np.sin(a), np.zeros(count)], -1)
    rest[:, 2] = 0.0015 + rng.random(count) * 0.026 * np.clip(1 - (r / 0.052) ** 1.6, 0.03, 1)
    rest[:, 1] = np.minimum(rest[:, 1], -0.042)
    pile = kit.Pieces(shape, kit.toned("shred", (0.98, 0.56, 0.060), (0.90, 0.38, 0.018), Roughness=0.4, Subsurface_Weight=0.2, Subsurface_Scale=0.002), rng, rest, flat=0.3)
    land = 0.16 + 0.72 * np.argsort(np.argsort(rest[:, 2] + rng.normal(0, 0.004, count))) / count

    def frame(index):
        t = index / LAST
        stroke = 0.5 + 0.5 * math.cos(TAU * 3 * min(t / 0.86, 1))
        f = 0.40 + 0.34 * stroke
        y = -(bottom[1] + (top[1] - bottom[1]) * f)
        size = 1 - 0.25 * kit.ease(t, 0, 0.86)
        cheese.scale = (1, size, 1)
        cheese.location = (0, y - 0.0150 * size - 0.003, lift + high * f + 0.004)
        cheese.rotation_euler = (-lean_front, 0, 0)
        ahead = np.maximum(land - t, 0)
        u = np.clip(1 - ahead / 0.14, 0, 1)
        start = np.stack([rest[:, 0] * 0.45, np.full(count, y - 0.006), np.full(count, lift + high * f - 0.02)], -1)
        place = start + (rest - start) * np.stack([u, u, u ** 2], -1)
        pile.place(place, ahead * 2, np.where(u > 0, 1.0, 0.0))
    shoot(scene, out, name, frame)


def grind(name):
    scene = stage((0.012, 0.006, 0.098), 0.96, 27)
    metal, trim = brass(scale=90, depth=0.0007), smooth_brass()
    turned([(0.0001, 0), (0.054, 0), (0.058, 0.003), (0.057, 0.008), (0.046, 0.012), (0.033, 0.018), (0.031, 0.024), (0.040, 0.031), (0.056, 0.042), (0.066, 0.060), (0.071, 0.084), (0.077, 0.100), (0.080, 0.103), (0.0795, 0.1065), (0.0735, 0.1065), (0.066, 0.094), (0.060, 0.066), (0.048, 0.050), (0.0001, 0.044)], metal)
    engrave(0.0690, 0.0700, trim, 44, 0.0046)
    engrave(0.0574, 0.0055, trim, 44, 0.0034)
    pestle = group(turned([(0.0001, 0), (0.012, 0.002), (0.0178, 0.010), (0.0185, 0.018), (0.0140, 0.030), (0.0085, 0.042), (0.0078, 0.085), (0.0090, 0.092), (0.0135, 0.096), (0.0145, 0.102), (0.0110, 0.108), (0.0090, 0.118), (0.0140, 0.128), (0.0150, 0.137), (0.0100, 0.146), (0.0001, 0.148)], trim))
    rng = np.random.default_rng(8)
    inside = type("Cup", (), {"inner": staticmethod(lambda z: 0.0615)})
    powder = kit.material("masala", (0.56, 0.22, 0.045), Roughness=0.8)
    pool = Pool(inside, powder, 0.068)
    layers = [chunks(n, size, light, dark, rng, afloat(n, 0.054, 0.0705, rng, gap, 0.002), 0.6, jitter=0.35, u=8, v=6, **shape)
              for n, size, light, dark, gap, shape in (
                  (900, (0.0030, 0.0026, 0.0022), (0.66, 0.30, 0.07), (0.34, 0.13, 0.03), 0.0, dict(dent=0.2)),
                  (160, (0.0064, 0.0022, 0.0022), (0.54, 0.34, 0.12), (0.30, 0.16, 0.05), 0.002, dict(point=0.3)),
                  (70, (0.0056, 0.0052, 0.0052), (0.80, 0.58, 0.24), (0.60, 0.38, 0.12), 0.006, dict(dent=0.1)),
                  (40, (0.0050,) * 3, (0.08, 0.05, 0.035), (0.03, 0.02, 0.015), 0.008, dict(dent=0.14)),
                  (14, (0.014, 0.0070, 0.0066), (0.36, 0.50, 0.12), (0.22, 0.32, 0.06), 0.016, dict(point=0.4, dent=0.06)),
                  (9, (0.013, 0.0036, 0.0036), (0.24, 0.08, 0.03), (0.12, 0.04, 0.02), 0.016, dict(point=0.6)))]

    def frame(index):
        t = index / LAST
        a = TAU * 2 * t
        at = np.array([0.027 * math.cos(a), 0.027 * math.sin(a), 0.062 + 0.004 * math.sin(TAU * 4 * t)])
        pestle.location = at
        pestle.rotation_mode = "QUATERNION"
        pestle.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector((0.30 - 0.22 * math.cos(a), 0.14 - 0.22 * math.sin(a), 0.92)).normalized())

        def ground(x, y):
            d = np.hypot(x - at[0], y - at[1])
            return -0.008 * np.exp(-(d / 0.018) ** 2) + 0.005 * np.exp(-((d - 0.026) / 0.010) ** 2) + 0.010 * (np.hypot(x, y) / 0.06) ** 3
        pool.place(ground(pool.x, pool.y) + 0.0008 * noise(pool.x, pool.y, 3, 260))
        for food in layers:
            moved, d = swirl(food.rest, a, at, 0.022, 0.0, 0.010)
            moved[:, 2] += ground(moved[:, 0], moved[:, 1]) - 0.0005
            food.place(moved, 0.08 * d)
    shoot(scene, out, name, frame)


def strain(name):
    scene = stage((0.030, 0, 0.098), 1.08, 24)
    metal = brass()
    bowl = kit.Bowl(0.104, 0.062, 0.0022, metal, belly=0.9)
    engrave(0.1055, 0.0645, smooth_brass(), 60, 0.0034)
    broth = kit.material("stock", (0.88, 0.38, 0.018), Roughness=0.05, Transmission_Weight=0.3, Coat_Weight=1.0)
    pool = Pool(bowl, broth, 0.040)
    shine = steel(0.15)
    # the sieve: a wire dome, a rim and a long handle
    up, r = 0.112, 0.074
    for k in range(34):
        x = -r * 0.97 + 2 * r * 0.97 * k / 33
        half = math.sqrt(r * r - x * x)
        for flip_ in (0, 1):
            wire = [(x, y, up - 0.048 * math.sqrt(max(1 - (x * x + y * y) / (r * r), 0))) for y in np.linspace(-half, half, 26)]
            tube([(b, a, c) for a, b, c in wire] if flip_ else wire, 0.00048, shine, 5)
    kit.lathe([(r + 0.0032 * math.cos(a), up + 0.0038 * math.sin(a)) for a in np.linspace(0, TAU, 16)], shine)
    tube(curve((r, -0.014, up), (0.110, -0.022, up + 0.006), (0.150, -0.032, up + 0.013), (0.180, -0.040, up + 0.016)), np.interp(np.linspace(0, 1, 39), [0, 0.3, 0.4, 0.9, 1], [0.0042, 0.0042, 0.0088, 0.0092, 0.006]), wood(), flat=0.7)
    tube(np.linspace((-r, 0, up), (-r - 0.034, 0.004, up - 0.002), 8), 0.0034, shine)
    rng = np.random.default_rng(4)
    dome = type("Dome", (), {"inner": staticmethod(lambda z: r * np.sqrt(np.clip(1 - (1 - np.clip(np.asarray(z) / 0.048, 0, 1)) ** 2, 0.02, 1))), "radius": r, "depth": 0.048})
    foods = []
    for n, size, light, dark, shape in ((110, (0.016, 0.014, 0.012), (0.98, 0.46, 0.05), (0.90, 0.30, 0.02), dict(power=0.5)), (90, (0.0105,) * 3, (0.26, 0.54, 0.04), (0.15, 0.38, 0.02), {}), (70, (0.015, 0.013, 0.010), (0.99, 0.88, 0.62), (0.94, 0.72, 0.36), dict(power=0.4))):
        food = chunks(n, size, light, dark, rng, kit.heap(n, dome, 0.030, 0.012, rng, floor=0.010, margin=0.009), 0.15, **shape)
        food.place(food.rest + np.array([0, 0, up - 0.047]))
        foods.append(food)
    poured = kit.Stream(broth)
    drips = [kit.Stream(broth, 60, 16) for _ in range(9)]
    spots = [(0.052 * math.sqrt((k + 0.5) / 9) * math.cos(k * 2.4), 0.052 * math.sqrt((k + 0.5) / 9) * math.sin(k * 2.4)) for k in range(9)]

    def frame(index):
        t = index / LAST
        phase = TAU * 10 * t
        poured.place((-0.004, 0.004), 0.235, up + 0.002, radius=0.0062, phase=phase, round_top=True)
        waves = 0
        for k, ((x, y), drip) in enumerate(zip(spots, drips)):
            drip.place((x, y), up - 0.046 + 0.6 * (x * x + y * y) / r, 0.0395, radius=0.0021 + 0.0005 * (k % 3), phase=phase + k * 2)
            d = np.hypot(pool.x - x, pool.y - y)
            waves = waves + 0.0007 * np.cos(d * 420 - TAU * 5 * t + k) * np.exp(-d * 60)
        pool.place(waves)
    shoot(scene, out, name, frame)


def marinate(name):
    scene = stage((0.004, 0, 0.068), 0.90, 36)
    rng = np.random.default_rng(3)
    bowl = kit.Bowl(0.115, 0.064, 0.0024, brass(), belly=0.9)
    engrave(0.1165, 0.0665, smooth_brass(), 68, 0.0034)
    n = 92
    meat = chunks(n, (0.034, 0.029, 0.024), (0.94, 0.48, 0.30), (0.64, 0.070, 0.006), rng, kit.heap(n, bowl, 0.034, 0.018, rng, floor=0.012, margin=0.016), 0.2, power=0.62, dent=0.11, jitter=0.22, u=22, v=16)
    paste = chunks(420, (0.0085, 0.0070, 0.0022), (0.80, 0.17, 0.020), (0.58, 0.07, 0.010), rng, np.zeros((420, 3)), 0.22, dent=0.2, jitter=0.5, u=8, v=6)
    top = kit.heap(420, bowl, 0.044, 0.020, rng, floor=0.036, margin=0.014)
    paste.rest = top
    green = herbs(70, rng, afloat(70, 0.085, 0.060, rng, 0.008, 0.002))
    green.rest[:, 2] -= 1.4 * (green.rest[:, 0] ** 2 + green.rest[:, 1] ** 2)
    fall = rng.uniform(0.02, 0.34, 420)
    drop = rng.uniform(0.70, 0.94, 70)
    shade = rng.random(n)

    def frame(index):
        t = index / LAST
        coat = kit.ease(t, 0.30, 0.74)
        tone = np.clip(coat * 1.25 - 0.25 * shade * (1 - coat) + 0.0, 0, 1) * (0.80 + 0.20 * shade)
        meat.object.data.attributes["tone"].data.foreach_set("value", np.repeat(tone, meat.per).astype(np.float32))
        stir_ = math.sin(math.pi * kit.ease(t, 0.30, 0.82))
        moved = meat.rest.copy()
        a = 1.1 * kit.ease(t, 0.28, 0.84)
        c, s = math.cos(a), math.sin(a)
        moved[:, :2] = moved[:, :2] @ np.array([[c, s], [-s, c]])
        moved[:, 2] += 0.011 * stir_ * np.sin(np.arange(n) * 2.1 + t * 26)
        meat.place(moved, 0.13 * stir_ * np.sin(np.arange(n) + t * 9), 1.0, bowl)
        ahead = np.maximum(fall - t, 0)
        spread = paste.rest.copy()
        spread[:, :2] *= (0.30 + 0.70 * kit.ease(t, 0.30, 0.66))
        spread[:, 2] += 2.4 * ahead ** 2 + 0.05 * ahead + 0.008 * stir_ + 0.012 * (1 - kit.ease(t, 0.3, 0.5))
        paste.place(spread, ahead, np.where(ahead > 0.20, 0.0, 1 - 0.35 * coat), None)
        green.place(green.rest + np.array([0, 0, 1])[None] * (2.6 * np.maximum(drop - t, 0) ** 2)[:, None], np.maximum(drop - t, 0), np.where(drop - t > 0.21, 0.0, 1.0))
    shoot(scene, out, name, frame)


def rest(name):
    scene = stage((0.004, 0, 0.066), 1.00, 26)
    metal, trim = brass(), smooth_brass()
    bowl = kit.Bowl(0.090, 0.062, 0.0022, metal, belly=0.9)
    bowl.object.location = (-0.048, 0.010, 0)
    rings, seg = 130, 260
    u, a = np.meshgrid(np.linspace(0, 1, rings), np.arange(seg) / seg * TAU, indexing="ij")
    u, a = u.ravel(), a.ravel()
    square = 0.137 / np.maximum(np.abs(np.cos(a + 0.5)), np.abs(np.sin(a + 0.5))) ** 0.75  # a square cloth
    s = u * square
    folds = 0.5 + 0.5 * np.sin(a * 13 + 1.5 * np.sin(a * 3))
    over = np.maximum(s - 0.094, 0)
    r = np.where(s < 0.094, s, 0.094 + over * (0.10 + 0.22 * folds * np.clip(over / 0.03, 0, 1)))
    z = 0.0665 + 0.020 * np.clip(1 - (s / 0.094) ** 2, 0, 1) - over * 0.94 + 0.0007 * noise(s * np.cos(a), s * np.sin(a), 3, 60)
    z = np.maximum(z, 0.004)
    faces = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(rings - 1) for k in range(seg)]
    cloth_mat = kit.material("cloth", (0.98, 0.82, 0.55), Roughness=0.85, Sheen_Weight=0.4)
    border = kit.material("border", (0.66, 0.045, 0.025), Roughness=0.8, Sheen_Weight=0.4)
    gold = kit.material("zari", (0.90, 0.58, 0.16), Roughness=0.35, Metallic=0.7)
    cloth = kit.mesh_object("cloth", np.stack([r * np.cos(a), r * np.sin(a), z], -1), faces, [cloth_mat, border, gold])
    for i, poly in enumerate(cloth.data.polygons):
        ring = i // seg / rings
        petal = ring < 0.045 or any(abs(ring - at_) / tall + abs(i % seg % every - every / 2) / wide < 1 for at_, tall, every, wide in ((0.15, 0.07, 26, 9), (0.36, 0.045, 20, 4.5), (0.56, 0.035, 13, 2.6)))
        poly.material_index = 1 if petal or ring > 0.93 else 2 if ring > 0.905 else 1 if 0.885 < ring < 0.892 else 0
    cloth.location = (-0.048, 0.010, 0)
    # the hourglass
    at = (0.092, -0.030)
    cup = [(0.0215, 0.012), (0.0225, 0.022), (0.0200, 0.036), (0.0100, 0.048), (0.0028, 0.0535), (0.0100, 0.059), (0.0200, 0.071), (0.0225, 0.085), (0.0215, 0.095)]
    profile = curve(*[(x, 0, h) for x, h in cup], n=80)
    clear = thin_glass()
    things = [kit.lathe([(p[0], p[2]) for p in profile], clear, 80)]
    things[0].visible_shadow = False
    for h, d in ((0.006, 1), (0.101, -1)):
        things.append(kit.lathe([(0.0001, h - 0.006), (0.030, h - 0.006), (0.032, h - 0.003), (0.030, h), (0.032, h + 0.003), (0.030, h + 0.006), (0.0001, h + 0.006)], trim, 80))
    for k in range(3):
        b = TAU * k / 3 + 0.5
        things.append(tube(np.linspace((0.027 * math.cos(b), 0.027 * math.sin(b), 0.010), (0.027 * math.cos(b), 0.027 * math.sin(b), 0.098), 30), 0.0019 + 0.0010 * np.sin(np.linspace(0, math.pi * 5, 30)) ** 2, trim, 12))
    sand = kit.material("sand", (0.84, 0.24, 0.012), Roughness=0.8)
    things.append(kit.lathe([(0.0001, 0.0545), (0.0030, 0.0560), (0.0092, 0.0600), (0.0180, 0.0705), (0.0172, 0.0715), (0.0001, 0.0680)], sand, 60))
    things.append(kit.lathe([(0.0001, 0.0300), (0.0090, 0.0245), (0.0200, 0.0180), (0.0205, 0.0125), (0.0001, 0.0125)], sand, 60))
    rng = np.random.default_rng(2)
    n = 130
    grains = kit.Pieces(kit.blobs(n, rng, (0.0013,) * 3, u=6, v=5), sand, rng, np.zeros((n, 3)))
    start, off = rng.random(n), rng.normal(0, 0.0005, (n, 2))
    root = group(*things, grains.object)
    root.location = (*at, 0)

    def frame(index):
        f = (start + 3 * index / LAST) % 1
        grains.place(np.column_stack([off * (1 + f[:, None]), 0.0545 - 0.0250 * f ** 1.6]))
    shoot(scene, out, name, frame)


def serve(name):
    scene = stage((0, 0, 0.024), 1.08, 40)
    metal, trim = brass(scale=60), smooth_brass()
    kit.lathe([(0.0001, 0), (0.132, 0), (0.146, 0.006), (0.158, 0.016), (0.162, 0.0175), (0.1625, 0.0200), (0.159, 0.0205), (0.147, 0.0110), (0.131, 0.0035), (0.0001, 0.0035)], metal)
    engrave(0.1575, 0.0192, trim, 90, 0.0040)
    rng = np.random.default_rng(6)
    fillings = [((0.96, 0.58, 0.05), (0.80, 0.36, 0.02)), ((0.10, 0.28, 0.02), (0.05, 0.16, 0.01)), ((0.98, 0.95, 0.88), (0.95, 0.88, 0.76))]
    for k, (light, dark) in enumerate(fillings):
        a = math.radians(38 + 52 * k)
        x, y = 0.094 * math.cos(a), 0.094 * math.sin(a)
        cup = kit.Bowl(0.033, 0.027, 0.0015, brass(scale=190, depth=0.0004), belly=0.82)
        cup.object.location = (x, y, 0.0035)
        soup = Pool(cup, kit.material("bowlful", light, Roughness=0.14, Subsurface_Weight=0.2, Subsurface_Scale=0.003, Coat_Weight=0.6), 0.0215)
        soup.place(0.0005 * noise(soup.x, soup.y, k, 160))
        soup.surface.object.location = (x, y, 0.0035)
        top = herbs(7, rng, afloat(7, 0.018, 0.0235, rng, 0.007), 0.0062)
        top.place(top.rest + np.array([x, y, 0.0035]))
    grains = 1500
    a, r = rng.uniform(0, TAU, grains), np.sqrt(rng.random(grains))
    heap = np.stack([-0.076 + 0.042 * r * np.cos(a), -0.020 + 0.042 * r * np.sin(a), 0.0045 + 0.030 * (1 - r ** 2) ** 0.8 - rng.random(grains) ** 2 * 0.004], -1)
    rice = chunks(grains, (0.0088, 0.0023, 0.0021), (1.0, 0.94, 0.80), (0.97, 0.84, 0.62), rng, heap, 0.35, u=8, v=6)
    rice.place(heap)
    under = kit.lathe([(0.0001, 0.030)] + [(0.041 * x, 0.002 + 0.028 * (1 - x * x) ** 0.8) for x in np.linspace(0.1, 0.99, 20)], kit.material("rice", (0.96, 0.92, 0.82), Roughness=0.7))
    under.location = (-0.076, -0.020, 0)
    n = 34
    a, r = rng.uniform(0, TAU, n), 0.040 * np.sqrt(rng.random(n))
    place = np.stack([0.034 + r * 1.25 * np.cos(a), -0.050 + r * 0.95 * np.sin(a), 0.010 + 0.022 * (1 - (r / 0.042) ** 2) * rng.random(n)], -1)
    paneer = chunks(n, (0.021, 0.020, 0.016), (0.94, 0.42, 0.055), (0.74, 0.17, 0.010), rng, place, 0.18, power=0.34, jitter=0.12, dent=0.03)
    puddle = Disc((0.82, 0.18, 0.020), (0.58, 0.07, 0.010), 0.12)
    puddle.object.location = (0.034, -0.050, 0)
    px, py = puddle.u * np.cos(puddle.a), puddle.u * np.sin(puddle.a)
    leaves = herbs(64, rng, np.column_stack([0.034 + 0.048 * (q := np.sqrt(rng.random(64))) * np.cos(b := rng.uniform(0, TAU, 64)), -0.050 + 0.038 * q * np.sin(b), 0.016 + 0.024 * (1 - q ** 2)]), 0.0085)
    land, late = 0.10 + 0.42 * rng.random(n), 0.60 + 0.30 * rng.random(64)

    def frame(index):
        t = index / LAST
        flow = kit.ease(t, 0.08, 0.60)
        puddle.place(0.012 + 0.044 * flow, 0.0040 + 0.0075 * flow * np.sqrt(np.clip(1 - puddle.u ** 2, 0, 1)) + 0.0010 * noise(px, py, 3, 14) * flow, 0.0036, 0.3 + 0.5 * noise(px, py, 5, 10))
        for food, when, limit in ((paneer, land, 0.24), (leaves, late, 0.26)):
            ahead = np.maximum(when - t, 0)
            where = food.rest.copy()
            where[:, 2] += 2.9 * ahead ** 2 + 0.06 * ahead
            food.place(where, ahead, np.where(ahead > limit, 0.0, 1.0))
    shoot(scene, out, name, frame)


def kettle_chai(name):
    scene = stage((0.004, 0, 0.098), 1.24, 18, -10)
    metal, trim = brass(scale=90, depth=0.0008), smooth_brass()
    body = turned([(0.0001, -0.048), (0.040, -0.048), (0.054, -0.040), (0.062, -0.018), (0.060, 0.008), (0.046, 0.030), (0.034, 0.038), (0.033, 0.042), (0.037, 0.044), (0.037, 0.047), (0.026, 0.054), (0.010, 0.059), (0.0001, 0.060)], metal)
    knob = kit.lathe([(0.0001, 0.058), (0.005, 0.059), (0.0045, 0.063), (0.0085, 0.069), (0.006, 0.075), (0.0001, 0.077)], trim, 50)
    belt = engrave(0.0620, -0.010, trim, 46, 0.0046)
    spout = tube(curve((0.052, 0, -0.022), (0.078, 0, -0.010), (0.090, 0, 0.016), (0.106, 0, 0.034), n=60), np.interp(np.linspace(0, 1, 60), [0, 0.5, 0.9, 1], [0.0150, 0.0092, 0.0062, 0.0072]), metal)
    arch = tube(np.array([(0.047 * math.cos(b) * (1 - 0.12 * (1 - math.sin(b))), 0, 0.036 + 0.066 * math.sin(b)) for b in np.linspace(math.pi, 0, 80)]), np.interp(np.linspace(0, 1, 80), [0, 0.3, 0.5, 0.7, 1], [0.0034, 0.0042, 0.0062, 0.0042, 0.0034]), trim)
    kettle = group(body, knob, belt, spout, arch)
    gx = 0.086
    clear = thin_glass((0.93, 0.96, 0.97), 0.7)
    tumbler = kit.lathe([(0.0001, 0.0), (0.0215, 0.0), (0.0225, 0.002), (0.0245, 0.030), (0.0290, 0.066), (0.0298, 0.0668), (0.0284, 0.0668), (0.0238, 0.030), (0.0215, 0.006), (0.0001, 0.006)], clear, 96)
    tumbler.location, tumbler.visible_shadow = (gx, 0, 0), False
    chai = kit.material("chai", (0.56, 0.20, 0.035), Roughness=0.10, Subsurface_Weight=0.3, Subsurface_Scale=0.004, Coat_Weight=0.8)
    rings = 30
    profile = np.linspace(0, 1, rings)
    drink = kit.lathe([(0.01, z) for z in range(rings)], chai, 80)
    drink.location = (gx, 0, 0)
    stream = kit.Stream(chai)
    rng = np.random.default_rng(1)
    froth = Bubbles(70, 0.024, kit.material("froth", (0.86, 0.48, 0.18), Roughness=0.1, Coat_Weight=0.8), rng, (0.0010, 0.0028), 2)
    steam = Steam((gx, 0, 0.066), 10, 0.072, 0.017, 0.010, 0.28, cycles=2)

    def frame(index):
        t = index / LAST
        tip = kit.ease(t, 0.03, 0.26) * (1 - kit.ease(t, 0.72, 0.96))
        kettle.location = (-0.036 + 0.004 * tip, 0, 0.049 + 0.092 * tip)
        kettle.rotation_euler = (0, 0.62 * tip, 0)
        c, s = math.cos(0.62 * tip), math.sin(0.62 * tip)
        mouth = (kettle.location.x + 0.108 * c + 0.034 * s, kettle.location.z - 0.108 * s + 0.034 * c)
        full = kit.ease(t, 0.26, 0.76)
        level = 0.0075 + 0.0475 * full
        heights = 0.0068 + (level - 0.0068) * np.clip(profile / 0.8, 0, 1)
        wide = np.interp(heights, [0, 0.030, 0.066], [0.0210, 0.0232, 0.0275]) * np.clip((1 - profile) / 0.2, 0, 1) ** 0.5
        wide[0] = 0.0001
        a = np.arange(80) / 80 * TAU
        move(drink, np.stack([(wide[:, None] * np.cos(a)), (wide[:, None] * np.sin(a)), np.repeat(heights[:, None], 80, 1)], -1))
        on = 0.22 < t < 0.80
        stream.hide(not on)
        if on:
            front, back = min((t - 0.22) / 0.07, 1), max((t - 0.72) / 0.08, 0)
            top, low = mouth[1] - 0.002, level - 0.001
            stream.place((mouth[0] * 0.35 + gx * 0.65, 0), top - (top - low) * back * 0.98, top - (top - low) * front, radius=0.0040, phase=t * 60, round_top=back > 0, round_bottom=front < 1)
            spread = np.array([v.co for v in stream.object.data.vertices])
            f = np.clip((spread[:, 2] - low) / (top - low), 0, 1)
            spread[:, 0] += (mouth[0] - (mouth[0] * 0.35 + gx * 0.65)) * f ** 2 + (gx - (mouth[0] * 0.35 + gx * 0.65)) * (1 - f) ** 2
            move(stream.object, spread)
        froth.place(t, level) if full > 0.15 else froth.place(t, -1)
        froth.pieces.object.location = (gx, 0, 0)
        steam.place(t, full)
    shoot(scene, out, name, frame)


MAKE = {"flame-low": flame, "flame-medium": flame, "flame-high": flame, "stir-dry": stir_dry, "stir-curry": stir_curry, "stir-green": stir_green,
        "stir-carrot": stir_strands, "stir-rice": stir_strands,
        "stir-white": stir_white, "fry-onions": fry_onions, "toss": toss, "boil": boil, "simmer": simmer, "deep-fry": deep_fry, "dosa": dosa, "roti": roti,
        "flip": flip, "lid": lid, "pressure-cooker": pressure_cooker, "microwave": microwave, "oven": oven, "toaster": toaster,
        "mixer-grinder": mixer_grinder, "whisk": whisk, "chop": chop, "roll": roll, "knead": knead, "grate": grate, "grind": grind, "strain": strain,
        "marinate": marinate, "temper": temper, "rest": rest, "serve": serve, "kettle-chai": kettle_chai}
if __name__ == "__main__":
    for thing in wanted or MAKE:
        MAKE[thing](thing)
