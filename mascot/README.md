# Mascot

Procedural Blender 4.x generator for the MaeFemi portrait. The output is a semi-realistic game-character head-and-shoulders render: a fair African woman with a light warm-brown complexion, balanced round jaw, soft cheek blush, bright blue eyes with radial-gradient irises and winged eyeliner, arched black brows, full berry lips, and full layered black hair sweeping from a side part. She wears small square silver CZ studs and a teal top with a thin gold collar against a slate-blue studio gradient.

Instead of sculpting a face from primitive spheres, the generator starts from a neutral CC0 human head cage and reshapes, shades and styles it entirely in script. The script remains a single pasteable file: the head cage is embedded compressed inside the bundle, so Blender needs no external asset library or downloads.

## Quick start

From the repository root:

```bash
# Build the paste-ready script
python3 mascot/build.py

# Run the checks
python3 mascot/build.py --check
blender -b --factory-startup --python mascot/checks/validate_scene.py
```

Then open `mascot/dist/build_mascot.py` in Blender 4.x, paste it into the Scripting tab, and press **Run Script**. Press **F12** to render the 1080 x 1080 portrait. The bundle only needs Blender's bundled Python with `bpy` and `mathutils`.

Requirements: Blender 4.x and Python 3.10+ for the bundler.

## What the script builds

- **Root:** `MaeFemi`, an empty at the world origin that parents the head, eyes, hair, camera and lights.
- **Head:** a 3,242-vertex quad cage with Subdivision Surface level 2 and a skin/makeup shader. Procedural shaping widens and mirrors the lower face for a round, even chin, refines the nose, and plumps the lips.
- **Makeup and skin shader:** Object-space analytic masks paint berry lips, brows, winged eyeliner, the teal top and its gold collar. A noise ramp varies a fair warm-brown skin tone, an elliptical cheek-blush mask adds warmth, subsurface scattering softens shadows, and a fine bump adds subtle skin texture.
- **Eyes:** `EyeWhite_L`, `EyeWhite_R`, `Iris_L`, `Iris_R`, `Glint_L` and `Glint_R`. Each iris is a curved cap sitting proud of the eyeball, shaded by a seven-stop radial ramp from dark pupil through blue to a navy limbal ring.
- **Earrings:** `Earring_L` and `Earring_R`, compact square-cut CZ studs with polished silver corner claws, matching the linked 6 mm reference.
- **Hair:** `Hair_Cap` is a close-fitting, subtly grained underlayer with a tucked hairline. Thirteen grouped meshes use 78 flow guides to form 78 broad locks and 702 finer strands, so overlapping hair mass carries the silhouette and the finer layer adds restrained texture. Extra side-fill locks cover the temple and side-cap gaps. Groups are `Hair_Crown`, `Hair_Bangs`, `Hair_Bangs_Sweep`, `Hair_Front_L`, `Hair_Front_R`, `Hair_Inner_L`, `Hair_Inner_R`, `Hair_Back_L`, `Hair_Back_R`, `Hair_Back_Center`, `Hair_Sidefill`, `Hair_Edges_L` and `Hair_Edges_R`.
- **Portrait studio:** `Mascot_Camera`, `Mascot_KeyLight`, `Mascot_FillLight`, `Mascot_RimLight` and the `Mascot_World` environment with a vertical slate gradient for camera rays.

The script replaces its own `Mascot` collection and `Mascot_`-prefixed data on each run. In an untouched factory scene it removes the stock cube, camera and point light first so the first run is clean.

## Character hierarchy

```text
MaeFemi
├── Head
├── EyeWhite_L, EyeWhite_R
├── Iris_L, Iris_R
├── Glint_L, Glint_R
├── Hair_Cap
├── Hair_Crown
├── Hair_Bangs
├── Hair_Bangs_Sweep
├── Hair_Front_L, Hair_Front_R
├── Hair_Inner_L, Hair_Inner_R
├── Hair_Back_L, Hair_Back_R
├── Hair_Back_Center
├── Hair_Sidefill
├── Hair_Edges_L, Hair_Edges_R
├── Earring_L, Earring_R
├── Mascot_Camera
└── Mascot_KeyLight, Mascot_FillLight, Mascot_RimLight
```

