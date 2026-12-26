# houdini_hda_collection

Houdini Digital Assets Collection

## Installation

Clone the repository, then save a package file in your Houdini preferences folder, such as `houdini22.0/packages/houdini-hda-collection.json`. Set `HDA_COLLECTION` to where you cloned it, and restart Houdini:

```json
{
    "env": [
        {"HDA_COLLECTION": "D:/path/to/houdini-hda-collection"},
        {"HOUDINI_OTLSCAN_PATH": {"value": "$HDA_COLLECTION/HDAs", "method": "append"}}
    ],
    "hpath": "$HDA_COLLECTION"
}
```

---

# SOP Nodes

## grid_cutter (SOP: Grid Cutter)

|![grid cutter node](docs/images/grid_cutter_node.png)|![grid cutter example](docs/images/grid_cutter.png)|
|---|---|

* Auto Align: Aligns the face to the X/Z plane before cutting. (Useful when using grid_cutter in a For-Each Primitive loop.)
  ![auto align](docs/images/grid_cutter_auto.png)
* Force Cut Long Side: Cuts the longer side at each iteration.
  ![force cut long side](docs/images/grid_cutter_force.png)
* Half Ratio: How close each cut is to the halfway point.

  | ![half ratio 05](docs/images/grid_cutter_h05.png)|  ![half ratio 1](docs/images/grid_cutter_h1.png) |
  |:----:|:----:|
  | Half Ratio: 0.5 | Half Ratio: 1 |

* Min Size: Limits the size of the smallest piece.

## line_cracker (SOP: Line Cracker)

Fractures based on polyline projection (X/Z plane).

|![line creacker node](docs/images/line_cracker_node.png)|![line crack example](docs/images/line_cracker_45.png)|
|---|---|

> Input 1: Ground plane (does not need to be flat)  
> Input 2: Polyline, as a single primitive.  
> Output: Fractured polygons with attributes.

|![close line example](docs/images/line_cracker_circle.png)|![open line example](docs/images/line_cracker_straight.png)|
|:---:|:---:|
|Close Line|Open Line|

The line needs to bend somewhere. A perfectly straight polyline has no interior detail to work from and passes the ground through uncracked.

* Iterations: Increase to better match the input line. (May not be a perfect match.)
* Iteration Threshold: Avoids extremely small pieces.
* Clean Zero Plane: Discards pieces that come out flat, judged from each piece's bounding box. On ground that is itself flat every piece qualifies, so the output ends up empty.
* Clean Threshold: The area below which a piece counts as flat, compared against the smallest face of its bounding box.

## matrix_deformer (SOP: Matrix Deformer)

Carries geometry along with a deforming surface. Each point keeps its offset from the closest spot on the rest surface and turns with that spot.

![matrix deformer example](docs/images/matrix_deformer.png)

> Input 1: Geometry to deform  
> Input 2: Rest geometry  
> Input 3: Deformer geometry, with the same topology as the rest geometry

## sop_biped_skeleton_retarget (SOP: Biped Skeleton Retarget)

Transfers animation between SOMA77, GNM Body, Mixamo, Unreal/MetaHuman, and Advanced Skeleton joints, in any direction. Rest skeletons may be in a T-pose or an A-pose, and in units that differ by powers of ten, such as centimeters and meters. Scale a skeleton in other units, such as inches, before this node. Requires Houdini 22.0.508 or later.

![biped skeleton retarget example](docs/images/biped_skeleton_retarget.png)

A SOMA77 motion (left) on GNM Body joints (middle) and on Houdini's Electra test character (right).

> Input 1: Target rest skeleton  
> Input 2: Source animation  
> Input 3: Source rest skeleton (optional when the animation already has a `rest_transform` point attribute)  
> Output: The target skeleton following the source motion

![biped skeleton retarget node](docs/images/biped_skeleton_retarget_node.png)

For an FBX character, connect the Capture Pose output of FBX Character Import to input 1. That output leaves out joints without skin weights, which cuts off the joints below them, so the skin tears on rigs such as Advanced Skeleton's. For those, connect the Animated Pose output on a frame in the rest pose.

