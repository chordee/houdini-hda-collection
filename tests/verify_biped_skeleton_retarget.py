"""Retargets a posed test biped between every supported naming convention.

Run from the repository root, with the root on HOUDINI_PATH:
    hython tests/verify_biped_skeleton_retarget.py [target preset]
"""
import copy
import os
import sys

import hou
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_ANGLE = 4.0

FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")


def rotation(axis, degrees):
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array({
        "x": [[1, 0, 0], [0, c, s], [0, -s, c]],
        "y": [[c, 0, -s], [0, 1, 0], [s, 0, c]],
        "z": [[c, s, 0], [-s, c, 0], [0, 0, 1]],
    }[axis])


class Biped:
    """Joint names in chains, placed on one body so conventions can be compared."""

    def __init__(self, preset, spine, neck, arm, leg, finger, sides,
                 scale=1.0, arm_drop=0.0, elbow_bend=0.0, neck_lean=0.02, root=None,
                 helpers=()):
        self.preset, self.scale = preset, scale
        self.names, self.parents, self.rest, self.key = [], [], [], {}
        self.undriven = []
        if root:
            self.add(root, None, (0, 0, 0))
        self.chain(root, spine, ((0, 1.0, 0), (0, 1.4, 0)), ("pelvis", "chest"))
        self.chain(spine[-1], neck, ((0, 1.5, 0), (0, 1.62, neck_lean)),
                   ("neck", "head"))
        for side, sign in zip(sides, (1, -1)):
            tag = "LR"[sign < 0]
            drop = rotation("z", -sign * arm_drop)
            shoulder = np.array((sign * 0.17, 1.42, 0))

            bend = rotation("y", -sign * elbow_bend)

            def reach(x, z=0.0):
                upper = np.array((sign * min(x, 0.28), 0, 0))
                lower = np.array((sign * max(x - 0.28, 0), 0, z)) @ bend
                return shoulder + (upper + lower) @ drop

            clavicle, upper, lower, hand = [
                [n.format(side) for n in part] for part in arm]
            self.add(clavicle[0], spine[-1], (sign * 0.03, 1.42, 0))
            self.chain(clavicle[0], upper + lower[:1], (reach(0), reach(0.28)),
                       (tag + "arm", tag + "elbow"))
            self.chain(lower[0], lower[1:] + hand, (reach(0.28), reach(0.54)),
                       (None, tag + "hand"), skip_first=True)
            for i, name in enumerate(FINGERS):
                joints = finger(side, name)
                z = 0.03 - 0.02 * i
                metacarpal = len(joints) == 5
                xs = [0.58] * metacarpal + [0.63, 0.67, 0.695, 0.715]
                parent = hand[0]
                for n, (joint, x) in enumerate(zip(joints, xs)):
                    self.add(joint, parent, reach(x, z))
                    if n >= metacarpal:
                        self.key[f"{tag}{name}{n - metacarpal}"] = joint
                    parent = joint
            hip, knee, foot, ball = [[n.format(side) for n in part] for part in leg]
            x = sign * 0.1
            self.chain(spine[0], hip + knee[:1], ((x, 0.93, 0), (x, 0.5, 0.01)),
                       (tag + "leg", tag + "knee"))
            self.chain(knee[0], knee[1:] + foot, ((x, 0.5, 0.01), (x, 0.09, -0.02)),
                       (None, tag + "foot"), skip_first=True)
            self.add(ball[0], foot[0], (x, 0.02, 0.11))
            self.key[tag + "ball"] = ball[0]
            self.undriven += upper[1:] + lower[1:] + hip[1:] + knee[1:]
            for helper, parent, offset in helpers:
                parent = parent.format(side)
                self.add(helper.format(side), parent,
                         self.rest[self.names.index(parent)] + np.array(offset))
                self.undriven.append(helper.format(side))

    def add(self, name, parent, position):
        self.names.append(name)
        self.parents.append(self.names.index(parent) if parent else -1)
        self.rest.append(np.array(position, dtype=float))

    def chain(self, parent, joints, ends, keys, skip_first=False):
        ts = np.linspace(0, 1, len(joints) + skip_first)[int(skip_first):]
        for joint, t in zip(joints, ts):
            self.add(joint, parent, (1 - t) * np.array(ends[0]) + t * np.array(ends[1]))
            parent = joint
        for key, joint in zip(keys, (joints[0], joints[-1])):
            if key:
                self.key[key] = joint

    def place(self, key):
        return self.rest[self.names.index(self.key[key])]

    def with_bent_fingers(self):
        """Bends every finger 65 degrees at its second joint and again at its third. Hangs a
        corrective joint from the second that continues the straight finger, and a chain of them
        beside the fingertip."""
        bent = copy.deepcopy(self)
        for side in "LR":
            across = self.place(f"{side}Pinky0") - self.place(f"{side}Index0")
            across /= np.linalg.norm(across)
            for finger in FINGERS:
                pivot = self.place(f"{side}{finger}1")
                along = pivot - self.place(f"{side}{finger}0")
                along /= np.linalg.norm(along)
                down = np.cross(across, along)
                down /= np.linalg.norm(down)
                place = pivot
                for n, bend in ((2, np.radians(65)), (3, np.radians(130))):
                    if f"{side}{finger}{n}" in self.key:
                        i = self.names.index(self.key[f"{side}{finger}{n}"])
                        length = np.linalg.norm(self.rest[i] - self.place(f"{side}{finger}{n - 1}"))
                        place = place + length * (np.cos(bend) * along + np.sin(bend) * down)
                        bent.rest[i] = place
                bent.add(f"{side}{finger}_corrective", self.key[f"{side}{finger}1"],
                         pivot + 0.01 * along)
                bent.undriven.append(f"{side}{finger}_corrective")
                parent = self.key[f"{side}{finger}2"]
                for n, letter in enumerate("abc", 1):
                    joint = f"{side}{finger}_side_{letter}"
                    bent.add(joint, parent, bent.place(f"{side}{finger}2") + 0.01 * n * across)
                    bent.undriven.append(joint)
                    parent = joint
        return bent

    def with_prefix(self, prefix):
        """Puts a prefix before every joint name, in place of any it has."""
        renamed = copy.deepcopy(self)
        new = {name: prefix + name.split(":")[-1] for name in self.names}
        renamed.names = [new[name] for name in self.names]
        renamed.undriven = [new[name] for name in self.undriven]
        renamed.key = {key: new[name] for key, name in self.key.items()}
        return renamed

    def with_hips_together(self):
        """Puts both hips in one place, where they do not tell left from right."""
        together = copy.deepcopy(self)
        for side in "LR":
            together.place(side + "leg")[0] = 0
        return together

    def without_fingertips(self):
        bare = copy.deepcopy(self)
        for key in [key for key in bare.key if key.endswith("3")]:
            i = bare.names.index(bare.key.pop(key))
            for values in (bare.names, bare.parents, bare.rest):
                del values[i]
            bare.parents = [parent - (parent > i) for parent in bare.parents]
        return bare

    def with_fingertip_helpers(self):
        """Hangs corrective joints from the last finger joints, placed like MetaHuman's. One of
        them has a name that ends like a fingertip's."""
        helped = copy.deepcopy(self)
        for side in "LR":
            across = self.place(f"{side}Pinky0") - self.place(f"{side}Index0")
            across /= np.linalg.norm(across)
            for finger in FINGERS:
                last, place = self.key[f"{side}{finger}2"], self.place(f"{side}{finger}2")
                bone = place - self.place(f"{side}{finger}1")
                beside = np.linalg.norm(bone) * across
                half, bulge = f"{side}{finger}_half", f"{last}_corrective_end"
                helped.add(half, last, place + 0.01 * beside)
                helped.add(half + "_side", half, place + 0.3 * beside)
                helped.add(bulge, last, place + 0.4 * bone + 0.4 * beside)
        return helped

    def with_fingertips_last(self):
        """Lists the fingertips after every other joint."""
        moved = self.without_fingertips()
        for key in self.key.keys() - moved.key.keys():
            i = self.names.index(self.key[key])
            moved.add(self.names[i], self.names[self.parents[i]], self.rest[i])
            moved.key[key] = self.names[i]
        return moved

    def geometry(self, pose=None, travel=(0, 0, 0)):
        turns = {self.key[k]: r for k, r in (pose or {}).items()}
        world, positions = [], []
        for name, parent, rest in zip(self.names, self.parents, self.rest):
            local = turns.get(name, np.eye(3))
            if parent < 0:
                world.append(local)
                positions.append(rest + np.array(travel))
            else:
                world.append(local @ world[parent])
                positions.append(positions[parent] + (rest - self.rest[parent]) @ world[parent])
        geo = hou.Geometry()
        geo.addAttrib(hou.attribType.Point, "name", "")
        geo.addAttrib(hou.attribType.Point, "transform", (0.0,) * 9).setOption("type", "matrix")
        points = []
        for name, turn, position in zip(self.names, world, positions):
            point = geo.createPoint()
            point.setPosition(position * self.scale)
            point.setAttribValue("name", name)
            point.setAttribValue("transform", turn.ravel().tolist())
            points.append(point)
        for point, parent in zip(points, self.parents):
            if parent >= 0:
                line = geo.createPolygon(is_closed=False)
                line.addVertex(points[parent])
                line.addVertex(point)
        return geo


