"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] (Blender 5.x), after python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the colour plate, 1280 x 628:
the pedal standing on a warm wooden table), and anchors.json (where every live control sits on the screen).
All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Howlz 0.2.0 / Junkz 0.2.0 (handbook references/pedal-3d-process.md); the table is new in Slicez 0.2.0.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32 if DRAFT else 256
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("Warm room")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.20, 0.17, 0.14, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.08)
nickel = material("Satin nickel", (0.62, 0.62, 0.61), 1.0, 0.30)
black = material("Black knob", (0.010, 0.010, 0.012), 0.0, 0.30, 0.30)
bezel = material("Lamp bezel", (0.01, 0.01, 0.01), 0.0, 0.35, 0.2)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
TEAL = srgb((8, 120, 121))


def node_chain(nt):
    def n(kind, **kw):
        node = nt.nodes.new(kind)
        for k, v in kw.items():
            setattr(node, k, v)
        return node
    return n


def top_material(name, wall, metal, rough_paint, rough_ink, coat_paint, coat_ink, use_mask=True, flake=True):
    """The face print projected straight down onto the top (where the normal points up); plain `wall` colour on the
    sides. Where face_mask.png says bare paint the surface is metallic-flake enamel, elsewhere (ink, panel) matte."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    n = node_chain(nt)
    tc = n("ShaderNodeTexCoord")
    mp = n("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = n("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / "face.png"))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    mtex = n("ShaderNodeTexImage")
    mtex.image = bpy.data.images.load(str(OUT / "face_mask.png"))
    mtex.image.colorspace_settings.name = "Non-Color"
    mtex.extension = "EXTEND"
    mtex.interpolation = "Cubic"
    geo = n("ShaderNodeNewGeometry")
    sep = n("ShaderNodeSeparateXYZ")
    top = n("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = n("ShaderNodeMix", data_type="RGBA")
    mixc.inputs["A"].default_value = (*wall, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], mtex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    # paint amount: 1 on the sides, the mask on the top
    pm = n("ShaderNodeMix", data_type="FLOAT")
    pm.inputs["A"].default_value = 1.0
    nt.links.new(top.outputs["Result"], pm.inputs["Factor"])
    if use_mask:
        nt.links.new(mtex.outputs["Color"], pm.inputs["B"])      # a colour into a float socket reads its average
    else:
        pm.inputs["B"].default_value = 0.0
    paint = pm.outputs["Result"]

    def lerp(lo, hi, name_):
        r = n("ShaderNodeMapRange")
        r.inputs["To Min"].default_value = lo
        r.inputs["To Max"].default_value = hi
        nt.links.new(paint, r.inputs["Value"])
        return r.outputs["Result"]
    mt = n("ShaderNodeMath", operation="MULTIPLY")
    mt.inputs[1].default_value = metal
    nt.links.new(paint, mt.inputs[0])
    nt.links.new(mt.outputs["Value"], bsdf.inputs["Metallic"])
    nt.links.new(lerp(rough_ink, rough_paint, "r"), bsdf.inputs["Roughness"])
    nt.links.new(lerp(coat_ink, coat_paint, "c"), bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    ink_sheen = lerp(0.18, 0.5, "s")
    nt.links.new(ink_sheen, bsdf.inputs["Specular IOR Level"])
    if flake:                                   # a fine metallic sparkle in the paint
        vo = n("ShaderNodeTexNoise")
        vo.inputs["Scale"].default_value = 1400
        vo.inputs["Detail"].default_value = 0
        bump = n("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.05
        bump.inputs["Distance"].default_value = 0.01
        nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
        nt.links.new(vo.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


paint_mat = top_material("Teal metal-flake enamel", TEAL, 0.42, 0.27, 0.55, 0.85, 0.10)
pad_mat = top_material("Rubber pad", (0.012, 0.013, 0.015), 0.0, 0.6, 0.6, 0.0, 0.0, use_mask=False, flake=False)

# ---- the table: planks of warm wood, grain running left to right ------------------------------------------------
wood = bpy.data.materials.new("Oiled wood")
wood.use_nodes = True
wt = wood.node_tree
wb = wt.nodes["Principled BSDF"]
n = node_chain(wt)
tc = n("ShaderNodeTexCoord")
sep = n("ShaderNodeSeparateXYZ")
wt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
PW_ = 3.0                                                # plank width, inches
yn = n("ShaderNodeMath", operation="DIVIDE")
yn.inputs[1].default_value = PW_
wt.links.new(sep.outputs["Y"], yn.inputs[0])
yo = n("ShaderNodeMath", operation="ADD")
yo.inputs[1].default_value = 0.31
wt.links.new(yn.outputs["Value"], yo.inputs[0])
yi = n("ShaderNodeMath", operation="FLOOR")
wt.links.new(yo.outputs["Value"], yi.inputs[0])
yf = n("ShaderNodeMath", operation="FRACT")
wt.links.new(yo.outputs["Value"], yf.inputs[0])
rnd = n("ShaderNodeTexWhiteNoise", noise_dimensions="1D")
wt.links.new(yi.outputs["Value"], rnd.inputs["W"])
# per-plank grain offset
ro = n("ShaderNodeMath", operation="MULTIPLY")
ro.inputs[1].default_value = 60.0
wt.links.new(rnd.outputs["Value"], ro.inputs[0])
gx = n("ShaderNodeMath", operation="ADD")
wt.links.new(sep.outputs["X"], gx.inputs[0])
wt.links.new(ro.outputs["Value"], gx.inputs[1])
comb = n("ShaderNodeCombineXYZ")
wt.links.new(gx.outputs["Value"], comb.inputs["X"])
wt.links.new(sep.outputs["Y"], comb.inputs["Y"])
comb.inputs["Z"].default_value = 0.7
# warp the grain lines: a slow stretched noise bends Y, so the lines wander and swell like real boards
wm_ = n("ShaderNodeMapping")
wm_.inputs["Scale"].default_value = (0.07, 0.45, 1.0)
wt.links.new(comb.outputs["Vector"], wm_.inputs["Vector"])
wn = n("ShaderNodeTexNoise")
wn.inputs["Scale"].default_value = 1.0
wn.inputs["Detail"].default_value = 2.0
wt.links.new(wm_.outputs["Vector"], wn.inputs["Vector"])
wa = n("ShaderNodeMapRange")
wa.inputs["From Min"].default_value = 0.2
wa.inputs["From Max"].default_value = 0.8
wa.inputs["To Min"].default_value = -0.55
wa.inputs["To Max"].default_value = 0.55
wt.links.new(wn.outputs["Fac"], wa.inputs["Value"])
wy = n("ShaderNodeMath", operation="ADD")
wt.links.new(sep.outputs["Y"], wy.inputs[0])
wt.links.new(wa.outputs["Result"], wy.inputs[1])
comb = n("ShaderNodeCombineXYZ")
wt.links.new(gx.outputs["Value"], comb.inputs["X"])
wt.links.new(wy.outputs["Value"], comb.inputs["Y"])
comb.inputs["Z"].default_value = 0.7
gmap = n("ShaderNodeMapping")
gmap.inputs["Scale"].default_value = (0.028, 1.0, 1.0)      # stretched along the grain
wt.links.new(comb.outputs["Vector"], gmap.inputs["Vector"])
wave = n("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Y", wave_profile="SIN")
wave.inputs["Scale"].default_value = 3.4
wave.inputs["Distortion"].default_value = 2.2
wave.inputs["Detail"].default_value = 2.0
wave.inputs["Detail Scale"].default_value = 1.6
wave.inputs["Detail Roughness"].default_value = 0.62
wt.links.new(gmap.outputs["Vector"], wave.inputs["Vector"])
pmap = n("ShaderNodeMapping")
pmap.inputs["Scale"].default_value = (0.02, 1.0, 1.0)
wt.links.new(comb.outputs["Vector"], pmap.inputs["Vector"])
pores = n("ShaderNodeTexNoise")
pores.inputs["Scale"].default_value = 75
pores.inputs["Detail"].default_value = 7
pores.inputs["Roughness"].default_value = 0.6
wt.links.new(pmap.outputs["Vector"], pores.inputs["Vector"])
ramp = n("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.10
ramp.color_ramp.elements[0].color = (0.14, 0.055, 0.021, 1)
ramp.color_ramp.elements[1].position = 0.95
ramp.color_ramp.elements[1].color = (0.47, 0.245, 0.098, 1)
mid = ramp.color_ramp.elements.new(0.52)
mid.color = (0.31, 0.15, 0.054, 1)
wt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
# per plank tint 0.80 .. 1.18
tint = n("ShaderNodeMapRange")
tint.inputs["To Min"].default_value = 0.85
tint.inputs["To Max"].default_value = 1.15
wt.links.new(rnd.outputs["Value"], tint.inputs["Value"])
c1 = n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
c1.inputs["Factor"].default_value = 1.0
wt.links.new(ramp.outputs["Color"], c1.inputs["A"])
tc_ = n("ShaderNodeCombineColor")
for ch in ("Red", "Green", "Blue"):
    wt.links.new(tint.outputs["Result"], tc_.inputs[ch])
wt.links.new(tc_.outputs["Color"], c1.inputs["B"])
# pores darken a little
pr = n("ShaderNodeMapRange")
pr.inputs["From Min"].default_value = 0.3
pr.inputs["From Max"].default_value = 0.7
pr.inputs["To Min"].default_value = 0.82
pr.inputs["To Max"].default_value = 1.12
wt.links.new(pores.outputs["Fac"], pr.inputs["Value"])
c2 = n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
c2.inputs["Factor"].default_value = 1.0
wt.links.new(c1.outputs["Result"], c2.inputs["A"])
pc_ = n("ShaderNodeCombineColor")
for ch in ("Red", "Green", "Blue"):
    wt.links.new(pr.outputs["Result"], pc_.inputs[ch])
wt.links.new(pc_.outputs["Color"], c2.inputs["B"])
# the seams between planks: a dark groove
dist = n("ShaderNodeMath", operation="MINIMUM")
inv = n("ShaderNodeMath", operation="SUBTRACT")
inv.inputs[0].default_value = 1.0
wt.links.new(yf.outputs["Value"], inv.inputs[1])
wt.links.new(yf.outputs["Value"], dist.inputs[0])
wt.links.new(inv.outputs["Value"], dist.inputs[1])
dm = n("ShaderNodeMath", operation="MULTIPLY")
dm.inputs[1].default_value = PW_
wt.links.new(dist.outputs["Value"], dm.inputs[0])
seam = n("ShaderNodeMapRange")
seam.inputs["From Min"].default_value = 0.0
seam.inputs["From Max"].default_value = 0.035
seam.inputs["To Min"].default_value = 0.08
seam.inputs["To Max"].default_value = 1.0
seam.clamp = True
wt.links.new(dm.outputs["Value"], seam.inputs["Value"])
c3 = n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
c3.inputs["Factor"].default_value = 1.0
wt.links.new(c2.outputs["Result"], c3.inputs["A"])
sc_ = n("ShaderNodeCombineColor")
for ch in ("Red", "Green", "Blue"):
    wt.links.new(seam.outputs["Result"], sc_.inputs[ch])
wt.links.new(sc_.outputs["Color"], c3.inputs["B"])
wt.links.new(c3.outputs["Result"], wb.inputs["Base Color"])
# relief: the grain lines and pores a touch, the seams as grooves
h1 = n("ShaderNodeMath", operation="MULTIPLY_ADD")
wt.links.new(wave.outputs["Fac"], h1.inputs[0])
h1.inputs[1].default_value = 0.35
wt.links.new(pores.outputs["Fac"], h1.inputs[2])
h2 = n("ShaderNodeMath", operation="MULTIPLY")
wt.links.new(h1.outputs["Value"], h2.inputs[0])
wt.links.new(seam.outputs["Result"], h2.inputs[1])
bump = n("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.12
bump.inputs["Distance"].default_value = 0.03
wt.links.new(h2.outputs["Value"], bump.inputs["Height"])
wt.links.new(bump.outputs["Normal"], wb.inputs["Normal"])
wb.inputs["Roughness"].default_value = 0.50
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.35
wb.inputs["Specular IOR Level"].default_value = 0.45


# ---- geometry ----------------------------------------------------------------------------------------------------
def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def wbox(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.035, segments=4):
    """A box whose mesh sits in world coordinates (its origin stays at 0, so the print projects by world x, y)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = ((x1 if v.co.x > 0 else x0), (y1 if v.co.y > 0 else y0), (z1 if v.co.z > 0 else z0))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many fine ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            r = rf * rib
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """A knurled skirt, a short plain shoulder, a gently chamfered flat top."""
    return [(0.00, 0.97 * R, 1.0), (0.02 * h, R, 1.0), (0.72 * h, R, 1.0), (0.78 * h, 0.985 * R, 0.4), (0.90 * h, 0.95 * R, 0.0),
            (0.96 * h, 0.90 * R, 0.0), (0.99 * h, 0.84 * R, 0.0), (h, 0.78 * R, 0.0), (h, 0.0001, 0.0)]


