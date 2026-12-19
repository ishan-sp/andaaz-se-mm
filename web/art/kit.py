"""Shared pieces for the rendered food: brass, light, and thousands of small things that fall and settle.

Everything is built in code (no scanned food), so any ingredient can be added as one line in katori.py.
Units are metres. Blender 5.3, Cycles on the GPU. See README.md in this folder.
"""
import math
import pathlib

import bpy
import numpy as np
from mathutils import Vector

TAU = 2 * math.pi


def setup(width, height, samples, hdr, transparent=True, look="AgX - Medium High Contrast"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.max_bounces = 8
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = look
    world = bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    env = nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdr)
    links.new(env.outputs[0], nodes["Background"].inputs[0])
    nodes["Background"].inputs[1].default_value = 0.5
    return scene


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def area_light(loc, size, power, color, at):
    data = bpy.data.lights.new("light", "AREA")
    data.size, data.energy, data.color = size, power, color
    obj = link(bpy.data.objects.new("light", data))
    obj.location = loc
    obj.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def camera(lens, fstop):
    data = bpy.data.cameras.new("camera")
    obj = link(bpy.data.objects.new("camera", data))
    bpy.context.scene.camera = obj
    data.lens, data.dof.use_dof, data.dof.aperture_fstop = lens, True, fstop
    return obj


def aim(cam, at, distance, elevation, azimuth):
    """Degrees. The focus stays on the food, not on the rim."""
    e, a = math.radians(elevation), math.radians(azimuth)
    at = Vector(at)
    cam.location = at + distance * Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.rotation_euler = (at - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.focus_distance = distance


def material(name, color, **inputs):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    for key, value in inputs.items():
        bsdf.inputs[key.replace("_", " ")].default_value = value
    return mat


def brass(scale=70, depth=0.0011, color=(0.83, 0.53, 0.20)):
    """Hand-hammered: each Voronoi cell is one blow of the hammer."""
    mat = material("brass", color, Metallic=1.0, Roughness=0.24)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coord = nodes.new("ShaderNodeTexCoord")
    cells = nodes.new("ShaderNodeTexVoronoi")
    cells.feature = "SMOOTH_F1"
    cells.inputs["Scale"].default_value = scale
    cells.inputs["Smoothness"].default_value = 0.35
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = depth
    bump.inputs["Strength"].default_value = 0.6
    links.new(coord.outputs["Object"], cells.inputs["Vector"])
    links.new(cells.outputs["Distance"], bump.inputs["Height"])
    links.new(bump.outputs[0], bsdf.inputs["Normal"])
    age = nodes.new("ShaderNodeTexNoise")
    age.inputs["Scale"].default_value = 18
    age.inputs["Detail"].default_value = 6
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.16, 0.42
    links.new(coord.outputs["Object"], age.inputs["Vector"])
    links.new(age.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], bsdf.inputs["Roughness"])
    return mat


