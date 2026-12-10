"""Small keyring wrapper for user secrets."""

from __future__ import annotations


class SecretStore:
    """Store API keys in the platform credential store when keyring is available."""

    _SERVICE_NAME = "dororo"

    def __init__(self) -> None:
        try:
            import keyring
        except Exception:
            keyring = None
        self._keyring = keyring

    @property
    def available(self) -> bool:
        """Whether a system keyring backend is available in this environment."""
        return self._keyring is not None

    def get_secret(self, key: str) -> str:
        """Return a stored secret or an empty string."""
        if self._keyring is None:
            return ""
        try:
            return self._keyring.get_password(self._SERVICE_NAME, key) or ""
        except Exception:
            return ""

    def set_secret(self, key: str, value: str) -> None:
        """Persist or delete a secret value."""
        if self._keyring is None:
            return
        try:
            if value:
                self._keyring.set_password(self._SERVICE_NAME, key, value)
            else:
                self.delete_secret(key)
        except Exception:
            return

    def delete_secret(self, key: str) -> None:
        """Delete one secret from the platform credential store."""
        if self._keyring is None:
            return
        try:
            self._keyring.delete_password(self._SERVICE_NAME, key)
        except Exception:
            return
