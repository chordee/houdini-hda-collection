"""Checks the USD nodes against small stages with known values.

Run from the repository root, for every group or only the named ones:
    hython tests/verify_usd_nodes.py [time instancer binding classes extents textures clip stitch]
"""
import glob
import itertools
import os
import sys
import tempfile

import hou
from pxr import Ar, Gf, Sdf, Usd, UsdGeom, UsdShade

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HALF_TURN = (0.0, 1.0, 0.0, 0.0)
failures = 0


def check(label, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got}, want {want}"))


def error_of(action):
    try:
        action()
    except hou.Error as exc:
        return str(exc) or type(exc).__name__
    return ""


def lop(name, build=None, *inputs, **parms):
    """A LOP cooked on the stage that build() makes."""
    stage = hou.node("/stage")
    node = stage.createNode(name)
    if build:
        source = stage.createNode("pythonscript")
        source.parm("python").set(
            "from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade\n"
            "stage = hou.pwd().editableStage()\n" + build)
        node.setInput(0, source)
    for parm, value in parms.items():
        node.parm(parm).set(value)
    return node


def values(prim):
    return {a.GetName(): (a.Get(), a.GetTimeSamples()) for a in prim.GetAuthoredAttributes()}


MOVING_MESH = """
mesh = UsdGeom.Mesh.Define(stage, '/w/m')
mesh.CreateFaceVertexCountsAttr([3])
move = UsdGeom.Xform.Define(stage, '/w').AddTranslateOp()
for t in (1, 2, 3):
    mesh.CreatePointsAttr().Set([(t, 0, 0)], t)
    move.Set(Gf.Vec3d(0, 10 * t, 0), t)
"""


def verify_time(folder):
    hou.setFrame(2)
    node = lop("kill_time_sample", MOVING_MESH, primitives="/w/m")
    error = error_of(lambda: node.cook(True))
    check("Kill Time Sample cooks on a mesh with empty attributes", error, "")
    if not error:
        got = values(node.stage().GetPrimAtPath("/w/m"))
        check("Kill Time Sample keeps the frame's points only",
              (sorted(got), [tuple(p) for p in got["points"][0]], got["points"][1]),
              (["faceVertexCounts", "points"], [(2, 0, 0)], []))

    node = lop("kill_camera_motion_blur", """
camera = UsdGeom.Camera.Define(stage, '/cam')
for t in (1, 2, 3):
    camera.CreateFocalLengthAttr().Set(10.0 * t, t)
""")
    error = error_of(lambda: node.cook(True))
    check("Kill Camera Motion Blur cooks without a transform", error, "")
    if not error:
        check("Kill Camera Motion Blur changes the animated attribute only",
              values(node.stage().GetPrimAtPath("/cam")), {"focalLength": (20.0, [])})
    spline = """
from pxr import Ts
spline = Ts.Spline('float')
for t in (1, 3):
    knot = Ts.Knot('float')
    knot.SetTime(t), knot.SetValue(10.0 * t), knot.SetNextInterpolation(Ts.InterpLinear)
    spline.SetKnot(knot)
UsdGeom.Camera.Define(stage, '/cam').CreateFocalLengthAttr().SetSpline(spline)
"""
    for name, parms in (("kill_time_sample", {"primitives": "/cam"}), ("kill_camera_motion_blur", {})):
        lens = UsdGeom.Camera(lop(name, spline, **parms).stage().GetPrimAtPath("/cam")).GetFocalLengthAttr()
        check(f"{name} holds an attribute with a spline", [lens.Get(t) for t in (1, 2, 3)], [20, 20, 20])
    for label, build, own_place in (
            ("the camera moves", "move, still = '/rig/cam', '/rig'", False),
            ("its parent moves", "move, still = '/rig', '/rig/cam'", True)):
        node = lop("kill_camera_motion_blur", build + """
UsdGeom.Xform.Define(stage, '/rig')
UsdGeom.Camera.Define(stage, '/rig/cam')
UsdGeom.Cube.Define(stage, '/rig/cube')
UsdGeom.Xformable(stage.GetPrimAtPath(still)).AddTranslateOp().Set(Gf.Vec3d(0, 5, 0))
op = UsdGeom.Xformable(stage.GetPrimAtPath(move)).AddTranslateOp()
for t in (1, 2, 3):
    op.Set(Gf.Vec3d(10 * t, 0, 0), t)
""")
        stage = node.stage()
        camera, cube = (UsdGeom.Xformable(stage.GetPrimAtPath("/rig/" + name)) for name in ("cam", "cube"))
        check(f"Kill Camera Motion Blur holds the camera still when {label}",
              ([tuple(camera.ComputeLocalToWorldTransform(t).ExtractTranslation()) for t in (1.75, 2, 2.25)],
               cube.ComputeLocalToWorldTransform(2.25).ExtractTranslation()[0], camera.GetResetXformStack()),
              ([(20, 5, 0)] * 3, 22.5 if own_place else 0, own_place))

    for label, build, want in (
            ("moving points and parent", MOVING_MESH, (1, 10, 0)),
            ("still points and parent", """
UsdGeom.Mesh.Define(stage, '/w/m').CreatePointsAttr([(1, 0, 0)])
UsdGeom.Xform.Define(stage, '/w').AddTranslateOp().Set(Gf.Vec3d(0, 5, 0))
""", (1, 5, 0)),
            ("points that start after the parent", MOVING_MESH + "mesh.GetPointsAttr().ClearAtTime(1)\n",
             (2, 20, 0)),
            ("a first sample without points", MOVING_MESH + "mesh.GetPointsAttr().Set(Sdf.ValueBlock(), 1)\n",
             (2, 20, 0)),
            ("another mesh without points", MOVING_MESH + "UsdGeom.Mesh.Define(stage, '/w/empty')\n",
             (1, 10, 0))):
        node = lop("create_mesh_rest_primvar_layer", build, root_prim="/w")
        rests = []
        for frame in (1, 3):
            hou.setFrame(frame)
            error = error_of(lambda: node.cook(True))
            if not error:
                rest = node.stage().GetPrimAtPath("/w/m").GetAttribute("primvars:rest")
                rests.append((tuple(rest.Get()[0]), rest.GetTimeSamples()))
        check(f"Mesh Rest Primvar, {label}", rests, [(want, []), (want, [])])


