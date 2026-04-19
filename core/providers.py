"""
Unified multi-provider LLM abstraction with streaming + normalized tool calling.

Supported providers:
  - anthropic         (native tool_use blocks)
  - openai            (function calling)
  - groq, openrouter, together, mistral, any OpenAI-compatible endpoint
  - gemini            (function_declarations)
  - ollama            (XML-tagged tool parsing for models without native tools)

Normalized message format used by the agent loop:

    {"role": "user" | "assistant" | "tool", "content": <str | list of parts>}

Parts:
    {"type": "text", "text": "..."}
    {"type": "tool_use", "id": "...", "name": "...", "input": {...}}
    {"type": "tool_result", "tool_use_id": "...", "content": "...", "is_error": bool}

Each provider translates to/from this format.

Stream events yielded by provider.stream():

    ("text", str)                               incremental text delta
    ("tool_call", {id, name, input})            complete tool call
    ("usage", {input_tokens, output_tokens})    usage info (may be partial)
    ("done", {stop_reason, assistant_message})  end of turn
    ("error", str)                              provider error
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Iterator


# ---------------------------------------------------------------------------
# Pricing table (USD per 1M tokens) — best-effort; "unknown" providers = $0
# ---------------------------------------------------------------------------

PRICING: dict[str, tuple[float, float]] = {
    # anthropic
    "claude-opus-4-7": (15.0, 75.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (0.8, 4.0),
    "claude-3-5-sonnet-20241022": (3.0, 15.0),
    "claude-3-5-haiku-20241022": (0.8, 4.0),
    # openai
    "gpt-4o": (2.5, 10.0),
    "gpt-4o-mini": (0.15, 0.6),
    "gpt-4-turbo": (10.0, 30.0),
    # groq (rough)
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "mixtral-8x7b-32768": (0.24, 0.24),
    # gemini
    "gemini-1.5-pro": (1.25, 5.0),
    "gemini-1.5-flash": (0.075, 0.30),
    "gemini-2.0-flash-exp": (0.0, 0.0),
}


def price_for(model: str, input_tokens: int, output_tokens: int) -> float:
    if model in PRICING:
        ip, op = PRICING[model]
    else:
        # partial match
        for k, v in PRICING.items():
            if model.startswith(k) or k in model:
                ip, op = v
                break
        else:
            return 0.0
    return (input_tokens / 1_000_000) * ip + (output_tokens / 1_000_000) * op


# ---------------------------------------------------------------------------
# Tool schema
# ---------------------------------------------------------------------------

@dataclass
class ToolSchema:
    """Provider-agnostic tool definition."""
    name: str
    description: str
    parameters: dict  # JSON Schema for the arguments


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class Provider:
    name: str = "base"

    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        self.model = model
        self.api_key = api_key
        self.base_url = base_url

    def stream(
        self,
        messages: list[dict],
        tools: list[ToolSchema],
        system: str,
        max_tokens: int = 4096,
    ) -> Iterator[tuple[str, Any]]:
        raise NotImplementedError

    def context_limit(self) -> int:
        return 128_000


# ---------------------------------------------------------------------------
# Anthropic
# ---------------------------------------------------------------------------

class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        super().__init__(model, api_key, base_url)
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key, base_url=base_url) if base_url \
            else anthropic.Anthropic(api_key=api_key)

    def context_limit(self) -> int:
        return 200_000

    def _to_anthropic_messages(self, messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            role = m["role"]
            content = m["content"]
            if role == "tool":
                # normalize to user message with tool_result block
                out.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": m["tool_use_id"],
                        "content": content if isinstance(content, str) else json.dumps(content),
                        "is_error": m.get("is_error", False),
                    }],
                })
                continue
            if isinstance(content, str):
                out.append({"role": role, "content": content})
            else:
                # list of parts — pass through, rewriting tool_use to Anthropic form
                parts = []
                for p in content:
                    if p["type"] == "text":
                        parts.append({"type": "text", "text": p["text"]})
                    elif p["type"] == "tool_use":
                        parts.append({
                            "type": "tool_use",
                            "id": p["id"],
                            "name": p["name"],
                            "input": p["input"],
                        })
                    elif p["type"] == "tool_result":
                        parts.append({
                            "type": "tool_result",
                            "tool_use_id": p["tool_use_id"],
                            "content": p["content"],
                            "is_error": p.get("is_error", False),
                        })
                out.append({"role": role, "content": parts})
        return out

    def stream(self, messages, tools, system, max_tokens=4096):
        api_tools = [
            {"name": t.name, "description": t.description, "input_schema": t.parameters}
            for t in tools
        ]
        anth_messages = self._to_anthropic_messages(messages)

        assistant_parts: list[dict] = []
        usage = {"input_tokens": 0, "output_tokens": 0}
        stop_reason = None

        try:
            with self.client.messages.stream(
                model=self.model,
                system=system,
                messages=anth_messages,
                tools=api_tools,
                max_tokens=max_tokens,
            ) as stream:
                current_tool: dict | None = None
                current_tool_json = ""
                current_text = ""

                for event in stream:
                    t = event.type
                    if t == "content_block_start":
                        block = event.content_block
                        if block.type == "tool_use":
                            current_tool = {"id": block.id, "name": block.name}
                            current_tool_json = ""
                        elif block.type == "text":
                            current_text = ""
                    elif t == "content_block_delta":
                        d = event.delta
                        if d.type == "text_delta":
                            current_text += d.text
                            yield ("text", d.text)
                        elif d.type == "input_json_delta":
                            current_tool_json += d.partial_json
                    elif t == "content_block_stop":
                        if current_tool is not None:
                            try:
                                inp = json.loads(current_tool_json) if current_tool_json else {}
                            except json.JSONDecodeError:
                                inp = {}
                            current_tool["input"] = inp
                            assistant_parts.append({
                                "type": "tool_use",
                                "id": current_tool["id"],
                                "name": current_tool["name"],
                                "input": inp,
                            })
                            yield ("tool_call", current_tool)
                            current_tool = None
                        elif current_text:
                            assistant_parts.append({"type": "text", "text": current_text})
                            current_text = ""
                    elif t == "message_delta":
                        if hasattr(event, "usage") and event.usage:
                            usage["output_tokens"] = event.usage.output_tokens
                        if hasattr(event.delta, "stop_reason"):
                            stop_reason = event.delta.stop_reason
                    elif t == "message_start":
                        if hasattr(event.message, "usage"):
                            usage["input_tokens"] = event.message.usage.input_tokens

                yield ("usage", usage)
                yield ("done", {
                    "stop_reason": stop_reason or "end_turn",
                    "assistant_message": {"role": "assistant", "content": assistant_parts},
                })
        except Exception as e:
            yield ("error", str(e))


# ---------------------------------------------------------------------------
# OpenAI-compatible (OpenAI, Groq, OpenRouter, Together, Mistral, ...)
# ---------------------------------------------------------------------------

class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        super().__init__(model, api_key, base_url)
        from openai import OpenAI
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self.client = OpenAI(**kwargs)

    def context_limit(self) -> int:
        return 128_000

    def _to_openai_messages(self, messages: list[dict], system: str) -> list[dict]:
        out = [{"role": "system", "content": system}]
        for m in messages:
            role = m["role"]
            content = m["content"]
            if role == "tool":
                c = content if isinstance(content, str) else json.dumps(content)
                out.append({
                    "role": "tool",
                    "tool_call_id": m["tool_use_id"],
                    "content": c,
                })
                continue
            if role == "assistant" and isinstance(content, list):
                text_parts = [p["text"] for p in content if p["type"] == "text"]
                tool_calls = [
                    {
                        "id": p["id"],
                        "type": "function",
                        "function": {
                            "name": p["name"],
                            "arguments": json.dumps(p["input"]),
                        },
                    }
                    for p in content if p["type"] == "tool_use"
                ]
                msg: dict = {"role": "assistant", "content": "\n".join(text_parts) or None}
                if tool_calls:
                    msg["tool_calls"] = tool_calls
                out.append(msg)
                continue
            if isinstance(content, list):
                content = "\n".join(p.get("text", "") for p in content if p.get("type") == "text")
            out.append({"role": role, "content": content})
        return out

    def stream(self, messages, tools, system, max_tokens=4096):
        api_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]
        oai_messages = self._to_openai_messages(messages, system)

        assistant_parts: list[dict] = []
        current_text = ""
        # accumulator: index -> {id, name, args_str}
        tool_accum: dict[int, dict] = {}
        usage = {"input_tokens": 0, "output_tokens": 0}
        stop_reason = None

        try:
            kwargs = dict(
                model=self.model,
                messages=oai_messages,
                max_tokens=max_tokens,
                stream=True,
                stream_options={"include_usage": True},
            )
            if api_tools:
                kwargs["tools"] = api_tools

            stream = self.client.chat.completions.create(**kwargs)

            for chunk in stream:
                if chunk.usage:
                    usage["input_tokens"] = chunk.usage.prompt_tokens or 0
                    usage["output_tokens"] = chunk.usage.completion_tokens or 0
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                delta = choice.delta
                if delta is None:
                    continue
                if delta.content:
                    current_text += delta.content
                    yield ("text", delta.content)
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index
                        acc = tool_accum.setdefault(idx, {"id": None, "name": "", "args": ""})
                        if tc.id:
                            acc["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                acc["name"] += tc.function.name
                            if tc.function.arguments:
                                acc["args"] += tc.function.arguments
                if choice.finish_reason:
                    stop_reason = choice.finish_reason

            if current_text:
                assistant_parts.append({"type": "text", "text": current_text})

            for _, acc in sorted(tool_accum.items()):
                try:
                    inp = json.loads(acc["args"]) if acc["args"] else {}
                except json.JSONDecodeError:
                    inp = {}
                tool_id = acc["id"] or f"call_{len(assistant_parts)}"
                assistant_parts.append({
                    "type": "tool_use",
                    "id": tool_id,
                    "name": acc["name"],
                    "input": inp,
                })
                yield ("tool_call", {"id": tool_id, "name": acc["name"], "input": inp})

            yield ("usage", usage)
            yield ("done", {
                "stop_reason": stop_reason or "stop",
                "assistant_message": {"role": "assistant", "content": assistant_parts},
            })
        except Exception as e:
            yield ("error", str(e))


# ---------------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------------

class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        super().__init__(model, api_key, base_url)
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        self.genai = genai

    def context_limit(self) -> int:
        return 1_000_000

    @staticmethod
    def _clean_schema(s: dict) -> dict:
        """Strip JSON-schema fields Gemini doesn't accept."""
        if not isinstance(s, dict):
            return s
        out = {}
        for k, v in s.items():
            if k in ("additionalProperties", "$schema", "default"):
                continue
            if k == "properties" and isinstance(v, dict):
                out[k] = {kk: GeminiProvider._clean_schema(vv) for kk, vv in v.items()}
            elif k == "items":
                out[k] = GeminiProvider._clean_schema(v)
            else:
                out[k] = v
        return out

    def _to_gemini_contents(self, messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            role = m["role"]
            content = m["content"]
            if role == "tool":
                out.append({
                    "role": "user",
                    "parts": [{
                        "function_response": {
                            "name": m.get("tool_name", "tool"),
                            "response": {"result": content if isinstance(content, str) else json.dumps(content)},
                        }
                    }],
                })
                continue
            grole = "model" if role == "assistant" else "user"
            if isinstance(content, str):
                out.append({"role": grole, "parts": [{"text": content}]})
            else:
                parts = []
                for p in content:
                    if p["type"] == "text":
                        parts.append({"text": p["text"]})
                    elif p["type"] == "tool_use":
                        parts.append({
                            "function_call": {"name": p["name"], "args": p["input"]}
                        })
                out.append({"role": grole, "parts": parts})
        return out

    def stream(self, messages, tools, system, max_tokens=4096):
        fn_decls = [
            {
                "name": t.name,
                "description": t.description,
                "parameters": self._clean_schema(t.parameters),
            }
            for t in tools
        ]
        model = self.genai.GenerativeModel(
            self.model,
            system_instruction=system,
            tools=[{"function_declarations": fn_decls}] if fn_decls else None,
        )
        contents = self._to_gemini_contents(messages)

        assistant_parts: list[dict] = []
        usage = {"input_tokens": 0, "output_tokens": 0}

        try:
            response = model.generate_content(
                contents,
                generation_config={"max_output_tokens": max_tokens},
                stream=True,
            )
            current_text = ""
            pending_calls: list[dict] = []

            for chunk in response:
                if not chunk.candidates:
                    continue
                cand = chunk.candidates[0]
                if not cand.content or not cand.content.parts:
                    continue
                for part in cand.content.parts:
                    if hasattr(part, "text") and part.text:
                        current_text += part.text
                        yield ("text", part.text)
                    if hasattr(part, "function_call") and part.function_call and part.function_call.name:
                        fc = part.function_call
                        args = dict(fc.args) if fc.args else {}
                        tool_id = f"call_{len(pending_calls)}"
                        pending_calls.append({"id": tool_id, "name": fc.name, "input": args})

            if hasattr(response, "usage_metadata") and response.usage_metadata:
                usage["input_tokens"] = response.usage_metadata.prompt_token_count or 0
                usage["output_tokens"] = response.usage_metadata.candidates_token_count or 0

            if current_text:
                assistant_parts.append({"type": "text", "text": current_text})
            for c in pending_calls:
                assistant_parts.append({"type": "tool_use", **c})
                yield ("tool_call", c)

            yield ("usage", usage)
            yield ("done", {
                "stop_reason": "tool_use" if pending_calls else "end_turn",
                "assistant_message": {"role": "assistant", "content": assistant_parts},
            })
        except Exception as e:
            yield ("error", str(e))


# ---------------------------------------------------------------------------
# Ollama (XML-tagged tool calling for models without native tool support)
# ---------------------------------------------------------------------------

TOOL_XML_SYSTEM_APPENDIX = """

You have access to tools. To call a tool, emit a block of this exact form,
and nothing else for that tool call:

<tool_call>
<name>TOOL_NAME</name>
<arguments>{"arg1": "value1", "arg2": "value2"}</arguments>
</tool_call>

You may emit multiple tool_call blocks in one turn. After tool results are
returned, continue reasoning. Only call tools from the list below.

Available tools:
{TOOL_LIST}
"""

_TOOL_CALL_RE = re.compile(
    r"<tool_call>\s*<name>(.*?)</name>\s*<arguments>(.*?)</arguments>\s*</tool_call>",
    re.DOTALL,
)


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        super().__init__(model, api_key, base_url or "http://localhost:11434")

    def context_limit(self) -> int:
        return 32_000

    def _format_messages(self, messages: list[dict], system: str, tools: list[ToolSchema]) -> list[dict]:
        tool_desc_lines = []
        for t in tools:
            tool_desc_lines.append(f"- {t.name}: {t.description}")
            tool_desc_lines.append(f"  args schema: {json.dumps(t.parameters)}")
        full_system = system + TOOL_XML_SYSTEM_APPENDIX.replace(
            "{TOOL_LIST}", "\n".join(tool_desc_lines)
        ) if tools else system

        out = [{"role": "system", "content": full_system}]
        for m in messages:
            role = m["role"]
            content = m["content"]
            if role == "tool":
                c = content if isinstance(content, str) else json.dumps(content)
                out.append({
                    "role": "user",
                    "content": f"<tool_result id=\"{m['tool_use_id']}\">\n{c}\n</tool_result>",
                })
                continue
            if isinstance(content, list):
                pieces = []
                for p in content:
                    if p["type"] == "text":
                        pieces.append(p["text"])
                    elif p["type"] == "tool_use":
                        pieces.append(
                            f"<tool_call>\n<name>{p['name']}</name>\n"
                            f"<arguments>{json.dumps(p['input'])}</arguments>\n</tool_call>"
                        )
                content = "\n".join(pieces)
            out.append({"role": role, "content": content})
        return out

    def stream(self, messages, tools, system, max_tokens=4096):
        import requests

        ollama_messages = self._format_messages(messages, system, tools)
        url = self.base_url.rstrip("/") + "/api/chat"

        assistant_parts: list[dict] = []
        full_text = ""
        usage = {"input_tokens": 0, "output_tokens": 0}

        try:
            with requests.post(
                url,
                json={
                    "model": self.model,
                    "messages": ollama_messages,
                    "stream": True,
                    "options": {"num_predict": max_tokens},
                },
                stream=True,
                timeout=600,
            ) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line.decode("utf-8"))
                    if "message" in data and data["message"].get("content"):
                        chunk = data["message"]["content"]
                        full_text += chunk
                        yield ("text", chunk)
                    if data.get("done"):
                        usage["input_tokens"] = data.get("prompt_eval_count", 0)
                        usage["output_tokens"] = data.get("eval_count", 0)

            # parse tool calls out of full_text
            tool_calls = []
            cleaned = full_text
            for i, m in enumerate(_TOOL_CALL_RE.finditer(full_text)):
                name = m.group(1).strip()
                args_raw = m.group(2).strip()
                try:
                    inp = json.loads(args_raw)
                except json.JSONDecodeError:
                    inp = {}
                tc = {"id": f"call_{i}", "name": name, "input": inp}
                tool_calls.append(tc)
                cleaned = cleaned.replace(m.group(0), "")

            cleaned = cleaned.strip()
            if cleaned:
                assistant_parts.append({"type": "text", "text": cleaned})
            for tc in tool_calls:
                assistant_parts.append({"type": "tool_use", **tc})
                yield ("tool_call", tc)

            yield ("usage", usage)
            yield ("done", {
                "stop_reason": "tool_use" if tool_calls else "end_turn",
                "assistant_message": {"role": "assistant", "content": assistant_parts},
            })
        except Exception as e:
            yield ("error", str(e))


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

OPENAI_COMPAT_DEFAULTS = {
    "openai": None,
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "together": "https://api.together.xyz/v1",
    "mistral": "https://api.mistral.ai/v1",
    "deepseek": "https://api.deepseek.com/v1",
}


def make_provider(provider_name: str, model: str, api_key: str | None, base_url: str | None = None) -> Provider:
    name = provider_name.lower().strip()
    if name == "anthropic":
        return AnthropicProvider(model, api_key, base_url)
    if name == "gemini" or name == "google":
        return GeminiProvider(model, api_key, base_url)
    if name == "ollama":
        return OllamaProvider(model, api_key, base_url)
    if name in OPENAI_COMPAT_DEFAULTS:
        default_base = OPENAI_COMPAT_DEFAULTS[name]
        return OpenAIProvider(model, api_key, base_url or default_base)
    # fallback: treat as OpenAI-compatible
    return OpenAIProvider(model, api_key, base_url)
