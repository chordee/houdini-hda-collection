"""Compares Vector Intersect's points with where the lines are known to cross.

Run from the repository root:
    hython tests/verify_vector_intersect.py
"""
import itertools
import os
import sys

import hou
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOLERANCE = 0.01

LEFT, RIGHT, UP, DOWN, CENTER = (-1, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 0)
LINES = [
    ("cross", (LEFT, RIGHT), (DOWN, UP)),
    ("line ending on the other", (LEFT, RIGHT), (CENTER, UP)),
    ("corner", (CENTER, RIGHT), (CENTER, UP)),
    ("lines that cross beyond their ends", ((-2, 0, 0), LEFT), (UP, (0, 2, 0))),
]
NO_CROSSING = [
    ("parallel", (LEFT, RIGHT), ((-1, 1, 0), (1, 1, 0))),
    ("parallel, close", (LEFT, RIGHT), ((-1, 0.001, 0), (1, 0.001, 0))),
    ("on the same line", (LEFT, RIGHT), ((2, 0, 0), (3, 0, 0))),
    ("no length", (LEFT, RIGHT), (CENTER, CENTER)),
    ("no length, away from the line", (LEFT, RIGHT), (UP, UP)),
]


def crossing(net, first, second):
    node = net.createNode("vector_intersect")
    node.parm("tolerance").set(TOLERANCE)
    for i, ends in enumerate((first, second)):
        geo = hou.Geometry()
        line = geo.createPolygon(is_closed=False)
        for end in ends:
            point = geo.createPoint()
            point.setPosition(hou.Vector3(end))
            line.addVertex(point)
        stash = net.createNode("stash")
        stash.parm("stash").set(geo)
        node.setInput(i, stash)
    return [np.array(point.position()) for point in node.geometry().points()]


def main():
    hou.hda.installFile(ROOT + "/HDAs/vector_intersect.hda")
    net = hou.node("/obj").createNode("geo")
    failures = 0
    for label, first, second in LINES:
        for gap, found in ((0, True), (0.9 * TOLERANCE, True), (1.1 * TOLERANCE, False)):
            moved = [(x, y, gap) for x, y, _ in second]
            for a, b in itertools.product((first, first[::-1]), (moved, moved[::-1])):
                points = crossing(net, a, b)
                ok = len(points) == found and all(
                    np.linalg.norm(point) <= gap + 0.001 for point in points)
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label}, {gap:.3f} apart, "
                      f"from {a[0]} and {b[0]}: {len(points)} points")
    for label, first, second in NO_CROSSING:
        for a, b in ((first, second), (second, first), (first, second[::-1])):
            points = crossing(net, a, b)
            failures += len(points) > 0
            print(f"{'FAIL' if points else 'ok  '} {label}, from {a[0]} and {b[0]}: {len(points)} points")
    # One degree apart, crossing 2 units past the end of the first line.
    points = crossing(net, (LEFT, RIGHT), ((3, 0, 0), (4, 0.01746, 0)))
    ok = len(points) == 1 and np.linalg.norm(points[0] - (3, 0, 0)) < 0.1
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} one degree apart: {points}")
    print(f"{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