def mesh_object(name, verts, faces, mats, smooth=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    if smooth:
        mesh.shade_smooth()
    for mat in mats if isinstance(mats, list) else [mats]:
        mesh.materials.append(mat)
    return link(bpy.data.objects.new(name, mesh))


def lathe(profile, mat, segments=192):
    """Spins (r, z) points around the z axis."""
    verts = [(r * math.cos(TAU * k / segments), r * math.sin(TAU * k / segments), z)
             for r, z in profile for k in range(segments)]
    faces = [(i * segments + k, i * segments + (k + 1) % segments,
              (i + 1) * segments + (k + 1) % segments, (i + 1) * segments + k)
             for i in range(len(profile) - 1) for k in range(segments)]
    return mesh_object("lathe", verts, faces, mat)


class Bowl:
    """A round-bottomed vessel. `inner(z)` is where its inside wall is, so nothing pokes through."""

    def __init__(self, radius, depth, wall, mat, belly=0.93):
        self.radius, self.depth, self.belly = radius, depth, belly
        t = np.linspace(0, 1, 40)
        inside = [(self.inner(z), z + wall) for z in (1 - t) * depth]
        outside = [(self.inner(z) + wall, z) for z in t * depth]
        rim = [(radius + wall / 2 + wall * 1.5 * math.cos(a), depth + wall + wall * 1.5 * math.sin(a))
               for a in np.linspace(-0.9, math.pi + 0.3, 12)]
        self.object = lathe([(0.0001, 0)] + outside + rim + inside + [(0.0001, wall)], mat)

    def inner(self, z):
        return self.radius * np.sqrt(np.clip(1 - self.belly * (1 - np.clip(np.asarray(z) / self.depth, 0, 1)) ** 2, 0.02, 1))


def handles(bowl, mat, size=0.030, tube=0.0048):
    """The two loops every kadhai has."""
    for side in (-1, 1):
        ring = 36
        verts, faces = [], []
        for i in range(ring + 1):
            a = math.pi * i / ring
            center = np.array([side * (bowl.radius + size * 1.05 * math.sin(a)), size * 1.35 * math.cos(a), bowl.depth - 0.006 + 0.016 * math.sin(a)])
            out = np.array([side * math.sin(a), math.cos(a), 0.0])
            for k in range(16):
                b = TAU * k / 16
                verts.append(center + tube * (math.cos(b) * out + math.sin(b) * np.array([0, 0, 1.0])))
        for i in range(ring):
            for k in range(16):
                faces.append((i * 16 + k, i * 16 + (k + 1) % 16, (i + 1) * 16 + (k + 1) % 16, (i + 1) * 16 + k))
        mesh_object("handle", verts, faces, mat)


# --- things that fall -----------------------------------------------------------------------------

def shreds(n, rng, length=(0.010, 0.026), width=0.00155, thick=0.00095):
    """Grated strands, every one different: bent, twisted and thinner at the ends."""
    rings, sides = 8, 6
    s = np.linspace(-0.5, 0.5, rings)[None, :]
    size = rng.uniform(*length, (n, 1))
    bend, lift, twist = rng.normal(0, 0.8, (n, 1)), rng.normal(0, 0.6, (n, 1)), rng.normal(0, 1.8, (n, 1))
    center = np.stack([s * size, bend * size * (s ** 2 - 0.08), lift * size * (s ** 3)], -1)
    taper = np.clip(1.15 - (2 * np.abs(s)) ** 3, 0.25, 1) * rng.uniform(0.75, 1.3, (n, 1))
    a = np.arange(sides) / sides * TAU
    y, z = np.cos(a) * width, np.sin(a) * thick
    roll = (twist * s)[..., None]
    ring = np.stack([np.zeros((n, rings, sides)), y * np.cos(roll) - z * np.sin(roll), y * np.sin(roll) + z * np.cos(roll)], -1)
    verts = (center[:, :, None] + ring * taper[..., None, None]).reshape(n, -1, 3)
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k)
             for i in range(rings - 1) for k in range(sides)]
    faces += [tuple(range(sides))[::-1], tuple((rings - 1) * sides + k for k in range(sides))]
    return verts, faces


def blobs(n, rng, size, jitter=0.2, power=1.0, bend=0.0, dent=0.0, point=0.0, u=12, v=8):
    """Ellipsoids, and what can be made from them: cubes (power<1), cashews (bend), raisins (dent), almonds (point)."""
    th = np.linspace(0.0, math.pi, v + 1)
    ph = np.arange(u) / u * TAU
    sign = lambda x: np.sign(x) * np.abs(x) ** power
    x = np.repeat(sign(np.cos(th))[:, None], u, 1)
    y = sign(np.sin(th))[:, None] * sign(np.cos(ph))[None]
    z = sign(np.sin(th))[:, None] * sign(np.sin(ph))[None]
    base = np.stack([x, y, z], -1).reshape(-1, 3)
    verts = np.repeat(base[None], n, 0)
    if point:
        verts[..., 1:] *= (1 - point * np.clip(verts[..., :1], 0, 1) ** 1.5)
    if dent:
        phase = rng.uniform(0, TAU, (n, 1, 3))
        ridges = np.sin(verts[..., [1]] * 7 + phase[..., [0]]) + np.sin(verts[..., [2]] * 9 + verts[..., [0]] * 3 + phase[..., [1]])
        verts = verts * (1 + dent * 0.5 * ridges)
    verts = verts * np.asarray(size)[None, None] * rng.uniform(1 - jitter, 1 + jitter, (n, 1, 3)) / 2
    if bend:
        verts[..., 1] += bend * verts[..., 0] ** 2 / size[0]
    faces = [(i * u + k, i * u + (k + 1) % u, (i + 1) * u + (k + 1) % u, (i + 1) * u + k) for i in range(v) for k in range(u)]
    return verts, faces


def rotations(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch), np.cos(roll), np.sin(roll)
    return np.stack([
        np.stack([cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], -1),
        np.stack([sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], -1),
        np.stack([-sp, cp * sr, cp * cr], -1)], -2)


