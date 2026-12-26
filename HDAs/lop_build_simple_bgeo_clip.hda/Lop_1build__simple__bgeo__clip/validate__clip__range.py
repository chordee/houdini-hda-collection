"""Checks every file in the sequence before the clip layer is written.

A file that is missing always stops the write. The Load Layer upstream reports
only the template frame. Looking a file up takes microseconds, so only the part
that opens the files depends on Check Time Samples.

Time samples are not looked at while the node cooks. Reading a file to find them
costs a millisecond or more, and the Load Layer releases the bgeo once it has
copied it, so the read is never cached -- on a node that exists to be quick, a
500 frame sequence would spend half a second of every stage evaluation on it.
The cook-time validation therefore covers only the Primitive path, which it can
answer from the stage it already holds.

That makes this the one place sample frames are verified, so it checks every
frame rather than just the template. A sequence written unevenly, some frames
through a usdconfigure Sample Frame and some not, would otherwise reach the clip
with frames that resolve to nothing.
"""
import hou
from pxr import Ar, Sdf

node = hou.pwd()
asset = node.node('..')

primpath = asset.parm('primpath').evalAsString().strip()
first = asset.parm('frame_range1').eval()
last = asset.parm('frame_range2').eval()
check_time_samples = asset.parm('check_time_samples').eval()
resolver = Ar.GetResolver()

unopened = []

for frame in range(first, last + 1):
    path = asset.parm('filepath').evalAsStringAtFrame(frame)
    if not check_time_samples:
        if not resolver.Resolve(Sdf.Layer.SplitIdentifier(path)[0]):
            unopened.append('%d: %s' % (frame, path))
        continue

    layer = Sdf.Layer.FindOrOpen(path)
    if layer is None:
        unopened.append('%d: %s' % (frame, path))
        continue

    sampled = []

    def visit(spec_path, layer=layer, sampled=sampled):
        if sampled:
            return
        spec = layer.GetAttributeAtPath(spec_path)
        if spec is not None and spec.HasInfo('timeSamples'):
            sampled.append(1)

    layer.Traverse(Sdf.Path(primpath), visit)

    if not sampled:
        raise hou.NodeError(
            'This file carries no USD time samples, so its frame would resolve '
            'to nothing: %s' % path)

if unopened:
    raise hou.NodeError(
        'These frames are missing or cannot be opened:\n' + '\n'.join(unopened))
