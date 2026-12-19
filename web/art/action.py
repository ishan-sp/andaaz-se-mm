"""What happens besides a bowl filling: a labelled packet or a spoon tipping, the flame, stirring, tossing, the lid.

blender -b -P action.py -- OUT HDR SPOON [name ...]

A packet's label is blank here. The page prints the ingredient's name on it, whatever it is, so this also writes where
the label's corners are in every picture (packet.json).
"""
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402
import kit  # noqa: E402

out, hdr, spoon_file, *wanted = sys.argv[sys.argv.index("--") + 1:]
FRAMES, FPS, SIDE = 25, 15, 288
COLOURS = {"white": ((0.96, 0.95, 0.92), (0.88, 0.87, 0.85)), "yellow": ((0.92, 0.52, 0.02), (0.80, 0.38, 0.01)),
           "red": ((0.68, 0.06, 0.012), (0.48, 0.028, 0.006)), "brown": ((0.44, 0.24, 0.10), (0.28, 0.14, 0.055)),
           "any": ((0.80, 0.62, 0.36), (0.60, 0.42, 0.22))}


def stage(target, distance, elevation=30, azimuth=-12):
    scene = kit.setup(SIDE, SIDE, 72, hdr)
    kit.area_light((-0.5, -0.36, 0.6), 0.35, 6.2, (1, 0.96, 0.90), (0, 0, 0.04))
    kit.area_light((0.45, 0.4, 0.34), 0.25, 4.2, (1, 0.80, 0.56), (0, 0, 0.04))
    cam = kit.camera(85, 16)
    kit.aim(cam, target, distance, elevation, azimuth)
    return scene, cam


def shoot(scene, name, frame, after=None):
    folder = pathlib.Path(out) / name
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(FRAMES):
        path = folder / f"{index:02d}.png"
        frame(index)
        if after:
            bpy.context.view_layer.update()
            after()
        if path.exists():
            continue
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)


def pouch(body, label):
    """A pillow packet, standing. Its origin is the mouth, so it turns around the place things fall from."""
    w, d, h, n, m = 0.030, 0.0125, 0.078, 40, 40
    verts, faces = [], []
    for j in range(m + 1):
        v = j / m
        fat = max(math.sin(math.pi * min(max(v, 0.02), 0.98)) ** 0.42, 0.10)
        crimp = 0.0009 * math.cos(v * h * 2600) if v < 0.07 or v > 0.93 else 0
        for i in range(n):
            a = math.tau * i / n
            c, s = math.cos(a), math.sin(a)
            x = math.copysign(abs(c) ** 0.45, c) * w * (1 - 0.05 * fat)
            y = math.copysign(abs(s) ** 0.8, s) * d * fat + crimp
            verts.append((x, y, -h + v * h))
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m) for i in range(n)]
    faces.append(tuple(range(n))[::-1])
    bag = kit.mesh_object("bag", verts, faces, body)
    corners = [(-0.0245, -0.0600), (0.0245, -0.0600), (0.0245, -0.0200), (-0.0245, -0.0200)]
    grid = [(corners[0][0] + (corners[1][0] - corners[0][0]) * i / 12, -0.0136 + 0.0016 * (2 * i / 12 - 1) ** 2, corners[0][1] + (corners[2][1] - corners[0][1]) * j / 8)
            for j in range(9) for i in range(13)]
    paper = kit.mesh_object("label", grid, [(j * 13 + i, j * 13 + i + 1, (j + 1) * 13 + i + 1, (j + 1) * 13 + i) for j in range(8) for i in range(12)], label)
    paper.parent = bag
    return bag, [Vector((x, -0.0128, z)) for x, z in corners]


