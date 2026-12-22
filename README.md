# MaeFemi

MaeFemi is a desktop companion that talks back, lip-syncs every word, and learns to speak in a voice you choose. This repo contains the visual character generator, the desktop client plan, the speech and talking pipeline, shared contracts, assets and documentation.

## Repository map

```text
.
├── README.md
├── .gitignore
├── LICENCE                  # MIT license
├── mascot/                  # Blender generator: source, bundler, checks, dist
│   ├── README.md
│   ├── build.py             # bundles modules into one pasteable Blender script
│   ├── character/, head/, scene/, shared/
│   ├── checks/              # headless Blender scene validation
│   └── dist/build_mascot.py # generated paste-ready script
├── desktop/
│   ├── README.md            # desktop client overview
│   ├── app/                 # macOS Wails shell with embedded frontend
│   └── bridge/              # Go client for the local ML inference service
├── ml/
│   └── README.md            # speech and talking pipeline overview
├── shared/
│   ├── README.md
│   └── contracts/           # versioned desktop <-> ML payloads
├── assets/
│   ├── README.md
│   ├── runtime/             # desktop-ready exports
│   ├── reference/           # art direction references
│   └── audio/               # audio fixtures
└── docs/
    ├── README.md
    ├── architecture/
    ├── decisions/
    └── product/
```

## Mascot generator

The Blender 4.x generator lives under `mascot/`. It builds a semi-realistic game-character portrait of MaeFemi: a fair chocolate-skinned woman with warm cheek blush, bright blue eyes, full berry lips, winged eyeliner, gold hoop earrings and long layered black hair, framed in a teal top with a gold collar against a slate studio gradient.

The head-and-shoulders portrait uses a CC0 neutral base head cage from Blender Studio's Human Base Meshes bundle, embedded compressed in the generator and reshaped, shaded and styled entirely by script. No external asset files are needed to paste and run the bundle.

```bash
python3 mascot/build.py
python3 mascot/build.py --check
blender -b --factory-startup --python mascot/checks/validate_scene.py
```

Open `mascot/dist/build_mascot.py` in Blender 4.x, paste it into the Scripting tab, and run it. Press F12 to render the 1080 x 1080 portrait.

Source changes go under `mascot/`; regenerate the bundle with `python3 mascot/build.py`.

## License

MaeFemi is released under the [MIT License](LICENCE).