U = G.UNIT
HB = G.H
HU = G.H + G.H_UP
LW, LL = G.PED_W, G.PED_L

table = box("Table", (0, 0, -0.05), (120, 120, 0.1), wood, 0)
yh = G.model_xy(0, G.HOOD_V)[1]
wbox("Lower body", -LW / 2, LW / 2, -LL / 2, yh + 0.30, 0.0, HB, paint_mat, 0.10, 12)
wbox("Upper housing", -LW / 2 + 0.03, LW / 2 - 0.03, yh, LL / 2, 0.0, HU, paint_mat, 0.10, 12)
px0, py0, px1, py1 = G.PAD
xa, ya = G.model_xy(px0, py0)
xb, yb = G.model_xy(px1, py1)
wbox("Pedal pad", xa, xb, yb, ya, HB - 0.01, HB + 0.07, pad_mat, 0.035, 6)

anchors = {"knobs": {}}


def knob_anchor(name, x, y, z, r):
    anchors["knobs"][name] = dict(c=(x, y, z), ex=(x + r, y, z), ey=(x, y + r, z), ez=(x, y, z - r))


ZK = HU + 0.03
# TEMPO / DUTY: the low ring; BALANCE / ATTACK: the cap standing in it
HR, HC = 0.12, 0.30
R, RC = G.RING_R * U, G.CAP_R * U
for ring_name, cap_name, (u, v) in (("Tempo", "Balance", G.BAL), ("Duty", "Attack", G.ATT)):
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, HU + 0.012), R * 0.70, 0.024, nickel, bevel=0.004, n=6)
    prof = [(0.0, 0.97 * R, 1.0), (0.02, R, 1.0), (0.80 * HR, R, 1.0), (0.92 * HR, 0.96 * R, 0.0), (HR, 0.90 * R, 0.0),
            (HR, RC * 1.02, 0.0), (HR - 0.01, RC * 1.0, 0.0)]
    lathe(ring_name + " ring", x, y, ZK, prof, black, knurl=56, depth=0.035)
    lathe(cap_name + " cap", x, y, ZK, knob_profile(RC, HC), black, knurl=40, depth=0.05)
    knob_anchor(ring_name, x, y, ZK + HR, R)
    knob_anchor(cap_name, x, y, ZK + HC, RC)
