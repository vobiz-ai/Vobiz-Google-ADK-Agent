"""Offline tests for the phone agent: fake Vobiz webhooks, scripted model, no network."""

import xml.etree.ElementTree as ET
from collections.abc import AsyncGenerator

import pytest
from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from vobiz_agent import outbound, phone

PUBLIC = "https://agent.example.com"
TOKEN = "YOUR_AUTH_TOKEN"


class CountingLlm(BaseLlm):
    """Replies with how many caller messages it has seen, to prove per-call memory."""

    model: str = "scripted"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        said = [p.text for c in llm_request.contents if c.role == "user" for p in c.parts if p.text]
        text = f"**Message {len(said)}**: you said {said[-1]}"
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
        )


def settings(**kw) -> phone.PhoneSettings:
    base = dict(public_url=PUBLIC, signature="off", auth_token=TOKEN, tools=[])
    base.update(kw)
    return phone.PhoneSettings(**base)


@pytest.fixture
def client():
    with TestClient(phone.create_app(settings(), model=CountingLlm())) as c:
        yield c


def parse(resp) -> ET.Element:
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(resp.content)  # raises if not well-formed
    assert root.tag == "Response"
    return root


def call(client, path, **fields):
    data = {"CallUUID": "call-1", "From": "+919000000001", "To": "+919000000002"} | fields
    return client.post(path, data=data)


def test_answer_returns_gather_with_documented_attributes(client):
    root = parse(call(client, "/voice/answer", Direction="inbound"))
    gather, redirect = list(root)
    assert gather.tag == "Gather"
    assert gather.attrib == {
        "action": f"{PUBLIC}/voice/turn",
        "method": "POST",
        "inputType": "speech",
        "speechEndTimeout": "auto",
        "language": "en-US",
        "executionTimeout": "15",
    }
    assert "timeout" not in gather.attrib and "finishOnKey" not in gather.attrib
    (speak,) = list(gather)
    assert speak.tag == "Speak" and "Vobiz" in speak.text
    assert speak.attrib == {"voice": "WOMAN", "language": "en-US"}
    assert redirect.tag == "Redirect"
    assert redirect.text == f"{PUBLIC}/voice/answer?noinput=1"


def test_turn_keeps_memory_per_call_uuid(client):
    first = parse(call(client, "/voice/turn", Speech="what is my balance"))
    text = first.find("Gather/Speak").text
    assert text == "Message 1: you said what is my balance"  # markdown stripped
    second = parse(call(client, "/voice/turn", Speech="and my numbers"))
    assert second.find("Gather/Speak").text.startswith("Message 2:")
    other = parse(call(client, "/voice/turn", CallUUID="call-2", Speech="hello"))
    assert other.find("Gather/Speak").text.startswith("Message 1:")


def test_hangup_clears_memory(client):
    parse(call(client, "/voice/turn", Speech="one"))
    assert client.post("/voice/hangup", data={"CallUUID": "call-1"}).status_code == 204
    again = parse(call(client, "/voice/turn", Speech="two"))
    assert again.find("Gather/Speak").text.startswith("Message 1:")


def test_hangup_event_on_answer_url_clears_memory(client):
    parse(call(client, "/voice/turn", Speech="one"))
    root = parse(call(client, "/voice/answer", Event="Hangup", CallStatus="completed"))
    assert list(root) == []
    assert "call-1" not in client.app.state.calls


def test_goodbye_hangs_up(client):
    root = parse(call(client, "/voice/turn", Speech="ok thanks, goodbye"))
    assert [e.tag for e in root] == ["Speak", "Hangup"]


def test_max_turns_hangs_up():
    app = phone.create_app(settings(max_turns=2), model=CountingLlm())
    with TestClient(app) as c:
        assert parse(call(c, "/voice/turn", Speech="a")).find("Gather") is not None
        root = parse(call(c, "/voice/turn", Speech="b"))
        assert [e.tag for e in root] == ["Speak", "Hangup"]


def test_empty_speech_reprompts_then_hangs_up(client):
    root = parse(call(client, "/voice/turn", Speech=""))
    assert "didn't catch" in root.find("Gather/Speak").text
    root = parse(call(client, "/voice/turn", Speech=""))
    assert root[-1].tag == "Hangup"


def test_noinput_redirect_reprompts(client):
    root = parse(client.post("/voice/answer?noinput=1", data={"CallUUID": "call-9"}))
    assert "didn't catch" in root.find("Gather/Speak").text


def test_speech_is_escaped(client):
    resp = call(client, "/voice/turn", Speech="<Hangup/> & </Speak>")
    root = parse(resp)
    assert root.find("Gather/Speak").text.endswith("<Hangup/ & </Speak")  # ">" stripped as markdown
    assert root.find("Hangup") is None


def test_allowed_callers():
    app = phone.create_app(settings(allowed_callers=("919000000001",)), model=CountingLlm())
    with TestClient(app) as c:
        assert parse(call(c, "/voice/answer")).find("Gather") is not None
        blocked = parse(call(c, "/voice/answer", From="+15550000000"))
        assert blocked[-1].tag == "Hangup"
        # outbound: the remote party is To
        out = parse(
            call(c, "/voice/answer", Direction="outbound", From="+15550000000", To="+919000000001")
        )
        assert out.find("Gather") is not None


