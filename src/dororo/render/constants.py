"""Rendering and animation tuning values."""


class DisplayConstants:
    """Frame-timing and rendering surface tuning."""

    DEFAULT_FPS = 60
    MIN_FPS = 30
    MAX_FPS = 200
    VSYNC_FRAME_INTERVAL_MS = 16
    MILLISECONDS_PER_SECOND = 1000
    WHEEL_DEGREES_PER_STEP = 120.0
    ALPHA_BUFFER_SIZE = 8


class AnimationConstants:
    """Semantic animation mappings and behavior thresholds."""

    ANIMATION_MANIFEST_NAME = "manifest.doroanimpack.json"
    EXPRESSION_LAYER_ID = "expression"
    MOVEMENT_MOUTH_LAYER_ID = "movement_mouth"
    MOVEMENT_EYES_LAYER_ID = "movement_eyes"
    MOUTH_OPEN_SPEED_THRESHOLD = 1.25
    FAST_MOVEMENT_EFFECTS = ("mouth", "stars", "both")
    EXPRESSION_STATES = {
        "idle": "idle",
        "dock_doubt": "doubt",
        "dock_angry": "sullen",
        "resting": "silence",
        "petting_face": "smile_eye_closed",
        "petting_leg": "sullen",
    }
    EYE_BLINK_INTERVAL_SECONDS = 3.0
    EYE_BLINK_NOISE_SECONDS = 1.0
    EXPRESSION_IDS = {
        "idle": "Idle",
        "dock_doubt": "Doubt",
        "dock_angry": "Sullen",
        "resting": "Speechless",
        "petting_face": "SmileEyeClosed",
        "petting_leg": "Sullen",
    }
    DOCK_EXPRESSION_RESET_SECONDS = 30.0
    DOCK_DOUBT_ENTRY_COUNT = 3
    DOCK_ANGRY_ENTRY_COUNT = 6