# VARIATION, TYPE
RD, HD = G.DIAL_R * U, 0.30
for name, (u, v) in (("Variation", G.VAR), ("Type", G.TYP)):
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, HU + 0.012), RD * 0.70, 0.024, nickel, bevel=0.004, n=6)
    lathe(name + " dial", x, y, ZK, knob_profile(RD, HD), black, knurl=44, depth=0.05)
    knob_anchor(name, x, y, ZK + HD, RD)
# the CHECK lamp: a black bezel (the lens is the skin's own 2D lamp)
lx, ly = G.model_xy(*G.LED)
cyl("Lamp bezel", (lx, ly, HU + 0.008), (G.LED_R + 1.6) * U, 0.02, bezel, bevel=0.006, n=48)
# jacks on both sides
for side, fr in ((-1, G.JACKS_L), (1, G.JACKS_R)):
    for f in fr:
        jy = G.model_xy(0, f * G.FH)[1]
        px_ = side * LW / 2
        zj = 0.50
        rot = (0, math.pi / 2, 0)
        cyl("Jack washer", (px_ + side * 0.008, jy, zj), 0.215, 0.016, rubber, rot, bevel=0.004)
        cyl("Jack nut", (px_ + side * 0.045, jy, zj), 0.190, 0.055, chrome, rot, bevel=0.012, n=6)
        cyl("Jack sleeve", (px_ + side * 0.105, jy, zj), 0.135, 0.075, nickel, rot, bevel=0.012)
        cyl("Jack bore", (px_ + side * 0.144, jy, zj), 0.085, 0.004, rubber, rot, bevel=0)
