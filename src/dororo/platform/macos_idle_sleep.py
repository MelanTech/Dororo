"""Own a macOS power assertion that prevents idle system sleep."""

from __future__ import annotations

import ctypes

_ASSERTION_LEVEL_ON = 255  # kIOPMAssertionLevelOn
_UTF8 = 0x08000100  # kCFStringEncodingUTF8


class IdleSleepAssertion:
    def __init__(self) -> None:
        self._assertion_id: int | None = None
        self._release = None

    @property
    def active(self) -> bool:
        return self._assertion_id is not None

    def acquire(self) -> None:
        if self.active:
            return

        iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        core_foundation = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        create_string = core_foundation.CFStringCreateWithCString
        create_string.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32)
        create_string.restype = ctypes.c_void_p
        release_string = core_foundation.CFRelease
        release_string.argtypes = (ctypes.c_void_p,)
        release_string.restype = None

        create = iokit.IOPMAssertionCreateWithName
        create.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        )
        create.restype = ctypes.c_int32
        release = iokit.IOPMAssertionRelease
        release.argtypes = (ctypes.c_uint32,)
        release.restype = ctypes.c_int32

        assertion_type = create_string(None, b"PreventUserIdleSystemSleep", _UTF8)
        name = create_string(None, b"Dororo Dynamic Island Keep Awake", _UTF8)
        assertion_id = ctypes.c_uint32()
        try:
            if assertion_type is None or name is None:
                raise OSError("Could not allocate the idle sleep assertion strings")
            result = create(assertion_type, _ASSERTION_LEVEL_ON, name, ctypes.byref(assertion_id))
        finally:
            if assertion_type is not None:
                release_string(assertion_type)
            if name is not None:
                release_string(name)
        if result != 0:
            raise OSError(f"IOPMAssertionCreateWithName failed: {result:#010x}")
        self._release = release
        self._assertion_id = assertion_id.value

    def release(self) -> None:
        if self._assertion_id is None:
            return
        result = self._release(self._assertion_id)
        if result != 0:
            raise OSError(f"IOPMAssertionRelease failed: {result:#010x}")
        self._assertion_id = None
        self._release = None
