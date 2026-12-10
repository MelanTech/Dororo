"""Runtime language selection and translation lookup."""

from __future__ import annotations

from dororo.i18n.catalogs.en_US import TRANSLATIONS as EN_US
from dororo.i18n.catalogs.zh_CN import TRANSLATIONS as ZH_CN

DEFAULT_LANGUAGE = "zh_CN"
SUPPORTED_LANGUAGES = frozenset({"zh_CN", "en_US"})
_CATALOGS = {"zh_CN": ZH_CN, "en_US": EN_US}
_language = DEFAULT_LANGUAGE


def set_language(language: str) -> None:
    """Select the active language for subsequent translation lookups."""
    global _language
    _language = language if language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def current_language() -> str:
    """Return the active UI language."""
    return _language


def t(key: str) -> str:
    """Translate a stable UI key, falling back to Simplified Chinese and then the key."""
    return _CATALOGS[_language].get(key, ZH_CN.get(key, key))
