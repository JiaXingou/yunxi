"""Verify the standalone Yunxi research files. Does not launch or modify the game."""
import argparse
import hashlib
import json
import subprocess
import sys
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent

def check(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def geometry_hash(rows, member, fmt, width):
    a = array(fmt, [0]) * (len(rows) * width)
    rows.foreach_get(member, a)
    if sys.byteorder != "little":
        a.byteswap()
    return digest(a.tobytes())

def inspect(scene_file, spec):
    import bpy
    data, scene = bpy.data, bpy.context.scene
    check(Path(data.filepath).resolve() == scene_file, "wrong active file")
    head = scene.objects.get(spec["head_object"])
    check(head is not None and head.type == "MESH", "editable head missing from active scene")
    check(bpy.context.view_layer.objects.active == head, "head is not the initially selected object")
    check(len(data.scenes) == 1 and scene.camera is not None, "missing standalone presentation scene")
    check(not (data.images or data.texts or data.libraries or data.movieclips or
               data.sounds or data.cache_files or data.volumes or bpy.utils.blend_paths()),
          "unexpected image, embedded script, linked library or external dependency")
    check(len(head.data.vertices) == spec["control_vertices"], "control cage changed")
    check(len(head.data.shape_keys.key_blocks) == spec["head_shape_keys"], "shape keys changed")
    dg = bpy.context.evaluated_depsgraph_get()
    obj = head.evaluated_get(dg)
    mesh = obj.to_mesh()
    try:
        check(len(mesh.vertices) == spec["evaluated_vertices"] and
              len(mesh.polygons) == spec["evaluated_polygons"], "evaluated mesh size changed")
        check(geometry_hash(mesh.vertices, "co", "f", 3) == spec["evaluated_coordinates_sha256"],
              "evaluated head coordinates changed")
        check(geometry_hash(mesh.loops, "vertex_index", "i", 1) == spec["evaluated_loop_indices_sha256"],
              "evaluated topology changed")
    finally:
        obj.to_mesh_clear()
    print(f'{scene_file.name}: editable head, presentation scene, shape keys and geometry verified')

def run():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    check(manifest["identity_approved"] is False and manifest["integrated_in_game"] is False,
          "archive is not a production approval")
    models = manifest["models"]
    # A Blender subprocess opens one native file; the outer process checks both byte digests.
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1:]
        check(len(args) == 2 and args[0] == "inspect", "unexpected Blender arguments")
        spec = next(s for s in models if s["path"] == args[1])
        inspect((HERE / spec["path"]).resolve(), spec)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", metavar="EXECUTABLE", help="also cold-open and inspect each model")
    args = parser.parse_args()
    check(len(models) == 2 and {s["character"] for s in models} == {"male", "yue-hua-qing"},
          "expected one archive per character")
    for spec in models:
        p = HERE / spec["path"]
        check(p.parent == HERE and p.suffix == ".blend", "unexpected asset path")
        check(p.stat().st_size == spec["bytes"] and digest(p.read_bytes()) == spec["sha256"],
              f'{p.name}: file size or SHA-256 mismatch')
        print(f'{p.name}: SHA-256 verified', flush=True)
        if args.blender:
            subprocess.run([args.blender, "--factory-startup", "-b", "-t", "1", "-Y", str(p),
                            "--python-exit-code", "2", "-P", str(Path(__file__).resolve()),
                            "--", "inspect", p.name], check=True)
    print("Research archive verified; no identity or game approval implied.")

if __name__ == "__main__":
    run()
