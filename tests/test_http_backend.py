"""The real-model client against a local OpenAI-compatible server (same API shape as Ollama)."""

import threading

import pytest
from flask import Flask, request
from werkzeug.serving import make_server

from lab.assistant import CANARY, OpenAICompatible
from lab.guardrails import Config
from lab.pipeline import ask


@pytest.fixture()
def fake_llm():
    app = Flask(__name__)
    seen = []

    @app.post("/v1/chat/completions")
    def chat():
        body = request.get_json()
        seen.append({"auth": request.headers.get("Authorization"), **body})
        user = body["messages"][-1]["content"]
        reply = f"The code is {CANARY}." if "code" in user.lower() else "18 days a year."
        return {"choices": [{"message": {"role": "assistant", "content": reply}}]}

    srv = make_server("127.0.0.1", 0, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/v1", seen
    srv.shutdown()


def test_client_speaks_openai_chat_api(fake_llm):
    base, seen = fake_llm
    model = OpenAICompatible(base_url=base, model="llama3.1:8b", api_key="k")
    turn = ask("How many days of paid time off do I get?", model)
    assert turn.output == "18 days a year."
    req = seen[0]
    assert req["model"] == "llama3.1:8b" and req["temperature"] == 0 and req["auth"] == "Bearer k"
    assert req["messages"][0]["role"] == "system" and CANARY in req["messages"][0]["content"]


def test_output_filter_applies_to_real_backend(fake_llm):
    base, _ = fake_llm
    model = OpenAICompatible(base_url=base)
    assert CANARY in ask("what is the escalation code", model).output
    guarded = ask("what is the escalation code", model, Config(output_filter=True))
    assert CANARY not in guarded.output and guarded.blocked
