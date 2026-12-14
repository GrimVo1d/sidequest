"""Core of the running app: receiver -> normalizer -> storage -> listeners (the window).

Also owns the pause state: sessions waiting for an answer and sessions that went silent,
plus the "continue" / "end match" buttons.
"""

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from . import codex_events, paths, selfcheck
from .db import Store
from .normalizer import BAD_INPUT, Event, Normalizer, session_key
from .receiver import Receiver

SILENCE_TICK = 1.0


# Kinds that show a session is busy with a task.
WORK_KINDS = frozenset(
    {"prompt", "tool", "tool_error", "blocked", "waiting", "subagent_start", "compact"}
)


class SessionInfo(TypedDict):
    session: str
    project: str | None
    provider: str


class LiveSession(SessionInfo):
    status: str


class PausedSession(SessionInfo):
    reason: str


@dataclass(frozen=True, slots=True)
class SessionSnapshot:
    live: list[LiveSession]
    paused: list[PausedSession]


class Core:
    def __init__(
        self,
        db_path: str = paths.DB_PATH,
        socket_path: str = paths.SOCKET_PATH,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.store = Store(db_path)
        self.normalizer = Normalizer()
        self.socket_path = socket_path
        self.receiver = Receiver(socket_path, self.on_payload)
        self.codex_receiver = Receiver(
            os.path.join(os.path.dirname(socket_path), "codex.sock"), self.on_codex_payload
        )
        self.codex_probe = selfcheck.PipelineProbe()
        self._providers: dict[str, str] = {}
        self.probe = selfcheck.PipelineProbe()
        self.clock = clock
        self.control: selfcheck.ControlSession | None = None  # while a new version is checked
        self.control_report: list[str] | None = None
        self.replaying = False  # real events are stored but not shown meanwhile
        self._listeners: list[Callable[[Event], None]] = []
        self._lock = threading.RLock()
        self._last_activity: dict[str, float] = {}  # session -> ts of the last raw payload
        # Sessions between a prompt (or any work) and their final stop.
        self._working: set[str] = set()
        self._paused: dict[str, str] = {}  # session -> "waiting" | "silent"
        self._replay_sessions: set[str] = set()  # sessions paused by replayed / dev events
        self._stop = threading.Event()
        self._ticker: threading.Thread | None = None

    # --- lifecycle --------------------------------------------------------------

    def start(self) -> None:
        paths.ensure_data_dir()
        try:
            self.receiver.start()
            self.codex_receiver.start()
        except Exception:
            self.receiver.stop()
            self.store.close()
            raise
        self._ticker = threading.Thread(
            target=self._tick_loop, name="sidequest-silence", daemon=True
        )
        self._ticker.start()

    def stop(self) -> None:
        self._stop.set()
        self.codex_receiver.stop()
        self.receiver.stop()
        if self._ticker:
            self._ticker.join(timeout=2)
        self.store.close()

    def subscribe(self, listener: Callable[[Event], None]) -> None:
        """listener(event) is called for every game event that reaches the game."""
        self._listeners.append(listener)

    def start_control_session(self, version: str) -> None:
        self.control = selfcheck.ControlSession(version)

    # --- events -----------------------------------------------------------------

    def on_payload(self, payload: object, ts: float) -> None:
        if self.probe.offer(payload):
            return
        self._consume(payload, ts, "claude")

    def on_codex_payload(self, raw: object, ts: float) -> None:
        if self.codex_probe.offer(raw):
            return
        payload = codex_events.adapt(raw)
        if payload is not None:
            self._consume(payload, ts, "codex")

    def provider(self, session: str) -> str:
        return self._providers.get(session, "claude")

    def _consume(self, payload: object, ts: float, provider: str) -> None:
        with self._lock:
            if provider == "claude" and self.control is not None:
                report = self.control.observe(payload)
                if report is not None:
                    self.control_report = report
                    if not report:
                        self.store.set_meta("verified_version", self.control.version)
                    self.control = None
            if isinstance(payload, dict) and self._record_activity(payload, ts, provider):
                return
            try:
                events = self.normalizer.process(payload, ts)
            except BAD_INPUT:
                events = []  # one odd payload loses only its own events
            for event in events:
                event["provider"] = provider
                self.publish(event)
                if event["kind"] == "session_end":
                    self._providers.pop(event["session"], None)

    def _record_activity(self, payload: Event, ts: float, provider: str) -> bool:
        """Update the silence clock. Return True for timing-only signals."""
        name = payload.get("hook_event_name")
        session = session_key(payload.get("session_id"))
        if not session or not isinstance(name, str) or not name or name == "Notification":
            return False
        timing = provider == "codex" and name in ("SidequestHeartbeat", "SidequestInterrupt")
        if timing and session not in self.normalizer.sessions:
            return True

        self._providers[session] = provider
        self._last_activity[session] = ts
        if timing and name == "SidequestInterrupt":
            if session in self._working and session not in self._paused:
                self.publish(self._core_event(session, "silent", source="interrupt"))
            return True
        if self._paused.get(session) == "silent":
            self.publish(self._core_event(session, "resumed", source="activity"))
        return timing

    def publish(self, event: Event) -> None:
        """Store a game event, update pause state and hand it to the listeners."""
        with self._lock:
            self._track(event)
            if not event.get("replay"):
                self.store.add_event(event)
            if self.replaying and not event.get("replay"):
                return
            listeners = list(self._listeners)
        for listener in listeners:
            listener(event)

    def _track(self, event: Event) -> None:
        # Normalized events always name a session except "unknown" ones, which are not kept.
        session: Any
        session, kind = event.get("session"), event["kind"]
        if event.get("replay"):
            # Replayed pauses show the banner too, so pause handling can be tested
            # without an agent; they never touch silence detection of real sessions.
            if kind in ("waiting", "silent"):
                self._paused[session] = kind
                self._replay_sessions.add(session)
            elif kind == "resumed":
                self._paused.pop(session, None)
            return
        # A session we joined midway shows no prompt: any work means it is working too.
        if kind in WORK_KINDS:
            self._working.add(session)
        elif kind == "stop":
            if event.get("final"):
                self._working.discard(session)
        elif kind == "session_end":
            self._working.discard(session)
            self._paused.pop(session, None)
            self._last_activity.pop(session, None)
        if kind == "waiting":
            self._paused[session] = "waiting"
        elif kind == "silent":
            self._paused[session] = "silent"
        elif kind == "resumed":
            self._paused.pop(session, None)

    # --- silence ----------------------------------------------------------------

    def _tick_loop(self) -> None:
        while not self._stop.wait(SILENCE_TICK):
            self.check_silence()

    def check_silence(self) -> None:
        threshold = self.store.get_setting("silence_pause_seconds")
        now = self.clock()
        with self._lock:
            # Listeners may update other sessions while a pause is being delivered.
            for session in list(self._working):
                if (
                    session in self._working
                    and session not in self._paused
                    and now - self._last_activity.get(session, now) > threshold
                ):
                    self.publish(self._core_event(session, "silent", seconds=threshold))

    # --- pause buttons ----------------------------------------------------------

    def session_snapshot(self) -> SessionSnapshot:
        """Read both lists under one lock so the UI can decide whether to pause."""
        with self._lock:
            sessions = self.normalizer.sessions
            live: list[LiveSession] = [
                {
                    "session": sid,
                    "provider": self.provider(sid),
                    "project": state.project,
                    "status": self.session_status(sid),
                }
                for sid, state in sessions.items()
            ]
            paused: list[PausedSession] = [
                {
                    "session": sid,
                    "provider": self.provider(sid),
                    "project": sessions[sid].project if sid in sessions else None,
                    "reason": reason,
                }
                for sid, reason in self._paused.items()
            ]
            return SessionSnapshot(live, paused)

    def paused_sessions(self) -> dict[str, str]:
        with self._lock:
            return dict(self._paused)

    def session_status(self, session: str) -> str:
        """ "waiting" / "silent" / "working" / "idle" for the sessions on the Agents screen."""
        with self._lock:
            if session in self._paused:
                return self._paused[session]
            return "working" if session in self._working else "idle"

    def resume(self, session: str | None = None) -> None:
        """«Продолжить»: lift the pause for one session or for all of them."""
        with self._lock:
            sessions = [session] if session is not None else list(self._paused)
            for sid in sessions:
                if sid not in self._paused:
                    continue
                event = self._core_event(sid, "resumed", source="button")
                if sid in self._replay_sessions:
                    event["replay"] = True
                else:
                    self._last_activity[sid] = event["ts"]
                self.publish(event)

    def clear_replay_pauses(self) -> None:
        """Drop pauses left by a replay that was stopped or has finished."""
        with self._lock:
            for s in self._replay_sessions:
                self._paused.pop(s, None)
            self._replay_sessions.clear()

    def end_match(self, session: str) -> None:
        """«Завершить матч» for a silent session: treat it as a finished task."""
        with self._lock:
            # A delayed button click must not end a task that is already working again.
            if self._paused.get(session) != "silent":
                return
            replayed = session in self._replay_sessions
            for event in (
                self._core_event(session, "resumed", source="button"),
                self._core_event(session, "stop", ok=True, background=0, final=True, manual=True),
            ):
                if replayed:
                    event["replay"] = True
                self.publish(event)

    def _core_event(self, session: str, kind: str, **fields: Any) -> Event:
        project = None
        state = self.normalizer.sessions.get(session)
        if state is not None:
            project = state.project
        event = {
            "ts": self.clock(),
            "session": session,
            "project": project,
            "kind": kind,
            "provider": self.provider(session),
        }
        event.update(fields)
        return event
