DoomSpriteBatchRender
=================

A spritesheet rendering plugin for Blender, adopted for Doom(primarly GZDoom).

![Blender addon GUI](doc/interface.png)

## What it does

Renders the scene from multiple directions and saves the results as separate files.

Multiple frames can be rendered. The animation frame range is read from the regular
`Start Frame` and `End Frame` rendering properties.

## Usage

Create an Empty and make the models to be rotated its children. This can be done by selecting all the objects, picking the parent Empty object last and pressing <kbd>Ctrl</kbd>+<kbd>P</kbd>.

Then set the correct settings from the `Sprite Batch Rendering` section of the `Render`-tab for controls. You can see the rendering status messages in the system console (Window > Toggle System Console). Click **Render Batch** to begin rendering.

You can cancel the rendering by pressing <kbd>CTRL</kbd>+<kbd>C</kbd> in the System Console window.

### Example .blend file
[monkey_sprite_example.blend](https://www.lofibucket.com/blender/monkey_sprite_example.blend) is an example how to set up the scene for sprite rendering.

The setup is the following:
* Camera projection is set to orthographic mode
* Scene render size is set to 128x128
* Frame range has been set to 0-0
* Sky color is set to transparent.

### Path format

Output path must be of format

    C:/myproject 
or
    /home/username/myproject 
on linux

### Output file names
When rendering ZDoom compatible sprites, the following naming schemes need to be used.

* 8 steps, set step names to `12345678` (default)
* 16 steps, set step names to `192A3B4C5D6E7F8G`

Output filename is `spritename + animation name + framename + stepname + .png`
If you dont want to use animation name you can leave it empty
The main purpose of animation name is to make work with sprites easier, you dont need to count frames and such, you just give one letter for one animation. 3^27 is 7625597484987 so you have a big namescape even with 3 letters
## Installation
Tested with Blender 5.3.1.

1. Download `sprite_batch_render.py` from releases
2. In Blender User Preferences, open the **Add-ons** section, press the **Install...** button and pick the downloaded `sprite_batch_render.py`. You should now see the plugin under the Render section in the Add-on listing.
3. Enable the plugin by checking the small checkbox on the right hand side of the plugin name.

![Enable the plugin from settings.](doc/installation.png)

You should now see the `Sprite Batch Rendering` controls under the `Render` tab of the `Outliner`:

![The tab](doc/tab.png)

![Blender addon GUI](doc/interface.png)

## Tips

* If you want lighting to stay constant, also parent the light to the root Empty object.

## License
GPLv2, see `COPYING` for details.


