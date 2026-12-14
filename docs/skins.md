# Local skins

Place each Cubism 3 model and its referenced files under `resources/models/`. Open Settings → Skins to rescan. Select a row to browse, then choose Apply skin to switch. A `preview.png` (including a rendered default pose) or `icon.png` beside the model supplies the static preview. Models without either image get a placeholder.

Dororo records the path relative to the model directory. If the selected model is missing or fails to load at launch, Dororo tries its default model.

The model uses its own Cubism physics, expressions, and declared motion groups. Standalone animation packs under `resources/animations/` match the model filename stem. Pack tracks must target parameters, groups, and parts available in that model. Features such as custom movement, feeding, and petting may be limited on other rigs. Exporter metadata such as `.vtube.json` and unreferenced motion files are outside Dororo's playback configuration.

Keep model assets local unless you have permission to redistribute them.