def numbered(pattern, numbers):
    return lambda side, finger: [pattern.format(side, finger, n) for n in numbers]


def soma_finger(side, finger):
    numbers = "123" if finger == "Thumb" else "1234"
    return [f"{side}Hand{finger}{n}" for n in numbers] + [f"{side}Hand{finger}End"]


def unreal_finger(side, finger):
    finger = finger.lower()
    joints = [f"{finger}_0{n}_{side}" for n in (1, 2, 3)]
    if finger == "thumb":
        return joints
    return [f"{finger}_metacarpal_{side}"] + joints + [f"{finger}_tip_{side}"]


BIPEDS = [
    Biped("SOMA77", ["Hips", "Spine1", "Spine2", "Chest"], ["Neck1", "Neck2", "Head"],
          (["{}Shoulder"], ["{}Arm"], ["{}ForeArm"], ["{}Hand"]),
          (["{}Leg"], ["{}Shin"], ["{}Foot"], ["{}ToeBase"]),
          soma_finger, ("Left", "Right")),
    Biped("GNM Body", ["hips", "spine_1", "spine_2", "spine_3"], ["neck", "head"],
          (["{}_shoulder"], ["{}_arm"], ["{}_elbow"], ["{}_hand"]),
          (["{}_leg"], ["{}_knee"], ["{}_foot"], ["{}_toe_base"]),
          lambda side, finger: numbered("{}_hand_{}_{}", "1234")(side, finger.lower()),
          ("left", "right"), arm_drop=45),
    Biped("Mixamo", ["mixamorig:" + n for n in ("Hips", "Spine", "Spine1", "Spine2")],
          ["mixamorig:Neck", "mixamorig:Head"],
          (["mixamorig:{}Shoulder"], ["mixamorig:{}Arm"], ["mixamorig:{}ForeArm"],
           ["mixamorig:{}Hand"]),
          (["mixamorig:{}UpLeg"], ["mixamorig:{}Leg"], ["mixamorig:{}Foot"],
           ["mixamorig:{}ToeBase"]),
          numbered("mixamorig:{}Hand{}{}", "1234"), ("Left", "Right"), scale=100),
    Biped("Unreal Mannequin", ["pelvis"] + [f"spine_0{n}" for n in range(1, 6)],
          ["neck_01", "neck_02", "head"],
          (["clavicle_{}"], ["upperarm_{}"], ["lowerarm_{}"], ["hand_{}"]),
          (["thigh_{}"], ["calf_{}"], ["foot_{}"], ["ball_{}"]),
          unreal_finger, ("l", "r"), scale=100, arm_drop=45, elbow_bend=39,
          root="root",
          helpers=(("upperarm_twist_01_{}", "upperarm_{}", (0, 0, 0)),
                   ("lowerarm_twist_01_{}", "lowerarm_{}", (0, 0, 0)),
                   ("thigh_twist_01_{}", "thigh_{}", (0, 0, 0)),
                   ("calf_twist_01_{}", "calf_{}", (0, 0, 0)),
                   ("index_01_corrective_{}", "index_01_{}", (0, 0.01, 0)))),
    Biped("Advanced Skeleton", ["Root_M", "Spine1_M", "Chest_M"],
          ["Neck_M", "NeckPart1_M", "NeckPart2_M", "Head_M"],
          (["Scapula_{}"], ["Shoulder_{}", "ShoulderPart1_{}", "ShoulderPart2_{}"],
           ["Elbow_{}", "ElbowPart1_{}", "ElbowPart2_{}"], ["Wrist_{}"]),
          (["Hip_{}", "HipPart1_{}", "HipPart2_{}"], ["Knee_{}"], ["Ankle_{}"], ["Toes_{}"]),
          lambda side, finger: [f"{finger}Finger{n}_{side}" for n in (1, 2, 3, 4)],
          ("L", "R"), scale=10, arm_drop=30, neck_lean=0.06),
]