def toned(name, light, dark, **inputs):
    """A material whose shade differs from piece to piece."""
    mat = material(name, light, **inputs)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    tone = nodes.new("ShaderNodeAttribute")
    tone.attribute_name = "tone"
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.name = "tone mix"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*light, 1), (*dark, 1)
    links.new(tone.outputs["Fac"], mix.inputs[0])
    links.new(mix.outputs[2], nodes["Principled BSDF"].inputs["Base Color"])
    return mat


class Pieces:
    """Many separate pieces in one mesh. `place` moves all of them at once, which keeps a frame to seconds."""

    def __init__(self, shape, mat, rng, rest, flat=0.35):
        self.local, faces = shape
        n, self.per, _ = self.local.shape
        self.n, self.rest = n, rest
        every = [tuple(i * self.per + f for f in face) for i in range(n) for face in faces]
        self.object = mesh_object("pieces", np.zeros((n * self.per, 3)), every, mat)
        tone = self.object.data.attributes.new("tone", "FLOAT", "POINT")
        tone.data.foreach_set("value", np.repeat(rng.random(n), self.per).astype(np.float32))
        self.angles = np.stack([rng.uniform(0, TAU, n), rng.normal(0, flat, n), rng.uniform(0, TAU, n) if flat > 0.2 else rng.normal(0, flat, n)])
        self.spin = rng.normal(0, 7, (3, n))
        self.start = rng.normal(0, 1, (2, n))

    def place(self, position, ahead=None, scale=1.0, inside=None):
        """`ahead`: seconds until each piece lands, used for tumbling."""
        turn = np.zeros(self.n) if ahead is None else ahead
        matrix = rotations(*(self.angles + self.spin * turn))
        points = np.einsum("nij,nvj->nvi", matrix, self.local * np.asarray(scale).reshape(-1, 1, 1) if np.ndim(scale) else self.local * scale)
        points += position[:, None]
        if inside:  # keep every point off the wall of the bowl
            points[..., 2] = np.maximum(points[..., 2], 0.0045)
            r = np.hypot(points[..., 0], points[..., 1])
            wall = inside.inner(points[..., 2] - 0.0024) - 0.0012
            points[..., :2] *= np.where(points[..., 2] < inside.depth, np.minimum(1, wall / np.maximum(r, 1e-6)), 1)[..., None]
        mesh = self.object.data
        mesh.vertices.foreach_set("co", points.astype(np.float32).ravel())
        mesh.update()

    def fall(self, t, land, spread=0.4, gravity=2.6, ceiling=0.6, where=None, scale=1.0, speed=0.25, inside=None):
        """Where the pieces are at time t, when each lands at `land`. Slower than life, so it can be seen."""
        ahead = np.maximum(land - t, 0)
        rest = self.rest if where is None else where
        drop = speed * ahead + gravity * ahead ** 2 / 2
        position = rest.copy()
        near = np.clip(drop / ceiling, 0, 1)[:, None]
        position[:, :2] = rest[:, :2] * (1 - near * (1 - spread)) + self.start.T * 0.016 * near
        position[:, 2] += drop
        size = np.where(drop > ceiling, 0.0, 1.0) * scale
        self.place(position, ahead, size, inside)


def heap(n, bowl, level, dome, rng, rough=0.006, floor=0.004, margin=0.006):
    """Rest positions that fill the bowl up to `level`, higher in the middle."""
    points = np.empty((0, 3))
    while len(points) < n:
        z = rng.uniform(floor, level + dome, n * 2)
        a, r = rng.uniform(0, TAU, n * 2), bowl.radius * np.sqrt(rng.random(n * 2))
        wall = bowl.inner(z) - margin
        top = level + dome * (1 - (r / bowl.radius) ** 2) + rough * np.sin(a * 3 + r * 60) * np.cos(a * 5 - r * 40)
        keep = (r < wall) & (z < top)
        points = np.concatenate([points, np.stack([r * np.cos(a), r * np.sin(a), z], -1)[keep]])
    return points[:n]