`Mascot_World` is the scene environment datablock, not a parented object.

## Base mesh source

The neutral head cage comes from **Human Base Meshes: Asset Bundle v1.4.1** by Blender Studio and community contributors, released under **CC0** (public domain): https://download.blender.org/demo/asset-bundles/human-base-meshes/

The `Head (Animation) - Realistic` cage was normalized into portrait coordinates (head centered on X, bust cut at z=0, uniform 2x scale) and embedded as zlib-compressed JSON in `shared/assets/head_mesh_data.py`. All proportions, shading, facial features, hair and styling on top are specific to MaeFemi.

## Project layout

```text
mascot/
├── build.py                 # bundles modules into dist/build_mascot.py
├── character/build.py       # top-level build_mascot() orchestration
├── head/
│   ├── base/                # embedded cage decode and facial shaping
│   ├── accessories/         # square CZ stud meshes and silver materials
│   ├── eyes/                # eyeballs, curved iris caps and glints
│   ├── hair/                # conforming underlayer cap, guide layout and fine strand builder
│   └── materials/           # skin/makeup nodes, black hair, iris and eye nodes
├── scene/                   # portrait camera, studio lights, gradient world
├── shared/
│   ├── assets/              # embedded CC0 head cage data
│   ├── color/               # sRGB to linear color helpers
│   ├── materials/           # shared Principled BSDF helpers
│   ├── naming/              # collection, datablock prefix and root name
│   └── palette/             # swatches and finish constants
├── checks/                  # headless Blender scene validation
└── dist/build_mascot.py     # generated single-file Blender script
```

`character/build.py` is the entry point. The bundler resolves its imports, orders modules dependencies-first, strips internal imports, hoists shared `bpy` and `mathutils` imports, rejects duplicate top-level names and appends the final `build_mascot()` call.

## Tuning guide

| Area | File |
| --- | --- |
| Lip mask footprint and vertex shaping amounts | `head/base/shaping.py` |
| Head cage decode, material slot and subdivision | `head/base/load.py` |
| Skin tones, cheek blush, makeup masks, top, collar, bump and subsurface | `head/materials/skin.py` |
| Hair strand sheen, matte underlayer finish and strand-grain bump | `head/materials/hair.py` |
| Iris gradient stops, sclera and glint finishes | `head/materials/eyes.py` |
| Eyeball, iris cap and glint geometry | `head/eyes/eyes.py` |
| Hair cap shape, hairline table and all 78 flow-guide paths | `head/hair/layout/paths.py` |
| Cap build and fine child-strand generation/grouping | `head/hair/shell/hair.py` |
| Square CZ stud dimensions, silver prongs and stone finish | `head/accessories/earrings.py` |
| Palette swatches | `shared/palette/swatches.py` |
| Material finish constants | `shared/palette/finish.py` |
| Camera angles, framing, exposure and resolution | `scene/camera/portrait.py` |
| Light positions, energies, sizes and colors | `scene/lighting/lights.py` |
| Backdrop gradient and ambient fill | `scene/lighting/world.py` |

After any edit, run `python3 mascot/build.py` and re-run the checks.

## Camera and lighting

- **Camera:** orthographic, 10 degrees to the viewer's left, 3 degrees above, 0.90 orthographic scale, 1080 x 1080 output.
- **Color:** AgX view transform with medium-high contrast and neutral exposure.
- **Lights:** three soft disk area lights: a warm 120 W key from upper front-left, a cool 55 W fill from lower right and a 130 W rear rim to separate black hair from the background. All cast shadows.
- **World:** ambient lighting uses a dim slate fill; camera rays see a separate vertical gradient from `#5F7089` at the bottom to `#B7C4D6` at the top.

## Validation

- `python3 mascot/build.py --check` verifies that `dist/build_mascot.py` matches a fresh bundle.
- `blender -b --factory-startup --python mascot/checks/validate_scene.py` runs the bundle twice in a clean scene and checks hierarchy, embedded head cage and modifiers, eye layers, earrings, hair families and bounds, material graphs, studio camera/lights/world, parenting and rerun hygiene.

This pass covers the head-and-shoulders portrait. Facial rigging, shape keys and the full body/outfit are the next stage once the portrait design is locked.
