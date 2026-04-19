from core.context import ContextManager, estimate_tokens


def test_estimate_tokens_basic():
    msgs = [{"role": "user", "content": "hello world"}]
    assert estimate_tokens(msgs) > 0


def test_trim_summarizes_large_tool_results():
    cm = ContextManager(limit=1000)
    msgs = [{"role": "user", "content": "go"}]
    for i in range(10):
        msgs.append({"role": "assistant", "content": f"turn {i}"})
        msgs.append({"role": "tool", "tool_use_id": f"t{i}", "content": "x" * 5000})
    trimmed, note = cm.trim(msgs)
    assert note
    assert len(trimmed) == len(msgs)
    # at least one tool message should be summarized in the head
    head = trimmed[:-6]
    assert any(
        isinstance(m.get("content"), str) and "summarized" in m["content"]
        for m in head if m["role"] == "tool"
    )
