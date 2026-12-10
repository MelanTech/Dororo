# Dororo Architecture

## Overview

Dororo is a modular Python desktop application. PySide6 owns the process and UI,
`live2d-py` renders the model, and platform adapters provide native window behavior.
The project deliberately remains a single process: module boundaries are used to
control coupling without adding IPC or a general-purpose dependency injection system.

## Dependency Direction

```text
UI -> controllers / runtimes -> domain services -> persistence / platform adapters
```

The reverse direction is represented by Qt signals. UI modules must not access
keyring, JSON files, provider SDKs, Cocoa, or Win32 directly.

## Packages

### `app.py`

The composition root. It creates `QApplication`, initializes Live2D, constructs the
settings controller and main window, and disposes the renderer at shutdown.

### `ui`

Contains widgets and UI-specific orchestration:

- `main_window.py`: pet window lifecycle, geometry, and top-level signal wiring.
- `toolbar.py`: compact pet toolbar and quick-chat input.
- `tray.py`: system tray actions and translated labels.
- `auxiliary_windows.py`: chat bubble and settings-window lifecycle.
- `settings/`: settings shell, feature page mixins, and reusable widgets.

UI components emit intent and render state. Provider calls and persistence belong
outside this package.

### `settings`

- `schema.py`: serialized dataclasses and validation.
- `store.py`: atomic JSON persistence and recovery.
- `secrets.py`: keyring access.
- `roles.py`: role-library CRUD.
- `chat_profiles.py`: chat-profile CRUD, validation, and secret handling.
- `controller.py`: compatibility facade and Qt signal boundary used by the UI.

API keys are never written to JSON. The active selections and profile metadata are
stored in JSON under the platform application-data directory.

### `chat`

- `client.py`: provider protocol adapters.
- `runtime.py`: conversation lifecycle and worker coordination.
- `context.py`: bounded message context.
- `connection_test.py`: asynchronous settings-page connection test.
- `models.py`: provider-neutral request and message types.

Provider-specific payload construction stays inside `client.py`.

### `animation`, `runtime`, `behavior`, and `render`

`PetRuntime` composes deterministic behaviors. Behavior modules own drag, scale,
mouse-follow, autonomous activity, screen docking, and external-window attachment.
Render modules own Live2D model access, alpha sampling, and animation state.

Behavior code may request semantic render operations, but UI code must not write
Live2D parameters directly.

`behavior/activity` implements low-interruption autonomous behavior:

- `controller.py`: activity state machine and cursor-aware target selection.
- `scheduler.py`: weighted shuffle-bag selection and per-activity cooldowns.
- `steering.py`: frame-rate-independent velocity, acceleration, and arrival.
- `types.py`: activity states and calm/lively/playful profiles.

User drag and docking suspend autonomous movement. `PetRuntime` arbitrates activity
output before applying locomotion speed, expression hints, and model orientation.

The `animation` package owns the versioned `doroanim` resource model, validation,
offline Cubism/Godot conversion, curve sampling, graph playback, and layer mixing.
`render.animation_controller` is the compatibility facade used by behaviors.
Custom tracks are mixed before model access: pre-physics values are written before
Cubism updates Physics/Pose, and post-physics values are applied afterward. See
[`animation-format.md`](animation-format.md) for the resource contract.

### `platform`

Native details remain behind platform modules. `WindowPlatform` is the UI-facing
facade for input transparency, always-on-top state, Spaces, off-screen movement,
external-window queries, and native attachment.

Platform failures return a safe fallback result rather than terminating the app.

### `i18n` and `resources`

Translation catalogs live in `i18n/catalogs`. The stable public API remains:

```python
from dororo.i18n import current_language, set_language, t
```

Application icons are package resources under `dororo/resources`. Code resolves
them with `importlib.resources`, so source runs and installed wheels use the same
lookup mechanism. Live2D models remain user-supplied external resources.

## Constants

Constants are grouped by ownership:

- `core.constants`: application-wide window constraints.
- `behavior.constants`: input, movement, and docking values.
- `chat.constants`: provider and profile limits.
- `render.constants`: rendering and animation values.
- `ui.constants`: widget dimensions and timing.

`core.constants` temporarily re-exports the old names for compatibility. New code
must import from the owning package.

## State Ownership

- `SettingsStore` owns persisted documents.
- `SettingsController` owns mutation signals and compatibility methods.
- `RoleLibrary` and `ChatProfileLibrary` own collection rules.
- `PetRuntime` owns live pet behavior state.
- `ChatRuntime` owns the current conversation request and context.
- Widgets own only transient presentation state such as selection and hover.

## Testing

Pure behavior, settings, and provider conversion logic is tested without creating
full windows. UI smoke checks may use Qt's offscreen platform for isolated widgets,
but the full Fluent settings window is validated interactively because the headless
platform can crash in third-party style code.

Required local checks:

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
ruff check src tests
```

## Extension Rules

1. Add behavior to its owning feature package before adding a global service.
2. Prefer explicit constructor dependencies and Qt signals over service locators.
3. Do not add a generic event bus until multiple independent producers and consumers
   require it.
4. Keep compatibility facades only while callers are being migrated.
5. Split a module when it owns multiple state machines or unrelated persistence
   boundaries, not solely because of line count.
