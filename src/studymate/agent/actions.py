"""Dispatch main-board actions and persist the dashboard's request and receipt stream."""

import asyncio
from contextlib import nullcontext
from dataclasses import asdict, dataclass
import json
from random import choice
from time import monotonic
from uuid import uuid4

import httpx
from pydantic import ValidationError

from .action_types import (
    ACTION_FIELDS, ACTION_JSON, SUPPRESSED_GROUP_FIELDS, SUPPRESSED_GROUP_JSON, TARGETS, ActionPage, ActionRecord,
    ActionTestResult, BoardReceipt, DisplayParams, GestureParams, SuppressedActionGroup, decode_outputs,
    default_action_map,
)
from .devices import endpoint
from .events import PERCEPTION
from .perception_expression import ExpressionSelection, select_expression
from .exploration import EXPLORATION
from .session_records import DECISION_QUERY
from .storage import encode
from .voice_cache import BUDDY_MODE_PHRASES, PCM_BYTES_PER_SECOND, scale_pcm

TIMEOUT_SECONDS = 3
POLL_SECONDS = 0.25
EXPIRY_MS = 30_000
REMINDER_LIFETIME_MS = 20_000
BOARD_RETRY_MS = 15_000
FOLLOWUP_LIFETIME_MS = 15 * 60_000
FOLLOWUP_RETRY_MS = 10_000
MANUAL_INTERVAL_MS = 3_000
MANUAL_REQUEST_SECONDS = 60
INTERACTION_NOTICE_SECONDS = 2

BOARD_ERRORS = {
    "busy", "expired", "invalid_params", "invalid_lines", "invalid_hold_s", "invalid_gesture", "invalid_sound",
    "invalid_expression", "expression_unavailable",
    "invalid_kind", "invalid_volume", "invalid_expires_ms", "invalid_audio_length", "oled_missing",
    "servo_init_failed", "speaker_init_failed", "oled_write_failed", "servo_write_failed", "speaker_write_failed",
    "driver_deinit_failed", "audio_disconnected", "audio_timeout", "driver_state_unknown",
}


@dataclass(frozen=True)
class Plan:
    kind: str
    params: dict
    detail: str
    synthesize: bool = False
    transform_voice: bool = True

    @property
    def target(self):
        return TARGETS[self.kind]


class ActionUnavailable(Exception):
    def __init__(self, error, retry_after_ms=None):
        super().__init__(error)
        self.error = error
        self.retry_after_ms = retry_after_ms


