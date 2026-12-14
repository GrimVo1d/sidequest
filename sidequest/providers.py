"""Hook configuration shared by the CLI and the window."""

import os

from . import claude_settings, codex_settings, paths, selfcheck
from .db import Store
from .i18n import t

NAMES = ("claude", "codex")


def codex_path(claude_path: str) -> str:
    if os.path.abspath(claude_path) == os.path.abspath(paths.CLAUDE_SETTINGS):
        return paths.CODEX_HOOKS
    return os.path.join(os.path.dirname(claude_path), "hooks.json")


def _validate_copy(path: str) -> None:
    if paths.is_codex_hooks(path) or paths.is_claude_settings(path):
        raise claude_settings.SettingsError(
            t(
                "Копия настроек указывает на рабочий файл агента.",
                "The settings copy points to a live agent configuration.",
            )
        )


def validate_pair(claude: str, codex: str) -> None:
    """A settings copy can never authorize an inferred write to live hooks."""
    if os.path.realpath(claude) == os.path.realpath(codex):
        raise claude_settings.SettingsError(t("Нужны разные файлы", "Use separate settings files"))
    if os.path.abspath(claude) != os.path.abspath(paths.CLAUDE_SETTINGS):
        _validate_copy(claude)
        _validate_copy(codex)


class Provider:
    def __init__(self, name: str, path: str) -> None:
        if name not in NAMES:
            raise ValueError("Unknown provider")
        self.name = name
        self.path = path
        self.codex = name == "codex"
        self.uninstall = (
            codex_settings.plan_uninstall if self.codex else claude_settings.plan_uninstall
        )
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
            if self.codex:
                return bool(codex_settings.find_entries(settings))
            return bool(claude_settings.find_entries(settings))
        except (claude_settings.SettingsError, OSError):
            return False

    def check(self, store: Store) -> selfcheck.Result:
        expected = store.get_meta(self.hash_key) if self.real else None
        check = selfcheck.check_codex_hooks if self.codex else selfcheck.check_hooks
        return check(self.path, self.script, expected)


def targets(selection: str, settings: str | None) -> list[Provider]:
    """Resolve all destinations before writing either configuration file."""
    if selection in NAMES:
        default = paths.CODEX_HOOKS if selection == "codex" else paths.CLAUDE_SETTINGS
        if settings and os.path.abspath(settings) != os.path.abspath(default):
            _validate_copy(settings)
        return [Provider(selection, settings or default)]
    if selection != "both":
        raise ValueError("Unknown provider")
    claude = settings or paths.CLAUDE_SETTINGS
    codex = codex_path(claude)
    validate_pair(claude, codex)
    return [Provider("claude", claude), Provider("codex", codex)]
