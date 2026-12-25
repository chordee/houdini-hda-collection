"""Biped Setup presets for skeletons Houdini 22 does not recognize itself."""
# Biped Setup only registers direct subclasses of Matcher, so these share no base class.
from kinefx.biped_retarget import Key, Matcher

# Biped Setup finds presets through weak references and reloads them only when none are left. Once
# a second preset file exists, garbage collection can take some presets, Houdini's own included,
# and leave the rest. These references keep every preset loaded before or after this file.
Matcher.kept_presets = Matcher.__subclasses__()


def _keep_preset(cls, **kwargs):
    super(Matcher, cls).__init_subclass__(**kwargs)
    Matcher.kept_presets.append(cls)


Matcher.__init_subclass__ = classmethod(_keep_preset)


def _biped(center, limbs, left, right):
    names = dict(center)
    for side, affix in (("L", left), ("R", right)):
        for part, joint in limbs.items():
            names[f"{side}_{part}"] = joint.format(affix)
    return names


def _match_joints(matcher):
    for key, joint in matcher.joints.items():
        matcher.findExactName(joint, key)


class Soma77Matcher(Matcher):
    name = "SOMA77"
    # Finger joint 1 is the metacarpal, except on the thumb.
    joints = _biped(
        {Key.PELVIS: "Hips", Key.SPINE: "Chest", Key.NECK: "Neck1", Key.HEAD: "Head"},
        {
            "arm": "{}Arm", "hand": "{}Hand", "leg": "{}Leg", "foot": "{}Foot",
            "thumb": "{}HandThumb1", "index": "{}HandIndex2", "middle": "{}HandMiddle2",
            "ring": "{}HandRing2", "pinky": "{}HandPinky2",
        },
        "Left", "Right")

    def prefixSeparators(self):
        return [":"]

    def match(self):
        _match_joints(self)


class GnmBodyMatcher(Matcher):
    name = "GNM Body"
    joints = _biped(
        {Key.PELVIS: "hips", Key.SPINE: "spine_3", Key.NECK: "neck", Key.HEAD: "head"},
        {
            "arm": "{}_arm", "hand": "{}_hand", "leg": "{}_leg", "foot": "{}_foot",
            "thumb": "{}_hand_thumb_1", "index": "{}_hand_index_1", "middle": "{}_hand_middle_1",
            "ring": "{}_hand_ring_1", "pinky": "{}_hand_pinky_1",
        },
        "left", "right")

    def prefixSeparators(self):
        return [":"]

    def match(self):
        _match_joints(self)


class AdvancedSkeletonMatcher(Matcher):
    name = "Advanced Skeleton"
    # Twist joints sit inside the limb chains, where Biped Setup would guess the wrong elbow or knee.
    joints = _biped(
        {Key.PELVIS: "Root_M", Key.SPINE: "Chest_M", Key.NECK: "Neck_M", Key.HEAD: "Head_M"},
        {
            "arm": "Shoulder_{}", "elbow": "Elbow_{}", "hand": "Wrist_{}",
            "leg": "Hip_{}", "knee": "Knee_{}", "foot": "Ankle_{}",
            "thumb": "ThumbFinger1_{}", "index": "IndexFinger1_{}", "middle": "MiddleFinger1_{}",
            "ring": "RingFinger1_{}", "pinky": "PinkyFinger1_{}",
        },
        "L", "R")

    def prefixSeparators(self):
        return [":"]

    def match(self):
        _match_joints(self)
