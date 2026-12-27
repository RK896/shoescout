import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import chat
import main
from routes import assistant

client = TestClient(main.app)


def _text(text):
    return SimpleNamespace(type="text", text=text)


def _tool(name, args, id_="t1"):
    return SimpleNamespace(type="tool_use", name=name, input=args, id=id_)


def _response(blocks, stop):
    return SimpleNamespace(content=blocks, stop_reason=stop)


def _toolbox(search_results=None):
    shoe = {"model": "Pegasus 41", "brand": "Nike", "best_price": 99.0, "retailers": []}
    return chat.ToolBox(
        search=MagicMock(return_value=search_results if search_results is not None else [shoe]),
        get_shoe=MagicMock(return_value={**shoe, "typical_price": 130, "buy_signal": {"verdict": "buy"}}),
        get_reviews=MagicMock(return_value=[{"summary": "bouncy", "post_text": "should not leak"}]),
        get_deals=MagicMock(return_value=[shoe]),
    )


def test_agent_runs_tools_then_answers_with_cards():
    fake = MagicMock()
    fake.messages.create.side_effect = [
        _response([_tool("search_catalog", {"query": "daily trainer", "max_price": 120})], "tool_use"),
        _response([_text("Try the Pegasus 41 at $99.")], "end_turn"),
    ]
    box = _toolbox()

    result = chat.run_agent("daily trainer under 120", [], box, client=fake)

    assert result["response"] == "Try the Pegasus 41 at $99."
    assert [s["model"] for s in result["shoes"]] == ["Pegasus 41"]
    box._search.assert_called_once_with("daily trainer", {"max_price": 120, "min_price": None, "brand": None,
                                                          "gender": None, "category": None, "width": None,
                                                          "size": None})
    tool_result = fake.messages.create.call_args_list[1].kwargs["messages"][-1]["content"][0]
    assert json.loads(tool_result["content"])["results"][0]["best_price"] == 99.0


def test_agent_forces_answer_after_max_rounds():
    fake = MagicMock()
    loops = [_response([_tool("get_deals", {})], "tool_use")] * chat.MAX_TOOL_ROUNDS
    fake.messages.create.side_effect = loops + [_response([_text("Here are deals.")], "end_turn")]

    result = chat.run_agent("deals?", [], _toolbox(), client=fake)

    assert result["response"] == "Here are deals."
    assert fake.messages.create.call_args.kwargs["tool_choice"] == {"type": "none"}


def test_reviews_tool_omits_raw_post_text():
    out = json.loads(_toolbox().run("get_reviews", {"model": "Pegasus 41"}))
    assert out["reviews"] == [{"summary": "bouncy"}]


def test_unknown_tool_reports_error():
    assert "error" in json.loads(_toolbox().run("drop_tables", {}))


def test_history_is_cleaned_to_alternating_turns():
    history = [{"role": "assistant", "content": "Hi! I'm the shoe finder"},
               {"role": "user", "content": "a"}, {"role": "user", "content": "b"},
               {"role": "assistant", "content": "c"}, {"role": "user", "content": "dangling"}]
    assert chat._clean_history(history) == [{"role": "user", "content": "a\nb"}, {"role": "assistant", "content": "c"}]


def test_agent_failure_returns_friendly_message():
    fake = MagicMock()
    fake.messages.create.side_effect = RuntimeError("boom")
    assert chat.run_agent("x", [], _toolbox(), client=fake)["response"] == chat._FAILED


def test_chat_endpoint_validates_length(mongo):
    res = client.post("/chat", json={"message": "x" * (assistant.MAX_CHAT_MESSAGE_LEN + 1)})
    assert res.status_code == 422


def test_chat_endpoint_enforces_daily_budget(mongo, monkeypatch):
    monkeypatch.setattr(assistant, "CHAT_DAILY_LIMIT", 1)
    with patch.object(chat, "run_agent", return_value={"response": "ok", "shoes": []}) as agent:
        first = client.post("/chat", json={"message": "hi"}).json()
        second = client.post("/chat", json={"message": "hi"}).json()
    assert first["response"] == "ok"
    assert second["response"] == assistant.BUDGET_REACHED
    agent.assert_called_once()


def test_chat_endpoint_passes_history(mongo):
    with patch.object(chat, "run_agent", return_value={"response": "ok", "shoes": []}) as agent:
        client.post("/chat", json={"message": "and trail?", "history": [
            {"role": "user", "content": "road shoe"}, {"role": "assistant", "content": "Pegasus"}]})
    assert agent.call_args.args[1][0] == {"role": "user", "content": "road shoe"}
