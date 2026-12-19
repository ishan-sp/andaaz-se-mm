"""One small brass katori per ingredient, filling up. 36 frames each: the last frame is also its still picture.

blender -b -P katori.py -- OUT HDR SPOON [name ...]

To add an ingredient, add a line to THINGS and its other names to web/src/lib/pantry.ts.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import kit  # noqa: E402

out, hdr, _, *wanted = sys.argv[sys.argv.index("--") + 1:]
FRAMES, FPS = kit.FRAMES, 28

# (count, size in metres, light, dark, how the shape differs from an egg)
DRY = {
    "carrot": (2600, "shreds", (0.90, 0.205, 0.018), (0.66, 0.075, 0.008), {}),
    "sugar": (9000, (0.0017,) * 3, (0.96, 0.95, 0.92), (0.86, 0.86, 0.84), dict(power=0.3, u=8, v=5, gloss=0.18, clear=0.35)),
    "salt": (14000, (0.0011,) * 3, (0.95, 0.95, 0.95), (0.88, 0.89, 0.90), dict(power=0.3, u=8, v=5)),
    "jaggery": (420, (0.0090, 0.0078, 0.0070), (0.66, 0.30, 0.055), (0.42, 0.15, 0.022), dict(power=0.55, dent=0.14, jitter=0.45, gloss=0.4)),
    "khoya": (620, (0.0085, 0.0072, 0.0066), (0.93, 0.83, 0.62), (0.86, 0.70, 0.44), dict(dent=0.26, jitter=0.5)),
    "paneer": (120, (0.0135, 0.0135, 0.0115), (0.96, 0.93, 0.85), (0.92, 0.87, 0.76), dict(power=0.22, jitter=0.12)),
    "cashew": (120, (0.0215, 0.0085, 0.0078), (0.86, 0.56, 0.25), (0.66, 0.34, 0.11), dict(bend=0.45, u=20, v=14)),
    "almond": (120, (0.0220, 0.0120, 0.0078), (0.40, 0.145, 0.042), (0.24, 0.075, 0.020), dict(point=0.55, dent=0.035, u=20, v=14)),
    "pistachio": (190, (0.0135, 0.0075, 0.0068), (0.45, 0.55, 0.13), (0.30, 0.25, 0.10), dict(dent=0.07, u=16, v=12)),
    "raisin": (170, (0.0125, 0.0086, 0.0080), (0.34, 0.10, 0.025), (0.14, 0.030, 0.010), dict(dent=0.12, u=20, v=14, gloss=0.3)),
    "cardamom": (170, (0.0150, 0.0072, 0.0070), (0.36, 0.46, 0.12), (0.21, 0.29, 0.06), dict(point=0.4, dent=0.06, u=18, v=12)),
    "clove": (520, (0.0125, 0.0034, 0.0034), (0.20, 0.075, 0.035), (0.09, 0.032, 0.016), dict(point=0.6, dent=0.08)),
    "cinnamon": (52, (0.0300, 0.0068, 0.0060), (0.48, 0.20, 0.075), (0.30, 0.11, 0.038), dict(power=0.5, dent=0.05, u=18)),
    "saffron": (900, "threads", (0.72, 0.060, 0.008), (0.36, 0.010, 0.004), {}),
    "seeds": (4200, (0.0056, 0.0018, 0.0018), (0.42, 0.25, 0.10), (0.24, 0.13, 0.045), dict(point=0.3)),
    "mustard": (5200, (0.0024,) * 3, (0.10, 0.055, 0.035), (0.045, 0.026, 0.020), dict(jitter=0.15, gloss=0.3)),
    "rice": (3600, (0.0078, 0.0021, 0.0019), (0.95, 0.93, 0.87), (0.88, 0.85, 0.76), dict(gloss=0.3)),
    "dal": (2600, (0.0052, 0.0050, 0.0026), (0.93, 0.56, 0.085), (0.80, 0.40, 0.045), dict(jitter=0.12)),
    "chickpea": (260, (0.0100, 0.0094, 0.0092), (0.85, 0.62, 0.33), (0.72, 0.46, 0.20), dict(dent=0.06, u=18, v=12)),
    "pea": (320, (0.0088,) * 3, (0.28, 0.52, 0.060), (0.17, 0.37, 0.030), dict(jitter=0.1, u=18, v=12, gloss=0.25)),
    "flour": (15000, (0.0013,) * 3, (0.95, 0.92, 0.85), (0.90, 0.86, 0.77), dict(u=6, v=4)),
    "besan": (15000, (0.0013,) * 3, (0.92, 0.72, 0.31), (0.84, 0.60, 0.21), dict(u=6, v=4)),
    "turmeric": (15000, (0.0012,) * 3, (1.0, 0.60, 0.03), (0.95, 0.46, 0.015), dict(u=6, v=4)),
    "chilli": (15000, (0.0012,) * 3, (0.66, 0.055, 0.012), (0.46, 0.025, 0.006), dict(u=6, v=4)),
    "masala": (15000, (0.0013,) * 3, (0.42, 0.23, 0.095), (0.26, 0.13, 0.050), dict(u=6, v=4)),
    "onion": (210, (0.0110, 0.0100, 0.0040), (0.94, 0.70, 0.78), (0.70, 0.22, 0.40), dict(power=0.4, jitter=0.3, gloss=0.2, clear=0.2)),
    "tomato": (150, (0.0125, 0.0115, 0.0098), (0.82, 0.090, 0.028), (0.66, 0.040, 0.014), dict(power=0.35, jitter=0.25, gloss=0.12)),
    "potato": (120, (0.0135, 0.0130, 0.0125), (0.93, 0.80, 0.44), (0.86, 0.68, 0.30), dict(power=0.25, jitter=0.15, gloss=0.35)),
    "green-chilli": (46, (0.0320, 0.0064, 0.0062), (0.20, 0.48, 0.045), (0.11, 0.32, 0.022), dict(point=0.7, bend=0.3, u=18, v=14, gloss=0.18)),
    "herbs": (640, (0.0120, 0.0092, 0.0007), (0.15, 0.40, 0.045), (0.070, 0.24, 0.022), dict(bend=0.4, jitter=0.4)),
    "ginger": (300, (0.0100, 0.0032, 0.0028), (0.90, 0.76, 0.42), (0.80, 0.62, 0.28), dict(power=0.4, jitter=0.35)),
    "coconut": (2600, "shreds", (0.97, 0.96, 0.93), (0.90, 0.89, 0.85), {}),
    "chicken": (64, (0.0205, 0.0165, 0.0140), (0.93, 0.60, 0.47), (0.84, 0.44, 0.34), dict(power=0.6, dent=0.12, jitter=0.25, gloss=0.22, clear=0.0)),
    "fish": (46, (0.0260, 0.0185, 0.0110), (0.95, 0.80, 0.70), (0.86, 0.60, 0.50), dict(power=0.45, dent=0.07, jitter=0.2, gloss=0.2)),
    "prawn": (78, (0.0250, 0.0105, 0.0100), (0.96, 0.56, 0.38), (0.88, 0.36, 0.20), dict(bend=0.75, dent=0.07, u=22, v=16, point=0.4, gloss=0.2)),
    "mince": (1300, (0.0068, 0.0052, 0.0048), (0.66, 0.27, 0.20), (0.46, 0.15, 0.11), dict(dent=0.2, jitter=0.4, gloss=0.3)),
    "butter": (64, (0.0165, 0.0160, 0.0130), (0.98, 0.84, 0.42), (0.95, 0.76, 0.30), dict(power=0.2, jitter=0.12, gloss=0.25)),
    "capsicum": (150, (0.0240, 0.0066, 0.0034), (0.20, 0.50, 0.050), (0.10, 0.33, 0.025), dict(power=0.6, bend=0.45, u=18, v=12, gloss=0.12)),
    "spinach": (260, (0.0230, 0.0165, 0.0008), (0.10, 0.31, 0.040), (0.045, 0.18, 0.020), dict(bend=0.3, jitter=0.3, point=0.5, gloss=0.3)),
    "mushroom": (120, (0.0185, 0.0155, 0.0062), (0.92, 0.84, 0.72), (0.66, 0.50, 0.36), dict(power=0.8, dent=0.07, jitter=0.25)),
    "corn": (520, (0.0084, 0.0070, 0.0056), (0.98, 0.76, 0.12), (0.92, 0.62, 0.06), dict(power=0.7, jitter=0.12, gloss=0.2)),
    "pieces": (190, (0.0115, 0.0100, 0.0090), (0.74, 0.60, 0.40), (0.56, 0.42, 0.26), dict(power=0.5, dent=0.06, jitter=0.3)),
}
LIQUID = {  # colour, gloss, how much light passes
    "milk": ((0.96, 0.925, 0.86), 0.12, 0.0), "ghee": ((0.95, 0.56, 0.055), 0.05, 0.3), "oil": ((0.95, 0.72, 0.16), 0.03, 0.75),
    "water": ((0.90, 0.97, 1.0), 0.02, 0.95), "cream": ((0.97, 0.93, 0.84), 0.22, 0.0), "curd": ((0.97, 0.95, 0.91), 0.28, 0.0),
    "honey": ((0.86, 0.42, 0.030), 0.04, 0.6), "rose-water": ((0.98, 0.78, 0.80), 0.02, 0.9), "egg": ((0.97, 0.62, 0.075), 0.10, 0.0), "gravy": ((0.74, 0.16, 0.030), 0.22, 0.0),
    "lemon-juice": ((0.96, 0.92, 0.58), 0.03, 0.75),
}


def build(name):
    scene = kit.setup(kit.SIDE, kit.SIDE, 64, hdr, look="AgX - Punchy")
    rng = np.random.default_rng(sum(map(ord, name)))
    bowl = kit.Bowl(0.050, 0.034, 0.0016, kit.brass(scale=170, depth=0.0005), belly=0.86)
    kit.area_light((-0.30, -0.16, 0.32), 0.22, 2.6, (1, 0.96, 0.90), (0, 0, 0.03))
    kit.area_light((0.24, 0.24, 0.17), 0.12, 1.8, (1, 0.78, 0.52), (0, 0, 0.03))
    ground = kit.mesh_object("ground", [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)],
                             kit.material("ground", (0.03,) * 3, Roughness=1.0, Specular_IOR_Level=0.0))
    ground.is_shadow_catcher = True
    kit.aim(kit.camera(85, 11), (0, 0, 0.030), 0.345, 36, -18)

    if name in DRY:
        count, size, light, dark, look = DRY[name]
        look = dict(look)
        gloss, clear = look.pop("gloss", 0.5), look.pop("clear", 0.0)
        if size == "shreds":
            shape, span = kit.shreds(count, rng, length=(0.008, 0.019), width=0.0012, thick=0.0008), 0.010
        elif size == "threads":
            shape, span = kit.shreds(count, rng, length=(0.012, 0.022), width=0.00036, thick=0.00030), 0.010
        else:
            shape, span = kit.blobs(count, rng, size, **look), max(size)
        mat = kit.toned(name, light, dark, Roughness=gloss, Subsurface_Weight=0.2 if span < 0.011 else 0.06, Subsurface_Scale=0.0015, Transmission_Weight=clear)
        fine = span < 0.003
        rest = kit.heap(count, bowl, 0.027, 0.0125, rng, rough=0.0004 if fine else 0.0015, floor=0.003, margin=min(span * 0.42, 0.006) + 0.0005)
        if fine:  # a fine powder is a skin over a solid heap
            depth = rng.random(count) ** 2 * 0.004
            r = np.hypot(rest[:, 0], rest[:, 1])
            rest[:, 2] = np.maximum(0.027 + 0.0125 * (1 - (r / bowl.radius) ** 2) - depth, 0.004)
            rest[:, :2] *= np.minimum(1, (bowl.inner(rest[:, 2]) - 0.001) / np.maximum(r, 1e-6))[:, None]
        pieces = kit.Pieces(shape, mat, rng, rest, flat=0.3)
        order = np.argsort(np.argsort(rest[:, 2] + rng.normal(0, 0.003, count))) / count
        land = 0.16 + 0.98 * order
        core = kit.Surface(bowl, kit.material("core", kit.blend(light, dark, 0.6) if span < 0.011 else kit.blend(dark, (0.02, 0.01, 0.005), 0.55), Roughness=0.8), 60, 96)

        def frame(t):
            pieces.fall(t, land, spread=0.30, gravity=1.6, ceiling=0.10, speed=0.12, inside=bowl)
            full = kit.ease(t, 0.16, 1.14)
            low = 0.0015 if fine else 0.007 if span < 0.011 else 0.014
            core.place(0.003 + (0.024 - low) * full if full > 0.02 else -5, swell=0.0115 * full, width=0.032)
    else:
        color, gloss, clear = LIQUID[name]
        mat = kit.material(name, color, Roughness=gloss, Subsurface_Weight=0.0 if clear else 0.5, Subsurface_Scale=0.003, Transmission_Weight=clear, IOR=1.36, Coat_Weight=0.4)
        if not clear:
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (1, 0.95, 0.88, 1), 0.10
        surface, stream = kit.Surface(bowl, mat, 90, 128), kit.Stream(mat)
        at = (0.008, -0.004)

        def frame(t):
            full = kit.ease(t, 0.10, 1.10)
            level = 0.004 + 0.0255 * full
            front, tail = t, t - 0.95
            bottom = max(0.16 - 0.4 * front - 2.2 * front ** 2, level - 0.001)
            top = 0.16 if tail < 0 else 0.16 - 0.4 * tail - 2.6 * tail ** 2
            on = top > bottom + 0.002 and t > 0
            stream.hide(not on)
            stream.place(at, max(top, bottom + 0.002), bottom, radius=0.0036, phase=t * 17, round_top=tail >= 0, round_bottom=front < 0.2)
            busy = float(on and front > 0.17)
            surface.place(level if t > 0.17 else -5, ripple=0.00035 * busy, phase=t * 26, at=at, swell=0.003 * busy, width=0.0042)

    folder = pathlib.Path(out) / name
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(FRAMES):
        path = folder / f"{index:02d}.png"
        if path.exists():
            continue
        frame(index / FPS if index < FRAMES - 1 else 99)
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)


for thing in wanted or [*DRY, *LIQUID]:
    build(thing)