def measure(metal):
    """A round measuring spoon. Its origin is the middle of its bowl."""
    cup = kit.lathe([(0.0001, -0.0135)] + [(0.021 * math.sin(a), -0.0135 * math.cos(a)) for a in np.linspace(0.05, math.pi / 2, 24)]
                    + [(0.0222 * math.sin(a), -0.0125 * math.cos(a) + 0.0006) for a in np.linspace(math.pi / 2, 0.05, 24)] + [(0.0001, -0.0119)], metal, 96)
    rows = [(-0.020, 0.0048), (-0.03, 0.0042), (-0.06, 0.0044), (-0.085, 0.0058), (-0.092, 0.0040)]
    verts = [(x, y, z) for x, half in rows for y, z in ((-half, 0.0), (half, 0.0), (half, 0.0014), (-half, 0.0014))]
    faces = [(4 * r + k, 4 * r + (k + 1) % 4, 4 * r + 4 + (k + 1) % 4, 4 * r + 4 + k) for r in range(len(rows) - 1) for k in range(4)] + [(3, 2, 1, 0), tuple(range(len(verts) - 4, len(verts)))]
    kit.mesh_object("handle", verts, faces, metal).parent = cup
    return cup


def pour(name):
    kind, colour = name.split("-")
    light, dark = COLOURS[colour]
    scene, cam = stage((-0.030, 0, 0.060), 0.62 if name.startswith("spoon") else 0.58, 24, -8)
    rng = np.random.default_rng(len(name))
    bowl = kit.Bowl(0.046, 0.032, 0.0016, kit.brass(scale=170, depth=0.0005), belly=0.86)
    packet = kind == "packet"
    coarse = colour == "any"
    count = 520 if coarse else 9000 if packet else 4200
    shape = kit.blobs(count, rng, (0.0088, 0.0078, 0.0070) if coarse else (0.0015,) * 3, power=0.6, jitter=0.3, dent=0.06 if coarse else 0, u=10 if coarse else 6, v=8 if coarse else 4)
    level, dome = (0.024, 0.012) if packet else (0.006, 0.012)
    rest = kit.heap(count, bowl, level, dome, rng, rough=0.0006, floor=0.003, margin=0.004 if coarse else 0.001)
    if not coarse:
        r = np.hypot(rest[:, 0], rest[:, 1])
        rest[:, 2] = np.maximum(level + dome * (1 - (r / bowl.radius) ** 2) - rng.random(count) ** 2 * 0.003, 0.004)
        rest[:, :2] *= np.minimum(1, (bowl.inner(rest[:, 2]) - 0.0012) / np.maximum(r, 1e-6))[:, None]
    pieces = kit.Pieces(shape, kit.toned(name, light, dark, Roughness=0.55, Subsurface_Weight=0.1, Subsurface_Scale=0.001), rng, rest, flat=0.3)
    core = kit.Surface(bowl, kit.material("core", kit.blend(light, dark, 0.7), Roughness=0.9), 40, 80)
    if packet:
        body = kit.material("body", (0.50, 0.30, 0.15) if coarse else kit.blend(light, dark, 0.35), Roughness=0.42, Coat_Weight=0.25)
        holder, corners = pouch(body, kit.material("label", (0.97, 0.96, 0.93), Roughness=0.6))
        home, over, turn = Vector((-0.088, 0.0, 0.079)), Vector((-0.010, 0.0, 0.094)), math.radians(122)
    else:
        holder = measure(kit.material("steel", (0.82, 0.82, 0.80), Metallic=1.0, Roughness=0.16))
        corners = []
        home, over, turn = Vector((-0.075, 0.0, 0.085)), Vector((-0.014, 0.0, 0.080)), math.radians(105)
    # every grain leaves the mouth at its own moment, then falls to its place
    order = np.argsort(np.argsort(rest[:, 2] + rng.normal(0, 0.003, count))) / count
    leave = 0.36 + 0.62 * order
    angle, radius, deep = rng.uniform(0, math.tau, count), 0.018 * np.sqrt(rng.random(count)), rng.random(count)
    held = np.stack([radius * np.cos(angle), radius * np.sin(angle), 0.0055 * (1 - (radius / 0.019) ** 2) - 0.003 * deep], -1)
    track = []

    def frame(index):
        t = index / FPS if index < FRAMES - 1 else 9
        tip = kit.ease(t, 0.02, 0.40) * (1 - kit.ease(t, 1.10, 1.56))
        place = home.lerp(over, kit.ease(tip, 0, 0.8))
        place.z += 0.020 * math.sin(math.pi * tip)
        holder.location, holder.rotation_euler = place, (0, turn * tip, 0)
        u = np.clip((t - leave) / 0.26, 0, 1)[:, None]
        mouth = np.array(place) + np.stack([0.004 * np.cos(angle) + (0 if packet else 0.016), 0.006 * np.sin(angle), np.zeros(count)], -1)
        position = mouth + (rest - mouth) * np.stack([u[:, 0], u[:, 0], u[:, 0] ** 2], -1)
        if packet:
            size = np.where(t < leave, 0.0, 1.0)
        else:
            c, s = math.cos(turn * tip), math.sin(turn * tip)
            inside = np.stack([held[:, 0] * c + held[:, 2] * s, held[:, 1], -held[:, 0] * s + held[:, 2] * c], -1) + np.array(place)
            position, size = np.where((t < leave)[:, None], inside, position), np.ones(count)
        pieces.place(position, np.maximum(leave + 0.26 - t, 0) * (t >= leave), size, None)
        full = kit.ease(t, 0.55, 1.22)
        core.place(0.003 + (level - 0.007) * full if full > 0.05 else -5, swell=dome * 0.85 * full, width=0.030)

    def label():
        points = [world_to_camera_view(scene, cam, holder.matrix_world @ c) for c in corners]
        track.append([[round(p.x, 4), round(1 - p.y, 4)] for p in points])

    shoot(scene, name, frame, label if packet else None)
    if packet:
        (pathlib.Path(out) / "packet.json").write_text(json.dumps(track))


