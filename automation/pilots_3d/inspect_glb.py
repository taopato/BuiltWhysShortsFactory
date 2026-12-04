"""Render a contact frame for a candidate CC0 model before using it."""

import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("asset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(args.asset))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes:
        raise SystemExit("no meshes")
    coords = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    lo = Vector([min(point[i] for point in coords) for i in range(3)])
    hi = Vector([max(point[i] for point in coords) for i in range(3)])
    center = (lo + hi) / 2
    span = hi - lo
    print(f"BOUNDS {tuple(round(v, 4) for v in span)} MESHES {len(meshes)}")
    bpy.ops.object.camera_add(location=center + Vector((span.x * 1.4, -max(span.y, span.x) * 2.7, span.z * 1.0)))
    camera = bpy.context.object
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = max(span.x, span.y, span.z) * 1.65
    bpy.context.scene.camera = camera
    bpy.ops.object.light_add(type="AREA", location=center + Vector((-span.x, -span.y * 3, span.z * 2)))
    bpy.context.object.data.energy = 300
    bpy.context.object.data.size = max(span.x, span.y, span.z) * 2
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.filepath = str(args.output)
    scene.render.image_settings.file_format = "PNG"
    scene.world.color = (0.07, 0.07, 0.07)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
