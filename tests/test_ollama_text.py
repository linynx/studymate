import asyncio
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Event, Thread
from types import SimpleNamespace

import httpx
import pytest

from studymate.agent.http_service import create_app
from studymate.agent.model import ModelError, select_model
from studymate.agent.ollama import OllamaProvider
from studymate.agent.service import StudyService
from studymate.agent.service_store import ServiceStore
from studymate.agent.service_types import ConsolidationOutput, MemoryText, ServiceSettings, StartInput


@pytest.fixture
def ollama():
    fake = SimpleNamespace(calls=[], replies=deque(), info={"capabilities": ["completion", "tools"]})

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.calls.append((self.path, payload))
            if self.path == "/api/show":
                status, response = 200, fake.info
            elif self.path == "/api/chat":
                reply = fake.replies.popleft()
                status, response = reply() if callable(reply) else reply
            else:
                status, response = 404, {"error": "unknown path"}
            content = json.dumps(response).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        fake.url = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield fake
        finally:
            server.shutdown()
            thread.join()


def settings(ollama, **overrides):
    return ServiceSettings(**({
        "personal_source": "http", "environment_source": "http",
        "voice_llm_url": ollama.url, "voice_llm_model": "local-test",
    } | overrides))


def response(content="", **fields):
    return 200, {"message": {"content": content, **fields}, "done": True}


def tool(name, arguments=None):
    return {"function": {"name": name, "arguments": arguments if arguments is not None else {}}}


def requests(ollama):
    return [payload for path, payload in ollama.calls if path == "/api/chat"]


@pytest.mark.parametrize("status,reason", [
    (None, None), (None, "codex_unavailable"), (1, "codex_not_logged_in"),
])
def test_startup_selects_local_backend(ollama, monkeypatch, status, reason):
    def executable(_):
        assert reason is not None
        return "/test/codex" if status is not None else None

    async def login(*args):
        assert args[0] == ["/test/codex", "login", "status"]
        return SimpleNamespace(returncode=status), b""

    monkeypatch.setattr("studymate.agent.model.shutil.which", executable)
    monkeypatch.setattr("studymate.agent.model.run_process", login)
    config = settings(ollama, **({"text_backend": "codex_cli"} if reason else {}))
    model = asyncio.run(select_model(config))
    assert (model.backend, model.name, model.fallback_reason, model.error) == ("ollama", "local-test", reason, None)
    assert ollama.calls == [("/api/show", {"model": "local-test"})]


@pytest.mark.parametrize("output,error", [
    ("valid", None), ("malformed", "ollama_invalid_output"), ("too_long", "invalid_summary"),
    ("bad_proposal", "ollama_invalid_output"), ("unavailable", "ollama_unavailable"),
])
def test_structured_summary_and_template_fallback(ollama, output, error):
    async def run():
        config = settings(ollama, voice_llm_url="http://127.0.0.1:1",
                          text_ollama_url=ollama.url, text_ollama_model="other-local-model")
        now = [1_799_999_970_000]
        with ServiceStore(":memory:", clock=lambda: now[0]) as store:
            service = StudyService(store, config, OllamaProvider(config))
            session = service.session("start", StartInput(note="I prefer pen and paper.")).session_id
            payload = {
                "summary": "学了五分钟。", "summary_en": "Studied for five minutes.", "proposals": [{
                    "action": "add", "entry_id": None, "text": "偏好纸笔学习。",
                    "text_en": "Prefers pen and paper.", "category": "preference", "evidence": [session],
                    "sample_count": 1,
                }],
            }
            if output == "too_long":
                payload["summary"] = "学" * 121
            if output == "bad_proposal":
                payload["proposals"][0]["text_en"] = None
            if output == "unavailable":
                ollama.replies.append((503, {}))
            else:
                ollama.replies.append(response("{" if output == "malformed" else json.dumps(payload)))
            now[0] += 300_001
            service.session("stop")
            summary = await service.consolidate(session)
            assert summary.error == error and summary.model_elapsed_ms is not None
            if error:
                assert summary.method == "template" and summary.summary_en.startswith("Studied 5 minute")
                assert service.record(session).profile_proposals == []
            else:
                assert (summary.method, summary.summary, summary.summary_en) == (
                    "model", payload["summary"], payload["summary_en"],
                )
                assert service.record(session).profile_proposals[0].status == "accepted"
        call, = requests(ollama)
        assert call["model"] == "other-local-model" and not call["stream"]
        assert call["format"] == ConsolidationOutput.model_json_schema()
        assert session in call["messages"][0]["content"]

    asyncio.run(run())


def test_native_tool_rounds_and_retained_history(ollama):
    async def run():
        config = settings(ollama, max_tool_rounds=1, retained_turns=1)
        ollama.replies.extend([
            response(tool_calls=[tool("get_state", {"invalid": 1})]), response("First reply."),
            response("Second reply."), response('{"text":"Earlier context."}'),
            response(tool_calls=[tool("get_profile"), tool("start_study")]), response(tool_calls=[tool("start_study")]),
        ])
        with ServiceStore(":memory:") as store:
            service = StudyService(store, config, OllamaProvider(config))
            for message in ("First question.", "Second question.", "Third question."):
                turn = service.chat.start(message)
                await service.chat.active_job
            terminal = store.events_after(0, turn)
            assert terminal[-1].data["code"] == "tool_loop_limit"
            assert [event.data["name"] for event in terminal if event.kind == "chat_tool_call"] == ["get_profile"]
            assert service.session_id is None
            calls = requests(ollama)
            assert calls[0]["tools"][0]["function"]["name"] == "get_state"
            assert calls[1]["messages"][-2]["tool_calls"][0]["function"]["arguments"] == {"invalid": 1}
            assert calls[1]["messages"][-1] == {
                "role": "tool", "tool_name": "get_state", "content": '{"error":"invalid_tool_arguments"}',
            }
            assert calls[2]["messages"][1:3] == [
                {"role": "user", "content": "chat:1\nFirst question."}, {"role": "assistant", "content": "First reply."},
            ]
            assert calls[3]["format"] == MemoryText.model_json_schema()
            assert "Earlier context." in calls[4]["messages"][0]["content"]
            assert "First question." not in str(calls[4]["messages"])
            assert calls[4]["messages"][1]["content"] == "chat:2\nSecond question."

    asyncio.run(run())


