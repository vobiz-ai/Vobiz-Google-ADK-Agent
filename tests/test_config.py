"""Offline tests: no credentials, no network, no Node.js, no model key."""

import importlib

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)

from vobiz_agent import config

WRITE_TOOLS = {
    "make_call",
    "send_message",
    "buy_phone_number",
    "release_phone_number",
    "transfer_call",
    "end_call",
    "create_sip_trunk",
    "delete_sip_trunk",
    "update_phone_number",
}


def test_default_filter_is_read_only():
    tools = config.tool_filter({})
    assert tools == list(config.DEFAULT_TOOLS)
    assert "get_account_balance" in tools
    assert not WRITE_TOOLS & set(tools)
    assert all(t.startswith(("get_", "list_", "search_")) for t in tools)


def test_filter_all_and_custom():
    assert config.tool_filter({"VOBIZ_ADK_TOOLS": "all"}) is None
    assert config.tool_filter({"VOBIZ_ADK_TOOLS": "ALL"}) is None
    assert config.tool_filter({"VOBIZ_ADK_TOOLS": " make_call, get_call_status ,,make_call"}) == [
        "make_call",
        "get_call_status",
    ]
    assert config.tool_filter({"VOBIZ_ADK_TOOLS": "   "}) == list(config.DEFAULT_TOOLS)


def test_model_name():
    assert config.model_name({}) == config.DEFAULT_MODEL
    assert config.model_name({"VOBIZ_ADK_MODEL": "gemini-2.5-pro"}) == "gemini-2.5-pro"


def test_server_env_forwards_vobiz_vars_only():
    env = {
        "PATH": "/usr/bin",
        "HOME": "/home/me",
        "VOBIZ_AUTH_ID": "MA_XXXXXXXX",
        "VOBIZ_AUTH_TOKEN": "YOUR_AUTH_TOKEN",
        "VOBIZ_ENABLE_CALLS": "false",
        "VOBIZ_ADK_TOOLS": "all",
        "VOBIZ_ADK_MODEL": "x",
        "GOOGLE_API_KEY": "not-for-the-server",
        "UNRELATED": "1",
    }
    out = config.server_env(env)
    assert out == {
        "PATH": "/usr/bin",
        "HOME": "/home/me",
        "VOBIZ_AUTH_ID": "MA_XXXXXXXX",
        "VOBIZ_AUTH_TOKEN": "YOUR_AUTH_TOKEN",
        "VOBIZ_ENABLE_CALLS": "false",
    }


def test_missing_credentials():
    assert config.missing_credentials({}) == ["VOBIZ_AUTH_ID", "VOBIZ_AUTH_TOKEN"]
    assert config.missing_credentials({"VOBIZ_AUTH_ID": "MA_X", "VOBIZ_AUTH_TOKEN": " "}) == [
        "VOBIZ_AUTH_TOKEN"
    ]
    assert config.missing_credentials({"VOBIZ_AUTH_ID": "MA_X", "VOBIZ_AUTH_TOKEN": "t"}) == []


def test_stdio_connection_runs_pinned_package():
    params = config.connection_params({"VOBIZ_AUTH_ID": "MA_XXXXXXXX"})
    assert isinstance(params, StdioConnectionParams)
    assert params.server_params.command == "npx"
    assert params.server_params.args == ["-y", config.VOBIZ_MCP_PACKAGE]
    assert "@" in config.VOBIZ_MCP_PACKAGE.removeprefix("@")  # version is pinned
    assert params.server_params.env["VOBIZ_AUTH_ID"] == "MA_XXXXXXXX"
    assert params.timeout == 60


def test_http_connection_when_url_set():
    url = "http://localhost:3000/mcp/" + "s" * 32
    params = config.connection_params({"VOBIZ_MCP_URL": url, "VOBIZ_MCP_TIMEOUT": "20"})
    assert isinstance(params, StreamableHTTPConnectionParams)
    assert params.url == url
    assert params.timeout == 20


def test_toolset_uses_filter():
    toolset = config.vobiz_toolset({"VOBIZ_ADK_TOOLS": "get_account_balance"})
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == ["get_account_balance"]


def test_root_agent_constructs(monkeypatch):
    monkeypatch.setenv("VOBIZ_ADK_MODEL", "gemini-test-model")
    monkeypatch.delenv("VOBIZ_ADK_TOOLS", raising=False)
    import vobiz_agent.agent as agent_module

    agent_module = importlib.reload(agent_module)
    agent = agent_module.root_agent
    assert isinstance(agent, LlmAgent)
    assert agent.name == "vobiz_agent"
    assert agent.model == "gemini-test-model"
    assert "billed" in agent.instruction
    (toolset,) = agent.tools
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == list(config.DEFAULT_TOOLS)
