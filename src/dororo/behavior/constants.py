"""Input, movement, and docking behavior tuning values."""


class InputConstants:
    """Pointer and rendered-alpha interaction tuning."""

    ALPHA_OPACITY_THRESHOLD = 16
    ALPHA_SAMPLE_FRAME_INTERVAL = 6
    MOUSE_FOLLOW_SMOOTH_FACTOR = 0.1


class RandomWanderConstants:
    """Idle random-movement timing and speed."""

    INTERVAL_SECONDS = 10.0
    SPEED_PIXELS_PER_SECOND = 250.0
    MIN_DURATION_SECONDS = 0.16


class DockConstants:
    """Screen-edge dock geometry and model presentation tuning."""

    EDGE_THRESHOLD_RATIO = 0.3
    DEFAULT_ANCHOR_RATIO = 0.5
    MODEL_BASE_VERTICAL_OFFSET = 0.14
    PRESENTATION_SMOOTH_FACTOR = 0.4
    BODY_PART_ID = "Body_group"

    ROTATION_DEGREES = {
        "left": -85.0,
        "right": 95.0,
        "top": -175.0,
        "bottom": 5.0,
        "none": 0.0,
    }
    HIDDEN_OFFSETS = {
        "left": 1.2,
        "right": 1.2,
        "top": 1.2,
        "bottom": 1.5,
    }
    POP_RATIOS = {
        "left": 0.66,
        "right": 0.66,
        "top": 0.55,
        "bottom": 0.6,
    }


class WindowAttachmentConstants:
    """External application window attachment and follow tuning."""

    ENTER_RATIO = 0.5
    OCCLUSION_QUERY_INTERVAL_SECONDS = 0.15
    HIDE_CONFIRMATION_POLLS = 2
    DRAG_LATCH_FRAMES = 2
    DRAG_LATCH_OUTER_RATIO = 0.08
    UNSNAP_COOLDOWN_SECONDS = 0.1
    MINIMUM_TARGET_SIZE = 80
    VISIBLE_ALPHA_THRESHOLD = 0.01
    FULLSCREEN_TOLERANCE = 3