class Actions:
    def __init__(self, service):
        self.service = service
        self.store = service.store
        self.db = service.db
        self.settings = service.settings
        self.tasks = set()
        self.active_groups = 0
        self.speaker_requests = 0
        self.speaker_ended_at = float("-inf")
        self.board_output = asyncio.Lock()
        self.expression_selection = ExpressionSelection()
        self.expression_session = None
        self.last_expression = None
        self.expression_attempt_ms = None
        self.inflight_poll = None
        self.next_inflight_poll = 0.0
        self.last_manual_ms = None
        self.manual_requests: dict[str, tuple[float, asyncio.Task[ActionTestResult]]] = {}
        self.interaction_feedback_gate = asyncio.Lock()

    def plans(self, name, *, default=False, target=None, custom=None, include_disabled_voice=False):
        group = custom or (default_action_map() if default else self.settings.action_map)[name]
        return self.group_plans(group, target=target, include_disabled_voice=include_disabled_voice)

    def group_plans(self, group, *, target=None, expression=None, include_disabled_voice=False):
        plans = []
        for kind in ("display", "gesture", "sound"):
            params = getattr(group, kind)
            if params is not None and (target in (None, "all") or TARGETS[kind] == target):
                detail = "\n".join(params.lines) if kind == "display" else params.name
                fields = params.model_dump()
                if kind == "display" and expression is not None:
                    fields["expression"] = expression
                if kind == "sound" and "volume" not in params.model_fields_set:
                    fields["volume"] = self.settings.chime_volume
                plans.append(Plan(kind, fields, detail))
        if group.display is None and expression is not None and target in (None, "all", "oled"):
            plans.insert(0, Plan("display", {"expression": expression, "hold_s": 3}, f"expression:{expression}"))
        if target in (None, "all") and (self.settings.voice_enabled or include_disabled_voice) and group.voice:
            plans.append(Plan("voice", {"text": group.voice, "volume": self.settings.voice_volume}, group.voice))
        return plans

    def reminder_plans(self, group):
        """Resolve the board output channels of a reminder in the current interaction mode."""
        plans = self.group_plans(group, expression=group.expression)
        if self.service.interaction_mode == "focus":
            return [plan for plan in plans if plan.kind == "display"]
        return plans

    def board_error(self):
        board = self.service.devices.main
        if board.url is None or not self.settings.main_action_token:
            return "board_unconfigured"
        if board.state != "online":
            return "board_offline"
        return None

    def actuators(self):
        report = self.service.devices.main.report
        return (report.actuators or {}) if report else {}

    def initialized_targets(self):
        return {
            target for target, actuator in self.actuators().items()
            if target in TARGETS.values() and actuator.initialized
        }

    def live_expression(self, now):
        service = self.service
        event = service.agent.memory.person
        if (service.agent.mode != "live" or not service.session_id or not event or event["type"] != PERCEPTION
                or event["data_origin"] != "real" or not 0 <= now - event["ts_ms"] <= 3_000
                or not service.person_available(event)):
            return None
        return select_expression(event["snapshot"], self.expression_selection)

    def poll_expression(self, now):
        session_id = self.service.session_id
        if session_id != self.expression_session:
            self.expression_selection.reset()
            self.last_expression = self.expression_attempt_ms = None
            self.expression_session = session_id
        expression = self.live_expression(now)
        if expression is None:
            self.expression_selection.reset()
            self.last_expression = None
            return
        report = self.service.devices.main.report
        if (report is None or not report.background_expressions or report.output_fault
                or self.tasks or self.active_groups or self.board_output.locked() or self.board_error()
                or "oled" not in self.initialized_targets() or self.service.voice_conversation.active is not None
                or self.service.voice_dialogue.active is not None or self.service.voice.task is not None):
            return
        # Renew the board's 15-second lease while live samples continue.
        delay = 5_000 if expression == self.last_expression else 1_000
        if self.expression_attempt_ms is not None and now - self.expression_attempt_ms < delay:
            return
        self.expression_attempt_ms = now
        self.start_task(self.show_live_expression(session_id, expression))

    async def show_live_expression(self, session_id, expression):
        def valid():
            if (self.active_groups or self.service.voice_conversation.active is not None
                    or self.service.voice_dialogue.active is not None or self.service.voice.task is not None):
                return "foreground_busy"
            if self.service.session_id != session_id or self.live_expression(self.store.clock()) != expression:
                return "stale_perception"
            return None

        plan = Plan("display", {"source": "perception", "expression": expression, "hold_s": 3, "background": True},
                    f"expression:{expression}")
        results = await self.run_group(uuid4().hex, [plan], valid=valid, background=True)
        if self.service.session_id == session_id:
            self.last_expression = expression if results and results[0].result == "ok" else None

    def reminder(self, action, variant, decision_id):
        name = {
            "suggest_break": variant, "suggest_wrapup": "wrapup", "selfcheck": "selfcheck", EXPLORATION: EXPLORATION,
        }.get(action)
        if name not in self.settings.action_map:
            return name, []
        group = self.settings.action_map[name]
        plans = self.group_plans(group, expression=group.expression, include_disabled_voice=True)
        return name, self.decision_plans(name, plans, self.service.decision(decision_id))

    def prepare_reminder(self, decision_id, at_ms, decision):
        session = self.service.agent.memory.session
        group_id = uuid4().hex
        name, plans = self.reminder(decision.action, decision.variant, decision_id)
        self.db.execute(
            "INSERT INTO reminder_attempts(decision_id,session_id,group_id,name,plans,pause_ms,expires_ms) "
            "VALUES(?,?,?,?,?,?,?)",
            (decision_id, session.id, group_id, name, encode([asdict(plan) for plan in plans]),
             self.service.agent.memory.transitions[-1][0], at_ms + REMINDER_LIFETIME_MS),
        )
        self.register_outputs(group_id, plans, decision_id)

    def dispatch(self, decision_id, action, variant):
        interaction_mode = self.service.interaction_mode
        attempt = self.db.execute(
            "UPDATE reminder_attempts SET claimed_ms=? WHERE decision_id=? AND claimed_ms IS NULL AND settled_ms IS NULL "
            "RETURNING group_id,name,plans", (self.store.clock(), decision_id),
        ).fetchone()
        if attempt is None and action != EXPLORATION:
            return
        if attempt:
            group_id, name = attempt["group_id"], attempt["name"]
            plans = [Plan(**plan) for plan in json.loads(attempt["plans"])]
        else:
            group_id = uuid4().hex
            name, plans = self.reminder(action, variant, decision_id)
            if not self.register_outputs(group_id, plans, decision_id):
                return
        if error := self.group_invalid(group_id, decision_id):
            self.skip_group(group_id, plans, decision_id, error)
            return
        if error := self.board_error():
            self.record_unavailable(group_id, plans, decision_id, "failed", error)
            return
        if not self.initialized_targets():
            self.record_unavailable(group_id, plans, decision_id, "skipped", "not_initialized")
            return
        self.start_task(self.run_reminder(group_id, plans, decision_id, name, interaction_mode))

    def start_task(self, work):
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    @staticmethod
    def display(lines):
        lines = ["".join(char for char in line if " " <= char <= "~")[:16] for line in lines]
        return Plan("display", DisplayParams(lines=lines).model_dump(), "\n".join(lines))

    def voice(self, text):
        return Plan("voice", {"text": text, "volume": self.settings.voice_volume}, text, synthesize=True)

    def decision_plans(self, name, plans, decision):
        """Fill a reminder's display and speech with the reading its decision was made on."""
        if decision is None:
            return plans
        if name == "ventilate" and isinstance(ppm := decision.snapshot.get("co2_ppm"), (int, float)):
            from .voice_commands import english

            rounded = int(ppm + 5) // 10 * 10
            spoken = f"{english(rounded // 100)} hundred" if 1100 <= rounded <= 1900 and rounded % 100 == 0 else english(rounded)
            display = self.display([f"CO2 {rounded} ppm", "Open window?"])
            original = next((plan for plan in plans if plan.kind == "display"), None)
            if original is not None and "expression" in original.params:
                display = Plan("display", {**display.params, "expression": original.params["expression"]}, display.detail)
            speak = self.settings.voice_enabled or any(plan.kind == "voice" for plan in plans)
            return [display,
                    *(p for p in plans if p.kind in ("gesture", "sound")),
                    *([self.voice(f"Your CO2 is at {spoken}. Open the window for a few minutes?")] if speak else [])]
        return plans

    async def speak_summary_sentence(self, text, *, valid):
        return await self.run_group(uuid4().hex, [self.voice(text)], valid=valid)

    async def voice_cue(self, lines, gesture, *, valid=None):
        if self.board_error():
            return
        params = GestureParams(name=gesture).model_dump()
        plans = [Plan("display", {"expression": "happy", "hold_s": 1}, "happy"), self.display(lines),
                 Plan("gesture", params, gesture)]
        await self.run_group(uuid4().hex, plans, valid=valid)

    def air_fresh(self, decision_id, ppm):
        """One delivery entry point for an accepted ventilation decision."""
        rounded = int(ppm + 5) // 10 * 10
        plans = [self.display([f"CO2 {rounded} ppm", "Fresh air"])]
        if self.settings.voice_enabled and self.service.interaction_mode != "focus":
            plans.append(self.voice("Air's fresh again. Ready to get back to it?"))
        group_id = uuid4().hex
        with self.store.transaction():
            self.db.execute(
                "UPDATE ventilation_followups SET notification_group_id=?,notification_attempts=notification_attempts+1,"
                "notification_retry_ms=NULL WHERE decision_id=?",
                (group_id, decision_id),
            )
            self.register_outputs(group_id, plans, decision_id)
        self.start_task(self.run_group(group_id, plans, decision_id))

    def group_invalid(self, group_id, decision_id):
        if decision_id is None:
            return None
        attempt = self.db.execute(
            "SELECT session_id,pause_ms,expires_ms,settled_ms FROM reminder_attempts WHERE group_id=?", (group_id,),
        ).fetchone()
        if attempt:
            memory = self.service.agent.memory
            if memory.session is None or memory.session.id != attempt["session_id"]:
                return "session_ended"
            if (memory.session.phase != "active" or memory.state != "pause"
                    or memory.transitions[-1][0] != attempt["pause_ms"]):
                return "pause_ended"
            if attempt["settled_ms"] is not None or self.store.clock() >= attempt["expires_ms"]:
                return "expired"
            if self.db.execute("SELECT 1 FROM feedback WHERE decision_id=?", (decision_id,)).fetchone():
                return "feedback_answered"
            if self.service.voice_conversation.active is not None:
                return "conversation_active"
            return None
        followup = self.db.execute(
            "SELECT d.session_id,f.accepted_ms,f.recovered_ms,f.baseline_ppm "
            "FROM ventilation_followups f JOIN decisions d USING(decision_id) "
            "WHERE f.decision_id=? AND f.notification_group_id=?", (decision_id, group_id),
        ).fetchone()
        decision = followup or self.db.execute(
            "SELECT session_id FROM decisions WHERE decision_id=?", (decision_id,),
        ).fetchone()
        if decision is None or decision["session_id"] != self.service.session_id:
            return "session_ended"
        if followup:
            now = self.store.clock()
            if now >= min(followup["accepted_ms"] + FOLLOWUP_LIFETIME_MS, followup["recovered_ms"] + 60_000):
                return "expired"
            reading = self.service.agent.memory.reading
            if (reading is None or not self.service.devices.environment_available(reading)
                    or (reading["co2_ppm"] >= 800 and (followup["baseline_ppm"] is None
                        or followup["baseline_ppm"] - reading["co2_ppm"] < 300))):
                return "air_recovery_stale"
            if (self.service.voice_conversation.active is not None or self.service.energy_check.active
                    or self.service.voice_dialogue.active is not None):
                return "conversation_active"
        return None

    def skip_group(self, group_id, plans, decision_id, reason):
        with self.store.transaction():
            for plan in plans:
                self.suppress_output(group_id, plan.kind, reason)
        self.settle_group(group_id, decision_id)

    async def run_reminder(self, group_id, plans, decision_id, name, interaction_mode):
        if name == EXPLORATION and (
            self.service.interaction_mode != "buddy" or not self.service.voice.pending(decision_id)
        ):
            self.skip_group(group_id, plans, decision_id, "feedback_window_unavailable")
            return
        receipts = await self.run_group(group_id, plans, decision_id)
        if interaction_mode != self.service.interaction_mode or interaction_mode != "buddy":
            return
        attempt = self.db.execute(
            "SELECT session_id,pause_ms FROM reminder_attempts WHERE group_id=?", (group_id,),
        ).fetchone()
        memory = self.service.agent.memory
        if attempt and (
            attempt["session_id"] != self.service.session_id or memory.state != "pause"
            or attempt["pause_ms"] != memory.transitions[-1][0] or memory.session.phase != "active"
        ):
            return
        self.service.voice.offer(decision_id, name, receipts)

    async def interaction_feedback(self, mode, *, announce=True):
        text = f"{mode.title()} mode"
        plans = [
            Plan("display", {"lines": [text], "expression": mode, "hold_s": INTERACTION_NOTICE_SECONDS}, text),
            Plan("sound", {"name": "chime", "volume": self.settings.chime_volume}, "Mode chime"),
        ]
        if mode == "buddy" and announce:
            phrase = choice(BUDDY_MODE_PHRASES)
            plans.append(Plan("voice", {"text": phrase, "volume": self.settings.voice_volume}, phrase))
        async with self.interaction_feedback_gate:
            await self.run_group(uuid4().hex, plans, share_conversation_audio=True)

    def recover_pending(self):
        for row in self.db.execute("SELECT action_id FROM hardware_actions WHERE result IS NULL").fetchall():
            self.finish(row[0], "failed", "interrupted")
        with self.store.transaction():
            self.db.execute(
                "UPDATE hardware_action_outputs SET status='suppressed',reason='interrupted' WHERE status IS NULL",
            )
            groups = self.db.execute(
                "SELECT o.group_id,MAX(o.decision_id) AS decision_id,"
                "(SELECT a.request_id FROM hardware_actions a WHERE a.group_id=o.group_id LIMIT 1) AS request_id "
                "FROM hardware_action_outputs o WHERE NOT EXISTS "
                "(SELECT 1 FROM hardware_action_groups g WHERE g.group_id=o.group_id) "
                "GROUP BY o.group_id HAVING SUM(o.status='suppressed')=COUNT(*) "
                "ORDER BY MIN(o.rowid)",
            ).fetchall()
            for group in groups:
                self.publish_suppressed_group(group["group_id"], group["decision_id"], group["request_id"])
            for attempt in self.db.execute(
                "SELECT group_id,decision_id FROM reminder_attempts WHERE settled_ms IS NULL",
            ).fetchall():
                self.publish_suppressed_group(attempt["group_id"], attempt["decision_id"], None)
            now = self.store.clock()
            self.db.execute(
                "UPDATE reminder_attempts SET settled_ms=?,retry_after_ms=? WHERE settled_ms IS NULL",
                (now, now + BOARD_RETRY_MS),
            )

    async def close(self):
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.recover_pending()

    def record_unavailable(self, group_id, plans, decision_id, result, error):
        for plan in plans:
            if self.output_suppressed(group_id, plan.kind):
                continue
            request = self.request(group_id, plan, decision_id)
            if request is None:
                break
            self.finish(request.action_id, result, error)
        self.settle_group(group_id, decision_id)

    def publish_output_change(self, decision_id):
        if decision_id is not None:
            decision = self.db.execute(DECISION_QUERY + " WHERE d.decision_id=?", (decision_id,)).fetchone()
            if decision is not None:
                self.service.publish_decision(decision)

    def register_outputs(self, group_id, plans, decision_id, *, explicit_voice=False):
        focus = decision_id is not None and self.service.interaction_mode == "focus"
        outputs = []
        for position, plan in enumerate(plans):
            reason = None
            if focus and plan.target != "oled":
                reason = "interaction_mode_focus"
            elif plan.kind == "voice" and not self.settings.voice_enabled and not explicit_voice:
                reason = "voice_disabled"
            outputs.append((group_id, plan.kind, position, decision_id, "suppressed" if reason else None, reason))
        in_transaction = self.db.in_transaction
        with (nullcontext() if in_transaction else self.store.transaction()):
            if decision_id is not None and self.db.execute(
                "SELECT 1 FROM decisions WHERE decision_id=?", (decision_id,),
            ).fetchone() is None:
                return False
            added = self.db.executemany(
                "INSERT OR IGNORE INTO hardware_action_outputs(group_id,kind,position,decision_id,status,reason) "
                "VALUES(?,?,?,?,?,?)", outputs,
            ).rowcount
            if added and not in_transaction:
                self.publish_output_change(decision_id)
        return True

    def output_suppressed(self, group_id, kind):
        row = self.db.execute(
            "SELECT status FROM hardware_action_outputs WHERE group_id=? AND kind=?", (group_id, kind),
        ).fetchone()
        return row is not None and row["status"] == "suppressed"

    def suppress_output(self, group_id, kind, reason):
        return self.db.execute(
            "UPDATE hardware_action_outputs SET status='suppressed',reason=? "
            "WHERE group_id=? AND kind=? AND status IS NULL", (reason, group_id, kind),
        ).rowcount

    def settle_group(self, group_id, decision_id, request_id=None):
        with self.store.transaction():
            settled = self.db.execute(
                "UPDATE hardware_action_outputs SET status='suppressed',reason='interrupted' "
                "WHERE group_id=? AND status IS NULL", (group_id,),
            ).rowcount
            if settled:
                self.publish_output_change(decision_id)
            self.publish_suppressed_group(group_id, decision_id, request_id)
            now = self.store.clock()
            failure = self.db.execute(
                "SELECT 1 FROM hardware_actions WHERE group_id=? AND (result IN ('failed','timeout') "
                "OR error='not_initialized') AND error NOT IN ('interrupted','session_ended','pause_ended',"
                "'feedback_answered','interaction_mode_focus','conversation_active')", (group_id,),
            ).fetchone()
            self.db.execute(
                "UPDATE reminder_attempts SET settled_ms=?,retry_after_ms=CASE WHEN ? AND NOT EXISTS "
                "(SELECT 1 FROM outputs WHERE output_id=reminder_attempts.decision_id) THEN ? END "
                "WHERE group_id=? AND settled_ms IS NULL",
                (now, failure is not None, now + BOARD_RETRY_MS, group_id),
            )
            self.db.execute(
                "UPDATE ventilation_followups SET notification_retry_ms=? "
                "WHERE notification_group_id=? AND notified_ms IS NULL AND NOT EXISTS "
                "(SELECT 1 FROM hardware_actions WHERE group_id=? AND "
                "(result='timeout' OR error IN ('interrupted','board_state_unknown','http_error','invalid_receipt')))",
                (now + FOLLOWUP_RETRY_MS, group_id, group_id),
            )

    def publish_suppressed_group(self, group_id, decision_id, request_id):
        outputs = self.db.execute(
            "SELECT status,reason FROM hardware_action_outputs WHERE group_id=? ORDER BY position", (group_id,),
        ).fetchall()
        if any(output["status"] != "suppressed" for output in outputs):
            return
        session_id = None
        if decision_id is not None:
            decision = self.db.execute("SELECT session_id FROM decisions WHERE decision_id=?", (decision_id,)).fetchone()
            if decision is None:
                return
            session_id = decision["session_id"]
        reason = ", ".join(dict.fromkeys(output["reason"] for output in outputs)) if outputs else "no_planned_outputs"
        now = self.store.clock()
        added = self.db.execute(
            "INSERT OR IGNORE INTO hardware_action_groups(group_id,decision_id,request_id,status,published_ms,reason) "
            "VALUES(?,?,?,'suppressed',?,?)", (group_id, decision_id, request_id, now, reason),
        ).rowcount
        if added:
            self.store.add_stream("action_group", self.group_record(group_id).model_dump(), session_id=session_id, ts_ms=now)

    def group_record(self, group_id):
        row = self.db.execute(
            f"SELECT {SUPPRESSED_GROUP_FIELDS} FROM hardware_action_groups WHERE group_id=?", (group_id,),
        ).fetchone()
        return SuppressedActionGroup.model_validate(decode_outputs(dict(row)))

    async def test(self, payload):
        request_id = payload.request_id
        if request_id is not None:
            now = monotonic()
            self.manual_requests = {
                key: (expires, task) for key, (expires, task) in self.manual_requests.items()
                if expires > now or not task.done()
            }
            if request_id in self.manual_requests:
                first = await asyncio.shield(self.manual_requests[request_id][1])
                return first.model_copy(update={"replayed": True})

        if error := self.board_error():
            raise ActionUnavailable(error)
        single_target = payload.target not in (None, "all")
        initialized = self.initialized_targets()
        if not initialized or (single_target and payload.target not in initialized):
            raise ActionUnavailable("not_initialized")
        if payload.expression is not None:
            plans = [Plan("display", {"expression": payload.expression, "hold_s": 3},
                          f"expression:{payload.expression}")]
        else:
            plans = self.plans(
                payload.action or "short_rest", default=payload.action is None, target=payload.target,
                custom=payload.custom_group(), include_disabled_voice=True,
            )
        now = self.store.clock()
        if self.last_manual_ms is not None and now - self.last_manual_ms < MANUAL_INTERVAL_MS:
            raise ActionUnavailable("rate_limited", MANUAL_INTERVAL_MS - (now - self.last_manual_ms))
        if single_target and (self.active_groups or any(item.busy for item in self.actuators().values())):
            raise ActionUnavailable("busy")
        self.last_manual_ms = now
        if request_id is None:
            return await self.run_manual(plans)

        # Register before awaiting, and keep executing if an HTTP caller disconnects.
        task = asyncio.create_task(self.run_manual(plans, request_id))
        self.manual_requests[request_id] = (monotonic() + MANUAL_REQUEST_SECONDS, task)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return await asyncio.shield(task)

    async def run_manual(self, plans, request_id=None):
        group_id = uuid4().hex
        results = await self.run_group(group_id, plans, request_id=request_id)
        return ActionTestResult(group_id=group_id, actions=results, min_interval_ms=MANUAL_INTERVAL_MS)

    def request(self, group_id, plan, decision_id, *, request_id=None):
        with self.store.transaction():
            if decision_id is not None:
                decision = self.db.execute("SELECT session_id FROM decisions WHERE decision_id=?", (decision_id,)).fetchone()
                if decision is None:
                    return None
            action_id, now = uuid4().hex, self.store.clock()
            self.db.execute(
                "INSERT INTO hardware_actions(action_id,kind,target,group_id,params,detail,decision_id,ts_ms,request_id) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (action_id, plan.kind, plan.target, group_id, encode(plan.params), plan.detail, decision_id, now, request_id),
            )
            item = self.record(action_id)
            self.store.add_stream("action_result", item.model_dump(), session_id=decision[0] if decision_id else None)
            self.service.devices.pending_updates.add("main")
            return item

    def record(self, action_id):
        row = self.db.execute(f"SELECT {ACTION_FIELDS} FROM hardware_actions WHERE action_id=?", (action_id,)).fetchone()
        return ActionRecord.model_validate(decode_outputs(dict(row))) if row else None

    def finish(self, action_id, result, error=None, written_bytes=None, *, late=False):
        session_id = None
        with self.store.transaction():
            now = self.store.clock()
            updated = self.db.execute(
                "UPDATE hardware_actions SET result=?,error=?,completed_ms=?,written_bytes=? "
                "WHERE action_id=? AND (result IS NULL OR (? AND error IN "
                "('timeout','interrupted','http_error','invalid_receipt')))",
                (result, error, now, written_bytes, action_id, late),
            ).rowcount
            if not updated:
                return None
            group_id, kind, params = self.db.execute(
                "SELECT group_id,kind,params FROM hardware_actions WHERE action_id=?", (action_id,),
            ).fetchone()
            if error is not None:
                self.suppress_output(group_id, kind, error)
            item = self.record(action_id)
            if item.decision_id:
                attempt = self.db.execute(
                    "SELECT pause_ms FROM reminder_attempts WHERE group_id=? AND decision_id=?",
                    (group_id, item.decision_id),
                ).fetchone()
                parameters = json.loads(params)
                user_facing = (
                    kind == "gesture"
                    or kind in ("sound", "voice") and parameters.get("volume", 0) > 0
                    or kind == "display" and (
                        any(line.strip() for line in parameters.get("lines", []))
                        or bool(parameters.get("expression") and parameters.get("hold_s", 1))
                    )
                )
                if result == "ok" and user_facing:
                    self.db.execute(
                        "UPDATE ventilation_followups SET notified_ms=? "
                        "WHERE notification_group_id=? AND notified_ms IS NULL", (now, group_id),
                    )
                if attempt and result == "ok" and user_facing:
                    added = self.db.execute(
                        "INSERT OR IGNORE INTO outputs(output_id,ts_ms,channel) VALUES(?,?,'main_board')",
                        (item.decision_id, now),
                    ).rowcount
                    if added:
                        self.db.execute("UPDATE reminder_attempts SET retry_after_ms=NULL WHERE group_id=?", (group_id,))
                        decision = self.db.execute(
                            "SELECT decision_id,session_id,action FROM decisions WHERE decision_id=?", (item.decision_id,),
                        ).fetchone()
                        self.store.record_reminder_delivery(decision, now, pause_ms=attempt["pause_ms"])
                decision = self.db.execute(DECISION_QUERY + " WHERE d.decision_id=?", (item.decision_id,)).fetchone()
                session_id = decision["session_id"]
            self.store.add_stream("action_result", item.model_dump(), session_id=session_id)
            if item.decision_id:
                self.service.publish_decision(decision)
        if result != "skipped":
            self.service.devices.action_finished(item.target, now, rejected_busy=error == "busy")
        if session_id and self.db.execute("SELECT 1 FROM session_records WHERE session_id=?", (session_id,)).fetchone():
            self.service.recalculate(session_id)
        return item

    def view(self, limit, cursor=None, decision_id=None):
        clauses, args = [], []
        if decision_id is not None:
            clauses.append("decision_id=?")
            args.append(decision_id)
        if cursor is not None:
            clauses.append("(ts_ms,is_group,seq) < (?,?,?)")
            args.extend(cursor)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.db.execute(
            "WITH page AS (SELECT seq,ts_ms,is_group,entry_id FROM ("
            "SELECT seq,ts_ms,0 AS is_group,action_id AS entry_id,decision_id FROM hardware_actions "
            "UNION ALL SELECT seq,published_ms AS ts_ms,1 AS is_group,group_id AS entry_id,decision_id "
            f"FROM hardware_action_groups){where} ORDER BY ts_ms DESC,is_group DESC,seq DESC LIMIT ?) "
            "SELECT seq,ts_ms,is_group,CASE WHEN is_group=1 THEN "
            f"(SELECT {SUPPRESSED_GROUP_JSON} FROM (SELECT {SUPPRESSED_GROUP_FIELDS} FROM hardware_action_groups "
            "WHERE group_id=page.entry_id)) ELSE "
            f"(SELECT {ACTION_JSON} FROM (SELECT {ACTION_FIELDS} FROM hardware_actions WHERE action_id=page.entry_id)) "
            "END AS record FROM page ORDER BY ts_ms DESC,is_group DESC,seq DESC",
            (*args, limit + 1),
        ).fetchall()
        last = rows[limit - 1] if len(rows) > limit else None
        next_cursor = None
        if last is not None:
            suffix = ".group" if last["is_group"] else ""
            next_cursor = f"{last['ts_ms']}.{last['seq']}{suffix}"
        return ActionPage(
            as_of_seq=self.store.latest_event_seq(),
            actions=[json.loads(row["record"]) for row in rows[:limit]],
            next_cursor=next_cursor,
        )

    async def run_group(self, group_id, plans, decision_id=None, *, request_id=None, share_conversation_audio=False,
                        voice_pcm=None, voice_effect=None, valid=None, background=False):
        if not self.register_outputs(group_id, plans, decision_id, explicit_voice=voice_pcm is not None):
            return []
        if not background:
            self.active_groups += 1
        try:
            results = []
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, trust_env=False, follow_redirects=False) as client:
                for plan in plans:
                    if self.output_suppressed(group_id, plan.kind):
                        continue
                    invalid = self.group_invalid(group_id, decision_id) or (valid() if valid else None)
                    if invalid:
                        self.skip_group(group_id, plans, decision_id, invalid)
                        break
                    if decision_id is not None and plan.target != "oled" and self.service.interaction_mode == "focus":
                        with self.store.transaction():
                            if self.suppress_output(group_id, plan.kind, "interaction_mode_focus"):
                                self.publish_output_change(decision_id)
                        continue
                    request = self.request(group_id, plan, decision_id, request_id=request_id)
                    if request is None:
                        break
                    if error := self.board_error():
                        receipt = self.finish(request.action_id, "failed", error)
                    elif plan.target not in self.initialized_targets():
                        receipt = self.finish(request.action_id, "skipped", "not_initialized")
                    else:
                        try:
                            playback = (
                                self.service.voice.audio_gate
                                if plan.target == "speaker" and not (
                                    share_conversation_audio and self.service.voice_conversation.active is not None
                                ) else nullcontext()
                            )
                            async with asyncio.timeout(request.timeout_ms / 1000), playback:
                                if voice_pcm is not None:
                                    result, error, written = await self.send(
                                        client, request.action_id, plan, voice_pcm=voice_pcm, voice_effect=voice_effect,
                                        valid=valid,
                                    )
                                elif plan.synthesize:
                                    result, error, written = await self.send_dynamic(client, request.action_id, plan, valid)
                                else:
                                    options = {"valid": valid} if valid else {}
                                    result, error, written = await self.send(client, request.action_id, plan, **options)
                        except TimeoutError:
                            result, error, written = "timeout", "timeout", None
                        except asyncio.CancelledError:
                            self.finish(request.action_id, "failed", "interrupted")
                            raise
                        receipt = self.finish(request.action_id, result, error, written)
                    if receipt is None:
                        break
                    results.append(receipt)
        finally:
            if not background:
                self.active_groups -= 1
            self.settle_group(group_id, decision_id, request_id)
        return [record for item in results if (record := self.record(item.action_id)) is not None]

    async def send_dynamic(self, client, action_id, plan, valid):
        effect = self.service.voice_effect
        try:
            pcm = await self.service.voice_dialogue.synthesize(plan.params["text"])
        except Exception:
            return "failed", "synthesis_failed", None
        if not pcm:
            return "failed", "synthesis_failed", None
        return await self.send(client, action_id, plan, voice_pcm=pcm, voice_effect=effect, valid=valid)

    async def send(self, client, action_id, plan, *, voice_pcm=None, voice_effect=None, valid=None):
        if plan.target != "speaker":
            return await self.send_request(client, action_id, plan, valid=valid)
        if voice_effect is None:
            voice_effect = self.service.voice_effect
        self.speaker_requests += 1
        try:
            return await self.send_request(client, action_id, plan, voice_pcm=voice_pcm, voice_effect=voice_effect,
                                           valid=valid)
        finally:
            self.speaker_requests -= 1
            self.speaker_ended_at = asyncio.get_running_loop().time()

    async def send_request(self, client, action_id, plan, *, voice_pcm=None, voice_effect=None, valid=None):
        url = self.service.devices.main.url
        if not url or self.settings.main_action_token is None:
            return "failed", "board_unconfigured", None
        headers = {"X-StudyMate-Token": self.settings.main_action_token.get_secret_value()}
        kind = "audio" if plan.kind == "voice" else plan.kind
        if kind == "audio":
            raw = voice_pcm if voice_pcm is not None else self.service.voice.cache.read(plan.params["text"])
            if raw is None and self.service.voice_profiles.persisted:
                try:
                    raw = await self.service.voice_dialogue.synthesize(plan.params["text"])
                except Exception:
                    return "failed", "synthesis_failed", None
            if raw is None:
                return "skipped", "voice_cache_missing", None
            if plan.transform_voice and plan.params["text"]:
                raw = await voice_effect.apply(raw)
            pcm = scale_pcm(raw, plan.params["volume"])
            headers.update({"X-Action-ID": action_id, "X-Expires-Ms": str(EXPIRY_MS),
                            "Content-Length": str(len(pcm)), "Content-Type": "application/octet-stream"})
            # The board acknowledges after draining I2S, and applies backpressure while playing.
            budget = TIMEOUT_SECONDS + len(pcm) / PCM_BYTES_PER_SECOND
            payload = {"content": pcm, "timeout": httpx.Timeout(TIMEOUT_SECONDS, read=budget, write=budget)}
        else:
            payload = {"json": {"id": action_id, "kind": kind, "params": plan.params, "expires_ms": EXPIRY_MS}}

        async with self.board_output:
            if not await self.resolve_inflight(client, url):
                return "failed", "board_state_unknown", None
            action = self.db.execute(
                "SELECT group_id,decision_id FROM hardware_actions WHERE action_id=?", (action_id,),
            ).fetchone()
            invalid = valid() if valid else None
            if action is not None:
                invalid = invalid or self.group_invalid(action["group_id"], action["decision_id"])
                if action["decision_id"] is not None and plan.target != "oled" and self.service.interaction_mode == "focus":
                    invalid = invalid or "interaction_mode_focus"
            if invalid:
                return "skipped", invalid, None
            expected = len(pcm) if kind == "audio" else None
            with self.store.transaction():
                if action is not None:
                    self.db.execute(
                        "UPDATE hardware_action_outputs SET status='delivered',reason=NULL "
                        "WHERE group_id=? AND kind=? AND status IS NULL", (action["group_id"], plan.kind),
                    )
                self.db.execute(
                    "INSERT INTO board_action_inflight(url,action_id,kind,expected_bytes) VALUES(?,?,?,?)",
                    (url, action_id, kind, expected),
                )
            return await self.exchange(client, url, action_id, kind, headers, payload, expected)

    async def exchange(self, client, url, action_id, kind, headers, payload, expected):
        posted = False
        try:
            async with asyncio.timeout(EXPIRY_MS / 1000):
                response = await client.post(endpoint(url, "audio" if kind == "audio" else "action"), headers=headers, **payload)
                posted = True
                while True:
                    if response.status_code == 401:
                        self.clear_inflight(url, action_id)
                        return "failed", "unauthorized", None
                    response.raise_for_status()
                    receipt = BoardReceipt.model_validate(response.json())
                    if receipt.id != action_id or receipt.kind != kind:
                        return "failed", "invalid_receipt", None
                    if receipt.result != "accepted":
                        break
                    await asyncio.sleep(POLL_SECONDS)
                    response = await client.get(endpoint(url, f"action/{action_id}"))
        except (httpx.TimeoutException, TimeoutError):
            return "timeout", "timeout", None
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            if not posted:
                self.clear_inflight(url, action_id)
            return "failed", "http_error" if posted else "board_offline", None
        except httpx.HTTPError:
            return "failed", "http_error", None
        except (ValidationError, ValueError):
            return "failed", "invalid_receipt", None

        self.clear_inflight(url, action_id)
        return self.receipt_result(receipt, expected)

    @staticmethod
    def receipt_result(receipt, expected):
        if receipt.result == "done":
            if expected is not None and receipt.written_bytes != expected:
                return "failed", "short_i2s_write", receipt.written_bytes
            return "ok", None, receipt.written_bytes
        error = receipt.result if receipt.result in ("busy", "expired") else (
            receipt.reason if receipt.reason in BOARD_ERRORS else "board_error"
        )
        return "failed", error, receipt.written_bytes

    def clear_inflight(self, url, action_id):
        self.db.execute("DELETE FROM board_action_inflight WHERE url=? AND action_id=?", (url, action_id))

    async def resolve_inflight(self, client, url):
        row = self.db.execute("SELECT * FROM board_action_inflight WHERE url=?", (url,)).fetchone()
        if row is None:
            return True
        action_id = row["action_id"]
        try:
            response = await client.get(endpoint(url, f"action/{action_id}"), timeout=0.3)
            report = self.service.devices.main.report
            if (response.status_code == 404 and report is not None and report.output_fault is not None
                    and self.settings.main_action_token is not None):
                response = await self.expire_unknown(client, url, action_id, row["kind"])
            response.raise_for_status()
            receipt = BoardReceipt.model_validate(response.json())
        except (httpx.HTTPError, ValueError):
            return False
        if receipt.id != action_id or receipt.kind != row["kind"] or receipt.result == "accepted":
            return False
        self.finish(action_id, *self.receipt_result(receipt, row["expected_bytes"]), late=True)
        self.clear_inflight(url, action_id)
        return True

    async def expire_unknown(self, client, url, action_id, kind):
        # The board looks up the ID before validating expiry. Zero expiry can
        # fence a lost request without starting a driver or replacing an active ID.
        headers = {"X-StudyMate-Token": self.settings.main_action_token.get_secret_value()}
        if kind == "audio":
            headers.update({"X-Action-ID": action_id, "X-Expires-Ms": "0", "Content-Length": "0"})
            return await client.post(endpoint(url, "audio"), headers=headers, content=b"", timeout=0.3)
        return await client.post(endpoint(url, "action"), headers=headers, timeout=0.3, json={
            "id": action_id, "kind": kind, "params": {}, "expires_ms": 0,
        })

    def poll_inflight(self):
        url = self.service.devices.main.url
        now = monotonic()
        if (url and not self.board_output.locked() and now >= self.next_inflight_poll
                and (self.inflight_poll is None or self.inflight_poll.done())
                and self.db.execute("SELECT 1 FROM board_action_inflight WHERE url=?", (url,)).fetchone()):
            self.next_inflight_poll = now + 1
            self.inflight_poll = self.start_task(self.poll_board(url))

    async def poll_board(self, url):
        async with self.board_output, httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
            await self.resolve_inflight(client, url)