def instancer(extra):
    return """
inst = UsdGeom.PointInstancer.Define(stage, '/i')
UsdGeom.Cube.Define(stage, '/i/c')
inst.CreatePrototypesRel().AddTarget('/i/c')
inst.CreatePositionsAttr([(0, 0, 0), (5, 0, 0)])
inst.CreateProtoIndicesAttr([0, 0])
""" + extra


def verify_instancer(folder):
    hou.setFrame(2)
    net = hou.node("/obj").createNode("geo")

    def fetch(build):
        source = lop("null", instancer(build))
        node = net.createNode("fetch_pointinstancer_points")
        node.parm("lop_path").set(source.path())
        node.parm("primitive").set("/i")
        return source, node

    for label, build, want in (
            ("no ids", "inst.CreateInvisibleIdsAttr([1])", (0, 1)),
            ("nothing hidden", "", (0, 0)),
            ("sparse ids", "inst.CreateIdsAttr([10, 20]); inst.CreateInvisibleIdsAttr([20])", (0, 1)),
            ("swapped ids", "inst.CreateIdsAttr([1, 0]); inst.CreateInvisibleIdsAttr([1])", (1, 0)),
            ("animated", "inst.CreateInvisibleIdsAttr().Set([0], 1); inst.GetInvisibleIdsAttr().Set([1], 2)",
             (0, 1))):
        node = fetch(build)[1]
        got = error_of(lambda: node.cook(True)) or node.geometry().pointIntAttribValues("invisible")
        check(f"Fetch PointInstancer, invisible with {label}", got, want)

    half = "inst.CreateOrientationsAttr([Gf.Quath({}, 0, {}, 0)] * 2);"
    full = "inst.CreateOrientationsfAttr([Gf.Quatf({}, 0, {}, 0)] * 2);"
    for label, build, want in (
            ("orientations", half.format(0, 1), HALF_TURN),
            ("orientationsf", full.format(0, 1), HALF_TURN),
            ("both", half.format(1, 0) + full.format(0, 1), HALF_TURN),
            ("neither", "", (0.0, 0.0, 0.0, 1.0))):
        got = fetch(build)[1].geometry().pointFloatAttribValues("orient")[:4]
        check(f"Fetch PointInstancer, orient from {label}", got, want)

    late = "inst.CreateOrientationsfAttr().Set([], 1); inst.GetOrientationsfAttr().Set([Gf.Quatf({}, 0, {}, 0)] * 2, 2);"
    got = fetch(half.format(0, 1) + late.format(1, 0))[1].geometry().pointFloatAttribValues("orient")[:4]
    check("Fetch PointInstancer, orient when orientationsf starts empty", got, HALF_TURN)

    for label, build in (
            ("no ids", half.format(1, 0)),
            ("orientationsf that is empty at this frame", half.format(1, 0) + """
inst.CreateOrientationsfAttr().Set([Gf.Quatf(1, 0, 0, 0)] * 2, 1)
inst.GetOrientationsfAttr().Set([], 2)
"""),
            ("sparse ids and orientationsf", full.format(1, 0) + "inst.CreateIdsAttr([10, 20])")):
        source, points = fetch(build)
        edit = net.createNode("attribwrangle")
        edit.setInput(0, points)
        edit.parm("snippet").set("i@invisible = @ptnum == 1; p@orient = {0, 1, 0, 0};")
        node = lop("modify_pointInstancer_from_sop_points", pointinstancer_primpath="/i",
                   sop_path=edit.path(), orientations=1, invisibleIds=1)
        node.setInput(0, source)
        inst = UsdGeom.PointInstancer(node.stage().GetPrimAtPath("/i"))
        turn = inst.ComputeInstanceTransformsAtTime(2, 2)[0].ExtractRotationQuat()
        check(f"Modify PointInstancer, {label}",
              (list(inst.ComputeMaskAtTime(2)), tuple(round(x) for x in turn.GetImaginary())),
              ([True, False], (0, 1, 0)))


