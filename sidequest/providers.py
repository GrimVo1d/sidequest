"""Hook configuration shared by the CLI and the window."""

import os

from . import claude_settings, codex_settings, paths, selfcheck
from .db import Store

NAMES = ("claude", "codex")


def codex_path(claude_path: str) -> str:
    if paths.is_claude_settings(claude_path):
        return paths.CODEX_HOOKS
    return os.path.join(os.path.dirname(claude_path), "hooks.json")


class Provider:
    def __init__(self, name: str, path: str) -> None:
        if name not in NAMES:
            raise ValueError("Unknown provider")
        self.name = name
        self.path = path
        self.codex = name == "codex"
        self.settings = codex_settings if self.codex else claude_settings
        self.script = paths.CODEX_EMIT_SCRIPT if self.codex else paths.EMIT_SCRIPT
        self.hash_key = "codex_emit_hash" if self.codex else "emit_hash"
        self.real = paths.is_codex_hooks(path) if self.codex else paths.is_claude_settings(path)

    def install(
        self, settings: claude_settings.Settings
    ) -> tuple[claude_settings.Settings, list[claude_settings.Change]]:
        plan = codex_settings.plan_install if self.codex else claude_settings.plan_install
        return plan(settings, self.script)

    def connected(self) -> bool:
        try:
            settings, _ = claude_settings.read_settings(self.path)
            return bool(self.settings.find_entries(settings))
        except (claude_settings.SettingsError, OSError):
            return False

    def check(self, store: Store) -> selfcheck.Result:
        expected = store.get_meta(self.hash_key) if self.real else None
        check = selfcheck.check_codex_hooks if self.codex else selfcheck.check_hooks
        return check(self.path, self.script, expected)