SEGMENTS = [("pelvis", "chest")] + [
    (side + a, side + b) for side in "LR"
    for a, b in (("arm", "elbow"), ("elbow", "hand"), ("leg", "knee"), ("knee", "foot"),
                 ("foot", "ball"), ("Index0", "Index1"), ("Index1", "Index2"),
                 ("Index2", "Index3"), ("Pinky0", "Pinky1"), ("Thumb0", "Thumb1"))]


def poses(biped):
    """Three poses with the arms brought to the same place whatever the rest pose."""
    arms = biped.place("Lelbow") - biped.place("Larm")
    drop = np.degrees(np.arctan2(-arms[1], arms[0]))
    for swing in (-1, 0, 1):
        yield {
            "Larm": rotation("z", drop - 50) @ rotation("x", 25 * swing),
            "Rarm": rotation("z", 50 - drop) @ rotation("x", -25 * swing),
            "Lleg": rotation("x", -30 * swing), "Rleg": rotation("x", 30 * swing),
            "Lknee": rotation("x", 25 + 20 * swing), "Rknee": rotation("x", 25 - 20 * swing),
            "LIndex1": rotation("z", -30), "RIndex1": rotation("z", 30),
            "LPinky0": rotation("z", -40), "RPinky0": rotation("z", 40),
            "neck": rotation("x", 10 * swing), "head": rotation("y", 25 * swing),
        }, (0.1 * swing, 0, 0.3 * swing)