def verify_binding(folder):
    node = lop("bind_materials_by_collection_name", """
holder = stage.DefinePrim('/collections')
UsdShade.Material.Define(stage, '/materials/red')
for name in ('red', 'blue'):
    stage.DefinePrim('/crowd/' + name, 'Mesh')
    Usd.CollectionAPI.Apply(holder, name).IncludePath('/crowd/' + name)
""")
    stage = node.stage()
    check("Bind Materials skips a collection without a material",
          ([str(p.GetPath()) for p in stage.Traverse() if p.IsA(UsdShade.Material)],
           [r.GetName() for r in stage.GetPrimAtPath("/crowd").GetRelationships()]),
          (["/materials/red"], ["material:binding:collection:red"]))


def verify_classes(folder):
    for label, build, want in (
            ("without children", "", ["/__CLASS__/a"]),
            ("with children", "stage.DefinePrim('/source/b/c', 'Mesh')\n",
             ["/__CLASS__/a", "/__CLASS__/a/b", "/__CLASS__/a/b/c"])):
        node = lop("create_class_from_primtive", build + """
stage.DefinePrim('/source', 'Mesh')
prim = stage.DefinePrim('/world/a')
prim.GetReferences().AddInternalReference('/source')
prim.SetInstanceable(True)
""", primitive="/world/a", inherit=1)
        stage = node.stage()
        check(f"Create Class, instance {label}",
              ([str(p.GetPath()) for p in Usd.PrimRange(stage.GetPrimAtPath("/__CLASS__"), Usd.PrimIsDefined)][1:],
               [str(p) for p in stage.GetPrimAtPath("/world/a").GetInherits().GetAllDirectInherits()]),
              (want, ["/__CLASS__/a"]))


def verify_extents(folder):
    box = hou.node("/obj").createNode("geo").createNode("box")
    box.parm("sizex").setExpression("$F * 2")
    for label, setting in (("manual", 0), ("from SOP", 1)):
        node = lop("manually_set_extentsHint", "stage.DefinePrim('/p', 'Xform')", prim_path="/p",
                   time_dependent=1, folders1=setting, sop_path=box.path())
        node.parmTuple("frange").deleteAllKeyframes()
        node.parmTuple("frange").set((1, 3))
        node.parm("maxvecx").setExpression("$F")
        for frame in (1, 2):
            hou.setFrame(frame)
            hint = UsdGeom.ModelAPI(node.stage().GetPrimAtPath("/p")).GetExtentsHintAttr()
            check(f"ExtentsHint {label}, cooked at frame {frame}",
                  {t: hint.Get(t)[1][0] for t in hint.GetTimeSamples()}, {1.0: 1.0, 2.0: 2.0, 3.0: 3.0})


