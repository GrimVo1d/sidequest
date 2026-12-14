"""Codex and Claude can share an arena without sharing hooks or session identity."""

import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from sidequest import app, codex_settings, paths, selfcheck
from sidequest.__main__ import main
from sidequest.core import Core

from .helpers import SID, post, raw, temp_dir


class CodexTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(temp_dir(self))
        self.core = Core(":memory:", str(self.root / "s.sock"), clock=lambda: 1000)
        self.addCleanup(self.core.stop)
        self.bridge = app.Bridge(self.core, False, str(self.root / "settings.json"))

    def test_mixed_history(self):
        self.core.on_payload(raw("UserPromptSubmit"), 1)
        send = self.core.on_codex_payload
        send(raw("UserPromptSubmit", prompt="SECRET", turn_id="SECRET"), 2)
        send(post("apply_patch", "SECRET", {"command": "+SECRET\n-SECRET"}, "SECRET"), 3)
        send(post("Bash", "SECRET", {"command": "pytest SECRET"}, {"exit_code": 2}), 4)
        send(post("SECRET", "SECRET", {}, "SECRET"), 5)
        sessions = self.bridge.live_sessions()
        self.assertEqual([s["provider"] for s in sessions], ["claude", "codex"])
        key = sessions[1]["session"]
        self.assertNotEqual(key, SID)
        events = self.bridge.session_events(key)
        self.assertNotIn("SECRET", json.dumps([events, self.bridge.drain(), self.bridge.status()]))
        self.assertEqual(events[2]["action"], "attack")
        self.assertEqual((events[2]["lines_added"], events[2]["lines_removed"]), (1, 1))
        self.assertEqual((events[3]["kind"], events[3]["exit_code"]), ("tool_error", 2))
        self.assertEqual(self.core.store.session_summaries()[0]["provider"], "codex")
        self.assertTrue(all(e["provider"] == "codex" for e in events))
        send(raw("Stop"), 6)
        self.assertEqual(self.core.session_status(key), "idle")
        self.assertEqual(self.core.session_status(SID), "working")
        send(raw("SessionEnd"), 7)
        self.assertEqual(self.bridge.live_sessions(), sessions[:1])

    def test_final_stop_releases_an_explorers_permission_wait(self):
        send = self.core.on_codex_payload
        send(raw("SubagentStart", agent_type="explorer", agent_id="sub"), 1)
        self.assertEqual(self.bridge.drain()[-1]["agent_type"], "Explore")
        send(raw("PermissionRequest", agent_id="sub", tool_name="Bash"), 2)
        self.assertEqual(self.bridge.live_sessions()[0]["status"], "waiting")
        send(raw("Stop"), 3)
        self.assertEqual(self.bridge.live_sessions()[0]["status"], "idle")
        self.assertEqual([e["kind"] for e in self.bridge.drain()], ["waiting", "resumed", "stop"])

    def test_heartbeat_and_interrupt(self):
        send = self.core.on_codex_payload
        send(raw("PreModelRequest"), 1)
        self.assertEqual(self.bridge.live_sessions(), [])
        send(raw("UserPromptSubmit"), 2)
        self.bridge.drain()
        send(raw("PostModelRequest", tokens=123, message="SECRET"), 999)
        self.core.check_silence()
        self.assertEqual(self.bridge.drain(), [])
        send(raw("Interrupt"), 1000)
        self.assertEqual(self.bridge.status()["paused"][0]["provider"], "codex")
        send(raw("PreModelRequest"), 1001)
        self.assertEqual([e["kind"] for e in self.bridge.drain()], ["silent", "resumed"])

    def test_interrupt_cannot_override_a_permission_wait(self):
        send = self.core.on_codex_payload
        send(raw("PermissionRequest", tool_name="Bash"), 1)
        self.bridge.drain()
        send(raw("Interrupt"), 2)
        send(raw("PostModelRequest"), 3)
        status = self.bridge.status()
        self.assertEqual(status["sessions"][0]["status"], "waiting")
        self.assertEqual(status["paused"][0]["reason"], "waiting")
        self.assertEqual(self.bridge.drain(), [])

    def test_repeated_interrupt_creates_one_journal_entry(self):
        send = self.core.on_codex_payload
        send(raw("UserPromptSubmit"), 1)
        self.bridge.drain()
        send(raw("Interrupt"), 2)
        send(raw("Interrupt"), 3)
        self.assertEqual([event["source"] for event in self.bridge.drain()], ["interrupt"])

    def test_agent_buttons(self):
        with (
            mock.patch.object(paths, "BACKUPS_DIR", str(self.root / "backups")),
            mock.patch.object(
                selfcheck, "check_pipeline", return_value=selfcheck.Result("p", True, "")
            ),
        ):
            self.assertEqual(
                self.bridge.install_preview("codex")["path"], str(self.root / "hooks.json")
            )
            self.assertTrue(self.bridge.install_apply("codex")["ok"])
            status = self.bridge.status()["providers"]
            self.assertTrue(status["codex"]["connected"])
            self.assertFalse(status["claude"]["connected"])
            self.assertTrue(status["codex"]["checks"][0]["ok"])
            self.assertTrue(self.bridge.uninstall_apply(False, False, "codex")["ok"])
            self.assertFalse(self.bridge.status()["connected"])
            self.assertFalse((self.root / "settings.json").exists())

    def test_both_install_and_independent_uninstall(self):
        original = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}
        hooks = self.root / "hooks.json"
        hooks.write_text(json.dumps(original))
        claude = self.root / "settings.json"
        with (
            mock.patch.object(paths, "BACKUPS_DIR", str(self.root / "backups")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            args = ["install", "both", "--settings", str(claude), "--yes"]
            self.assertEqual(main(args), 0)
            installed = hooks.read_bytes()
            self.assertEqual(
                set(codex_settings.find_entries(json.loads(installed))),
                set(codex_settings.HOOK_EVENTS),
            )
            self.assertEqual(main(args), 0)
            self.assertEqual(hooks.read_bytes(), installed)
            self.assertEqual(main(["uninstall", "codex", "--settings", str(hooks), "--yes"]), 0)
            self.assertEqual(json.loads(hooks.read_bytes()), original)
            self.assertIn("sidequest-emit.sh", claude.read_text())
            self.assertEqual(len(os.listdir(self.root / "backups")), 2)

    def test_global_settings_copy_is_never_replaced_by_a_default(self):
        real = self.root / "real.json"
        copy = self.root / "copy.json"
        with (
            mock.patch.object(paths, "CODEX_HOOKS", str(real)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(["--settings", str(copy), "install", "codex", "--yes"]), 0)
            self.assertTrue(copy.exists())
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["install", "codex", "--settings", "", "--yes"])
            self.assertFalse(real.exists())

    def test_copy_cannot_follow_a_sibling_link_to_live_hooks(self):
        copy = self.root / "settings.json"
        live = self.root / "live.json"
        live.write_text("{}")
        (self.root / "hooks.json").symlink_to(live)
        with (
            mock.patch.object(paths, "CODEX_HOOKS", str(live)),
            mock.patch.object(paths, "BACKUPS_DIR", str(self.root / "backups")),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(main(["install", "both", "--settings", str(copy), "--yes"]), 1)
            link = str(self.root / "hooks.json")
            self.assertEqual(main(["install", "codex", "--settings", link, "--yes"]), 1)
            self.assertEqual(main(["install", "claude", "--settings", str(live), "--yes"]), 1)
            self.assertFalse(self.bridge.install_preview("codex")["ok"])
            self.assertFalse(self.bridge.install_apply("codex")["ok"])
            self.assertFalse(self.bridge.uninstall_apply(provider="codex")["ok"])
        self.assertFalse(copy.exists())
        self.assertEqual(live.read_text(), "{}")
        self.assertFalse((self.root / "backups").exists())

    def test_requires_explicit_provider(self):
        for command in ("install", "uninstall"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([command, "--settings", str(self.root / "copy"), "--yes"])
