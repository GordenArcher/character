# Mascot

Procedural Blender 4.x generator for the PetRoot mascot. The character is built from scratch by Python, with no external models, textures or hand-made `.blend` files required.

The output is a friendly white character with a large rounded head, side ears, glossy orange-red eyes, a charcoal smile, a curved antenna with a white ball, a small rounded body, mitten hands and stubby feet. A three-quarter orthographic camera, soft studio lights, a pale backdrop and a soft oval shadow produce a 1080 x 1080 icon on render.

## Quick start

From the repository root:

```bash
# Build the paste-ready script
python3 mascot/build.py

# Run the checks
python3 mascot/build.py --check
python3 mascot/checks/validate_layout.py
blender -b --factory-startup --python mascot/checks/validate_scene.py
```

Then open `mascot/dist/build_mascot.py` in Blender 4.x, paste it into the Scripting tab, and press **Run Script**. Press **F12** to render the icon. The generated script is self-contained: it only needs Blender's bundled Python and its standard `bpy` and `mathutils` modules.

Requirements: Blender 4.x for running the bundle and headless validation, and Python 3.10+ for the bundler.

## What the script builds

- **Character bodies:** `Body`, `Arm_L`, `Arm_R`, `Hand_L`, `Hand_R`, `Leg_L` and `Leg_R`, all sharing a warm satin white material.
- **Head:** `Head`, `Ear_L`, `Ear_R`, `Antenna` and `Antenna_Ball`. These objects follow `Head` when it moves or tilts.
- **Face:** a single `Face` mesh on the front of the head containing the glossy orange eye domes and the curved charcoal mouth strip.
- **Shape keys:** `Basis`, `Blink`, `MouthOpen`, `Smile` and `Squint`. Blink and Squint squash the eyes vertically, MouthOpen pulls the lower lip down, and Smile lifts the corners.
- **Stage:** `Mascot_Camera`, `Mascot_KeyLight`, `Mascot_FillLight`, `Mascot_RimLight`, `Mascot_Shadow` and the `Mascot_World` environment.
- **Root:** `PetRoot`, an empty at the world origin. Feet rest on `z = 0`, and the whole icon rig is parented under it.

The script replaces its own `Mascot` collection and `Mascot_`-prefixed data on each run. In an untouched factory scene it also removes the stock cube, camera and point light before building, so the first run is clean without manual setup.

## Character hierarchy

```text
PetRoot
├── Body
├── Arm_L, Arm_R, Hand_L, Hand_R
├── Leg_L, Leg_R
├── Head
│   ├── Face
│   ├── Ear_L, Ear_R
│   ├── Antenna
│   └── Antenna_Ball
├── Mascot_Shadow
├── Mascot_Camera
└── Mascot_KeyLight, Mascot_FillLight, Mascot_RimLight
```

`Mascot_World` is the scene environment datablock, not a parented object.

## Project layout

```text
mascot/
├── build.py                 # bundles modules into dist/build_mascot.py
├── character/build.py       # top-level build_mascot() orchestration
├── body/                    # torso, arms, hands, legs and body dimensions
├── head/                    # head, ears, antenna, face mesh and shape keys
├── scene/                   # camera, lights, world, shadow, cleanup, PetRoot
├── shared/                  # geometry, materials, palette, color and naming
├── checks/                  # layout and headless Blender validation
└── dist/build_mascot.py     # generated single-file Blender script
```

`character/build.py` is the entry point used by the bundler. The bundler walks its imports, orders modules dependencies-first, strips internal import lines, hoists shared `bpy` and `mathutils` imports, checks for duplicate top-level names, and appends the final `build_mascot()` call. `dist/build_mascot.py` is generated output; source edits belong in the modules above it.

## Tuning guide

| Area | File |
| --- | --- |
| Torso, arm, hand and leg dimensions | `body/layout/proportions.py` |
| Head center, radii and mesh resolution | `head/layout/proportions.py` |
| Ear placement and size | `head/shell/ears.py` |
| Antenna path, thickness and ball size | `head/shell/antenna.py` |
| Eye and mouth placement on the head | `head/face/layout/dimensions.py` |
| Expression strength (`Blink`, `Squint`, etc.) | `head/face/layout/key_amounts.py` |
| White, eye and ink colors | `shared/palette/swatches.py` |
| Material roughness, specular and coat values | `shared/palette/finish.py` |
| Camera angle, framing, exposure and resolution | `scene/camera/portrait.py` |
| Light positions, sizes, colors and energy | `scene/lighting/lights.py` |
| Background and ambient colors | `scene/lighting/world.py` |
| Shadow oval size, softness and opacity | `scene/stage/shadow.py` |

After any module edit, run `python3 mascot/build.py` and re-run the checks.

## Camera and lighting

- **Camera:** orthographic, 14 degrees to the viewer's left, 8 degrees above the subject, 3.0 orthographic scale, 1080 x 1080 output.
- **Color:** AgX view transform with medium-high contrast and a small positive exposure lift.
- **Lights:** three soft disk area lights: a warm key from upper front-left, a cool fill from the right and a rear rim. All cast shadows.
- **Shadow:** a flat ellipse under the feet with a radial transparent shader. It blends a soft grey oval over the pale background without needing a lit floor plane.
- **World:** ambient fill is dimmer and cooler than the near-white backdrop seen by camera rays.

## Validation

- `python3 mascot/build.py --check` verifies that `dist/build_mascot.py` matches a fresh bundle.
- `python3 mascot/checks/validate_layout.py` checks the repository folder layout.
- `blender -b --factory-startup --python mascot/checks/validate_scene.py` runs the bundle twice in a clean scene and checks hierarchy, materials, face keys, stage setup, parenting, rerun hygiene and overall bounds.
