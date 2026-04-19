"""
Context window manager.

Tracks approximate token usage and summarizes old tool results when the
conversation approaches the model's context limit.

Token estimation: uses tiktoken if available, otherwise a ~4 chars/token
heuristic. Good enough for budgeting.
"""

from __future__ import annotations

import json
from typing import Any

try:
    import tiktoken
    _ENC = tiktoken.get_encoding("cl100k_base")
    def _count(s: str) -> int:
        return len(_ENC.encode(s))
except Exception:
    def _count(s: str) -> int:
        return max(1, len(s) // 4)


def estimate_tokens(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        c = m.get("content", "")
        if isinstance(c, str):
            total += _count(c)
        else:
            for p in c:
                total += _count(json.dumps(p))
    return total


class ContextManager:
    def __init__(self, limit: int):
        self.limit = limit  # model context window
        self.soft_limit = int(limit * 0.80)

    def needs_trim(self, messages: list[dict]) -> bool:
        return estimate_tokens(messages) > self.soft_limit

    def trim(self, messages: list[dict]) -> tuple[list[dict], str]:
        """
        Summarize older tool_result blocks to reclaim space.
        Keeps: system (handled by caller), first user msg, last N turns fully,
               earlier turns with tool_result bodies replaced by a short note.

        Returns (new_messages, human_readable_note).
        """
        if len(messages) < 6:
            return messages, ""

        keep_tail = 6  # keep last 6 messages verbatim
        head = messages[: -keep_tail]
        tail = messages[-keep_tail:]

        trimmed_head: list[dict] = []
        replaced = 0
        for m in head:
            if m["role"] == "tool":
                content = m.get("content", "")
                original_len = len(content) if isinstance(content, str) else len(json.dumps(content))
                if original_len > 400:
                    m = dict(m)
                    m["content"] = f"[summarized: {original_len} chars of tool output elided]"
                    replaced += 1
            elif m["role"] == "assistant" and isinstance(m.get("content"), list):
                new_parts = []
                for p in m["content"]:
                    if p["type"] == "text" and len(p.get("text", "")) > 1500:
                        new_parts.append({"type": "text", "text": p["text"][:400] + " [...summarized...]"})
                    else:
                        new_parts.append(p)
                m = dict(m)
                m["content"] = new_parts
            trimmed_head.append(m)

        note = f"context manager: summarized {replaced} old tool result(s) to stay under the window"
        return trimmed_head + tail, note
