extends SceneTree

# Run from the source Godot project:
# godot --headless --path /path/to/project \
#   --script /path/to/export_animations.gd -- \
#   --input res://anim --output /absolute/path/godot-animations.json


func _initialize() -> void:
    call_deferred("_run")


func _run() -> void:
    var options := _parse_options(OS.get_cmdline_user_args())
    if not options.has("input") or not options.has("output"):
        push_error("Required arguments: --input <res://directory> --output <file>")
        quit(2)
        return

    var source_files: Array[String] = []
    _collect_resources(options["input"], source_files)
    var animations: Array[Dictionary] = []
    var failures: Array[Dictionary] = []
    for source_path in source_files:
        var resource := ResourceLoader.load(source_path)
        if resource is Animation:
            animations.append(_export_animation(source_path, resource))
        elif resource == null:
            failures.append({"source": source_path, "reason": "load_failed"})

    var document := {
        "format": "dororo.godot-animation-export",
        "version": "1.0",
        "animations": animations,
        "failures": failures,
    }
    var output_path: String = options["output"]
    var output := FileAccess.open(output_path, FileAccess.WRITE)
    if output == null:
        push_error("Could not open output file: %s" % output_path)
        quit(3)
        return
    output.store_string(JSON.stringify(document, "  "))
    output.store_string("\n")
    print("Exported %d animations to %s" % [animations.size(), output_path])
    quit(0)


func _parse_options(arguments: PackedStringArray) -> Dictionary:
    var result := {}
    var index := 0
    while index < arguments.size():
        var argument := arguments[index]
        if argument.begins_with("--") and index + 1 < arguments.size():
            result[argument.trim_prefix("--")] = arguments[index + 1]
            index += 2
        else:
            index += 1
    return result


func _collect_resources(directory_path: String, output: Array[String]) -> void:
    var directory := DirAccess.open(directory_path)
    if directory == null:
        push_error("Could not open animation directory: %s" % directory_path)
        return
    directory.list_dir_begin()
    while true:
        var entry := directory.get_next()
        if entry.is_empty():
            break
        if entry.begins_with("."):
            continue
        var child_path := directory_path.path_join(entry)
        if directory.current_is_dir():
            _collect_resources(child_path, output)
        elif entry.ends_with(".res") or entry.ends_with(".tres"):
            output.append(child_path)
    directory.list_dir_end()


func _export_animation(source_path: String, animation: Animation) -> Dictionary:
    var tracks: Array[Dictionary] = []
    for track_index in animation.get_track_count():
        var track_type := animation.track_get_type(track_index)
        var keys: Array[Dictionary] = []
        for key_index in animation.track_get_key_count(track_index):
            var key := {
                "time": animation.track_get_key_time(track_index, key_index),
                "transition": animation.track_get_key_transition(track_index, key_index),
            }
            if track_type == Animation.TYPE_BEZIER:
                key["value"] = animation.bezier_track_get_key_value(track_index, key_index)
                key["in_handle"] = _json_value(
                    animation.bezier_track_get_key_in_handle(track_index, key_index)
                )
                key["out_handle"] = _json_value(
                    animation.bezier_track_get_key_out_handle(track_index, key_index)
                )
            else:
                key["value"] = _json_value(
                    animation.track_get_key_value(track_index, key_index)
                )
            keys.append(key)
        tracks.append(
            {
                "type": track_type,
                "path": str(animation.track_get_path(track_index)),
                "interpolation": animation.track_get_interpolation_type(track_index),
                "enabled": animation.track_is_enabled(track_index),
                "keys": keys,
            }
        )

    return {
        "source": source_path,
        "name": animation.resource_name,
        "duration": animation.length,
        "loop_mode": animation.loop_mode,
        "tracks": tracks,
    }


func _json_value(value: Variant) -> Variant:
    match typeof(value):
        TYPE_NIL, TYPE_BOOL, TYPE_INT, TYPE_FLOAT, TYPE_STRING:
            return value
        TYPE_VECTOR2:
            return [value.x, value.y]
        TYPE_VECTOR3:
            return [value.x, value.y, value.z]
        TYPE_COLOR:
            return [value.r, value.g, value.b, value.a]
        _:
            return {"unsupported_variant": type_string(typeof(value)), "text": str(value)}
