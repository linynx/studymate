"""Session-owned first-pause energy question using the normal probe records."""

import asyncio
from hashlib import sha256
import logging
from uuid import uuid4

from .fast_decisions import MIN_PAUSE_MS
from .voice_input import Capture, words

LOG = logging.getLogger(__name__)
WINDOW_MS = 30_000
QUESTION = "How's your energy? Say good or low."
ENERGY_ANSWERS = {
    ("good",): "good", ("low",): "low",
    ("i", "feel", "good"): "good", ("i", "feel", "low"): "low",
}


class EnergyCheck:
    def __init__(self, service):
        self.service = service
        self.store = service.store
        self.db = service.db
        self.task = None
        self.task_probe = None

    @property
    def active(self):
        row = self.row(self.service.session_id)
        return bool(row and row["status"] == "prompted" and (row["expires_ms"] or 0) > self.store.clock())

    def schedule(self, session_id):
        if self.service.settings.energy_check_timing != "first_pause" or self.service.agent.mode != "live":
            return
        probe_id = sha256(f"probe:{session_id}:0".encode()).hexdigest()[:24]
        self.db.execute("INSERT INTO probes(probe_id,session_id,ordinal,status) VALUES(?,?,0,'scheduled')",
                        (probe_id, session_id))

    def row(self, session_id):
        if session_id is not None and self.service.settings.energy_check_timing != "off":
            return self.db.execute("SELECT * FROM probes WHERE session_id=? AND ordinal=0", (session_id,)).fetchone()
        return None

    def due(self, now):
        memory = self.service.agent.memory
        session = memory.session
        return (session is not None and session.phase == "active" and session.engaged_seen and memory.state == "pause"
                and now - max(session.started_ms, memory.state_since) >= MIN_PAUSE_MS)

    def blocking(self, now):
        row = self.row(self.service.session_id)
        if row and ((row["status"] == "prompted" and (row["expires_ms"] or 0) > now)
                    or (row["status"] == "scheduled" and self.due(now))):
            return "energy_check_pending"
        return None

    def awaiting(self, probe_id, session_id):
        row = self.row(session_id)
        return (
            session_id == self.service.session_id and row is not None and row["probe_id"] == probe_id
            and row["status"] == "prompted" and self.store.clock() < (row["expires_ms"] or 0)
        )

    def publish(self, session_id):
        row = self.row(session_id)
        if row and row["prompted_ms"] is not None:
            fields = ("probe_id", "session_id", "prompted_ms", "expires_ms", "interaction_mode",
                      "status", "energy", "answered_ms")
            self.store.add_stream("energy_check", {name: row[name] for name in fields}, session_id=session_id)

    def cancel(self):
        if self.task is not None and self.task is not asyncio.current_task():
            self.task.cancel()

    def answered(self, probe_id, session_id):
        if probe_id == self.task_probe:
            self.cancel()
        self.publish(session_id)

    def expire(self, now):
        session_id = self.service.session_id
        row = self.row(session_id)
        if row and row["status"] == "prompted" and now >= (row["expires_ms"] or 0):
            self.store.answer_probe(row["probe_id"], now, session_scoped=True)
            self.answered(row["probe_id"], session_id)

    def poll(self, now, previous_session):
        service = self.service
        session_id = service.session_id
        if previous_session and previous_session != session_id:
            self.cancel()
            self.publish(previous_session)
        row = self.row(session_id)
        if row is None or row["status"] != "scheduled" or not self.due(now):
            return
        if (service.actions.active_groups or service.voice_conversation.active is not None
                or service.voice_dialogue.active is not None or service.voice.task is not None):
            return
        mode = service.interaction_mode
        probe_id = row["probe_id"]
        self.db.execute(
            "UPDATE probes SET status='prompted',prompted_ms=?,expires_ms=?,interaction_mode=? WHERE probe_id=?",
            (now, now + WINDOW_MS, mode, probe_id),
        )
        self.publish(session_id)
        self.task_probe = probe_id
        self.task = asyncio.create_task(self.prompt(probe_id, session_id, mode))

    async def prompt(self, probe_id, session_id, mode):
        service = self.service
        voice = service.voice

        def valid():
            if not self.awaiting(probe_id, session_id):
                return "probe_closed"
            if service.interaction_mode != mode:
                return "interaction_mode_changed"
            if service.voice_conversation.active is not None or service.voice_dialogue.active is not None:
                return "conversation_active"
            return None

        try:
            display = service.actions.display(["Energy?", "good / low"])
            display.params["hold_s"] = WINDOW_MS // 1000
            plans = [display]
            if mode == "buddy" and service.settings.voice_enabled:
                plans.append(service.actions.voice(QUESTION))
            receipts = await service.actions.run_group(uuid4().hex, plans, valid=valid)
            if (valid() or not any(item.kind == "voice" and item.result == "ok" for item in receipts)
                    or not voice.source or not voice.recognizer or voice.audio_gate.locked()):
                return
            async with asyncio.timeout(max(0, (self.row(session_id)["expires_ms"] - self.store.clock()) / 1000)):
                async with voice.audio_gate:
                    await asyncio.sleep(service.settings.voice_conversation_echo_guard_ms / 1000)
                    if valid():
                        return
                    capture = Capture()
                    pcm = await voice.record(capture)
                if not pcm or capture.ambient or not capture.speech_ms or valid():
                    return
                transcript = await asyncio.to_thread(voice.recognizer.recognize, pcm)
                if answer := ENERGY_ANSWERS.get(tuple(words(transcript))):
                    if not valid():
                        service.answer_probe(probe_id, energy=answer)
        except TimeoutError:
            return
        except Exception:
            LOG.exception("Energy probe failed")

    async def close(self):
        if self.task is not None:
            self.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