def flame(name):
    """Seen from a little above, as a cook sees it. The loop closes."""
    height = {"low": 0.016, "medium": 0.030, "high": 0.050}[name.split("-")[1]]
    scene, _ = stage((0, 0, 0.016), 0.50, 26, 0)
    iron = kit.material("iron", (0.028, 0.028, 0.030), Roughness=0.45, Metallic=0.6)
    kit.lathe([(0.0001, 0.016), (0.030, 0.016), (0.036, 0.013), (0.038, 0.006), (0.052, 0.004), (0.056, 0), (0.0001, 0)], iron)
    for k in range(4):
        a = math.tau * (k + 0.5) / 4
        c, s = math.cos(a), math.sin(a)
        bar = [(r * c - side * s * 0.0028, r * s + side * c * 0.0028, z) for r, low, top in ((0.044, 0.040, 0.046), (0.090, 0.040, 0.046), (0.094, 0.0, 0.046)) for side in (-1, 1) for z in (low, top)]
        kit.mesh_object("grate", bar, [(0, 1, 3, 2), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4), (4, 8, 9, 5), (6, 7, 11, 10), (5, 9, 11, 7), (8, 10, 11, 9), (4, 6, 10, 8)], iron, smooth=False)
    jets, rings, sides = 26, 14, 10
    layers = []
    for scale, colour, power in ((1.0, (0.03, 0.16, 1.0), 2.2), (0.55, (0.35, 0.72, 1.0), 4.5)):
        mat = kit.material("flame", (0, 0, 0), Alpha=0.62 if scale == 1 else 0.9)
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (*colour, 1), power
        faces = [(o + i * sides + k, o + i * sides + (k + 1) % sides, o + (i + 1) * sides + (k + 1) % sides, o + (i + 1) * sides + k)
                 for o in range(0, jets * rings * sides, rings * sides) for i in range(rings - 1) for k in range(sides)]
        layers.append((scale, kit.mesh_object("jets", np.zeros((jets * rings * sides, 3)), faces, mat)))
    phase = np.random.default_rng(3).uniform(0, math.tau, (jets, 3))

    def frame(index):
        turn = math.tau * index / (FRAMES - 1)
        for scale, obj in layers:
            points = []
            for j in range(jets):
                a = math.tau * j / jets
                tall = height * scale * (1 + 0.16 * math.sin(turn * 3 + phase[j, 0]) + 0.10 * math.sin(turn * 5 + phase[j, 1]))
                for i in range(rings):
                    f = i / (rings - 1)
                    wide = 0.0042 * scale * math.sin(math.pi * min(f * 0.9 + 0.12, 1)) ** 0.8 * (1 - f * 0.35)
                    r = 0.037 + 0.016 * math.sin(f * 1.9) * (height / 0.03) ** 0.4 * (0.6 + 0.4 * scale) + 0.0015 * math.sin(turn * 4 + phase[j, 2] + f * 4)
                    sway = 0.03 * f * math.sin(turn * 2 + phase[j, 1])
                    for k in range(sides):
                        b = math.tau * k / sides
                        rr, aa = r + wide * math.cos(b), a + sway + wide * math.sin(b) / r
                        points.append((rr * math.cos(aa), rr * math.sin(aa), 0.010 + tall * f))
            obj.data.vertices.foreach_set("co", np.asarray(points, np.float32).ravel())
            obj.data.update()

    shoot(scene, name, frame)