def verify_textures(folder):
    os.makedirs(folder + "/set/tex")
    names = ["full.png", "high.1101.png", "near.png", "plain.1001.png", "plain.1101.png", "tiles.1001.png", "tiles.1002.png",
             "up.1001.png"]
    for name in names:
        open(f"{folder}/set/tex/{name}", "w").close()
    stage = Usd.Stage.CreateNew(folder + "/set/materials.usda")
    for name, path in (("full", folder + "/set/tex/full.png"), ("near", "./tex/near.png"),
                       ("tiles", "./tex/tiles.<UDIM>.png"), ("plain", "tex/plain.<UDIM>.png"),
                       ("high", "tex/high.<UDIM>.png"), ("up", "../set/tex/up.<UDIM>.png"), ("empty", "")):
        shader = UsdShade.Shader.Define(stage, "/materials/" + name)
        shader.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(path))
    stage.Save()
    source = lop("sublayer", filepath1=folder + "/set/materials.usda")
    for i, (label, root) in enumerate((
            ("forward slashes", folder + "/set"),
            ("the system's own slashes", os.path.normpath(folder + "/set")),
            ("a slash at the end", folder + "/set/"))):
        copy = f"{folder}/copy{i}"
        node = hou.node("/obj").createNode("topnet").createNode("collect_stage_textures")
        node.parm("lop_node").set(source.path())
        node.parm("texture_root_path").set(root)
        node.parm("copy_to").set(copy)
        node.cookWorkItems(block=True)
        check(f"Collect Stage Textures copies relative and UDIM paths, root with {label}",
              sorted(os.listdir(copy + "/tex")) if os.path.isdir(copy + "/tex") else [], names)

    hip = hou.hipFile.name()
    hou.hipFile.setName(folder + "/scene.hip")
    node.parm("texture_root_path").set("set")
    node.parm("copy_to").set("relative")
    node.cookWorkItems(block=True)
    hou.hipFile.setName(hip)
    check("Collect Stage Textures copies with folders relative to the scene",
          sorted(os.listdir(folder + "/relative/tex")) if os.path.isdir(folder + "/relative/tex") else [], names)

    # A path set in Houdini has no layer file to start from.
    start = os.getcwd()
    os.chdir(folder + "/set")
    source = lop("null", """
shader = UsdShade.Shader.Define(stage, '/materials/tiles')
shader.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath('tex/tiles.<UDIM>.png'))
""")
    node.parm("lop_node").set(source.path())
    node.parm("texture_root_path").set(folder + "/set")
    node.parm("copy_to").set(folder + "/unsaved")
    node.cookWorkItems(block=True)
    os.chdir(start)
    check("Collect Stage Textures copies a UDIM path set in Houdini",
          sorted(os.listdir(folder + "/unsaved/tex")) if os.path.isdir(folder + "/unsaved/tex") else [],
          ["tiles.1001.png", "tiles.1002.png"])

    # USD takes the folder of tile 1001, which is not the one next to the layer.
    os.makedirs(folder + "/library/tex")
    for name in ("library/tex/split.1001.png", "library/tex/split.1003.png", "set/tex/split.1002.png"):
        open(f"{folder}/{name}", "w").close()
    Ar.DefaultResolver.SetDefaultSearchPath([folder + "/library"])
    stage = Usd.Stage.CreateNew(folder + "/set/split.usda")
    shader = UsdShade.Shader.Define(stage, "/materials/split")
    shader.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath("tex/split.<UDIM>.png"))
    stage.Save()
    node = hou.node("/obj").createNode("topnet").createNode("collect_stage_textures")
    node.parm("lop_node").set(lop("sublayer", filepath1=folder + "/set/split.usda").path())
    node.parm("texture_root_path").set(folder)
    node.parm("copy_to").set(folder + "/split")
    node.cookWorkItems(block=True)
    check("Collect Stage Textures copies the UDIM tiles that a renderer reads",
          sorted(name for _, _, found in os.walk(folder + "/split") for name in found),
          ["split.1001.png", "split.1003.png"])

    copied = folder + "/split/library/tex/split.1001.png"
    os.utime(copied, (1e9, 1e9))
    node.cookWorkItems(block=True)
    check("Collect Stage Textures cooked again without a change leaves the copy alone", os.path.getmtime(copied), 1e9)
    with open(folder + "/library/tex/split.1001.png", "w") as texture:
        texture.write("new")
    node.cookWorkItems(block=True)
    with open(copied) as texture:
        check("Collect Stage Textures copies a texture that was saved again", texture.read(), "new")

    # The root holds the tiles, holds none of them, and is the folder to copy to.
    tiles = ["split.1001.png", "split.1003.png"]
    for root, copy, copied in (("library", "again", True), ("set", "outside", False), ("library", "library", True)):
        node.parm("texture_root_path").set(f"{folder}/{root}")
        node.parm("copy_to").set(f"{folder}/{copy}")
        node.cookWorkItems(block=True)
        check(f"Collect Stage Textures cooked again from {root} to {copy}",
              os.path.isfile(f"{folder}/{copy}/tex/split.1001.png"), copied)
        node.dirtyAllWorkItems(True)
        check(f"Collect Stage Textures from {root} to {copy}, deleting the results keeps the sources",
              sorted(os.listdir(folder + "/library/tex")), tiles)
    check("Collect Stage Textures, deleting the results deletes the copies",
          os.path.isfile(folder + "/again/tex/split.1001.png"), False)
    Ar.DefaultResolver.SetDefaultSearchPath([])


