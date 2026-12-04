"""Headless 3D storyboard for a *representative wired on/off* room thermostat.

The physical circuit is illustrative: sensor -> controller -> relay -> boiler
heat call. No vendor-specific PCB or mains wiring is represented. Review only.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thermostat_scene_v1 import cube, cylinder_between, label, material, sphere

FPS = 12
FRAMES = 30 * FPS


def key(obj, frames, prop="location"):
    for frame, value in frames:
        if prop == "location":
            obj.location = value
        elif prop == "scale":
            obj.scale = value
        elif prop == "ortho_scale":
            obj.ortho_scale = value
        obj.keyframe_insert(data_path=prop, frame=frame)


def show_from(obj, first, last=FRAMES):
    obj.hide_render = True
    obj.keyframe_insert(data_path="hide_render", frame=1)
    obj.hide_render = False
    obj.keyframe_insert(data_path="hide_render", frame=first)
    if last < FRAMES:
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=last + 1)


def text(words, location, size, mat, first=1, last=FRAMES):
    obj = label(words, location, size, mat)
    if first > 1 or last < FRAMES:
        show_from(obj, first, last)
    return obj


def build(output: Path, samples: int):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE_NEXT"
    sc.eevee.taa_render_samples = samples
    sc.render.resolution_x = 720
    sc.render.resolution_y = 1280
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.world.color = (0.012, 0.018, 0.035)
    sc.frame_start = 1
    sc.frame_end = FRAMES
    sc.render.fps = FPS
    sc.render.filepath = str(output / "frames" / "frame_")
    output.mkdir(parents=True, exist_ok=True)
    (output / "frames").mkdir(exist_ok=True)

    # Restrained palette: physical product white, electronics green, signal cyan,
    # heat amber. Keep labels in the scene; narration captions are added later.
    white = material("warm ceramic", (0.78, 0.83, 0.84), roughness=0.26)
    edge = material("ceramic edge", (0.38, 0.43, 0.46), metallic=0.24)
    display = material("display glass", (0.014, 0.035, 0.045), roughness=0.1)
    pcb = material("PCB laminate", (0.018, 0.17, 0.15), roughness=0.38)
    chip = material("IC package", (0.017, 0.022, 0.031), roughness=0.5)
    copper = material("copper", (0.68, 0.34, 0.12), metallic=0.82)
    cyan = material("cyan signal", (0.05, 0.81, 0.88), emission=2)
    heat = material("amber heat", (1.0, 0.24, 0.035), emission=2)
    blue = material("cold blue", (0.08, 0.26, 0.43), emission=0.3)
    red = material("warm room", (0.51, 0.13, 0.08), emission=0.45)
    navy = material("night studio", (0.013, 0.025, 0.045), roughness=0.55)

    cube("backdrop", (3, 2.2, 2.4), (18, 0.2, 8), navy, 0.04)
    cube("plinth", (3, 0, -0.2), (18, 5, 0.32), navy, 0.08)
    cube("thermostat mounting plate", (0, 0.04, 2.5), (3.35, 0.23, 2.65), edge, 0.15)
    cube("thermostat back housing", (0, -0.2, 2.5), (3.2, 0.4, 2.52), white, 0.17)
    board = cube("circuit board", (0, -0.47, 2.48), (2.72, 0.1, 1.98), pcb, 0.06)
    # Screw heads and copper pads make the exploded object read as hardware.
    for x in (-1.25, 1.25):
        for z in (1.62, 3.35):
            sphere("board screw", (x, -0.57, z), 0.055, edge)
    for x in (-1.1, -0.7, -0.3, 0.2, 0.6, 1.05):
        cube("copper pad", (x, -0.54, 1.64), (0.14, 0.025, 0.08), copper, 0.01)

    # Representative air sensor, microcontroller, and exposed relay contacts.
    sensor = sphere("NTC sensor bead (illustrative)", (-0.92, -0.63, 2.75), 0.075, chip)
    for x in (-0.95, -0.89):
        cylinder_between("sensor lead", (x, -0.57, 2.54), (x, -0.62, 2.70), 0.012, copper)
    sensor_halo = sphere("sensor measurement glow", (-0.92, -0.69, 2.75), 0.095, cyan)
    show_from(sensor_halo, 98, 117)
    cube("controller chip", (0.02, -0.6, 2.55), (0.72, 0.18, 0.72), chip, 0.045)
    for x in (-0.38, 0.42):
        for z in (2.31, 2.47, 2.63, 2.79):
            cube("controller pin", (x, -0.61, z), (0.09, 0.035, 0.045), copper, 0.006)
    relay = cube("relay base", (0.93, -0.59, 2.55), (0.78, 0.19, 0.85), chip, 0.06)
    coil_core = cylinder_between("relay coil core", (0.72, -0.75, 2.38), (0.72, -0.75, 2.76), 0.07, edge)
    for turn in range(9):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.075, minor_radius=0.012,
                                         location=(0.72, -0.75, 2.40 + turn * 0.042))
        winding = bpy.context.object
        winding.name = "copper relay winding"
        winding.data.materials.append(copper)
    for x in (0.72, 1.10):
        sphere("relay terminal", (x, -0.7, 2.55), 0.07, copper)
    bridge = cube("moving relay contact", (0.91, -0.75, 2.7), (0.48, 0.06, 0.06), copper, 0.02)
    key(bridge, [(1, (0.91, -0.75, 2.85)), (155, (0.91, -0.75, 2.85)),
                 (177, (0.91, -0.75, 2.59)), (318, (0.91, -0.75, 2.59)),
                 (335, (0.91, -0.75, 2.85))])
    cylinder_between("sensor trace", (-0.75, -0.54, 2.75), (-0.35, -0.54, 2.75), 0.015, copper)
    cylinder_between("controller trace", (0.41, -0.54, 2.67), (0.56, -0.54, 2.67), 0.015, copper)
    for z in (2.04, 2.12, 2.20):
        cylinder_between("PCB track left", (-0.75, -0.53, z), (0.34, -0.53, z), 0.009, copper)
    for z in (2.83, 2.91):
        cylinder_between("PCB track right", (0.43, -0.53, z), (1.18, -0.53, z), 0.009, copper)
    for x in (-0.42, -0.23, 0.44, 0.59):
        cube("surface mount component", (x, -0.59, 1.92), (0.12, 0.07, 0.09), chip, 0.01)
    # Explanatory labels live in the 2D title-safe overlay. 3D labels here
    # were clipped by close-up camera moves in the contact-sheet preflight.

    cover = cube("detachable front cover", (0, -0.78, 2.5), (3.25, 0.28, 2.55), white, 0.19)
    key(cover, [(1, (0, -0.78, 2.5)), (52, (0, -0.78, 2.5)),
                (91, (-3.8, -1.5, 2.5)), (320, (-3.8, -1.5, 2.5)),
                (350, (0, -0.78, 2.5))])
    screen = cube("LCD window", (0, -0.95, 2.7), (2.64, 0.04, 1.57), display, 0.075)
    key(screen, [(1, (0, -0.95, 2.7)), (52, (0, -0.95, 2.7)),
                 (91, (-3.8, -1.67, 2.7)), (320, (-3.8, -1.67, 2.7)),
                 (350, (0, -0.95, 2.7))])
    temperature = text("18°", (0, -0.99, 2.35), 0.77, cyan, 1, 67)
    key(temperature, [(1, (0, -0.99, 2.35)), (52, (0, -0.99, 2.35)),
                      (91, (-3.8, -1.71, 2.35)), (FRAMES, (-3.8, -1.71, 2.35))])
    setpoint = text("SET 30°", (0, -1.00, 3.05), 0.18, white, 1, 67)
    key(setpoint, [(1, (0, -1.00, 3.05)), (52, (0, -1.00, 3.05)),
                   (91, (-3.8, -1.72, 3.05)), (320, (-3.8, -1.72, 3.05)),
                   (350, (0, -1.00, 3.05))])
    text("30°", (0, -0.99, 2.35), 0.77, cyan, 349, 360)
    text("SET 30°", (0, -1.00, 3.05), 0.18, white, 349, 360)

    # Cold particles converge on the sensor: deterministic positions/frames.
    for i in range(12):
        theta = i * math.tau / 12
        dot = sphere("air sample", (-2.1 + math.cos(theta) * 0.4, -1.0,
                                    2.7 + math.sin(theta) * 0.5), 0.04, blue)
        key(dot, [(83, dot.location.copy()),
                  (117, (-0.9 + math.cos(theta) * 0.25, -0.85,
                         2.75 + math.sin(theta) * 0.25))])
        show_from(dot, 80, 121)
    pulse = sphere("control pulse", (-0.78, -0.75, 2.75), 0.065, cyan)
    key(pulse, [(112, (-0.78, -0.75, 2.75)), (158, (0.34, -0.75, 2.75)),
                (177, (0.8, -0.75, 2.75))])
    show_from(pulse, 112, 180)

    # Miniature system beyond the wall: schematic physical shapes, not a wiring guide.
    cube("boiler enclosure", (4.25, -0.18, 2.35), (2.4, 0.7, 3.25), white, 0.16)
    cube("boiler status", (4.25, -0.59, 3.1), (1.7, 0.04, 0.55), display, 0.04)
    text("BOILER", (4.25, -0.66, 3.02), 0.24, cyan)
    for i in range(8):
        cube("boiler ventilation slot", (3.46 + i * 0.22, -0.56, 1.27),
             (0.14, 0.012, 0.025), edge, 0.005)
    sphere("boiler status light", (4.25, -0.64, 2.45), 0.055, cyan)
    flame = sphere("burner glow", (4.25, -0.64, 2.02), 0.33, heat)
    show_from(flame, 179, 334)
    for i in range(9):
        x = 7.15 + i * 0.23
        fin = cube(f"radiator panel {i}", (x, -0.2, 2.15), (0.18, 0.35, 2.4), white, 0.045)
        # Consecutive hot reflections make the direction of heat legible.
        if i % 2 == 0:
            glow = cube("warm fin edge", (x, -0.41, 2.15), (0.05, 0.015, 1.9), heat, 0.01)
            show_from(glow, 216 + i * 2, 334)
    cylinder_between("hot pipe", (5.3, 0.0, 0.55), (8.1, 0.0, 0.55), 0.085, copper)
    cylinder_between("radiator rise", (8.1, 0.0, 0.55), (8.1, 0.0, 1.0), 0.085, copper)
    cylinder_between("radiator header", (7.05, -0.25, 3.37), (9.1, -0.25, 3.37), 0.09, edge)
    cylinder_between("radiator footer", (7.05, -0.25, 1.06), (9.1, -0.25, 1.06), 0.09, edge)
    for i in range(7):
        bead = sphere("water pulse", (5.35, -0.03, 0.55), 0.055, heat)
        key(bead, [(191 + i * 4, (5.35, -0.03, 0.55)),
                   (219 + i * 4, (8.05, -0.03, 0.55))])
        show_from(bead, 191 + i * 4, 220 + i * 4)

    # Hero camera, with vertical-safe framing to leave room for captions.
    bpy.ops.object.camera_add(location=(0, -7, 3.2))
    camera = bpy.context.object
    camera.name = "story camera"
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 5.35
    sc.camera = camera
    target = bpy.data.objects.new("camera aim", None)
    bpy.context.collection.objects.link(target)
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"
    key(camera, [(1, (0, -8.0, 3.0)), (50, (0, -6.2, 3.0)),
                 (90, (0, -5.7, 3.0)), (125, (-0.8, -3.5, 3.1)),
                 (160, (0.05, -3.8, 3.0)), (200, (0.85, -3.7, 3.0)),
                 (235, (3.8, -7.0, 3.4)), (280, (7.75, -7.0, 3.2)),
                 (319, (0.85, -4.0, 3.0)), (350, (0, -6.2, 3.0)),
                 (360, (0, -6.0, 3.0))])
    key(target, [(1, (0, 0, 2.5)), (90, (0, 0, 2.5)),
                 (125, (-0.8, 0, 2.6)), (160, (0.05, 0, 2.55)),
                 (200, (0.85, 0, 2.55)), (235, (4.25, 0, 2.35)),
                 (280, (8.1, 0, 2.3)), (319, (0.85, 0, 2.55)),
                 (350, (0, 0, 2.5)), (360, (0, 0, 2.5))])
    key(camera.data, [(1, 5.35), (90, 5.35), (125, 2.9), (160, 2.9),
                      (200, 2.9), (235, 5.2), (280, 5.2),
                      (319, 3.1), (350, 5.35), (360, 5.35)], "ortho_scale")

    bpy.ops.object.light_add(type="AREA", location=(-3, -5, 7))
    bpy.context.object.data.energy = 1150
    bpy.context.object.data.size = 5.0
    bpy.ops.object.light_add(type="AREA", location=(5, -3, 7))
    bpy.context.object.data.energy = 950
    bpy.context.object.data.size = 5.5
    bpy.ops.object.light_add(type="AREA", location=(0, 3, 5))
    bpy.context.object.data.energy = 700
    bpy.context.object.data.size = 5.5
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "thermostat-v2.blend"))
    print(f"SCENE={output / 'thermostat-v2.blend'} FRAMES={FRAMES} FPS={FPS}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=16)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build(options.out, options.samples)
