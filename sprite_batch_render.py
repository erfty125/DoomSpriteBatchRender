"""
Sprite Batch Renderer, a Blender addon
Copyright (C) 2015-2021 Pekka Väänänen

This program is free software; you can redistribute it and/or
modify it under the terms of the GNU General Public License
as published by the Free Software Foundation; either version 2
of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

See COPYING for details.
"""

"""
Renders the scene from multiple directions and saves the results in separate files.
The "front" direction is the same as Blender's front view, in other words your model
should face to the negative y direction.

Multiple frames can be rendered. The animation Frame Range is read from the regular
Start Frame and End Frame rendering properties.

Usage:
    Set your camera (called "Camera") to track an object placed at the origo.
    Place your camera to the distance and height you'd like it to render the object from.

    See Sprite Batch Rendering section of the Render-tab for controls.

    Note: the rendering process can't be canceled once started, so make sure your
    Frame Range and image resolution are correct.

"""

import bpy
import math
import sys
import subprocess
import time
import signal

from bpy.props import *

import struct
import zlib

import logging
logger = logging.getLogger("sprite_render")

bl_info = \
    {
        "name" : "Sprite Batch Render",
        "author" : "Pekka Väänänen <pekka.vaananen@iki.fi>",
        "version" : (1, 3, 2),
        "blender" : (2, 91, 0),
        "location" : "Render",
        "description" :
            "Renders the scene from multiple directions.",
        "warning" : "Open System Console to cancel rendering",
        "wiki_url" : "",
        "tracker_url" : "",
        "category" : "Render",
    }


def write_grab_chunk(png_path, x_offset, y_offset):
    with open(png_path, 'rb') as f:
        data = f.read()

    signature = data[:8]
    pos = 8
    chunks = []

    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos+4])[0]
        chunk_type = data[pos+4:pos+8]
        chunk_data = data[pos+8:pos+8+length]
        crc = data[pos+8+length:pos+12+length]
        chunks.append((chunk_type, chunk_data, crc))
        pos += 12 + length

    new_chunks = []
    inserted = False
    for chunk_type, chunk_data, crc in chunks:
        new_chunks.append((chunk_type, chunk_data, crc))
        if chunk_type == b'IHDR' and not inserted:
            grab_data = struct.pack('>ii', x_offset, y_offset)
            grab_crc = struct.pack('>I', zlib.crc32(b'grAb' + grab_data) & 0xffffffff)
            new_chunks.append((b'grAb', grab_data, grab_crc))
            inserted = True

    with open(png_path, 'wb') as f:
        f.write(signature)
        for chunk_type, chunk_data, crc in new_chunks:
            f.write(struct.pack('>I', len(chunk_data)))
            f.write(chunk_type)
            f.write(chunk_data)
            f.write(crc)

def auto_crop_render(image_path, alpha_threshold=10, use_alpha=True):
    img = bpy.data.images.load(image_path)
    w, h = img.size
    pixels = list(img.pixels)  # RGBA, 0~1 float

    left, right = w, 0
    top, bottom = h, 0

    for y in range(h):
        for x in range(w):
            idx = (y * w + x) * 4
            r, g, b, a = pixels[idx:idx+4]
            if use_alpha:
                has_content = a > (alpha_threshold / 255.0)
            else:
                has_content = (r > 0.02 or g > 0.02 or b > 0.02)

            if has_content:
                if x < left: left = x
                if x > right: right = x
                if y < top: top = y
                if y > bottom: bottom = y

    if left > right or top > bottom:
        logger.warning("image not found")
        bpy.data.images.remove(img)
        return

    crop_w = right - left + 1
    crop_h = bottom - top + 1

    new_img = bpy.data.images.new("cropped", width=crop_w, height=crop_h)
    new_pixels = []

    for y in range(top, bottom + 1):
        row_start = y * w + left
        row_end = row_start + crop_w
        new_pixels.extend(pixels[4 * row_start : 4 * row_end])

    new_img.pixels = new_pixels
    new_img.filepath_raw = image_path