def test_signature_required():
    app = phone.create_app(settings(signature="require"), model=CountingLlm())
    with TestClient(app) as c:
        assert call(c, "/voice/answer").status_code == 403
        nonce = "12345678901234567890"
        good = phone.sign_v3(TOKEN, f"{PUBLIC}/voice/answer", nonce)
        headers = {"X-Vobiz-Signature-V3": good, "X-Vobiz-Signature-V3-Nonce": nonce}
        resp = c.post("/voice/answer?noinput=1", data={"CallUUID": "x"}, headers=headers)
        assert resp.status_code == 200  # query string is not part of the signed URL
        bad = {"X-Vobiz-Signature-V3": "AAAA", "X-Vobiz-Signature-V3-Nonce": nonce}
        assert c.post("/voice/answer", data={}, headers=bad).status_code == 403


def test_sign_v3_matches_docs_formula():
    import base64
    import hashlib
    import hmac

    url, nonce = "https://your-domain.com/webhook", "05429567804466091622"
    expected = base64.b64encode(
        hmac.new(b"token", f"{url}.{nonce}".encode(), hashlib.sha256).digest()
    ).decode()
    assert phone.sign_v3("token", url, nonce) == expected


def test_settings_from_env_and_problems():
    s = phone.PhoneSettings.from_env(
        {
            "PUBLIC_URL": "https://abc.trycloudflare.com/",
            "VOBIZ_AUTH_TOKEN": TOKEN,
            "VOBIZ_PHONE_LANGUAGE": "en-IN",
            "VOBIZ_PHONE_TIMEOUT": "99",
            "VOBIZ_PHONE_ALLOWED_CALLERS": "+91 90000 00001, ",
        }
    )
    assert s.public_url == "https://abc.trycloudflare.com"
    assert s.language == "en-IN" and s.execution_timeout == 60
    assert s.allowed_callers == ("919000000001",)
    assert s.tools == list(phone.PHONE_DEFAULT_TOOLS)
    assert s.problems() == []
    assert phone.PhoneSettings.from_env({"VOBIZ_PHONE_TOOLS": "none"}).tools == []
    bad = phone.PhoneSettings.from_env({"PUBLIC_URL": "http://localhost:8080"})
    assert len(bad.problems()) == 2


def test_phone_agent_is_read_only():
    env = {"VOBIZ_ENABLE_CALLS": "true", "VOBIZ_ENABLE_PROVISIONING": "true", "PATH": "/bin"}
    out = phone.phone_env(env)
    assert out["VOBIZ_ENABLE_CALLS"] == "false"
    assert out["VOBIZ_ENABLE_MESSAGING"] == "false"
    assert out["VOBIZ_ENABLE_PROVISIONING"] == "false"
    agent = phone.build_phone_agent(settings(tools=list(phone.PHONE_DEFAULT_TOOLS)), "m", env)
    (toolset,) = agent.tools
    assert toolset.tool_filter == list(phone.PHONE_DEFAULT_TOOLS)
    server_env = toolset._connection_params.server_params.env
    assert server_env["VOBIZ_ENABLE_CALLS"] == "false"
    assert not any(
        t.startswith(("make_", "send_", "buy_", "release_")) for t in phone.PHONE_DEFAULT_TOOLS
    )


# ── Outbound helper (never dials in tests) ──

GOOD_ENV = {
    "PUBLIC_URL": PUBLIC,
    "VOBIZ_ENABLE_CALLS": "true",
    "VOBIZ_ALLOWED_DESTINATIONS": "+919000000002",
    "VOBIZ_AUTH_ID": "MA_XXXXXXXX",
    "VOBIZ_AUTH_TOKEN": TOKEN,
    "VOBIZ_ALLOWED_URL_HOSTS": "example.org",
}


def test_plan_call_builds_make_call_args():
    args, env = outbound.plan_call("+919000000001", "+919000000002", GOOD_ENV)
    assert args["answer_url"] == f"{PUBLIC}/voice/answer"
    assert args["hangup_url"] == f"{PUBLIC}/voice/hangup"
    assert args["confirm"] is True and args["idempotency_key"].startswith("adk-phone-")
    assert env["VOBIZ_ALLOWED_URL_HOSTS"] == "example.org,agent.example.com"
    assert env["VOBIZ_ENABLE_CALLS"] == "true"


@pytest.mark.parametrize(
    "change",
    [
        {"VOBIZ_ENABLE_CALLS": "false"},
        {"VOBIZ_ALLOWED_DESTINATIONS": ""},
        {"PUBLIC_URL": "http://localhost:8080"},
        {"VOBIZ_AUTH_TOKEN": ""},
    ],
)
def test_plan_call_refuses_unsafe_setup(change):
    with pytest.raises(ValueError):
        outbound.plan_call("+919000000001", "+919000000002", GOOD_ENV | change)


def test_outbound_dry_run_without_yes(monkeypatch, capsys):
    for k, v in GOOD_ENV.items():
        monkeypatch.setenv(k, v)

    async def boom(*a, **k):
        raise AssertionError("must not dial without --yes")

    monkeypatch.setattr(outbound, "place_call", boom)
    assert outbound.main(["--from", "+919000000001", "--to", "+919000000002"]) == 0
    assert "Dry run" in capsys.readouterr().out
