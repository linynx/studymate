"""Shared Ollama transport and the StudyMate text provider."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
import json
from time import monotonic

import httpx
from pydantic import BaseModel, ValidationError

from .model import Call, DialogueInput, DialogueOutput, ModelError
from .service_types import ServiceSettings
from .storage import encode


class OllamaClient:
    def __init__(self, url, model, *, transport=None):
        self.url, self.model, self.transport = url, model, transport

    def client(self, timeout):
        return httpx.AsyncClient(base_url=self.url, timeout=timeout, trust_env=False, transport=self.transport)

    def chat_payload(self, messages, *, stream, tools=None):
        payload = {
            "model": self.model, "stream": stream, "think": False,
            "options": {"temperature": 0}, "messages": messages,
        }
        if tools is not None:
            payload["tools"] = tools
        return payload

    async def require_local(self, *, tools=False):
        try:
            async with self.client(5) as client:
                reply = (await client.post("/api/show", json={"model": self.model})).raise_for_status().json()
                if reply.get("remote_host") or reply.get("remote_model"):
                    raise ModelError("ollama_local_model_required")
                if tools and "tools" not in reply.get("capabilities", ()):
                    raise ModelError("ollama_tools_unsupported")
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, TypeError, AttributeError):
            raise ModelError("ollama_unavailable") from None

    async def complete(self, messages, *, tools=None, output_schema=None):
        payload = self.chat_payload(messages, stream=False, tools=tools)
        if output_schema is not None:
            payload["format"] = output_schema
        try:
            # The text provider applies a deadline to the entire call.
            async with self.client(None) as client:
                response = (await client.post("/api/chat", json=payload)).raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            raise ModelError("ollama_unavailable") from None
        try:
            reply = response.json()
            if reply.get("error"):
                raise ModelError("ollama_generation_failed")
            message = reply["message"]
            if reply.get("done") is True and isinstance(message, dict):
                return message
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
        raise ModelError("ollama_invalid_output")


def tool_call(name, arguments):
    return {"type": "function", "function": {"name": name, "arguments": arguments}}


def tool_parameters(schema: dict) -> dict:
    definitions = schema.get("$defs", {})
    properties = {}
    for name, field in schema["properties"].items():
        reference = field.get("$ref", "").removeprefix("#/$defs/")
        # Ollama's tool parser reads the type on the parameter itself.
        properties[name] = definitions.get(reference, {}) | field
    return schema | {"properties": properties}


def dialogue_messages(request: DialogueInput) -> list[dict]:
    instructions = request.instructions + (
        "\n需要工具时，每次只调用一个。对象类型参数直接传 JSON 对象。"
        "\n已经有工具结果时据此继续，不要重复已完成的操作。只有工具确认成功才能说操作已完成。"
        "画像工具的 status 为 accepted 才代表已保存，有 error 或 status 为 rejected 时，修正后重试或如实说明失败。"
        "\n最终回复使用用户的语言，直接给出文字。用户消息开头的 chat 编号可作为画像依据。"
    )
    if request.summary:
        instructions += f"\n较早的对话摘要：{encode(request.summary)}"
    messages = [{"role": "system", "content": instructions}]
    for turn in request.recent:
        messages.extend((
            {"role": "user", "content": f"chat:{turn['turn_id']}\n{turn['user_message']}"},
            {"role": "assistant", "content": turn["reply"]},
        ))
    messages.append({"role": "user", "content": f"chat:{request.turn}\n{request.message}"})
    for step in request.steps:
        try:
            arguments = json.loads(step["arguments_json"])
        except ValueError:
            arguments = None
        name = step["name"]
        messages.extend((
            {"role": "assistant", "content": "", "tool_calls": [tool_call(
                name, arguments if isinstance(arguments, dict) else {},
            )]},
            {"role": "tool", "tool_name": name, "content": encode(step["result"])},
        ))
    return messages


def dialogue_output(message: dict) -> DialogueOutput:
    calls = message.get("tool_calls")
    if calls:
        function = calls[0]["function"]
        return DialogueOutput(
            action="tool", tool_name=function["name"], arguments_json=encode(function["arguments"]), reply=None,
        )
    return DialogueOutput(action="reply", tool_name=None, arguments_json=None, reply=message.get("content"))


class OllamaProvider:
    backend = "ollama"

    def __init__(self, settings: ServiceSettings):
        self.name = settings.text_ollama_model or settings.voice_llm_model
        self.client = OllamaClient(settings.text_ollama_url or settings.voice_llm_url, self.name)
        self.timeout = settings.model_timeout_seconds
        self.fallback_reason: str | None = None
        self.error: str | None = None

    async def probe(self) -> None:
        try:
            async with asyncio.timeout(min(5, self.timeout)):
                await self.client.require_local()
        except TimeoutError:
            self.error = "ollama_timeout"
        except ModelError as error:
            self.error = error.code
        else:
            self.error = None

    async def request[T: BaseModel](
        self, messages: list[dict], parse: Callable[[dict], T], *, tools=None, output_schema=None,
    ) -> Call[T]:
        started = monotonic()
        try:
            async with asyncio.timeout(self.timeout):
                await self.client.require_local(tools=tools is not None)
                message = await self.client.complete(messages, tools=tools, output_schema=output_schema)
                value = parse(message)
        except TimeoutError:
            self.error = "ollama_timeout"
        except ModelError as error:
            self.error = error.code
        except (KeyError, TypeError, ValidationError):
            self.error = "ollama_invalid_output"
        else:
            self.error = None
            return Call(value, round((monotonic() - started) * 1000))
        raise ModelError(self.error, elapsed_ms=round((monotonic() - started) * 1000)) from None

    async def dialogue(self, request: DialogueInput) -> AsyncGenerator[Call[DialogueOutput], None]:
        tools = [{"type": "function", "function": {
            "name": spec["name"], "description": spec["description"], "parameters": tool_parameters(spec["arguments"]),
        }} for spec in request.tools]
        yield await self.request(dialogue_messages(request), dialogue_output, tools=tools)

    async def structured[T: BaseModel](self, prompt: str, schema: type[T]) -> Call[T]:
        return await self.request(
            [{"role": "user", "content": prompt}],
            lambda message: schema.model_validate_json(message["content"]),
            output_schema=schema.model_json_schema(),
        )
