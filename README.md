# PetRoot

PetRoot is a desktop mascot that lives on your screen, talks with you, and can learn to speak in a chosen voice. This repo contains the visual mascot generator, the desktop client plan, the speech and talking pipeline, shared contracts, assets and documentation.

## Repository map

```text
.
├── README.md
├── .gitignore
├── LICENCE                  # MIT license
├── mascot/                  # Blender generator: source, bundler, checks, dist
│   ├── README.md
│   ├── build.py             # bundles modules into one pasteable Blender script
│   ├── body/, head/, scene/, shared/, character/
│   ├── checks/              # layout and headless Blender validation
│   └── dist/build_mascot.py # generated paste-ready script
├── desktop/
│   └── README.md            # desktop client overview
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

The Blender 4.x generator lives under `mascot/`. Source modules are grouped by capability, and `mascot/dist/build_mascot.py` is bundled from them.

```bash
python3 mascot/build.py
python3 mascot/build.py --check
python3 mascot/checks/validate_layout.py
blender -b --factory-startup --python mascot/checks/validate_scene.py
```

Open `mascot/dist/build_mascot.py` in Blender 4.x, paste it into the Scripting tab, and run it. The script builds the mascot, camera, lights, shadow and backdrop; F12 renders the 1080 x 1080 icon.

Source changes go under `mascot/`; regenerate the bundle with `python3 mascot/build.py`.

## License

PetRoot is released under the [MIT License](LICENCE).