def verify_clip(folder):
    net = hou.node("/obj").createNode("geo")
    grid = net.createNode("grid")
    grid.parmTuple("rows").set((2,)), grid.parmTuple("cols").set((3,))
    uv = net.createNode("attribwrangle")
    uv.setInput(0, grid)
    uv.parm("class").set("vertex")
    uv.parm("snippet").set("int k = (@vtxnum + int(@Frame)) % 4; v@uv = set(k % 2, k / 2, 0);")
    config = net.createNode("usdconfigure")
    config.setInput(0, uv)
    for parm, value in (("enable_sampleframe", 1), ("enable_indexattribs", 1), ("indexattribs", "uv")):
        config.parm(parm).set(value)
    config.parm("sampleframe").setExpression("$F")

    def export(name, missing=None, samples=1, last=4, prim="/Geometry"):
        for frame in range(1, 5):
            if frame != missing:
                config.geometryAtFrame(frame).saveToFile(f"{folder}/{name}.{frame}.bgeo.sc")
        node = lop("build_simple_bgeo_clip", filepath=f"{folder}/{name}.$F.bgeo.sc", frame_range1=1,
                   frame_range2=last, scene_range1=1, scene_range2=last, check_time_samples=samples, primpath=prim,
                   lopoutput=f"{folder}/{name}.usd")
        error_of(lambda: node.parm("execute").pressButton())
        return " ".join(node.node("usd_rop1").errors())

    hou.setFrame(1)
    export("whole")
    clip = Usd.Stage.Open(f"{folder}/whole.usd")
    path = next(p.GetPath() for p in clip.Traverse() if p.IsA(UsdGeom.Mesh))
    export("mesh", prim=str(path))
    for frame, name in itertools.product(range(1, 5), ("whole", "mesh")):
        clip = Usd.Stage.Open(f"{folder}/{name}.usd")
        source = Usd.Stage.Open(f"{folder}/{name}.{frame}.bgeo.sc")
        got, want = (list(UsdGeom.PrimvarsAPI(s.GetPrimAtPath(path)).GetPrimvar("st").ComputeFlattened(frame) or [])
                     for s in (clip, source))
        check(f"bgeo Clip of the {name}, indexed uv at frame {frame}", (got, len(got)), (want, 8))
    for samples, missing in itertools.product((0, 1), (1, 3, 4)):
        label = f"frame {missing} is missing, Check Time Samples {'on' if samples else 'off'}"
        name = f"without{missing}{samples}"
        error = export(name, missing, samples)
        check(f"bgeo Clip stops when {label}",
              (f"{name}.{missing}.bgeo.sc" in error, os.path.exists(f"{folder}/{name}.usd")), (True, False))
        name = f"kept{missing}{samples}"
        files = [f"{folder}/{name}{ending}" for ending in (".usd", ".manifest.usd")]
        error = export(name, samples=samples, last=2)
        before = [open(path, "rb").read() for path in files]
        os.remove(f"{folder}/{name}.{missing}.bgeo.sc")
        check(f"bgeo Clip keeps the earlier export when {label}",
              (error, bool(export(name, missing, samples)), [open(path, "rb").read() for path in files] == before),
              ("", True, True))


