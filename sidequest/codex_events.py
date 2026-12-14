"""Translate Codex hook input for the normalizer. Only derived game events leave it."""

import hashlib
import re
from typing import Any

from .codex_settings import HOOK_EVENTS

_ROLES = {"explorer": "Explore", "plan": "Plan"}
_TOOLS = {"Bash": "Bash", "exec_command": "Bash", "apply_patch": "Edit", "update_plan": "TodoWrite"}
_EXIT = re.compile(r"^(?:Process exited with code |Exit code: )(-?\d{1,9})\b")


def _id(value: object) -> str | None:
    if isinstance(value, str) and value:
        return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()
    return None


def _exit_code(response: object) -> int | None:
    if isinstance(response, dict):
        for item in (response, response.get("metadata")):
            if isinstance(item, dict) and type(item.get("exit_code")) is int:
                code = item["exit_code"]
                if -(2**31) <= code < 2**31:
                    return int(code)
    if isinstance(response, str) and (match := _EXIT.match(response)):
        return int(match[1])
    return None


def adapt(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = raw.get("hook_event_name")
    sid = _id(raw.get("session_id"))
    if not sid or name not in HOOK_EVENTS:
        return None
    out: dict[str, Any] = {
        "session_id": "codex:" + sid,
        "hook_event_name": name,
        "cwd": raw.get("cwd"),
        "agent_id": _id(raw.get("agent_id")),
    }
    if name in ("PreModelRequest", "PostModelRequest"):
        out["hook_event_name"] = "SidequestHeartbeat"
    elif name == "Interrupt":
        out["hook_event_name"] = "SidequestInterrupt"
    elif name == "UserPromptSubmit":
        out["prompt_id"] = _id(raw.get("turn_id"))
    elif name == "SessionStart":
        source = raw.get("source")
        out["source"] = source if source in ("startup", "resume", "compact") else "startup"
    elif name in ("PreCompact", "PostCompact"):
        out["trigger"] = "manual" if raw.get("trigger") == "manual" else "auto"
    elif name in ("SubagentStart", "SubagentStop"):
        role = raw.get("agent_type")
        out["agent_type"] = _ROLES.get(role, "Agent") if isinstance(role, str) else "Agent"
    elif name in ("PreToolUse", "PermissionRequest", "PostToolUse"):
        _tool(raw, out)
    return out


def _tool(raw: dict[str, Any], out: dict[str, Any]) -> None:
    name = raw.get("tool_name")
    tool = _TOOLS.get(name, "Other") if isinstance(name, str) else "Other"
    out.update(tool_name=tool, tool_use_id=_id(raw.get("tool_use_id")))
    inputs = raw.get("tool_input")
    command = inputs.get("command") if isinstance(inputs, dict) else None
    if tool == "Bash" and isinstance(command, str):
        # Transient input for the shared command classifier.
        out["tool_input"] = {"command": command}
    if out["hook_event_name"] != "PostToolUse":
        return
    response = raw.get("tool_response")
    code = _exit_code(response)
    if code or (isinstance(response, dict) and response.get("isError") is True):
        out["hook_event_name"] = "PostToolUseFailure"
        if code:
            out["error"] = f"Exit code {code}"
    elif tool == "Edit" and isinstance(command, str):
        signs = [line[0] for line in command.splitlines() if line.startswith(("+", "-"))]
        out["tool_response"] = {"structuredPatch": [{"lines": signs}]}
