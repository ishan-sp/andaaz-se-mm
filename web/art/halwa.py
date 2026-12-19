"""Gajar ka halwa, from an empty kadhai to the finished dish.

blender -b -P halwa.py -- pan  OUT HDR SPOON [first last step]   the home page sequence (transparent)
blender -b -P halwa.py -- film OUT HDR SPOON [first last step]   the illustrated video behind the sample recipe
"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import kit  # noqa: E402
from kit import blend, ease  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
kind, out, hdr, spoon_file = args[:4]
first, last, step = (int(a) for a in args[4:7]) if len(args) > 6 else (0, None, 1)
FILM = kind == "film"
FPS = 12 if FILM else 24
LAST = 120 * FPS if FILM else 119

scene = kit.setup(*((768, 432, 48) if FILM else (1120, 1120, 110)), hdr, transparent=not FILM)
rng = np.random.default_rng(7)

metal = kit.brass()
pan = kit.Bowl(0.16, 0.092, 0.0024, metal)
kit.handles(pan, metal)

# When things happen, in seconds. The film follows the sample recipe (backend/src/andaaz/sample.py).
if FILM:
    GHEE, CARROT, MILK, MORE, COOK, NUTS = (9, 11), (21, 29), (45, 48), (60, 62), (62, 108), (97, 98.2)
    SUGAR, KHOYA, SPICE, GHEE2 = (68, 70), (74, 75.2), (81, 82.2), (89, 90)
    RAISINS, SAFFRON, DARK = (100, 101.2), (110, 112.2), (51, 58)
    STIRS = [(30, 41), (63, 66.5), (76.5, 80), (84, 88), (91.5, 95.5), (103, 108)]
else:
    GHEE, CARROT, MILK, MORE, COOK, NUTS = (0.0, 0.75), (0.95, 2.05), (2.2, 3.1), None, (3.15, 4.2), (4.15, 4.75)
    STIRS = [(3.2, 4.15)]

# --- what is in the pan ---------------------------------------------------------------------------
RAW, RAW2 = (0.90, 0.205, 0.018), (0.66, 0.075, 0.008)
DONE, DONE2 = (0.80, 0.150, 0.014), (0.52, 0.058, 0.006)
carrot_mat = kit.toned("carrot", RAW, RAW2, Roughness=0.34, Subsurface_Weight=0.3, Subsurface_Scale=0.003, Coat_Weight=0.2, Coat_Roughness=0.15)
COUNT = 17000
rest = kit.heap(COUNT, pan, 0.060, 0.030, rng, margin=0.004)
carrot = kit.Pieces(kit.shreds(COUNT, rng), carrot_mat, rng, rest)
raw_shape = carrot.local
order = np.argsort(np.argsort(rest[:, 2] + rng.normal(0, 0.006, COUNT))) / COUNT
carrot_land = CARROT[0] + 0.28 + (CARROT[1] - CARROT[0] - 0.28) * order
core = kit.Surface(pan, kit.material("core", DONE, Roughness=0.6))  # what lies under the strands

ghee_mat = kit.material("ghee", (0.93, 0.66, 0.16), Roughness=0.06, Subsurface_Weight=0.5, Subsurface_Scale=0.006, Coat_Weight=0.6)
pool = kit.Surface(pan, ghee_mat)
lump_shape = kit.blobs(1, rng, (0.052, 0.046, 0.034), jitter=0, dent=0.05, u=48, v=32)
lump = kit.Pieces(lump_shape, kit.material("lump", (0.95, 0.74, 0.28), Roughness=0.25, Subsurface_Weight=0.8, Subsurface_Scale=0.01), rng, np.array([[0.0, 0.0, 0.016]]), flat=0.05)

MILK_WHITE, MILK_COOKED = (0.96, 0.925, 0.86), (0.80, 0.36, 0.11)
milk_mat = kit.material("milk", MILK_WHITE, Roughness=0.13, Subsurface_Weight=0.5, Subsurface_Scale=0.004, Coat_Weight=0.5, Coat_Roughness=0.05,
                        Emission_Color=(1.0, 0.95, 0.88, 1), Emission_Strength=0.10)
milk = kit.Surface(pan, milk_mat)
stream = kit.Stream(milk_mat)
SPOT = (0.028, -0.030)
drops_shape = kit.blobs(46, rng, (0.0027, 0.0027, 0.0027), jitter=0.45, u=14, v=10)
drops = kit.Pieces(drops_shape, milk_mat, rng, np.zeros((46, 3)))
drop_at, drop_dir, drop_up = rng.uniform(*MILK, 46), rng.uniform(0, kit.TAU, 46), rng.uniform(0.28, 0.62, 46)


def garnish(shape, mat, count, radius, lift, when, flat=0.5):
    a, r = rng.uniform(0, kit.TAU, count), radius * np.sqrt(rng.random(count))
    z = 0.056 + 0.034 * (1 - (r / pan.radius) ** 2)
    pieces = kit.Pieces(shape, mat, rng, np.stack([r * np.cos(a), r * np.sin(a), z * 0.86 + lift], -1), flat=flat)
    return pieces, np.sort(rng.uniform(when[0] + 0.25, when[1], count))


def toned(name, light, dark, **look):
    return kit.toned(name, light, dark, Subsurface_Weight=0.2, Subsurface_Scale=0.002, **look)


NUT = {
    "cashew": lambda n: (kit.blobs(n, rng, (0.023, 0.0088, 0.0080), bend=0.42, u=20, v=14), toned("cashew", (0.88, 0.62, 0.32), (0.66, 0.36, 0.13), Roughness=0.36)),
    "raisin": lambda n: (kit.blobs(n, rng, (0.0135, 0.009, 0.0085), dent=0.10, u=20, v=14), toned("raisin", (0.30, 0.085, 0.020), (0.12, 0.024, 0.008), Roughness=0.3)),
    "pistachio": lambda n: (kit.blobs(n, rng, (0.0150, 0.0034, 0.0017), power=0.8, u=10, v=8), toned("pistachio", (0.42, 0.56, 0.12), (0.24, 0.34, 0.05), Roughness=0.5)),
    "almond": lambda n: (kit.blobs(n, rng, (0.0165, 0.0058, 0.0012), power=0.85, u=12, v=8), toned("almond", (0.94, 0.85, 0.66), (0.84, 0.66, 0.42), Roughness=0.45)),
    "sugar": lambda n: (kit.blobs(n, rng, (0.0018,) * 3, power=0.35, u=8, v=6), toned("sugar", (0.95, 0.94, 0.90), (0.85, 0.84, 0.80), Roughness=0.2)),
    "khoya": lambda n: (kit.blobs(n, rng, (0.011, 0.009, 0.008), dent=0.26, jitter=0.5, u=14, v=10), toned("khoya", (0.93, 0.83, 0.62), (0.86, 0.70, 0.44), Roughness=0.5)),
    "cardamom": lambda n: (kit.blobs(n, rng, (0.0016,) * 3, u=8, v=6), toned("cardamom", (0.38, 0.40, 0.16), (0.20, 0.20, 0.08), Roughness=0.7)),
    "saffron": lambda n: (kit.shreds(n, rng, length=(0.012, 0.022), width=0.0004, thick=0.0003), toned("saffron", (0.80, 0.07, 0.01), (0.45, 0.015, 0.005), Roughness=0.4)),
}


def added(name, count, radius, when, stirred=None):
    shape, mat = NUT[name](count)
    return *garnish(shape, mat, count, radius, 0.004, when), stirred


if FILM:
    extras = [added("sugar", 1500, 0.065, SUGAR, 73), added("khoya", 130, 0.075, KHOYA, 80), added("cardamom", 900, 0.05, SPICE, 88),
              added("cashew", 26, 0.10, NUTS), added("raisin", 30, 0.105, RAISINS), added("saffron", 60, 0.075, SAFFRON)]
    katori = kit.Bowl(0.050, 0.034, 0.0016, kit.brass(scale=170, depth=0.0005), belly=0.86)
    katori.object.location = (0.205, -0.135, 0)
    waiting = kit.Pieces(*NUT["khoya"](420), rng, kit.heap(420, katori, 0.027, 0.0125, rng, margin=0.005))
    waiting.object.location = katori.object.location
    waiting.place(waiting.rest, inside=katori)
else:
    extras = [added("cashew", 20, 0.105, NUTS), added("raisin", 24, 0.11, NUTS), added("pistachio", 60, 0.118, NUTS), added("almond", 44, 0.118, NUTS)]

# --- the spoon ------------------------------------------------------------------------------------
bpy.ops.import_scene.gltf(filepath=spoon_file)
wood = [o for o in bpy.context.selected_objects if o.type == "MESH"][0]
spoon = kit.link(bpy.data.objects.new("spoon", None))
bpy.context.view_layer.update()
box = np.array([wood.matrix_world @ kit.Vector(c) for c in wood.bound_box])
longest = int(np.argmax(np.ptp(box, axis=0)))
for mod in [wood.modifiers.new("smooth", "SUBSURF")]:
    mod.render_levels = 2
wood.parent = spoon
tip = box.mean(0)
tip[longest] = box[:, longest].min() + 0.03  # the bowl of the spoon
wood.matrix_parent_inverse = kit.bpy.data.objects["spoon"].matrix_world.inverted()
wood.location = wood.location - kit.Vector(tip)
AXIS = [kit.Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1))][longest]

# --- light and camera -----------------------------------------------------------------------------
kit.area_light((-0.75, -0.35, 0.75), 0.55, 15, (1, 0.95, 0.89), (0, 0, 0.05))
kit.area_light((0.62, 0.60, 0.42), 0.28, 11, (1, 0.74, 0.46), (0, 0, 0.05))
kit.area_light((0.1, -0.9, 0.25), 0.5, 2.2, (0.78, 0.87, 1), (0, 0, 0.05))
ground = kit.mesh_object("ground", [(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)], [(0, 1, 2, 3)],
                         kit.material("stone", (0.030, 0.034, 0.034), Roughness=0.34 if FILM else 1.0, Specular_IOR_Level=0.5 if FILM else 0.0))
ground.is_shadow_catcher = not FILM
cam = kit.camera(58 if FILM else 70, 7.1)


def tint(mat, light, dark=None):
    nodes = mat.node_tree.nodes
    if dark is None:
        nodes["Principled BSDF"].inputs["Base Color"].default_value = (*light, 1)
    else:
        nodes["tone mix"].inputs[6].default_value, nodes["tone mix"].inputs[7].default_value = (*light, 1), (*dark, 1)


def frame(index):
    t = index / FPS
    cooked = ease(t, *COOK)
    poured = ease(t, MILK[0] + 0.22, MILK[1] + 0.05)
    if MORE:
        poured = poured * 0.8 + 0.2 * ease(t, *MORE)
    shrink = 1 - 0.14 * cooked

    # ghee: lands, slumps, runs out into a pool
    begin, end = GHEE2 if FILM and t > 60 else GHEE
    drop = max(begin + 0.30 - t, 0)
    melt = ease(t, begin + 0.33, end + (2.5 if FILM else 0.1))
    gone = t > end + (3 if FILM else 0.12)
    floor = 0.074 if begin > 60 else 0.004  # the second spoon lands on top of the halwa
    lump.place(np.array([[0, 0, 0.018 * (1 - melt) + floor + 0.6 * drop + 3.0 * drop ** 2]]), np.array([drop]),
               0.0 if gone or t < begin else 1 - 0.75 * melt)
    pool.place(0.0062 + 0.004 * melt if melt > 0 else -5, radius=0.018 + 0.058 * melt, edge=0.003, ripple=0.0002, phase=t * 6)

    # carrot: falls from the bottom of the heap up; later it is stirred and cooks down
    where = rest.copy()
    turn = sum(ease(t, *s) * (s[1] - s[0]) * (0.55 if FILM else 1.5) for s in STIRS)
    r = np.hypot(where[:, 0], where[:, 1])
    a = np.arctan2(where[:, 1], where[:, 0]) + turn * np.exp(-((r - 0.075) / 0.06) ** 2)
    stir = max((ease(t, s[0], s[0] + 0.25) * (1 - ease(t, s[1] - 0.25, s[1])) for s in STIRS), default=0)
    where[:, 0], where[:, 1] = r * np.cos(a), r * np.sin(a)
    where[:, 2] = 0.004 + (where[:, 2] - 0.004) * shrink + stir * 0.0035 * np.sin(a * 5 + r * 70 + t * 5)
    carrot.local = raw_shape * np.array([1 - 0.42 * cooked, 1 + 0.55 * cooked, 1 + 0.8 * cooked])  # softer, shorter, swollen
    carrot.fall(t, carrot_land, spread=0.32, where=where, inside=pan)
    tint(carrot_mat, blend(RAW, DONE, cooked), blend(RAW2, DONE2, cooked))
    carrot_mat.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value = 0.2 + 0.25 * cooked
    filled = ease(t, CARROT[0] + 0.35, CARROT[1])
    core.place(0.004 + 0.044 * filled * shrink if filled > 0.02 else -5, swell=0.018 * filled, width=0.09)
    tint(core.object.data.materials[0], blend(blend(RAW, RAW2, 0.5), DONE2, cooked))

    # milk: a stream from above, then a level that climbs through the strands and cooks away
    level = 0.018 + 0.0675 * poured - 0.060 * ease(t, COOK[0], COOK[0] + (COOK[1] - COOK[0]) * 0.75)
    pours = [p for p in (MILK, MORE) if p]
    flow = next((p for p in pours if p[0] <= t <= p[1] + 0.3), None)
    busy = 0.0
    if flow:
        front, tail = t - flow[0], t - flow[1]
        bottom = max(0.62 - 0.5 * front - 3.2 * front ** 2, max(level, 0.058) - 0.004)
        top = 0.62 if tail < 0 else 0.62 - 0.5 * tail - 3.2 * tail ** 2
        stream.hide(top <= bottom + 0.004)
        stream.place(SPOT, max(top, bottom + 0.004), bottom, phase=t * 17, round_top=tail >= 0, round_bottom=front < 0.35)
        busy = float(front > 0.3 and top > bottom + 0.004)
    else:
        stream.hide(True)
    milk.place(level if poured > 0.02 and cooked < 0.97 else -5, ripple=0.0007 * max(busy, 0.15 * stir), phase=t * 26, at=SPOT, swell=0.011 * busy, width=0.0105)
    tint(milk_mat, blend(MILK_WHITE, MILK_COOKED, ease(cooked, 0.05, 0.8)))
    since = t - drop_at
    flying = (since > 0.3) & (since < 0.75) & (busy > 0)
    s = np.where(flying, since - 0.3, 0)
    drops.place(np.stack([SPOT[0] + 0.16 * s * np.cos(drop_dir), SPOT[1] + 0.16 * s * np.sin(drop_dir), max(level, 0.075) + drop_up * s - 1.3 * s * s], -1),
                scale=np.where(flying, 1.0, 0.0))

    # what goes on top; in the film these are stirred in again
    for extra in extras:
        pieces, land, stirred = extra
        sunk = ease(t, stirred - 5, stirred) if stirred else 0
        spot = pieces.rest.copy()
        spot[:, 2] -= 0.012 * sunk
        pieces.fall(t, land, spread=0.55, where=spot, scale=1 - sunk)

    # the spoon comes in, goes round, and leaves
    spoon_on = next((s for s in STIRS if s[0] <= t <= s[1]), None)
    wood.hide_render = spoon_on is None
    if spoon_on:
        inside = ease(t, spoon_on[0], spoon_on[0] + 0.28) * (1 - ease(t, spoon_on[1] - 0.28, spoon_on[1]))
        angle = -0.6 + (t - spoon_on[0]) * (0.9 if FILM else 4.2)
        spoon.location = (0.075 * math.cos(angle), 0.075 * math.sin(angle), 0.058 + 0.34 * (1 - inside))
        handle = kit.Vector((0.45 + 0.2 * math.cos(angle), 0.35 + 0.2 * math.sin(angle), 0.92)).normalized()
        spoon.rotation_mode = "QUATERNION"
        spoon.rotation_quaternion = AXIS.rotation_difference(handle)

    if FILM:
        katori.object.hide_render = waiting.object.hide_render = t > KHOYA[0] - 1
        scene.view_settings.exposure = -5.5 * ease(t, DARK[0] - 0.4, DARK[0] + 0.3) * (1 - ease(t, DARK[1] - 0.3, DARK[1] + 0.4))
    if FILM:  # a hand-held look, as a relative filming would
        kit.aim(cam, (0.004 * math.sin(t * 0.5), 0.004 * math.cos(t * 0.37), 0.05), 0.97 - 0.13 * ease(t, 0, 116), 46 + 3 * math.sin(t * 0.11), 8 * math.sin(t * 0.07))
    else:
        f = ease(t, 0, LAST / FPS)
        kit.aim(cam, (0, 0, 0.145 - 0.085 * f), 1.02 - 0.17 * f, 27 + 27 * f, -26 + 44 * f)


pathlib.Path(out).mkdir(parents=True, exist_ok=True)
def wanted(index):
    """The film is drawn in full only while something goes in. ffmpeg blends the quiet parts."""
    t = index / FPS
    moving = any(a - 0.2 <= t <= b + 1 for a, b in (GHEE, CARROT, MILK, MORE, SUGAR, KHOYA, SPICE, GHEE2, NUTS, RAISINS, SAFFRON, (50.5, 50.6), (57.5, 57.6)))
    stirring = any(a <= t <= b for a, b in STIRS)
    return index % (1 if moving else 2 if stirring else 4) == 0


for index in range(first, (LAST if last is None else last) + 1, step):
    if FILM and not wanted(index):
        continue
    path = pathlib.Path(out) / f"{index:04d}.png"
    if path.exists():
        continue
    frame(index)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