def directions(biped, geo):
    place = {p.attribValue("name"): np.array(p.position()) for p in geo.points()}
    out = {}
    for start, end in SEGMENTS:
        if start in biped.key and end in biped.key:
            line = place[biped.key[end]] - place[biped.key[start]]
            out[start] = line / np.linalg.norm(line)
    return out


def geometry_problem(biped, geo):
    """Checks that the output is a usable KineFX skeleton whose root follows the pelvis."""
    for name in ("P", "transform", "localtransform", "__effectivelocaltransform"):
        if not np.isfinite(geo.pointFloatAttribValues(name)).all():
            return f"{name} has values that are not finite"
    place = {p.attribValue("name"): np.array(p.position()) for p in geo.points()}
    turn = {p.attribValue("name"): np.reshape(p.attribValue("transform"), (3, 3))
            for p in geo.points()}
    local = {p.attribValue("name"): np.reshape(p.attribValue("localtransform"), (4, 4))
             for p in geo.points()}
    rest = dict(zip(biped.names, biped.rest))
    for name, parent in zip(biped.names, biped.parents):
        if parent < 0:
            continue
        parent = biped.names[parent]
        length = np.linalg.norm(place[name] - place[parent])
        expected = np.linalg.norm(rest[name] - rest[parent]) * biped.scale
        if parent != "root" and not abs(length - expected) <= 0.01 * biped.scale:
            return f"{parent} to {name} is {length:.3f} long instead of {expected:.3f}"
        off = local[name][3, :3] @ turn[parent] + place[parent] - place[name]
        if np.abs(off).max() > 1e-3 * biped.scale:
            return f"localtransform of {name} disagrees with P"
        if np.abs(local[name][:3, :3] @ turn[parent] - turn[name]).max() > 1e-3:
            return f"localtransform of {name} disagrees with transform"
        if name in biped.undriven and np.abs(local[name][:3, :3] - np.eye(3)).max() > 1e-3:
            return f"{name} left its rest offset from {parent}"
    for point in geo.points():
        effective = np.subtract(point.attribValue("__effectivelocaltransform"),
                                point.attribValue("localtransform"))
        if np.abs(effective).max() > 1e-3 * biped.scale:
            return f"__effectivelocaltransform of {point.attribValue('name')} is out of date"
    pelvis = biped.key["pelvis"]
    root = biped.names[0]
    if root != pelvis and np.abs((place[root] - place[pelvis])[[0, 2]]).max() > 0.01 * biped.scale:
        return f"{root} is not under {pelvis}"
    return ""