def food(count, bowl, level, rng):
    """Something savoury that could be any dish."""
    shape = kit.blobs(count, rng, (0.019, 0.016, 0.013), power=0.55, jitter=0.35, dent=0.08)
    mat = kit.toned("food", (0.88, 0.47, 0.10), (0.52, 0.17, 0.03), Roughness=0.3, Subsurface_Weight=0.1, Subsurface_Scale=0.003)
    return kit.Pieces(shape, mat, rng, kit.heap(count, bowl, level, 0.012, rng, floor=0.008, margin=0.009), flat=0.3)


def stir(name):
    scene, _ = stage((0, 0, 0.055), 0.98, 36, -14)
    rng = np.random.default_rng(5)
    metal = kit.brass()
    bowl = kit.Bowl(0.130, 0.078, 0.0024, metal)
    kit.handles(bowl, metal)
    pieces = food(620, bowl, 0.036, rng)
    kit.Surface(bowl, kit.material("gravy", (0.62, 0.20, 0.025), Roughness=0.25), 60, 96).place(0.030)
    bpy.ops.import_scene.gltf(filepath=spoon_file)
    wood = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    bpy.ops.object.select_all(action="DESELECT")
    points = np.array([wood.matrix_world @ v.co for v in wood.data.vertices])
    size = np.ptp(points, axis=0)
    longest = int(np.argmax(size))
    tip = points.mean(0)
    tip[longest] = points[:, longest].min() + 0.03
    local = points - tip
    wood.parent = None
    wood.matrix_world.identity()
    axis = np.zeros(3)
    axis[longest] = 1
    rest = pieces.rest.copy()

    def frame(index):
        a = math.tau * index / (FRAMES - 1) - 0.6
        at = np.array([0.060 * math.cos(a), 0.060 * math.sin(a), 0.044])
        handle = Vector((0.40 + 0.22 * math.cos(a), 0.16 + 0.22 * math.sin(a), 0.92)).normalized()
        turn = np.array(Vector(axis).rotation_difference(handle).to_matrix())
        wood.data.vertices.foreach_set("co", (local @ turn.T + at).astype(np.float32).ravel())
        wood.data.update()
        away = rest[:, :2] - at[:2]
        near = np.exp(-(np.hypot(*away.T) / 0.032) ** 2)
        moved = rest.copy()
        moved[:, 2] += 0.012 * near
        moved[:, :2] += 0.018 * near[:, None] * np.array([-math.sin(a), math.cos(a)])
        pieces.place(moved, 0.10 * near, 1.0, bowl)

    shoot(scene, name, frame)