#    new_img.file_format = 'PNG'
#    new_img.alpha_mode = 'PREMUL'
#    new_img.save()
    new_img.save_render(image_path, scene=bpy.context.scene)
    x_offset = crop_w // 2
    y_offset = crop_h
#    write_grab_chunk(image_path, x_offset, y_offset)

    bpy.data.images.remove(img)
    bpy.data.images.remove(new_img)
    logger.warning(f"cropped: ({crop_w}x{crop_h})")

class SpriteRenderSettings(bpy.types.PropertyGroup):
    path: StringProperty (
        name = "Sprite render folder path",
        description = "Where to save the sprite frames",
        default = "C:/temp"
    )

    steps: IntProperty (
        name = "Steps",
        description = "The number of different angles to render",
        default = 8
    )

    framenames: StringProperty (
        name = "Frame names",
        description = """The naming scheme for all frames.
 Each letter corresponds to a single frame.""",
        default = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    )

    animname: StringProperty (
        name = "animation name",
        description = "a single letter",
        default = "a"
    )

    spritename: StringProperty (
        name = "sprite name",
        description = "Name of sprite, 3 letters max",
        default = "dem"
    )

    anglenames: StringProperty (
        name = "Step names",
        description = """The naming scheme for rotation steps.
 Each letter corresponds to a single camera angle.""",
        default = "12345678"
    )

    target: StringProperty (
        name = "Target object",
        description = """The object to be rotated. Usually an Empty
with the actual models as children.""",
        default = ""
    )

    autocrop: BoolProperty(
        name="Auto Crop",
        description="Automatically crop rendered image to content",
        default=False
    )

    offset_mode: EnumProperty(
        name="Offset Mode",
        description="How to set sprite offsets",
        items=[
            ('MONSTER', "Monster", "Anchor at bottom center, typical for monsters"),
            ('PROJECTILE', "Projectile", "Anchor at image center"),
            ('HUD', "HUD", "For weapons and HUD stuff"),
            ('CUSTOM', "Custom", "For unusual things"),
            ('OFF', "Off", "Dont write offsets"),
        ],
        default='OFF'
    )

    custom_x_offset: IntProperty(
        name="Custom X Offset",
        description="Custom X offset in pixels",
        default=0
    )

    custom_y_offset: IntProperty(
        name="Custom Y Offset",
        description="Custom Y offset in pixels",
        default=0
    )

class SpriteRenderOperator(bpy.types.Operator):
    bl_idname = "render.spriterender_operator"
    bl_label = "Sprite Render Operator"
    bl_options = {'REGISTER'}

    abort = False

    def execute(self, context):
        frame_start = context.scene.frame_start
        frame_end = context.scene.frame_end

        SpriteRenderOperator.abort = False

        def handler(signum, frame):
            print("Aborted rendering")
            SpriteRenderOperator.abort = True

        signal.signal(signal.SIGINT, handler)

        self.render(
            context.scene,
            context.scene.sprite_render.target,
            context.scene.sprite_render.path,
            context.scene.sprite_render.steps,
            context.scene.sprite_render.framenames,
            context.scene.sprite_render.anglenames,
            context.scene.sprite_render.animname,
            context.scene.sprite_render.spritename,
            context.scene.sprite_render.autocrop,
            context.scene.sprite_render.offset_mode,
            context.scene.sprite_render.custom_x_offset,
            context.scene.sprite_render.custom_y_offset,
            frame_start,
            frame_end,
        )

        signal.signal(signal.SIGINT, signal.default_int_handler)

        return {'FINISHED'}


    def render(self, scene, obj_name, filepath, steps, framenames, anglenames, animnam, spritenam, autocrop, offset_mode, \
           custom_x_offset, custom_y_offset, startframe=0, endframe=0):
        camera = scene.camera
        oldframe = scene.frame_current

        if not obj_name in scene.objects:
            self.report({'ERROR_INVALID_INPUT'}, "Target object '%s' not found!" % (obj_name))
            return
        obj = scene.objects[obj_name]

        if steps > len(anglenames) or steps <= 0:
            self.report({'ERROR_INVALID_INPUT'}, "Not enough step names specified for current rotation step count")
            return

        stepnames = anglenames

        if endframe-startframe > len(framenames)-1:
            self.report({'WARNING'}, "Only {0}/{1} frame names given".format(len(framenames), endframe-startframe))
            endframe = len(framenames)-1

        frame = startframe
        count = 0
        obj.rotation_mode = 'XYZ'
        orig_rotation = obj.rotation_euler.z
        done = False

        for f in range(startframe, endframe+1):
            scene.frame_current = f
            relative_frame = f - startframe

            print()

            for i in range(0, steps):
                angle = ((math.pi*2.0) / steps) * i

                obj.rotation_euler.z = orig_rotation - angle
                print (obj.rotation_euler.z)

                bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)

                stepname = stepnames[i]
                name = framenames[relative_frame]