def neck_problem(source, posed, target, geo):
    """Checks that the neck and head turn as far from rest as the source's, and that each joint
    between them adds an even share of the turn."""
    def turns(biped, geo):
        turn = {p.attribValue("name"): np.reshape(p.attribValue("transform"), (3, 3))
                for p in geo.points()}
        neck, head = [biped.names.index(biped.key[key]) for key in ("neck", "head")]
        return [turn[name] for name in biped.names[neck:head + 1]]

    expected, actual = turns(source, posed), turns(target, geo)
    first, last = [hou.Quaternion(hou.Matrix3(expected[i].tolist())) for i in (0, -1)]
    for i, turn in enumerate(actual):
        share = i / (len(actual) - 1)
        wanted = first.slerp(last, share).extractRotationMatrix3().asTupleOfTuples()
        off = np.degrees(np.arccos(np.clip((np.trace(turn @ np.transpose(wanted)) - 1) / 2, -1, 1)))
        if not off <= 1:
            return f"the joint {share:.0%} along the neck is turned {off:.1f} degrees away"
    return ""


def create_node(net, *inputs):
    node = net.createNode("biped_skeleton_retarget")
    stashes = []
    for i, geo in enumerate(inputs):
        stashes.append(net.createNode("stash"))
        stashes[-1].parm("stash").set(geo)
        node.setInput(i, stashes[-1])
    return node, stashes


def input_problems(net, target, source):
    """Checks inputs that once broke the output without an error."""
    rest, posed = source.geometry(), source.geometry(*next(poses(source)))
    expected = create_node(net, target.geometry(), posed, rest)[0].geometry()

    tagged = target.geometry()
    tagged.addAttrib(hou.attribType.Global, "to_meters", 1)
    for name in ("limb_joints", "biped_root"):
        tagged.createPointGroup(name).add(
            [p for p in tagged.points() if p.attribValue("name") == target.key["Larm"]])
    for geo, rate in ((tagged, 24), (posed, 30)):
        geo.addAttrib(hou.attribType.Global, "clipinfo", {})
        geo.setGlobalAttribValue("clipinfo", {"rate": rate, "range": (0, 2)})
    actual = create_node(net, tagged, posed, rest)[0].geometry()
    if not np.allclose(actual.pointFloatAttribValues("P"), expected.pointFloatAttribValues("P")):
        yield "attributes and groups on the target change the result"
    if actual.findGlobalAttrib("to_meters") is None or actual.attribValue("to_meters") != 1:
        yield "a detail attribute on the target is lost"
    if len(actual.findPointGroup("limb_joints").points()) != 1:
        yield "a group on the target is changed"
    if actual.attribValue("clipinfo").get("rate") != 30:
        yield "the output does not have the source's clipinfo"

    bare, helped = target.without_fingertips(), target.with_fingertip_helpers()
    pose = next(poses(target))
    for label, plain, crowded in (
            ("in place of", bare, bare.with_fingertip_helpers()),
            ("listed after", target, helped),
            ("listed before", target, helped.with_fingertips_last())):
        for side, inputs in (
                ("target", [(b.geometry(), posed, rest) for b in (plain, crowded)]),
                ("source", [(rest, b.geometry(*pose), b.geometry()) for b in (plain, crowded)])):
            before, after = [{p.attribValue("name"): p.attribValue("transform")
                              for p in create_node(net, *geos)[0].geometry().points()}
                             for geos in inputs]
            off = np.abs(np.subtract([after[name] for name in before], list(before.values())))
            if not off.max() <= 0.01 or not np.isfinite(list(after.values())).all():
                yield f"corrective joints {label} the {side}'s fingertips turn its fingers"

    flat = copy.deepcopy(source)
    for finger in ("Middle", "Pinky"):
        flat.rest[flat.names.index(flat.key[f"L{finger}0"])] = flat.place("LIndex0")
    for label, destination, origin in (
            ("a source palm without a direction", target, flat),
            ("a source whose hips meet", target, source.with_hips_together()),
            ("a target whose hips meet", target.with_hips_together(), source)):
        node = create_node(net, destination.geometry(), origin.geometry(), origin.geometry())[0]
        turns = np.reshape(node.geometry().pointFloatAttribValues("transform"), (-1, 3, 3))
        local = node.geometry().pointFloatAttribValues("localtransform")
        if not np.allclose(np.linalg.det(turns), 1, atol=1e-3) or not np.isfinite(local).all():
            yield f"{label} gives joints broken transforms"


