"""Plan Sidequest-only changes to Codex command hooks. File I/O is shared with Claude."""

import copy
import os
import shlex

from .claude_settings import Change, Settings, SettingsError
from .i18n import t

HOOK_EVENTS = (
    "SessionStart",
    "SessionEnd",
    "UserPromptSubmit",
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "PreModelRequest",
    "PostModelRequest",
    "Stop",
    "Interrupt",
    "SubagentStart",
    "SubagentStop",
    "PreCompact",
    "PostCompact",
)


def trust_hint() -> str:
    return t(
        "Разрешите хуки Sidequest в Codex: /hooks в CLI или Settings → Hooks в приложении.",
        "Trust Sidequest hooks in Codex: /hooks in the CLI or Settings → Hooks in the app.",
    )


def _path(handler: object) -> str | None:
    if not isinstance(handler, dict) or handler.get("type") != "command":
        return None
    command = handler.get("command")
    if not isinstance(command, str):
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if len(words) != 1 or not os.path.isabs(words[0]) or command != shlex.quote(words[0]):
        return None
    return words[0] if words[0].endswith("/sidequest-codex-emit.sh") else None


def find_entries(settings: Settings) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    hooks = settings.get("hooks")
    if isinstance(hooks, dict):
        for name, groups in hooks.items():
            for group in groups if isinstance(groups, list) else []:
                handlers = group.get("hooks") if isinstance(group, dict) else None
                for handler in handlers if isinstance(handlers, list) else []:
                    if path := _path(handler):
                        found.setdefault(name, []).append(path)
    return found


def _plan(settings: Settings, emit: str | None) -> tuple[Settings, list[Change]]:
    new = copy.deepcopy(settings)
    hooks = new.get("hooks", {})
    if not isinstance(hooks, dict):
        raise SettingsError(
            t("Ожидался объект hooks в hooks.json", "Expected an object for hooks in hooks.json")
        )
    changes: list[Change] = []
    for name in HOOK_EVENTS:
        groups = hooks.get(name, [])
        if not isinstance(groups, list):
            raise SettingsError(t(f"hooks.{name} не массив", f"hooks.{name} is not an array"))
        kept = []
        for group in groups:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(handlers, list) or not any(_path(h) for h in handlers):
                kept.append(group)
                continue
            remaining = [h for h in handlers if not _path(h)]
            if remaining:
                kept.append(dict(group, hooks=remaining))
        had_entry = kept != groups
        if emit:
            # Codex invokes a shell, including for paths with spaces or metacharacters.
            kept.append(
                {"hooks": [{"type": "command", "command": shlex.quote(emit), "timeout": 3}]}
            )
        if kept != groups:
            changes.append((name, ("update" if had_entry else "add") if emit else "remove"))
            if kept:
                hooks[name] = kept
            else:
                del hooks[name]
    if changes:
        if hooks:
            new["hooks"] = hooks
        else:
            new.pop("hooks", None)
    return new, changes


def plan_install(settings: Settings, emit_path: str) -> tuple[Settings, list[Change]]:
    return _plan(settings, emit_path)


def plan_uninstall(settings: Settings) -> tuple[Settings, list[Change]]:
    return _plan(settings, None)
