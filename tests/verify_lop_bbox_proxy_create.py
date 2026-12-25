"""Compares BBox Proxy Create's boxes with the bounds of the primitives they stand for.

Run from the repository root:
    hython tests/verify_lop_bbox_proxy_create.py
"""
import itertools
import os
import sys

import hou
import numpy as np
from pxr import Usd, UsdGeom

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STAGE = """
from pxr import Gf, UsdGeom
stage = hou.pwd().editableStage()

def place(prim, transform):
    move, turn, scale = transform
    prim.AddTranslateOp().Set(Gf.Vec3d(*move))
    prim.AddRotateXYZOp().Set(Gf.Vec3f(*turn))
    prim.AddScaleOp().Set(Gf.Vec3f(*scale))

place(UsdGeom.Xform.Define(stage, "/world"), {parent})
for name, center in (("pig", (-3, 1, 0)), ("toy", (3, 2, 1))):
    prim = UsdGeom.Xform.Define(stage, "/world/" + name)
    place(prim, {own})
    prim.SetResetXformStack({reset})
    place(UsdGeom.Cube.Define(stage, prim.GetPath().AppendChild("cube")),
          (center, (0, 0, 0), (0.5, 1, 1.5)))
UsdGeom.Xform.Define(stage, "/empty")
{extra}
"""

STILL = ((0, 0, 0), (0, 0, 0), (1, 1, 1))
PLACED = ((2, 5, -1), (0, 90, 0), (2, 1, 0.5))


def create_node(pattern, purpose="default", parent=STILL, own=STILL, reset=False, extra=""):
    """Returns the node, and the bounds of both primitives before it changes their purpose."""
    source = hou.node("/stage").createNode("pythonscript")
    source.parm("python").set(STAGE.format(parent=parent, own=own, reset=reset, extra=extra))
    before = {name: bounds(source.stage(), "/world/" + name) for name in ("pig", "toy")}
    node = hou.node("/stage").createNode("lop_bbox_proxy_create")
    node.setInput(0, source)
    node.parm("primpattern").set(pattern)
    node.parm("original_purpose").set(purpose)
    return node, before


def bounds(stage, path):
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render", "proxy"])
    box = cache.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
    return np.array((*box.GetMin(), *box.GetMax()))


def box_problem(node, before, names):
    stage = node.stage()
    if node.errors():
        return " ".join(node.errors())
    boxes = {str(p.GetPath()) for p in stage.Traverse() if p.GetName().endswith("_proxy")}
    if boxes != {f"/world/{name}_proxy" for name in names}:
        return f"the boxes are {sorted(boxes)}"
    for name in names:
        off = np.abs(bounds(stage, f"/world/{name}_proxy") - before[name]).max()
        if not off < 1e-3:
            return f"the box of {name} is off by {off:.3g}"
        for path, purpose in ((f"/world/{name}", "render"), (f"/world/{name}_proxy", "proxy")):
            found = UsdGeom.Imageable(stage.GetPrimAtPath(path)).ComputePurpose()
            if found != purpose:
                return f"{path} has the {found} purpose"
    return ""


def main():
    hou.hda.installFile(ROOT + "/HDAs/lop_bbox_proxy_create.hda")
    failures = 0

    def report(label, problem):
        nonlocal failures
        failures += bool(problem)
        print(f"{'FAIL' if problem else 'ok  '} {label} {problem}")

    for parent, own, reset, names in itertools.product(
            (STILL, PLACED), (STILL, PLACED), (False, True), (["pig"], ["pig", "toy"])):
        node, before = create_node(" ".join("/world/" + name for name in names),
                                   parent=parent, own=own, reset=reset)
        report(f"parent {'placed' if parent is PLACED else 'still '} "
               f"prim {'placed' if own is PLACED else 'still '} "
               f"{'resets transform' if reset else 'inherits        '} {len(names)} selected",
               box_problem(node, before, names))

    render = 'UsdGeom.Imageable(stage.GetPrimAtPath("/world/pig")).CreatePurposeAttr("render")'
    report("render purpose", box_problem(
        *create_node("/world/pig", purpose="render", extra=render), ["pig"]))

    for label, message, node in (
            ("path in use", "/world/pig_proxy already exists",
             create_node("/world/pig", extra='UsdGeom.Mesh.Define(stage, "/world/pig_proxy")')[0]),
            ("other purpose", "/world/pig has no geometry with the default purpose",
             create_node("/world/pig", extra=render)[0]),
            ("no geometry", "/empty has no geometry with the default purpose",
             create_node("/empty")[0])):
        try:
            node.cook(force=True)
        except hou.OperationFailed:
            pass
        report(label, "" if message in " ".join(node.errors()) else f"no error: {message}")

    print(f"{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