def test_nested_profile_tool_exposes_object_type_and_uses_validated_arguments(ollama):
    async def run():
        config = settings(ollama)
        with ServiceStore(":memory:") as store:
            service = StudyService(store, config, OllamaProvider(config))
            turn = service.chat.start("Remember I review after lunch.")
            arguments = {"source": "user", "proposal": {
                "action": "add", "text": "Prefers to review after lunch.", "category": "preference",
                "evidence": [f"chat:{turn}"], "sample_count": 1,
            }}
            ollama.replies.extend([response(tool_calls=[tool("propose_profile", arguments)]), response("Saved.")])
            await service.chat.active_job
            events = store.events_after(0, turn)
            result = next(event.data["result"] for event in events if event.kind == "chat_tool_result")
            assert result["status"] == "accepted"
            profile = service.profile.get(result["entry_id"])
            assert (profile.text, profile.source, profile.status) == ("Prefers to review after lunch.", "user", "active")
            spec = next(item["function"] for item in requests(ollama)[0]["tools"]
                        if item["function"]["name"] == "propose_profile")
            proposal = spec["parameters"]["properties"]["proposal"]
            assert proposal["type"] == "object"
            assert set(proposal["required"]) == {"action", "evidence", "sample_count"}

    asyncio.run(run())


@pytest.mark.parametrize("cancel", [True, False])
def test_slow_ollama_finishes_with_cancel_or_timeout(ollama, cancel):
    entered, release = Event(), Event()

    def slow():
        entered.set()
        release.wait(5)
        return response(tool_calls=[tool("start_study")])

    async def run():
        config = settings(ollama, model_timeout_seconds=2 if cancel else 0.35)
        ollama.replies.extend([slow, response("Ready again.")])
        with ServiceStore(":memory:") as store:
            service = StudyService(store, config, OllamaProvider(config))
            turn = service.chat.start("Slow")
            job = service.chat.active_job
            assert await asyncio.to_thread(entered.wait, 1)
            if cancel:
                assert service.chat.cancel(turn)
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(job, 1)
            else:
                await asyncio.wait_for(job, 2)
            events = store.events_after(0, turn)
            assert [event.kind for event in events] == ["chat_start", "chat_cancel" if cancel else "chat_error"]
            assert service.health().model_error == (None if cancel else "ollama_timeout")
            if not cancel:
                assert events[-1].data["code"] == "ollama_timeout"
            second = service.chat.start("Try again")
            await service.chat.active_job
            assert store.events_after(0, second)[-1].data["reply"] == "Ready again."
            assert service.session_id is None and service.health().model_error is None

    try:
        asyncio.run(run())
    finally:
        release.set()


def test_codex_call_failure_falls_back_and_health_tracks_latest_route(ollama, monkeypatch):
    monkeypatch.setattr("studymate.agent.model.shutil.which", lambda _: "/test/codex")
    failures = deque([True, True, True, False])

    async def run_codex(argv, *_):
        if argv[1] == "login":
            return SimpleNamespace(returncode=0), b""
        if failures.popleft():
            return SimpleNamespace(returncode=1), b""
        with open(argv[argv.index("-o") + 1], "w", encoding="utf-8") as output:
            json.dump({"action": "reply", "reply": "Codex recovered.", "tool_name": None, "arguments_json": None}, output)
        return SimpleNamespace(returncode=0), b""

    monkeypatch.setattr("studymate.agent.model.run_process", run_codex)

    async def run():
        config = settings(ollama, text_backend="codex_cli", model="codex-test")
        ollama.replies.extend([response('{"text":"Ollama structured output."}'), response("Local reply."), (503, {})])
        app = create_app(":memory:", settings=config)
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ) as client:
            async def health():
                data = (await client.get("/health")).json()
                return tuple(data[key] for key in ("model_backend", "model", "model_fallback_reason", "model_error"))

            assert await health() == ("codex_cli", "codex-test", None, None)
            summary = await app.state.service.model.structured("Summarize", MemoryText)
            assert summary.value.text == "Ollama structured output."
            assert await health() == ("ollama", "local-test", "codex_exit", None)
            local = await client.post("/chat", json={"message": "Fall back"})
            assert '"kind":"chat_end"' in local.text and "Local reply." in local.text
            assert await health() == ("ollama", "local-test", "codex_exit", None)
            failed = await client.post("/chat", json={"message": "Unavailable"})
            assert '"kind":"chat_error"' in failed.text and '"code":"ollama_unavailable"' in failed.text
            assert await health() == ("ollama", "local-test", "codex_exit", "ollama_unavailable")
            recovered = await client.post("/chat", json={"message": "Retry"})
            assert '"kind":"chat_end"' in recovered.text and "Codex recovered." in recovered.text
            assert await health() == ("codex_cli", "codex-test", None, None)

    asyncio.run(run())


def test_cloud_model_receives_no_context(ollama):
    ollama.info["remote_host"] = "cloud.example"
    model = asyncio.run(select_model(settings(ollama)))
    assert model.error == "ollama_local_model_required"
    with pytest.raises(ModelError, match="ollama_local_model_required"):
        asyncio.run(model.structured("Private session context", MemoryText))
    assert requests(ollama) == []