def verify_stitch(folder):
    module = hou.nodeType(hou.sopNodeTypeCategory(), "USD_Stitch_Export").hdaModule()
    names = ("out.usd", "out.topology.usd", "out.manifest.usd")

    def sequence(size):
        paths = []
        for frame in (1, 2, 3):
            path = f"{folder}/size{size}.{frame}.usd"
            stage = Usd.Stage.CreateNew(path)
            mesh = UsdGeom.Mesh.Define(stage, "/Geometry")
            mesh.CreatePointsAttr().Set([(size, frame, 0)], frame)
            mesh.GetPrim().CreateAttribute(f"size{size}", Sdf.ValueTypeNames.Int).Set(1, frame)
            stage.SetStartTimeCode(frame)
            stage.SetEndTimeCode(frame)
            stage.Save()
            paths.append((frame, path))
        return paths

    def contents():
        return [open(f"{folder}/{n}", "rb").read() if os.path.exists(f"{folder}/{n}") else None for n in names]

    def stitch(paths):
        return error_of(lambda: module.stitch(paths, folder + "/out.usd", "/Geometry", 1, 3, 24))

    old, new = sequence(1), sequence(2)
    check("Stitch, first export", stitch(old), "")
    before = contents()
    # Other systems replace a file that is open.
    for name in names if os.name == "nt" else ():
        with open(f"{folder}/{name}", "rb"):
            error = stitch(new)
        check(f"Stitch, {name} is locked: stops and keeps the old set",
              (name in error, "left as they were" in error, contents() == before), (True, True, True))
    real = os.replace

    def stitch_without(name):
        def broken(source, target):
            if "__tmp__" in source and target.endswith("/" + name):
                raise PermissionError(13, "Access is denied", target)
            real(source, target)
        os.replace = broken
        try:
            return stitch(new)
        finally:
            os.replace = real

    for name in names:
        error = stitch_without(name)
        check(f"Stitch, {name} cannot be written: stops and keeps the old set",
              (bool(error), contents() == before), (True, True))
    check("Stitch, second export", stitch(new), "")
    clip = Usd.Stage.Open(folder + "/out.usd")
    points = UsdGeom.Mesh(clip.GetPrimAtPath("/Geometry")).GetPointsAttr()
    check("Stitch, second export has the new points", [tuple(points.Get(t)[0]) for t in (1, 3)],
          [(2, 1, 0), (2, 3, 0)])
    check("Stitch leaves no temporary files", glob.glob(folder + "/__*"), [])
    for state in ("exists", "cannot be written", "does not exist"):
        if state == "does not exist":
            for name in names:
                os.remove(f"{folder}/{name}")
        others = [f"{folder}/{prefix}{name}" for prefix in ("__bak__", "__tmp__") for name in names]
        for path in others:
            with open(path, "w") as other:
                other.write("other")
        error = stitch_without(names[1]) if state == "cannot be written" else stitch(old)
        left = [path.replace("\\", "/") for path in glob.glob(folder + "/__*")]
        check(f"Stitch leaves other __bak__ and __tmp__ files alone when the output {state}",
              (bool(error), sorted(left), {open(path).read() for path in left}),
              (state == "cannot be written", sorted(others), {"other"}))

    stitch(old)
    before = contents()

    def broken(source, target):
        if ("__tmp__" in source and target.endswith(names[2])) or ("__bak__" in source and target.endswith(names[0])):
            raise PermissionError(13, "Access is denied", target)
        real(source, target)
    os.replace = broken
    try:
        error = stitch(new)
    finally:
        os.replace = real
    check("Stitch, one file cannot be put back: names it and puts back the others",
          (names[0] in error, names[1] in error, contents()[1:] == before[1:]), (True, False, True))

    stitch(old)
    clip = Sdf.Layer.FindOrOpen(folder + "/out.usd")
    remove = os.remove

    def keep(path):
        if "__bak__" in path:
            raise PermissionError(13, "Access is denied", path)
        remove(path)
    os.remove = keep
    try:
        error = stitch(new)
    finally:
        os.remove = remove
    topology = Usd.Stage.Open(clip)
    check("Stitch, an old file cannot be deleted: the export still counts and is loaded",
          (error, topology.GetPrimAtPath("/Geometry").HasAttribute("size2")), ("", True))

    node = hou.node("/obj").createNode("geo").createNode("USD_Stitch_Export")
    sync, clip, version = (node.parm(p) for p in ("sync_version", "clip_version", "version"))
    got = []
    for toggle, number in ((None, 2), (0, 3), (1, 4)):
        if toggle is not None:
            sync.set(toggle)
            sync.pressButton()
        version.set(number)
        got.append(clip.eval())
    check("Stitch, Clip Version follows, stays, and follows again", got, [2, 2, 4])


def main():
    for path in glob.glob(ROOT + "/HDAs/*.hda"):
        hou.hda.installFile(path)
    groups = {name[7:]: f for name, f in globals().items() if name.startswith("verify_")}
    for name in sys.argv[1:] or groups:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            groups[name](folder.replace("\\", "/"))
    print(f"{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