def toss(name):
    """A frying pan flicks, and everything turns over in the air."""
    scene, _ = stage((0.05, 0, 0.085), 1.28, 24, -10)
    rng = np.random.default_rng(6)
    iron = kit.material("iron", (0.035, 0.034, 0.036), Roughness=0.35, Metallic=0.7)
    bowl = kit.Bowl(0.125, 0.036, 0.0030, iron, belly=0.6)
    grip = kit.material("grip", (0.30, 0.15, 0.07), Roughness=0.5)
    rows = [(0.122, 0.010), (0.16, 0.008), (0.17, 0.012), (0.30, 0.013), (0.315, 0.009)]
    verts = [(x, half * math.cos(b), 0.034 + (x - 0.12) * 0.22 + half * 0.6 * math.sin(b)) for x, half in rows for b in np.arange(16) / 16 * math.tau]
    handle = kit.mesh_object("grip", verts, [(16 * r + k, 16 * r + (k + 1) % 16, 16 * r + 16 + (k + 1) % 16, 16 * r + 16 + k) for r in range(4) for k in range(16)] + [tuple(range(64, 80))], grip)
    handle.parent = bowl.object
    pieces = food(170, bowl, 0.016, rng)
    rest, high, late = pieces.rest.copy(), rng.uniform(0.10, 0.20, 170), rng.uniform(0, 0.12, 170)

    def frame(index):
        t = index / (FRAMES - 1)
        tilt = 0.16 * math.sin(math.pi * kit.ease(t, 0.0, 0.34)) - 0.05 * math.sin(math.pi * kit.ease(t, 0.75, 1.0))
        bowl.object.rotation_euler = (0, -tilt, 0)
        bowl.object.location = (0.018 * math.sin(math.tau * t), 0, 0.018 * math.sin(math.pi * kit.ease(t, 0.0, 0.5)))
        u = np.clip((t - 0.12 - late) / 0.66, 0, 1)
        up = 4 * u * (1 - u)
        moved = rest.copy()
        moved[:, 2] += high * up + 0.004
        moved[:, 0] += -0.045 * np.sin(math.pi * u) * (rest[:, 0] / 0.12 + 0.3)
        pieces.place(moved, u * (u < 1) * 1.4, 1.0, None)

    shoot(scene, name, frame)


def lid(name):
    scene, _ = stage((0, 0, 0.075), 1.02, 28, -14)
    metal = kit.brass()
    bowl = kit.Bowl(0.130, 0.078, 0.0024, metal)
    kit.handles(bowl, metal)
    food(520, bowl, 0.040, np.random.default_rng(8)).place(np.zeros((520, 3)) - 5)
    pieces = food(520, bowl, 0.040, np.random.default_rng(8))
    pieces.place(pieces.rest, inside=bowl)
    cover = kit.lathe([(0.133, 0.0), (0.135, 0.002), (0.130, 0.006)] + [(0.130 * math.cos(a), 0.006 + 0.030 * math.sin(a)) for a in np.linspace(0.05, 1.50, 30)]
                      + [(0.010, 0.0365), (0.008, 0.042), (0.013, 0.048), (0.013, 0.054), (0.008, 0.058), (0.0001, 0.059)], kit.brass(color=(0.86, 0.60, 0.28)))

    def frame(index):
        down = kit.ease(index / (FRAMES - 1), 0.08, 0.72)
        cover.location = (0.16 * (1 - down), 0, 0.082 + 0.20 * (1 - down))
        cover.rotation_euler = (0, 0.6 * (1 - down), 0)

    shoot(scene, name, frame)


MAKE = {**{f"packet-{c}": pour for c in COLOURS}, **{f"spoon-{c}": pour for c in ("white", "yellow", "red", "brown")},
        "flame-low": flame, "flame-medium": flame, "flame-high": flame, "stir": stir, "toss": toss, "lid": lid}
for thing in wanted or MAKE:
    MAKE[thing](thing)
