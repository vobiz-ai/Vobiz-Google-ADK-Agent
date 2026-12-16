"""Live smoke test: real Vobiz MCP Server, read-only tool, no model key needed.

Run it with: uv run pytest -m smoke

A scripted model stands in for Gemini, so this checks the ADK -> MCP -> Vobiz path
(process start, credentials, tool filter, tool call) without spending model quota.
It only calls get_account_balance.
"""

import json
import os
from collections.abc import AsyncGenerator

import pytest
from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from vobiz_agent import config

pytestmark = pytest.mark.smoke


class ScriptedLlm(BaseLlm):
    """Calls get_account_balance once, then echoes the tool result."""

    model: str = "scripted"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        last = llm_request.contents[-1].parts[0]
        if last.function_response:
            text = str(last.function_response.response)
            part = types.Part.from_text(text=text)
        else:
            part = types.Part.from_function_call(name="get_account_balance", args={})
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


@pytest.mark.skipif(
    bool(config.missing_credentials()), reason="VOBIZ_AUTH_ID / VOBIZ_AUTH_TOKEN not set"
)
async def test_balance_via_adk_runner():
    env = dict(os.environ, VOBIZ_ADK_TOOLS="get_account_balance")
    toolset = config.vobiz_toolset(env)
    tools = await toolset.get_tools()
    assert [t.name for t in tools] == ["get_account_balance"]

    agent = LlmAgent(name="smoke", model=ScriptedLlm(), tools=[toolset])
    runner = InMemoryRunner(agent=agent, app_name="smoke")
    session = await runner.session_service.create_session(app_name="smoke", user_id="smoke")
    responses = []
    try:
        async for event in runner.run_async(
            user_id="smoke",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part.from_text(text="balance?")]),
        ):
            responses.extend(event.get_function_responses())
    finally:
        await runner.close()

    assert len(responses) == 1
    response = responses[0].response
    assert not response.get("isError"), response
    text = response["content"][0]["text"]
    data = json.loads(text)
    assert data["ok"] is True
    assert "balance" in data["balances"][0]


class BalanceLlm(BaseLlm):
    """Phone stand-in: calls get_account_balance, then speaks the amount."""

    model: str = "scripted"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        last = llm_request.contents[-1].parts[0]
        if last.function_response:
            data = json.loads(last.function_response.response["content"][0]["text"])
            wallet = data["balances"][0]
            text = f"Your balance is {wallet['balance']} {wallet['currency']}."
            part = types.Part.from_text(text=text)
        else:
            part = types.Part.from_function_call(name="get_account_balance", args={})
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


@pytest.mark.skipif(
    bool(config.missing_credentials()), reason="VOBIZ_AUTH_ID / VOBIZ_AUTH_TOKEN not set"
)
def test_phone_turn_with_real_tools():
    import xml.etree.ElementTree as ET

    from fastapi.testclient import TestClient

    from vobiz_agent import phone

    s = phone.PhoneSettings(public_url="https://agent.example.com", signature="off")
    with TestClient(phone.create_app(s, model=BalanceLlm())) as client:
        data = {"CallUUID": "smoke-1", "From": "+10000000000", "Speech": "what is my balance"}
        root = ET.fromstring(client.post("/voice/turn", data=data).content)
    text = root.find("Gather/Speak").text
    assert text.startswith("Your balance is ") and text.endswith("."), text
