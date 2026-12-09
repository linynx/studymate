"""Daily service regressions. Clock, observations, text provider and board I/O are fixtures."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from threading import Event

import httpx
from pydantic import SecretStr
import pytest

from studymate.agent import actions, devices
from studymate.agent.energy_check import WINDOW_MS
from studymate.agent.events import SUGGESTION
from studymate.agent.http_service import create_app
from studymate.agent.service import load_service_settings
from test_hardware_actions import NOW, TOKEN, main_board

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def simulated_board_readings(monkeypatch):
    if find_spec("xgboost") is None:
        pytest.skip("install the model extra to test the daily XGBoost loop")
    event = devices.Reading.event
    monkeypatch.setattr(devices.Reading, "event", lambda self, now: event(self, now) | {"data_origin": "simulated"})


@asynccontextmanager
async def daily(db, board, clock, **updates):
    real_settings = load_service_settings(ROOT / "examples" / "mvp-service.toml")
    assert (real_settings.decision_mode, real_settings.personal_source, real_settings.environment_source) == (
        "live", "file", "device",
    )
    settings = real_settings.without_perception().model_copy(update={
        "personal_source": "http", "camera_url": None,
        "main_url": board.url, "main_action_token": SecretStr(TOKEN), "voice_enabled": False, "voice_input": "none",
        "decision_model_dir": str(ROOT / "models" / "decision"), **updates,
    })
    app = create_app(db, settings=settings, force_fake=True, clock=lambda: clock[0])
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
    ) as client, httpx.AsyncClient(trust_env=False) as wire:
        service = app.state.service
        await service.devices.read(wire, service.devices.main, "status")
        assert service.decision_engine.backend == "xgboost"
        yield client, service


async def observe(client, service, clock, board, elapsed_ms, *, activity=None, duration=0, ppm=None):
    clock[0] += elapsed_ms
    # Refresh the loopback board's ordinary status as the fixture clock moves.
    async with httpx.AsyncClient(trust_env=False) as wire:
        await service.devices.read(wire, service.devices.main, "status")
        if ppm is not None:
            board.reading.update(seq=board.reading["seq"] + 1, co2_ppm=ppm)
            await service.devices.read(wire, service.devices.main, "reading")
    if activity:
        perception = {
            "source": "studymate_perception", "schema_version": 1, "activity": activity,
            "timestamp": datetime.fromtimestamp(clock[0] / 1000, timezone.utc).isoformat(),
            "online": True, "decision_ready": True, "transition_pending": False,
            "state_duration_seconds": duration, "data_origin": "simulated",
        }
        assert (await client.post("/events", json=perception)).json()["status"] == "accepted"
    service.step(clock[0])


async def start_session(client, goal=25):
    return (await client.post("/sessions/start", json={"goal_minutes": goal})).raise_for_status().json()["session_id"]


async def study_until_pause(client, service, clock, board, *, seconds=1200, ppm=1450):
    for elapsed in range(10, seconds + 1, 10):
        await observe(client, service, clock, board, 10_000, activity="paper_study", duration=elapsed, ppm=ppm)
    assert service.agent.memory.state == "engaged"
    assert not service.snapshot().pending_probes
    await observe(client, service, clock, board, 1000, activity="pause", ppm=ppm)
    assert service.snapshot().energy_probe_id is None
    await observe(client, service, clock, board, 11_000, activity="pause", duration=11, ppm=ppm)
    probe_id = service.snapshot().energy_probe_id
    assert probe_id is not None
    return probe_id


async def settle_actions(service):
    if service.energy_check.task is not None:
        await asyncio.wait_for(asyncio.shield(service.energy_check.task), 3)
    if service.actions.tasks:
        await asyncio.wait_for(asyncio.gather(*service.actions.tasks), 3)


def ventilation(service, session):
    return [row for row in service.decisions(session) if row.variant == "ventilate"]


@pytest.mark.parametrize("response", ["accept", "wait"])
def test_live_xgboost_from_empty_database_to_records(tmp_path, main_board, response):
    path, clock = tmp_path / "daily.sqlite", [NOW]

    async def run():
        async with daily(path, main_board, clock) as (client, service):
            assert service.session_id is None and service.decisions(None) == []
            key = await start_session(client)
            probe = await study_until_pause(client, service, clock, main_board)
            await settle_actions(service)
            assert [post[2]["lines"] for post in main_board.posts] == [["Energy?", "good / low"]]
            assert not ventilation(service, key)
            assert (await client.post(f"/probes/{probe}/answer", json={"energy": "low"})).status_code == 200
            energy_events = [event for event in service.store.events_after(0) if event.kind == "energy_check"]
            assert [(event.data["probe_id"], event.data["status"]) for event in energy_events] == [
                (probe, "prompted"), (probe, "answered"),
            ]
            await observe(client, service, clock, main_board, 1000, activity="pause", duration=12, ppm=1450)
            await settle_actions(service)
            reminder, = ventilation(service, key)
            assert (reminder.backend, reminder.model_version, reminder.model_action) == ("xgboost", "mvp", "ventilate")
            assert reminder.snapshot["recent_energy"] == "low" and reminder.contains_simulated_data
            assert reminder.emitted_ms == clock[0] and reminder.feedback is None
            assert [(item.kind, item.result) for item in reminder.actions] == [("display", "ok")]
            assert (await client.post("/feedback", json={
                "decision_id": reminder.decision_id, "response": response,
            })).status_code == 200
            if response == "accept":
                main_board.overrides["display"] = "error"
            await observe(client, service, clock, main_board, 1000, activity="paper_study", duration=0, ppm=760)
            await settle_actions(service)
            if response == "accept":
                recovered = service.decision(reminder.decision_id)
                assert recovered.ventilation_recovered_ppm == 760 and recovered.ventilation_notified_ms is None
                assert recovered.actions[-1].result == "failed"
                main_board.overrides.clear()
            await observe(client, service, clock, main_board, 1000, activity="paper_study", duration=1, ppm=760)
            await settle_actions(service)
            if response == "accept":
                assert sum("Fresh air" in post[2].get("lines", []) for post in main_board.posts) == 1
                await observe(client, service, clock, main_board, actions.FOLLOWUP_RETRY_MS,
                              activity="paper_study", duration=11, ppm=760)
                await settle_actions(service)
            saved = service.decision(reminder.decision_id)
            assert saved.feedback == response and service.agent.memory.session.emitted == 1
            fresh = [post for post in main_board.posts if "Fresh air" in post[2].get("lines", [])]
            if response == "accept":
                assert len(fresh) == 2  # First attempt returned an explicit board error.
                assert saved.ventilation_recovered_ppm == 760
                assert saved.ventilation_recovered_ms < saved.ventilation_notified_ms
            else:
                assert not fresh and saved.ventilation_recovered_ms is None and saved.ventilation_notified_ms is None
            assert (await client.post("/sessions/stop")).status_code == 200
            assert (await client.post(f"/probes/{probe}/answer", json={"energy": "good"})).status_code == 409

            quiet = await start_session(client, goal=45)
            posts_before = len(main_board.posts)
            quiet_probe = await study_until_pause(client, service, clock, main_board, seconds=300, ppm=620)
            await settle_actions(service)
            assert quiet_probe != probe
            assert (await client.post(f"/probes/{quiet_probe}/answer", json={"energy": "good"})).status_code == 200
            await observe(client, service, clock, main_board, 1000, activity="pause", duration=12, ppm=620)
            await settle_actions(service)
            quiet_rows = service.decisions(quiet)
            assert any(row.model_action == "silent" and row.action == "silent"
                       and row.snapshot["recent_energy"] == "good" for row in quiet_rows)
            assert not any(row.emitted for row in quiet_rows)
            assert len(main_board.posts) == posts_before + 1  # Only the energy question.
            assert (await client.post("/sessions/stop")).status_code == 200
        async with daily(path, main_board, clock) as (client, service):
            assert service.session_id is None
            record = (await client.get(f"/records/{key}")).raise_for_status().json()
            assert record["session_id"] == key and record["contains_simulated_data"]
            assert record["time"]["effective_ms"] == 1_215_000 + (actions.FOLLOWUP_RETRY_MS if response == "accept" else 0)
            assert any(row["energy"] == "low" for row in record["probes"])
            assert next(row for row in record["decisions"] if row["decision_id"] == saved.decision_id)["feedback"] == response
            assert service.db.execute("PRAGMA foreign_key_check").fetchall() == []

    asyncio.run(run())


def test_failed_pending_partial_and_rebuilt_delivery(tmp_path, main_board, monkeypatch):
    path, clock = tmp_path / "delivery.sqlite", [NOW]

    async def run():
        async with daily(path, main_board, clock, energy_check_timing="off") as (client, service):
            key = await start_session(client)
            await observe(client, service, clock, main_board, 1_200_000, activity="paper_study", duration=1200, ppm=1440)
            main_board.overrides["display"] = "error"
            await observe(client, service, clock, main_board, 1000, activity="pause")
            await observe(client, service, clock, main_board, 11_000, activity="pause", duration=11, ppm=1450)
            await settle_actions(service)
            failed, = ventilation(service, key)
            assert not failed.emitted and failed.actions[0].result == "failed"
            await observe(client, service, clock, main_board, 1000, activity="pause", duration=12, ppm=1450)
            assert service.decisions(key)[-1].hard_rule == "board_retry"
            assert service.agent.memory.session.emitted == 0 and not service.agent.memory.session.pause_suggested
            assert (await client.post("/feedback", json={"decision_id": failed.decision_id, "response": "wait"})).status_code == 409

            main_board.overrides.clear()
            entered, release = asyncio.Event(), asyncio.Event()
            original = service.actions.exchange

            async def hold(*args):
                entered.set()
                await release.wait()
                return await original(*args)

            monkeypatch.setattr(service.actions, "exchange", hold)
            await observe(client, service, clock, main_board, actions.BOARD_RETRY_MS, activity="pause", duration=27, ppm=1450)
            await asyncio.wait_for(entered.wait(), 1)
            pending = ventilation(service, key)[-1]
            assert not pending.emitted and pending.actions[0].result is None
            await observe(client, service, clock, main_board, 1000, activity="pause", duration=28, ppm=1450)
            assert service.decisions(key)[-1].hard_rule == "output_pending"
            assert len(ventilation(service, key)) == 2
            release.set()
            await settle_actions(service)
            assert service.decision(pending.decision_id).emitted
            assert service.actions.finish(pending.actions[0].action_id, "ok") is None
            await observe(client, service, clock, main_board, 1000, activity="pause", duration=29, ppm=1450)
            assert service.agent.memory.session.emitted == 1 and service.agent.memory.session.pause_suggested
            assert service.db.execute("SELECT COUNT(*) FROM events WHERE type='SuggestionDelivered'").fetchone()[0] == 1
        async with daily(path, main_board, clock) as (_, service):
            assert service.session_id == key and service.agent.memory.session.emitted == 1
            assert service.agent.memory.session.pause_suggested
            assert service.agent.memory.session.last_live_ms == service.decision(pending.decision_id).emitted_ms

    asyncio.run(run())


@pytest.mark.parametrize("stop_before_reading", [True, False])
def test_recovery_never_dispatches_after_owning_session_stops(tmp_path, main_board, stop_before_reading):
    clock = [NOW]

    async def run():
        async with daily(tmp_path / "air.sqlite", main_board, clock, energy_check_timing="off") as (client, service):
            key = await start_session(client)
            await observe(client, service, clock, main_board, 1_200_000, activity="paper_study", duration=1200, ppm=1440)
            await observe(client, service, clock, main_board, 1000, activity="pause")
            await observe(client, service, clock, main_board, 11_000, activity="pause", duration=11, ppm=1450)
            await settle_actions(service)
            reminder, = ventilation(service, key)
            assert (await client.post("/feedback", json={
                "decision_id": reminder.decision_id, "response": "accept",
            })).status_code == 200

            async with service.actions.board_output:
                if stop_before_reading:
                    await client.post("/sessions/stop")
                await observe(client, service, clock, main_board, 1000, activity="paper_study", ppm=760)
                if not stop_before_reading:
                    followup = service.decision(reminder.decision_id)
                    assert followup.ventilation_recovered_ppm == 760 and followup.ventilation_notified_ms is None
                    await asyncio.sleep(0)
                    await client.post("/sessions/stop")
                assert await start_session(client) != key
            await observe(client, service, clock, main_board, 1000, activity="paper_study", duration=1, ppm=750)
            await settle_actions(service)
            assert not any("Fresh air" in post[2].get("lines", []) for post in main_board.posts)
            followup = service.decision(reminder.decision_id)
            assert (followup.ventilation_recovered_ms is None) == stop_before_reading
            assert followup.ventilation_notified_ms is None

    asyncio.run(run())


@pytest.mark.parametrize("answer", ["good", None])
def test_energy_buddy_voice_and_timeout_stay_bound_to_probe(tmp_path, main_board, monkeypatch, answer):
    clock = [NOW]

    async def run():
        async with daily(tmp_path / "probe.sqlite", main_board, clock, voice_enabled=True,
                         voice_conversation_echo_guard_ms=0) as (client, service):
            service.db.execute("UPDATE interaction_settings SET interaction_mode='buddy'")
            service.voice.source = SimpleNamespace()
            service.voice.recognizer = SimpleNamespace(recognize=lambda _: answer or "")

            async def record(capture):
                if answer:
                    capture.speech_ms = 200
                    return b"fixture microphone input"
                return b""

            async def synthesize(_):
                return b"\0" * 6400

            monkeypatch.setattr(service.voice, "record", record)
            monkeypatch.setattr(service.voice_dialogue, "synthesize", synthesize)
            # Mark the microphone and synthesis as test seams. The board sees
            # silent synthetic PCM so the test never plays audio on a device.
            key = await start_session(client, goal=45)
            probe = await study_until_pause(client, service, clock, main_board, seconds=300, ppm=620)
            await settle_actions(service)
            assert [post[1] for post in main_board.posts] == ["display", "audio"]
            await observe(client, service, clock, main_board, WINDOW_MS, activity="pause", duration=41, ppm=620)
            row = service.energy_check.row(key)
            assert row["probe_id"] == probe and row["energy"] == answer
            assert row["status"] == ("answered" if answer else "skipped")
            assert [event.data["status"] for event in service.store.events_after(0) if event.kind == "energy_check"] == [
                "prompted", row["status"],
            ]
            assert (await client.post(f"/probes/{probe}/answer", json={"energy": "low"})).status_code == 409
            await client.post("/sessions/stop")
            assert await start_session(client) != key and service.snapshot().energy_probe_id is None
            service.voice.source = None

    asyncio.run(run())


def test_late_confirmation_counts_once_without_marking_new_pause(tmp_path, main_board):
    clock = [NOW]

    async def run():
        async with daily(tmp_path / "late.sqlite", main_board, clock, energy_check_timing="off") as (client, service):
            key = await start_session(client)
            await observe(client, service, clock, main_board, 1_200_000, activity="paper_study", duration=1200, ppm=1450)
            release = main_board.gates["display"] = Event()
            try:
                await observe(client, service, clock, main_board, 1000, activity="pause")
                await observe(client, service, clock, main_board, 11_000, activity="pause", duration=11, ppm=1450)
                async with asyncio.timeout(2):
                    while not main_board.receipts:
                        await asyncio.sleep(0.005)
                first, = ventilation(service, key)
                assert not first.emitted and service.agent.memory.session.emitted == 0
                await observe(client, service, clock, main_board, 1000, activity="paper_study")
                await observe(client, service, clock, main_board, 1000, activity="pause", duration=0)
                assert service.agent.memory.state == "pause"
                release.set()
                await settle_actions(service)
                await observe(client, service, clock, main_board, 1000, activity="pause", duration=1)
                assert service.decision(first.decision_id).emitted_ms == clock[0] - 1000
                assert service.agent.memory.session.emitted == 1 and not service.agent.memory.session.pause_suggested
            finally:
                release.set()

    asyncio.run(run())


def test_legacy_receipts_and_unclaimed_intent_after_restart(tmp_path, main_board, monkeypatch):
    path, clock = tmp_path / "legacy.sqlite", [NOW]

    async def run():
        async with daily(path, main_board, clock, energy_check_timing="off",
                         agent={"policy": {"spacing_seconds": 0}}) as (client, service):
            key = await start_session(client)
            await observe(client, service, clock, main_board, 1_200_000, activity="paper_study", duration=1200, ppm=1450)
            await observe(client, service, clock, main_board, 1000, activity="pause")
            await observe(client, service, clock, main_board, 11_000, activity="pause", duration=11, ppm=1450)
            await settle_actions(service)
            original, = ventilation(service, key)
            await observe(client, service, clock, main_board, 1000, activity="paper_study")
            # Represent the decision and its success as main's old separate event
            # and output row, then leave a new transaction committed before dispatch.
            service.db.execute("DELETE FROM events WHERE type='SuggestionDelivered'")
            service.db.execute("DELETE FROM reminder_attempts")
            legacy = service.store.internal_event(
                SUGGESTION, original.decision_id, key, original.ts_ms, mode="live", action=original.action,
            )
            service.store.insert_event(legacy, internal=True, applied_ms=original.ts_ms)
            monkeypatch.setattr(service.actions, "dispatch", lambda *args: None)
            monkeypatch.setattr(service.actions, "recover_pending", lambda: None)
            await observe(client, service, clock, main_board, 1000, activity="pause")
            await observe(client, service, clock, main_board, 11_000, activity="pause", duration=11, ppm=1450)
            unclaimed = ventilation(service, key)[-1]
            assert unclaimed.decision_id != original.decision_id and not unclaimed.emitted
            assert unclaimed.planned_outputs and not unclaimed.actions
            posts = len(main_board.posts)

        async with daily(path, main_board, clock, energy_check_timing="off") as (_, service):
            assert len(main_board.posts) == posts
            assert service.decision(original.decision_id).emitted
            assert service.agent.memory.session.emitted == 1 and not service.agent.memory.session.pause_suggested
            abandoned = service.decision(unclaimed.decision_id)
            assert any(item.reason == "interrupted" for item in abandoned.suppressed_outputs)
            assert not abandoned.emitted and not abandoned.actions
            assert service.db.execute("PRAGMA foreign_key_check").fetchall() == []

    asyncio.run(run())