def mapping_problems(net, target, source):
    """Checks that the choice in the mapping menu is used."""
    node = create_node(net, target.geometry(), source.geometry(), source.geometry())[0]
    wrong = "SOMA77" if target.preset == "Mixamo" else "Mixamo"
    for choice, works in ((wrong, False), (target.preset, True)):
        node.parm("target_mapping").set(choice)
        if (node.geometry() is not None) != works:
            yield f"choosing the target mapping {choice} {'fails' if works else 'has no effect'}"


def check_pair(net, source, target):
    """Returns the worst bone angle with its bone, and a description of any other problem."""
    node, stashes = create_node(net, target.geometry(), source.geometry(), source.geometry())
    worst, problem = (0.0, ""), ""
    for pose, travel in poses(source):
        stashes[1].parm("stash").set(source.geometry(pose, travel))
        try:
            node.cook(True)
        except hou.OperationFailed:
            problem = " ".join(node.errors())
            break
        problem = (problem or geometry_problem(target, node.geometry())
                   or neck_problem(source, stashes[1].geometry(), target, node.geometry()))
        expected = directions(source, stashes[1].geometry())
        actual = directions(target, node.geometry())
        for part in expected.keys() & actual.keys():
            angle = np.degrees(np.arccos(np.clip(expected[part] @ actual[part], -1, 1)))
            worst = max(worst, (angle, part))
    for side, biped in (("TARGET", target), ("SOURCE", source)):
        found = node.node(side + "_SETUP").evalParm("autolabelinternal")
        if found != biped.preset:
            problem += f" {side} recognized as {found!r}"
    node.destroy()
    return worst, problem


def main():
    presets = [biped.preset for biped in BIPEDS]
    if sys.argv[1:] and sys.argv[1] not in presets:
        print(f"Unknown preset {sys.argv[1]!r}. Choose from: {', '.join(presets)}")
        return 2
    hou.hda.installFile(ROOT + "/HDAs/sop_biped_skeleton_retarget.hda")
    net = hou.node("/obj").createNode("geo")
    hou.setFrame(20)  # A node that first cooks at frame 1 can hide a value keyed there
    failures = 0
    for target in BIPEDS:
        if sys.argv[1:] and target.preset != sys.argv[1]:
            continue
        for problem in (*mapping_problems(net, target, BIPEDS[0]),
                        *input_problems(net, target, BIPEDS[0])):
            failures += 1
            print(f"FAIL {target.preset}: {problem}")
        cases = [(source, target, "") for source in BIPEDS]
        cases.append((BIPEDS[0], target.with_bent_fingers(), "target fingers bent "))
        prefixed = target.with_bent_fingers().with_prefix("Blender1:")
        cases.append((prefixed, BIPEDS[0], "source fingers bent, names prefixed "))
        for source, destination, note in cases:
            worst, problem = check_pair(net, source, destination)
            ok = not problem and worst[0] <= MAX_ANGLE
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {source.preset:18} -> {destination.preset:18} "
                  f"worst {worst[0]:5.1f} deg at {worst[1]} {note}{problem}")
    print(f"{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
