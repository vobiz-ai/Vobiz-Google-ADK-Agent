"""Configuration for the Vobiz ADK agent.

Everything here is plain Python driven by environment variables, so it can be
tested offline without credentials, Node.js or a model key.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from mcp import StdioServerParameters

# Pinned Vobiz MCP Server release. Bump it deliberately after reading the changelog.
VOBIZ_MCP_PACKAGE = "@vobiz/mcp@1.4.3"

# ADK's own default Gemini model in google-adk 2.16. Override with VOBIZ_ADK_MODEL.
DEFAULT_MODEL = "gemini-3.5-flash"

# Read-only tools the agent gets by default. None of them spend money,
# contact anyone or change the account.
DEFAULT_TOOLS: tuple[str, ...] = (
    "get_account_details",
    "get_account_balance",
    "get_concurrency",
    "list_transactions",
    "list_phone_numbers",
    "get_phone_number_details",
    "get_number_health",
    "search_available_numbers",
    "list_call_records",
    "get_call_details",
    "list_live_calls",
    "get_call_status",
    "list_recordings",
    "list_applications",
    "get_application",
    "list_sip_trunks",
    "get_sip_trunk",
    "list_sip_endpoints",
    "list_vobiz_skills",
    "get_vobiz_skill",
)

# Variables passed through to the Vobiz MCP Server process. The MCP stdio client
# only forwards a minimal environment by default, so VOBIZ_* must be passed explicitly.
_PASSTHROUGH_PREFIX = "VOBIZ_"
_SYSTEM_VARS = ("PATH", "HOME", "USERPROFILE", "APPDATA", "SYSTEMROOT", "TEMP", "TMP")

# Variables this example reads itself (not forwarded to the server).
_ADK_ONLY_VARS = {"VOBIZ_ADK_MODEL", "VOBIZ_ADK_TOOLS", "VOBIZ_MCP_URL", "VOBIZ_MCP_TIMEOUT"}


def tool_filter(env: Mapping[str, str] | None = None) -> list[str] | None:
    """Return the tool names the agent may use.

    VOBIZ_ADK_TOOLS unset or empty -> DEFAULT_TOOLS (read-only).
    VOBIZ_ADK_TOOLS=all             -> None (every tool the server offers).
    VOBIZ_ADK_TOOLS=a,b,c           -> exactly those tools.
    """
    env = os.environ if env is None else env
    raw = env.get("VOBIZ_ADK_TOOLS", "").strip()
    if not raw:
        return list(DEFAULT_TOOLS)
    if raw.lower() == "all":
        return None
    names = [name.strip() for name in raw.split(",") if name.strip()]
    return list(dict.fromkeys(names))


def model_name(env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    return env.get("VOBIZ_ADK_MODEL", "").strip() or DEFAULT_MODEL


def server_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build the environment for the `npx @vobiz/mcp` child process."""
    env = os.environ if env is None else env
    out = {k: env[k] for k in _SYSTEM_VARS if k in env}
    for key, value in env.items():
        if key.startswith(_PASSTHROUGH_PREFIX) and key not in _ADK_ONLY_VARS:
            out[key] = value
    return out


def missing_credentials(env: Mapping[str, str] | None = None) -> list[str]:
    env = os.environ if env is None else env
    return [k for k in ("VOBIZ_AUTH_ID", "VOBIZ_AUTH_TOKEN") if not env.get(k, "").strip()]


def connection_params(
    env: Mapping[str, str] | None = None,
) -> StdioConnectionParams | StreamableHTTPConnectionParams:
    """Stdio (local `npx`) by default; Streamable HTTP when VOBIZ_MCP_URL is set."""
    env = os.environ if env is None else env
    timeout = float(env.get("VOBIZ_MCP_TIMEOUT", "") or 60)
    url = env.get("VOBIZ_MCP_URL", "").strip()
    if url:
        return StreamableHTTPConnectionParams(url=url, timeout=timeout)
    return StdioConnectionParams(
        server_params=StdioServerParameters(
            command="npx",
            args=["-y", VOBIZ_MCP_PACKAGE],
            env=server_env(env),
        ),
        # First run downloads the package, so allow more than ADK's 5 s default.
        timeout=timeout,
    )


def vobiz_toolset(env: Mapping[str, str] | None = None) -> McpToolset:
    return McpToolset(connection_params=connection_params(env), tool_filter=tool_filter(env))