For a [kimodo-houdini-bridge](https://github.com/chordee/kimodo-houdini-bridge) motion, connect the Animated Pose output to input 2 and the T-Pose output to input 3.

For video motion capture from [RGB MoCap](https://github.com/toyxyz/toyxyz_RGBMocap), export a BVH with the Generic / Blender profile and read it with two Mocap Import nodes, both with File Type set to BioVision. Connect the one with Output set to Animation to input 2, and the one with Output set to Rest Pose to input 3. Auto recognizes both its SOMA skeleton (GEM-X, or FlowHMR with the SOMA-X body) and its 52-joint skeleton (the SMPL-based models).

To use an FBX instead, turn on RGB MoCap's FBX Compatibility (Maya) export option, because Houdini reports its default FBX as corrupted. An FBX needs only one FBX Animation Import node in input 2, because that node stores the rest pose in `rest_transform`.

* Target/Source Mapping: How the joints are recognized. Auto picks the matching preset; File reads a mapping exported from Biped Setup.
* Stride Blend: 0 scales the stride to the target's size, 1 lands the feet where the source's feet land.
* Reach Hands/Feet: How far the hands and feet reach for the source's positions.
* Match Hands: Points the palms and finger bones the way the source's point.
* Move Root Joint: Moves a root joint above the pelvis, such as Unreal's `root`, along the floor.

Twist and corrective joints follow their parent and are not driven, and Advanced Skeleton receives motion on its joints, not its controls.

The SOMA77, GNM Body, and Advanced Skeleton presets are in `biped_templates/`, which Houdini finds when the collection is loaded with the [package file](#installation). They also work in Houdini's own Biped Setup node. To check every direction, run `hython tests/verify_biped_skeleton_retarget.py` with the package loaded.

## sop_check_sequence_files_status (SOP: Check Sequence Files Status)

Visualizes sequence file status using Houdini point data — showing file size and modification time.

![check sequence files status example](docs/images/check_sequence_files_status.png)

Non-existent files appear in red and are added to the `non_exist` point group. Point attributes include: `size` (in MB), `mod_time` (minutes since the file was modified), `frame`, `file_path`, `exists`. Point groups: `size`, `time`.

* Files: Sequence files to visualize.
* Start/End: Frame range.
* Preview Length: Range of generated points along the X-axis.
* Preview Height: Range of generated points along the Y-axis.
* Font Size: Guide text size.

## sop_fetch_pointinstancer_points (SOP: Fetch PointInstancer Points)

Fetches point data from a USD PointInstancer primitive into SOP geometry.

* LOP Path: Path to the LOP node containing the stage.
* Primitives: USD PointInstancer primitive to fetch. Must resolve to a single instancer.

## sop_smooth_polyline (SOP: Smooth Polyline)

Rounds off a polyline by adding points on a Bézier curve between each pair of neighboring points. The original points stay where they are.

![smooth polyline example](docs/images/smooth_polyline.png)

> Input: One open polyline with a `tangentu` point attribute, and with its points numbered in order along the line

Add `tangentu` with a PolyFrame node, whose default settings create it. The tangents from Resample point the other way and put loops at the corners. If the points are out of order, add a Sort node set to By Vertex Order.

* Bias: Length of the curve handles relative to the distance between the two points. At 0 the line stays straight.
* Step: Number of segments each original segment is divided into.

## sop_USD_Stitch_Export (SOP: Usd Stitch Export)

Exports the incoming SOP geometry to a per-frame USD sequence and stitches it into a USD value clip, so a geometry cache can be referenced as a single animated asset. Save to Disk writes the per-frame files; Stitch Value Clip then stitches them.

* Load from Disk: Read geometry back from the exported sequence instead of cooking the input.
* Import Path Prefix: USD scope the geometry is imported under.
* Base Name / Base Folder / Version: Output naming and location.
* Files Frame Start/End/Inc: Frame range to export.
* Save to Disk: Write the per-frame USD sequence.
* Sync Version / Clip Version: Clip version, optionally independent of the export version.
* Stitch Value Clip: Stitch the sequence into a value clip (validates the whole range first and lists every missing or unreadable frame).
* Relative Asset Paths: Write clip asset paths relative to the stitched file instead of absolute.

## thunder_builder (SOP: Thunder Builder)

Procedurally generates lightning bolt geometry from a polyline.

![thunder builder example](docs/images/thunder_builder.png)

> Input 1: Rest line  
> Input 2: Animated line to match (optional)

* Match Tip: Snap the end of the bolt to the tip of the input line.
* Match Animated: Follow the animated input line each frame.
* Segments: Number of segments in the generated bolt.
* Growthing: Growth amount (0–1).
* Tail Attrib: Output a tail point attribute.
* Main tab: Noise Type, Frequency, Offset, Fractal Type, Roughness, Bias Angle, Exponent, Bias Along Curve ramp.
* Branch tab: Branch probability, Max Branch count, Seed, Angle settings, Branch Step settings, Noise settings.

## vector_intersect (SOP: Vector Intersect)

Finds the point where two lines cross. The lines count as infinitely long, so the point can lie beyond their ends.

![vector intersect example](docs/images/vector_intersect.png)

> Input 1: First line, one polyline with two points  
> Input 2: Second line, one polyline with two points  
> Output: The crossing point, or nothing when the lines miss each other by more than Tolerance allows

* Tolerance: Lines that miss each other by less than this distance still give a point close to both.

---

# LOP Nodes

## lop_bbox_proxy_create (LOP: BBox Proxy Create)

Adds a bounding box beside each specified primitive, named after it with `_proxy` at the end. The box gets the proxy purpose and the primitive gets the render purpose. If something already exists at the box's path, or the primitive has no geometry with the Original Purpose, the node reports an error.

|![stage with the render purpose](docs/images/bbox_proxy_create_render.png)|![stage with the proxy purpose](docs/images/bbox_proxy_create_proxy.png)|
|:---:|:---:|
|Render purpose|Proxy purpose|

* Primitives: USD primitives to create proxy for.
* Original Purpose: Purpose of the geometry the box is measured from (Default / Render / Proxy).

## lop_bind_materials_by_collection_name (LOP: Bind Materials By Collection Name)

Binds materials to primitives by matching collection names to material names.

* Collections: Root path of collections.
* Materials: Root path of materials.
* Primitive: Target primitive to apply bindings to.

## lop_build_simple_bgeo_clip (LOP: Build Simple bgeo Clip)

Builds USD value clips from a bgeo sequence. Requires a `usdconfigure` SOP to set the sample frame detail attribute on the bgeo files. Writing to disk also produces a `<output>.manifest.usd` sidecar next to the output, referenced by a relative path, so it must travel alongside the output file.

* File: bgeo sequence path.
* Template Frame: Frame used as the clip template.
* Clip: Clip set name.
* Files Frame Start/End: Frame range of the source bgeo files.
* Scene Frame Start/End: Frame range in the USD scene.
* Loop: Enable looping.
* Primitive: Target USD primitive path (must match the prim path the bgeo imports to).
* Output File: Path to write the clip USD file.
* Check Time Samples: Before writing, open every file in the range and stop if any carries no USD time samples under the Primitive. Without it such a frame still goes into the clip and resolves to nothing, with no error. Off by default, since it reads every file: about a millisecond for a small one, 20 for one with 90,000 points. Missing files always stop the write.
* Save to Disk: Write the output USD file and generate the manifest sidecar.
* Use Relative Paths: Write relative paths in the output USD.

## lop_create_class_from_primtive (LOP: Create Class from Primitive)

Creates a USD class primitive and moves the hierarchy below a specified primitive into it.

* Primitive: The primitive whose hierarchy will be placed in the class.
* Class: Name for the new class primitive (specifier will be `class`).
* New Name: Optionally rename the top-level prim when placed in the class.

## lop_create_crowd_collections_by_agent_stage_material (LOP: Create Crowd Collections By Agent Stage Material)

Creates USD collections based on the material binding names of the source agent mesh.

![Create Crowd Collections node](docs/images/crowd_collections_node.png)

* Collection: Collection prim path.
* From Path
* Replace Path

## lop_create_mesh_rest_primvar_layer (LOP: Create Mesh Rest Primvar Layer)

Creates a USD layer that adds a rest primvar to mesh primitives, from their point positions in world space. An animated mesh uses its first time sample, so the rest pose does not move.

* Root Primitive: Root of the prim hierarchy to process.
* Primvar Name: Name of the rest primvar (default: `rest`).

## lop_custom_houdini_procedural (LOP: Custom Houdini Procedural)

Sets a specified primitive to use a Houdini Procedural for rendering.

> **WARNING:** The render command must include `--allowed-procedurals all` unless only curves and points are used.

* Graph File: The SOP-level graph file for the procedural.
* Procedural Script: The Python script the renderer runs, `invokegraph.py` by default. It is an asset path: the asset resolver is tried first, then `houdiniprocedurals` in `HOUDINI_HUSDPLUGINS_PATH`. Use a full path or a bare file name; a `./` relative path resolves against the layer it is saved in, which this node cannot know. The node errors when the script cannot be found, since the renderer would skip it silently. A custom script defines `procedural(prim, args)` and returns a `hou.Geometry`; `args` carries `graph`, `inputs` and `overrides`.
* Procedural Name: Name of the Houdini Procedural.
* Procedural Primitive: The primitive to make procedural.
* Animated Procedural: Run the procedural before every frame. Off, it runs once before the render and every frame uses that result.
* Inputs: Primitives to use as graph inputs. Each entry is one input and may be a pattern or several primitives.
* Overrides: Override graph parameters and USD primitive properties.

## lop_houdini_ocean_procedural_configure (LOP: Houdini Ocean Procedural Configure)

Configures a USD primitive that is already on the stage to render as a Houdini Ocean surface via the ocean rendering procedural, so the displaced surface (and optional foam/interior) is generated at render time from cached ocean spectrum data. Unlike SideFX's stock ocean setup, which imports a SOP mesh into Solaris, this node targets an existing primitive on the input stage as the ocean surface — that is the only difference.

> **WARNING:** The render command must include `--allowed-procedurals all` for the ocean procedural to load.

* Spectrum File / Mask File: Ocean spectrum and optional mask geometry caches.
* Surface Mesh Primitive: Existing stage primitive used as the ocean surface.
* Enable Interior / Interior Mesh Primitive: Optional underwater volume.
* Dicing Quality, Screen Window Size, Downsample, Anti-Alias Blur: Render-time tessellation controls.
* Materials Path / Surface / Interior / Proxy Material: Material assignments.
* Enable Foam / Foam Particles: Render foam from a particle cache.

## lop_kill_camera_motion_blur (LOP: Kill Camera Motion Blur)

Removes all time samples from camera primitives to disable camera motion blur only. When a parent of the camera moves, the camera gets its world position at the current frame instead and no longer follows that parent.

## lop_kill_time_sample (LOP: Kill Time Sample)

Removes all time samples from specified primitives, collapsing animated properties to a single value.

* Primitives: USD primitives to process.
* Frame: The frame value to retain when flattening time samples.

## lop_load_sequence_vdbs (LOP: Load Sequence VDBs)

Creates a USD stage with a Volume and one OpenVDB primitive per grid from a VDB file sequence. The `filePath`, `fieldName`, and `fieldIndex` properties of each OpenVDB primitive are time-sampled.

* Parent Primitive: Root path for the Volume primitive.
* Primitive Name: Name of the Volume primitive.
* VDB Files: Sequence file path.
* Start/End: Frame range.
* Grids: Grid names to include (space-separated). One OpenVDB primitive is created per grid.
* Grid Index: Grid index (usually 0).
* ExtentsHint From File: Load each VDB per frame to compute and write a time-sampled `extentsHint` on the Volume. Accurate but slow.

## lop_manually_set_extentsHint (LOP: Manually Set ExtentsHint)

Manually sets `extentsHint` on a primitive from a manual value, SOP node, geometry file, or VDB file. Supports time-dependent mode to write time samples.

* Prim Path: Primitive to set extentsHint on.
* Time Dependent: Enable per-frame time sampling.
* Start/End: Frame range (when Time Dependent is enabled).
* Manually: Min/Max bound values.
* From SOP: SOP Path, Group Type, Group name. With Time Dependent, the SOP is cooked on every frame of the range.
* From Files: File path, Group Type, Group name.
* From VDB Files: VDB file path.

## lop_modify_pointInstancer_from_sop_points (LOP: Modify PointInstancer from SOP Points)

Updates PointInstancer data using point attributes from a SOP node.

* PointInstancer Primitive: Target PointInstancer USD prim path.
* SOP: Source SOP node.
* Positions: Sync from `P` attribute.
* Orientations: Sync from `orient` attribute.
* Scales: Sync from `scale` attribute.
* ProtoIndices: Sync from `index` attribute.
* InvisibleIds: Sync from `invisible` attribute.

---

# VOP Nodes

## fisheye_vex (VOP: Fisheye Lens VEX)

A CVEX lens shader that applies a fisheye distortion for Mantra rendering.

* FOV: Field of view in degrees (default: 180).
* Mask: Enable/disable masking outside the circular frame.

## cylindrical_ortho (VOP: Cylindrical Ortho)

A CVEX lens shader that renders a cylindrical orthographic projection in Mantra. The width of the image wraps around the camera, and its height covers a fixed distance in the scene instead of an angle.

* fov_h: Horizontal field of view in degrees.
* height: Height of the image in scene units.

## Mandelbrot3D (VOP)

[Entagma - VEX in Houdini: Mandelbrot and Mandelbulb](https://vimeo.com/176911687)

[Zeus VFX - 3D Fractal in Houdini Tutorial](https://youtu.be/-qgtQ91oItQ)

![Mandelbrot3D](docs/images/mandelbrot3d.png)

## vop_mtlx_fake_window (VOP: MaterialX Fake Window)

Fakes an interior seen through a window using five directional maps and no geometry, for Solaris and Karma. Walks the incident ray into a virtual box behind the surface and samples whichever wall it reaches.

|![fake window from the front](docs/images/mtlx_fake_window.png)|![fake window from an angle](docs/images/mtlx_fake_window_angled.png)|
|:---:|:---:|
|From the front|From an angle|

Both pictures show a single flat square with labels in place of room textures.

Place it in a Material Library or MaterialX Builder and connect its output to the base colour or emission of an mtlxstandard_surface. The surface needs usable UVs, since the room is laid out in UV space.

* Opposite / Left Side / Right Side / Top / Bottom Map: Textures for the five walls of the virtual room.
* Depth: How far the room extends behind the surface, in UV units.
* Outputs: Color, In Depth (0 at the window to Depth at the back wall), Out Normal (world space, for the surface shader's normal input), and Wall Id (0 back, 1 left, 2 right, 3 ceiling, 4 floor).

## vop_mtlx_volume_texture (VOP: MaterialX Volume Texture)

Resamples a 3D voxel field out of a volume texture atlas exported by **Labs VolumeTexture Export**, for Solaris and Karma. For a given position it picks the two slices either side of it and blends between them, reconstructing the field the atlas was baked from.

It feeds a volume shader, not a surface one. Place it in a Material Library or MaterialX Builder and drive `kma_volume`'s scattering or emission with it, or an EDF/VDF feeding `mtlxvolume`. The usual subject is a uniform volume — the Cube a Karma Fog Box creates, for instance — where the shader supplies the field the volume does not carry itself.

Export the atlas with **Up Axis** set to Y, which is the axis this node slices along.

MaterialX has no access to a bounding box, so the box is supplied as two constant primvars and the node works out the position inside it. They must describe the box the atlas was exported from, which is the prim's own `extent` whenever the geometry matches that box:

```text
primvars:bboxmin   float3   constant
primvars:bboxmax   float3   constant
```

Being constant primvars rather than shader parameters, one material can be bound to many prims and each still uses its own box. The names are parameters, so they can point at whatever the scene already carries.

* Volume Texture: The atlas image.
* U Tile / V Tile: Slice columns and rows in the atlas. Must match the export.
* BBox Min Primvar / BBox Max Primvar: Names of the constant primvars holding the box corners.
* out: The field sampled at the shading position, blended from the two nearest slices.

---

# TOP Nodes

## top_collect_stage_textures (TOP: Collect Stage Textures)

Collects all textures referenced in a USD stage and copies them to a new directory, replacing the path prefix.

* Stage LOP Node: The LOP node providing the USD stage.
* Texture Root Path: Source texture root path to match against. Textures outside it are not copied.
* Copy To: Destination directory.
