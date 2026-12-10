"""Role-library persistence and mutation operations."""

from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from dororo.settings.schema import Role, utc_now_iso
from dororo.settings.store import SettingsStore


class RoleLibrary:
    """Manage saved roles independently from Qt signals and widgets."""

    def __init__(self, store: SettingsStore) -> None:
        self._store = store

    def for_ui(self) -> list[dict[str, str | bool]]:
        return [
            {
                "id": role.id,
                "name": role.name,
                "summary": role.summary,
                "prompt": role.system_prompt,
                "builtin": False,
            }
            for role in self._store.roles
        ]

    def find(self, role_id: str | None) -> Role | None:
        return next((role for role in self._store.roles if role.id == role_id), None)

    def create(self) -> Role:
        role = Role.create(str(uuid4()))
        self._store.roles.append(role)
        self._store.save_roles()
        return role

    def duplicate(self, role_id: str) -> Role | None:
        role = self.find(role_id)
        if role is None:
            return None
        now = utc_now_iso()
        duplicate = replace(
            role,
            id=str(uuid4()),
            name=f"{role.name} 副本",
            created_at=now,
            updated_at=now,
            revision=1,
        )
        self._store.roles.append(duplicate)
        self._store.save_roles()
        return duplicate

    def update(
        self,
        role_id: str,
        *,
        name: str | None = None,
        summary: str | None = None,
        system_prompt: str | None = None,
    ) -> bool:
        role = self.find(role_id)
        if role is None:
            return False
        changed = False
        for attribute, value in (
            ("name", name),
            ("summary", summary),
            ("system_prompt", system_prompt),
        ):
            if value is not None and getattr(role, attribute) != value:
                setattr(role, attribute, value)
                changed = True
        if not changed:
            return False
        role.updated_at = utc_now_iso()
        role.revision += 1
        self._store.save_roles()
        return True

    def delete(self, role_id: str) -> bool:
        role = self.find(role_id)
        if role is None:
            return False
        self._store.roles.remove(role)
        self._store.save_roles()
        return True