# the thumbscrew at the front edge
cyl("Thumbscrew", (0, -LL / 2 - 0.07, 0.42), 0.17, 0.22, black, (math.pi / 2, 0, 0), bevel=0.02, n=28)
cyl("Thumbscrew washer", (0, -LL / 2 + 0.005, 0.42), 0.21, 0.02, nickel, (math.pi / 2, 0, 0), bevel=0.004, n=48)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-6.5, 3.5, 10), 1500, (1.0, 0.93, 0.84), 7, 5)
area("Front fill", (1.5, -9, 6), 300, (1.0, 0.95, 0.90), 8, 3)
area("Right edge", (8, 1, 5), 380, (0.85, 0.90, 1.0), 4, 6)
area("Back strip", (0, 9, 6), 330, (1.0, 0.90, 0.78), 9, 1.2)
area("Overhead reflector", (0, 7.0, 19.0), 800, (1.0, 0.98, 0.95), 16, 12, aim=(0, 0, 0))

# camera: in front of and above the pedal, the pedal framed on the left of the screen
TILT = math.radians(15)
DIST = 24.8
target = Vector((0, -0.02, HU * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.340
cam.data.shift_y = 0.0
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n_: pixel(p) for n_, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["led"] = dict(c=pixel((lx, ly, HU + 0.03)), r=round(pixel((lx + G.LED_R * U, ly, HU))[0] - pixel((lx, ly, HU))[0], 2))
pad_pts = [pixel((x_, y_, HB + 0.07)) for x_ in (xa, xb) for y_ in (ya, yb)]
layout["pad"] = [min(p[0] for p in pad_pts), min(p[1] for p in pad_pts), max(p[0] for p in pad_pts), max(p[1] for p in pad_pts)]
corners = [pixel((sx * LW / 2, sy * LL / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, HU)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)
