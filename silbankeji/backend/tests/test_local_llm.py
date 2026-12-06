"""The local-model path, tested against a real HTTP server that behaves like LM Studio."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import actions, demo_data, engine as engine_mod
from app.agent import Agent
from app.db import init_db, make_engine, make_session_factory
from app.llm_local import LocalLLM, LocalLLMError, clean_text, extract_text_tool_calls, normalize_base_url
from app.main import create_app
from app.models import User
from app.money_ops import balance, ensure_core, ensure_demo_pins
from app.seed import seed
from app.settings import Settings

KNOWN = {"create_transfer", "get_balance", "ping"}


class FakeLMStudio:
    """Scripted LM Studio. `script(body)` returns a message dict, or (status, text) for an error."""

    def __init__(self, script, models=("qwen2.5-7b-instruct", "text-embedding-nomic-embed-text-v1.5")):
        self.script = script
        self.models = list(models)
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # silence
                pass

            def _send(self, status, payload):
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path.endswith("/models"):
                    self._send(200, {"data": [{"id": m} for m in outer.models]})
                else:
                    self._send(404, {})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                result = outer.script(body)
                if isinstance(result, tuple):
                    self._send(result[0], {"error": result[1]})
                else:
                    self._send(200, {"model": body["model"], "choices": [{"index": 0, "finish_reason": "stop", "message": result}]})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def native_call(name, args, call_id="call_1"):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def say_text(text):
    return {"role": "assistant", "content": text}


@pytest.fixture()
def lm():
    servers: list[FakeLMStudio] = []

    def make(script, **kwargs):
        server = FakeLMStudio(script, **kwargs)
        servers.append(server)
        return server

    yield make
    for server in servers:
        server.close()


@pytest.fixture()
def session():
    engine = make_engine("sqlite://", shared_memory=True)
    init_db(engine)
    with make_session_factory(engine)() as db:
        seed(db)
        ensure_core(db)
        ensure_demo_pins(db)
        demo_data.seed_history(db)
        db.commit()
        yield db


def who(session, name) -> User:
    return session.scalar(select(User).where(User.display_name == name))


def settings_for(server, **extra) -> Settings:
    return Settings(llm_provider="lmstudio", lmstudio_base_url=server.url, lmstudio_timeout=20, **extra)


# ---------- parsing what small models write ----------


@pytest.mark.parametrize(
    "raw",
    [
        '<tool_call>{"name": "create_transfer", "arguments": {"recipient": "Hedi", "amount_millimes": 20000}}</tool_call>',
        '<tool_call>\n{"name": "create_transfer", "arguments": {"recipient": "Hedi", "amount_millimes": 20000}}\n',  # no closing tag
        '```json\n{"name": "create_transfer", "parameters": {"recipient": "Hedi", "amount_millimes": 20000}}\n```',
        '{"name": "create_transfer", "parameters": {"recipient": "Hedi", "amount_millimes": 20000}}',
        '<function=create_transfer>{"recipient": "Hedi", "amount_millimes": 20000}</function>',
        "<|python_tag|>{\"name\": \"create_transfer\", \"parameters\": {\"recipient\": \"Hedi\", \"amount_millimes\": 20000}}",
        "<tool_call>{'name': 'create_transfer', 'arguments': {'recipient': 'Hedi', 'amount_millimes': 20000,}}</tool_call>",  # single quotes, trailing comma
    ],
)
def test_tool_calls_written_as_text_are_understood(raw):
    calls, rest = extract_text_tool_calls(raw, KNOWN)
    assert [c.name for c in calls] == ["create_transfer"]
    assert calls[0].arguments == {"recipient": "Hedi", "amount_millimes": 20000}
    assert "tool_call" not in rest and "create_transfer" not in rest


def test_unknown_tool_names_are_ignored():
    assert extract_text_tool_calls('{"name": "delete_everything", "arguments": {}}', KNOWN)[0] == []
    assert extract_text_tool_calls("ab3ath 20 dinar", KNOWN)[0] == []


def test_reasoning_blocks_never_reach_the_person():
    assert clean_text("<think>he wants money</think>Bahi, tawa nchoufelek.") == "Bahi, tawa nchoufelek."
    assert clean_text("he wants money</think>Bahi.") == "Bahi."
    assert clean_text("Bahi.<think>unfinished") == "Bahi."
    assert clean_text("<|im_start|>Bahi<|im_end|>") == "Bahi"


def test_server_addresses_are_forgiven():
    assert normalize_base_url("localhost:1234") == "http://127.0.0.1:1234/v1"
    assert normalize_base_url("http://127.0.0.1:1234/") == "http://127.0.0.1:1234/v1"
    assert normalize_base_url("http://192.168.1.20:1234/v1") == "http://192.168.1.20:1234/v1"
    with pytest.raises(LocalLLMError):
        normalize_base_url("ftp://x")
    with pytest.raises(LocalLLMError):
        normalize_base_url("")


# ---------- the agent on a local model ----------


def test_local_model_proposes_and_the_dialect_comes_from_templates(session, lm):
    server = lm(lambda body: native_call("create_transfer", {"recipient": "Hedi", "amount_millimes": 20000}))
    fatma, before = who(session, "Fatma"), None
    before = balance(session, fatma, "live")
    reply = Agent(settings_for(server)).reply(session, fatma, "ab3ath 20 dinar l Hedi")
    assert reply.engine == "lmstudio" and reply.model == "qwen2.5-7b-instruct"
    assert len(reply.proposals) == 1 and reply.proposals[0]["amountMillimes"] == 20_000
    assert balance(session, fatma, "live") == before  # nothing moved
    assert reply.text.startswith("Bahi.") and "Confirmi" in reply.text
    assert len(server.requests) == 1  # one model call: the tool result already speaks Tunisian
    sent = server.requests[0]
    assert sent["messages"][0]["role"] == "system" and "Silbankeji" in sent["messages"][0]["content"]
    assert {t["function"]["name"] for t in sent["tools"]} >= {"create_transfer", "get_balance"}
    out = actions.confirm(session, fatma, reply.proposals[0]["id"])
    assert out.ok and balance(session, fatma, "live") < before


def test_a_model_that_confuses_dinars_and_millimes_is_corrected(session, lm):
    server = lm(lambda body: native_call("create_transfer", {"recipient": "Hedi", "amount_millimes": 20}))
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "ab3ath 20 dinar l Hedi")
    assert reply.proposals[0]["amountMillimes"] == 20_000
    assert reply.tool_calls[0]["args"]["amount_millimes"] == 20_000


def test_the_typed_amount_wins_over_a_wrong_model_amount(session, lm):
    server = lm(lambda body: native_call("create_transfer", {"recipient": "Hedi", "amount_millimes": 900000}))
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "ab3ath 20 dinar l Hedi")
    assert reply.proposals[0]["amountMillimes"] == 20_000


def test_tool_call_written_as_text_still_works(session, lm):
    server = lm(lambda body: say_text('<think>ok</think><tool_call>{"name": "get_balance", "arguments": {}}</tool_call>'))
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chhal 3andi")
    assert reply.engine == "lmstudio" and reply.cards[0]["type"] == "balance"
    assert reply.text.startswith("Tawa 3andek")


def test_small_talk_uses_the_model_words_cleaned(session, lm):
    server = lm(lambda body: say_text("<think>hmm</think>**Labes 3lik!** Ena hna dima.\n- chnowa t7eb"))
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chbik ya silbankeji kifech el 7al")
    assert reply.engine == "lmstudio"
    assert "<think>" not in reply.text and "*" not in reply.text and "\n" not in reply.text
    assert reply.text.startswith("Labes 3lik!")


def test_wrong_script_falls_back_to_the_rules(session, lm):
    server = lm(lambda body: say_text("أهلا وسهلا كيف يمكنني مساعدتك اليوم"))
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chbik ya sahbi kifech el 7al")
    assert reply.engine == "fallback" and "wrong script" in reply.engine_note
    assert reply.text  # the rules still answer


def test_model_that_invents_an_answer_without_a_tool_gets_overruled(session, lm):
    server = lm(lambda body: say_text("Bahi, ba3athet 20 dinar l Hedi. Solde jdid 100 DT."))
    fatma = who(session, "Fatma")
    before = balance(session, fatma, "live")
    reply = Agent(settings_for(server)).reply(session, fatma, "ab3ath 20 dinar l Hedi")
    assert reply.engine == "fallback" and "without calling a tool" in reply.engine_note
    assert len(reply.proposals) == 1 and balance(session, fatma, "live") == before
    assert "100 DT" not in reply.text


def test_server_down_falls_back_to_the_rules(session):
    settings = Settings(llm_provider="lmstudio", lmstudio_base_url="http://127.0.0.1:9/v1", lmstudio_timeout=5)
    reply = Agent(settings).reply(session, who(session, "Fatma"), "ab3ath 20 dinar l Hedi")
    assert reply.engine == "fallback" and "Cannot reach" in reply.engine_note
    assert len(reply.proposals) == 1


def test_templates_that_reject_tools_are_retried_in_a_plainer_shape(session, lm):
    def script(body):
        if "tools" in body:
            return (400, "Tools are not supported by this model's chat template")
        assert body["messages"][0]["role"] == "user"  # the system prompt was folded into the first user message
        assert "<tool_call>" in body["messages"][0]["content"]  # and the tools are described in words
        return say_text('<tool_call>{"name": "get_balance", "arguments": {}}</tool_call>')

    server = lm(script)
    reply = Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chhal 3andi")
    assert reply.engine == "lmstudio" and reply.cards[0]["type"] == "balance"
    assert len(server.requests) == 2 and "tools" in server.requests[0] and "tools" not in server.requests[1]


def test_hybrid_mode_answers_known_things_without_the_model(session, lm):
    server = lm(lambda body: say_text("Labes, ena hna."))
    agent = Agent(settings_for(server, agent_mode="hybrid"))
    fatma = who(session, "Fatma")
    reply = agent.reply(session, fatma, "chhal 3andi")
    assert reply.engine == "fallback" and server.requests == []
    reply = agent.reply(session, fatma, "ya silbankeji nheb nfahem 3lech el flous ghalyin")
    assert reply.engine == "lmstudio" and len(server.requests) == 1


def test_qwen3_gets_the_no_think_switch(session, lm):
    server = lm(lambda body: say_text("Labes."), models=("qwen3-8b",))
    Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chbik ya sahbi")
    assert server.requests[0]["messages"][-1]["content"].endswith("/no_think")


def test_cash_agent_tools_stay_role_filtered_for_local_models(session, lm):
    server = lm(lambda body: say_text("Labes."))
    Agent(settings_for(server)).reply(session, who(session, "Fatma"), "chbik ya sahbi")
    names = {t["function"]["name"] for t in server.requests[0]["tools"]}
    assert "cash_in" not in names and "create_transfer" in names


# ---------- probe and API ----------


def test_probe_reports_native_tool_calling(lm):
    server = lm(lambda body: native_call("ping", {"word": "hello"}))
    result = engine_mod.probe(Settings(), base_url=server.url)
    assert result["ok"] and result["toolCalling"] == "native"
    assert result["models"] == ["qwen2.5-7b-instruct"]  # the embedding model is not offered as a chat model
    assert result["model"] == "qwen2.5-7b-instruct"


def test_probe_reports_text_tool_calling_and_missing_tool_calling(lm):
    text_server = lm(lambda body: say_text('<tool_call>{"name": "ping", "arguments": {"word": "hello"}}</tool_call>'))
    assert engine_mod.probe(Settings(), base_url=text_server.url)["toolCalling"] == "text"
    chat_only = lm(lambda body: say_text("Hello!"))
    result = engine_mod.probe(Settings(), base_url=chat_only.url)
    assert result["toolCalling"] == "none" and "tool" in result["hint"]


def test_probe_explains_a_stopped_server():
    result = engine_mod.probe(Settings(), base_url="http://127.0.0.1:9/v1")
    assert not result["ok"] and "Cannot reach" in result["error"] and "LM Studio" in result["hint"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + (tmp_path / "engine.db").as_posix())
    monkeypatch.setenv("DEMO_HISTORY", "false")
    with TestClient(create_app(Settings())) as c:
        persona = c.get("/api/v1/personas").json()["personas"][0]["id"]
        c.headers["X-Persona-Id"] = persona
        yield c


def test_engine_settings_roundtrip_and_survive_a_restart(client, lm, tmp_path, monkeypatch):
    server = lm(lambda body: native_call("ping", {"word": "hello"}))
    assert client.get("/api/v1/engine").json()["effective"] == "rules"
    saved = client.put("/api/v1/engine", json={"provider": "lmstudio", "baseUrl": server.url.replace("127.0.0.1", "localhost"), "mode": "hybrid"}).json()
    assert saved["effective"] == "lmstudio" and saved["mode"] == "hybrid"
    assert saved["lmstudio"]["baseUrl"] == server.url  # localhost was rewritten to 127.0.0.1
    assert client.post("/api/v1/engine/test", json={}).json()["toolCalling"] == "native"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + (tmp_path / "engine.db").as_posix())
    with TestClient(create_app(Settings())) as again:
        assert again.get("/api/v1/engine", headers=client.headers).json()["effective"] == "lmstudio"


def test_engine_rejects_nonsense(client):
    assert client.put("/api/v1/engine", json={"provider": "skynet"}).status_code == 422
    assert client.put("/api/v1/engine", json={"baseUrl": "ftp://nope"}).status_code == 422


def test_chat_stream_over_a_local_model_reports_progress(client, lm):
    server = lm(lambda body: native_call("get_balance", {}))
    client.put("/api/v1/engine", json={"provider": "lmstudio", "baseUrl": server.url})
    with client.stream("POST", "/api/v1/chat/stream", json={"text": "chhal 3andi"}) as response:
        raw = "".join(response.iter_text())
    events = [line.removeprefix("event: ") for line in raw.splitlines() if line.startswith("event: ")]
    assert events[0] == "avatar" and "status" in events and events[-1] == "done"
    assert '"engine": "lmstudio"' in raw and "get_balance" in raw
    trace = client.get("/api/v1/me/trace").json()
    assert trace["engine"] == "lmstudio"