class Surface:
    """A round liquid surface that can rise, ripple and swell up to a stream that feeds it."""

    def __init__(self, bowl, mat, rings=150, segments=200):
        self.bowl, self.rings, self.segments = bowl, rings, segments
        self.u = np.repeat(np.linspace(0, 1, rings + 1), segments)
        self.a = np.tile(np.arange(segments) / segments * TAU, rings + 1)
        faces = [(i * segments + k, (i + 1) * segments + k, (i + 1) * segments + (k + 1) % segments, i * segments + (k + 1) % segments)
                 for i in range(rings) for k in range(segments)]
        self.object = mesh_object("surface", np.zeros((len(self.u), 3)), faces, mat)

    def place(self, level, radius=None, ripple=0.0, phase=0.0, at=(0, 0), swell=0.0, width=0.01, edge=0.0):
        r = self.u * (self.bowl.inner(level) if radius is None else radius)
        if radius is not None:
            r = r * (1 + 0.06 * np.sin(self.a * 3 + 1) + 0.04 * np.sin(self.a * 5))
        x, y = r * np.cos(self.a), r * np.sin(self.a)
        d = np.hypot(x - at[0], y - at[1])
        z = level + ripple * np.cos(d * 330 - phase) * np.exp(-d * 24) + ripple * 0.5 * np.sin(x * 90 + phase * 0.6) * np.cos(y * 75 - phase * 0.4)
        z += swell * np.exp(-(d / width) ** 1.3)
        z -= edge * np.clip(self.u, 0, 1) ** 8
        if level < -1:
            z[:] = level
        self.object.data.vertices.foreach_set("co", np.stack([x, y, z], -1).astype(np.float32).ravel())
        self.object.data.update()


class Stream:
    """A falling thread of liquid: thinner as it speeds up, never quite straight."""

    def __init__(self, mat, rings=90, sides=32):
        self.rings, self.sides = rings, sides
        faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k)
                 for i in range(rings - 1) for k in range(sides)]
        faces += [tuple(range(sides))[::-1], tuple((rings - 1) * sides + k for k in range(sides))]
        self.object = mesh_object("stream", np.zeros((rings * sides, 3)), faces, mat)

    def place(self, at, top, bottom, radius=0.0085, phase=0.0, round_top=False, round_bottom=False):
        f = np.linspace(0, 1, self.rings)[:, None]
        z = bottom + (top - bottom) * f
        a = (np.arange(self.sides) / self.sides * TAU)[None]
        fallen = np.clip(0.62 - z, 0, 1)
        width = radius / (1 + 2.6 * fallen) ** 0.5 * (1 + 0.06 * np.sin(z * 60 + phase) + 0.03 * np.sin(z * 133 + phase * 1.7))
        wide = 1 + 0.28 * np.sin(z * 16 + phase * 0.3) * np.cos(a * 2)  # a little ribbon-like, as milk from a lip is
        if round_bottom:
            width = width * np.sqrt(np.clip(f / 0.06, 0, 1))
        if round_top:
            width = width * np.sqrt(np.clip((1 - f) / 0.12, 0, 1))
        x = at[0] + 0.004 * np.sin(z * 13 + phase * 0.5) * (z - bottom) / 0.4 + width * wide * np.cos(a)
        y = at[1] + 0.003 * np.sin(z * 11 + phase * 0.4) * (z - bottom) / 0.4 + width * np.sin(a)
        points = np.stack([x, y, np.broadcast_to(z, x.shape)], -1)
        self.object.data.vertices.foreach_set("co", points.astype(np.float32).ravel())
        self.object.data.update()

    def hide(self, hidden):
        self.object.hide_render = hidden


def ease(t, start, end):
    """0 before start, 1 after end, smooth between."""
    x = min(max((t - start) / (end - start), 0.0), 1.0)
    return x * x * (3 - 2 * x)


def blend(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


# --- one animated picture -------------------------------------------------------------------------

FRAMES, FPS, SIDE = 36, 18, 512  # every asset has the same shape, so the page can play any of them


def shoot(scene, out, name, frame, after=None, only=None):
    """Calls frame(0..35) and saves OUT/NAME/NN.png. Finished pictures are skipped. The last one is also the still."""
    folder = pathlib.Path(out) / name
    folder.mkdir(parents=True, exist_ok=True)
    for index in only or range(FRAMES):
        frame(index)
        if after:
            bpy.context.view_layer.update()
            after(index)
        path = folder / f"{index:02d}.png"
        if path.exists():
            continue
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)


def bounce(t, land, height=0.10, gravity=3.2, spring=0.42):
    """Height above its place of something dropped so that it first lands at `land`, then bounces and settles."""
    if t < land:
        return min(gravity * (land - t) ** 2 / 2, height * 4)
    speed, start = math.sqrt(2 * gravity * height) * spring, land
    while speed > 0.03:
        last = 2 * speed / gravity
        if t < start + last:
            return speed * (t - start) - gravity * (t - start) ** 2 / 2
        start, speed = start + last, speed * spring
    return 0.0
