# Dororo Animation Format

Dororo converts every playable animation into `*.doroanim.json`. Cubism
`motion3`/`exp3` files and Godot resources are import sources only; application
code does not parse them during playback.

## Resource Layout

```text
resources/
├── models/
│   └── Doro/
└── animations/
    └── Doro/
        ├── manifest.doroanimpack.json
        ├── clips/
        │   ├── expression/
        │   ├── motion/
        │   └── control/
        │       └── head/
        └── graphs/
            └── main.dorograph.json
```

The manifest maps stable clip IDs to relative files. Graphs reference IDs rather
than paths, so files may be reorganized without changing behavior code.
Each animation package is stored separately under `resources/animations/<model-name>`.
The directory name matches the model's `*.model3.json` base name.
Clips are grouped by runtime purpose, never by their source format. Import
provenance remains available through each clip's `metadata.source`.

## Clip Format

The current schema is
[`doroanim-v1.schema.json`](../src/dororo/animation/schemas/doroanim-v1.schema.json).
A clip contains scalar tracks, discrete events, playback behavior, fades, and
source metadata.

Supported targets:

- `parameter`
- `parameter_group`
- `part_opacity`
- `model_transform`

Supported interpolation:

- `linear`
- `hold`
- `jump`
- `cubic_bezier`

Supported blending:

- `override`
- `add`
- `multiply`

Tracks are applied in either `pre_physics` or `post_physics`. Pre-physics values
feed Cubism Physics and Pose. Post-physics values intentionally replace their
outputs. Physics output parameters with `Phy` or `Physics` prefixes are rejected.

Playback mode is one of `once`, `loop`, or `ping_pong`. A zero-duration expression
uses `once` together with `hold_end`.

## Graph Format

Graphs contain orchestration rather than keyframes. Version 1 supports:

- `state_machine`
- always-active `clip` layers
- `one_shot` layers
- `blend_space_2d`
- per-state speed, equivalent to Godot `TimeScale`
- layer priority, weight, blending, and transition duration

The runtime reduces all active layers into one value per target before touching
the Live2D model. This prevents additive values from accumulating across frames.
Regular `-1/0/1` directional blend spaces use bilinear interpolation with an
implicit neutral center. Arbitrary point clouds fall back to inverse-distance
weighting.

## Conversion

Convert the model's Cubism resources:

```bash
python scripts/convert_animations.py resources/models/Doro/Doro.model3.json
```

Export binary Godot resources from the old project:

```bash
"/Applications/Godot Mono 4.6.app/Contents/MacOS/Godot" \
  --headless \
  --path ../Dororo \
  --script ./scripts/godot/export_animations.gd \
  -- \
  --input res://anim \
  --output /tmp/dororo-godot-animations.json
```

Then combine both sources into one animation pack:

```bash
python scripts/convert_animations.py \
  resources/models/Doro/Doro.model3.json \
  --godot-export /tmp/dororo-godot-animations.json
```

The checked-in Doro pack was generated with this process. Its graph preserves the
old locomotion transition, dynamic component, weighted head blend space,
expression transition, eye-blink one-shot, and run speed multiplier.

## Compatibility

Loaders reject unknown major versions. Minor additions may add optional fields,
but cannot change existing field meaning. Conversion errors are fatal when a
track cannot be represented without silently losing data.