#                scene.render.filepath = filepath % (name, stepname)
                ahhpath = f"{filepath}/{spritenam}{animnam}{framenames[relative_frame]}{stepname}.png"
                scene.render.filepath = ahhpath
                bpy.ops.render.render(animation=False, write_still=True)
                if autocrop:
                    auto_crop_render(ahhpath)

                img = bpy.data.images.load(ahhpath)
                crop_w, crop_h = img.size
                bpy.data.images.remove(img)
                x_offset = 0
                y_offset = 0
                if offset_mode != 'OFF':
                    if offset_mode == 'MONSTER':
                        x_offset = crop_w // 2
                        y_offset = max(0, crop_h - crop_h // 8)
                    if offset_mode == 'PROJECTILE':
                        x_offset = crop_w // 2
                        y_offset = crop_h // 2
                    if offset_mode == 'HUD':
                        x_offset = -160 + (crop_w // 2)
                        y_offset = -120 + (crop_h // 2)
                    if offset_mode == 'CUSTOM':
                        x_offset = custom_x_offset
                        y_offset = custom_y_offset

                    write_grab_chunk(ahhpath, x_offset, y_offset)

                count += 1

                if SpriteRenderOperator.abort:
                    break

            if SpriteRenderOperator.abort:
                break


        print ("Rendered %d shots" % (count))
        scene.frame_current = oldframe

        obj.rotation_euler.z = orig_rotation


class SpriteRenderPanel(bpy.types.Panel):
    bl_idname = 'sprite_panel'
    bl_label = 'Sprite Batch Rendering'
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "render"

    def draw(self, context):
        l = self.layout
        framerow = l.row()
        props = context.scene.sprite_render

        l.column().prop_search(props, "target", context.scene, "objects",\
                icon='OBJECT_DATA', text="Target object")

        if props.target not in context.scene.objects:
            l.column().label(text = "Invalid target object '%s'!" % (props.target),
            icon='ERROR')

        l.row().prop(props, "steps", text="Rotation steps")
        l.column().prop(props, "framenames", text="Frame names")
        l.column().prop(props, "animname", text="Animation name")
        l.column().prop(props, "spritename", text="Sprite name")
        l.column().prop(props, "autocrop", text="Auto Crop")
        l.column().prop(props, "offset_mode", text="Offset mode")
        if props.offset_mode == 'CUSTOM':
            l.column().prop(props, "custom_x_offset", text="Custom X Offset")
            l.column().prop(props, "custom_y_offset", text="Custom Y Offset")
        frames = context.scene.frame_end - context.scene.frame_start
        if frames > len(props.framenames)-1:
            l.column().label(text = "Only {1} / {0} frame names given.".format(frames, len(props.framenames)-1), icon='ERROR')

        l.column().prop(props, "anglenames", text="Step names")

        if len(props.anglenames) < props.steps:
            l.column().label(text = "Need at least %d step names." % (props.steps),
            icon='ERROR')

        l.row().prop(props, "path", text="Path format")
        row = l.row()

        row.operator("render.spriterender_operator", text="Render Batch", icon='RENDER_ANIMATION')


classes = (SpriteRenderOperator, SpriteRenderPanel, SpriteRenderSettings)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.Scene.sprite_render = bpy.props.PointerProperty(type=SpriteRenderSettings)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.sprite_render


if __name__ == "__main__":
    register()
