"""Place one outbound call that the phone agent answers. The call is real and billed.

Usage: uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER [--yes]

It calls the Vobiz MCP Server's make_call tool with answer_url=<PUBLIC_URL>/voice/answer.
Without --yes it only prints what it would do. It refuses to run unless
VOBIZ_ENABLE_CALLS=true and TO_NUMBER is listed in VOBIZ_ALLOWED_DESTINATIONS.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

from . import config


def _digits(number: str) -> str:
    return "".join(ch for ch in number if ch.isdigit())


def plan_call(frm: str, to: str, env: Mapping[str, str]) -> tuple[dict, dict[str, str]]:
    """Validate the request and return (make_call arguments, server environment)."""
    problems = []
    public_url = env.get("PUBLIC_URL", "").strip().rstrip("/")
    if not public_url.startswith("https://"):
        problems.append("Set PUBLIC_URL to the public https URL of the running phone agent.")
    if env.get("VOBIZ_ENABLE_CALLS", "").strip().lower() != "true":
        problems.append("Set VOBIZ_ENABLE_CALLS=true to allow outbound calls.")
    allowed = {
        _digits(n) for n in env.get("VOBIZ_ALLOWED_DESTINATIONS", "").split(",") if n.strip()
    }
    if _digits(to) not in allowed:
        problems.append(f"Add {to} to VOBIZ_ALLOWED_DESTINATIONS (comma-separated E.164 numbers).")
    problems += [f"Set {k}." for k in config.missing_credentials(env)]
    if problems:
        raise ValueError(" ".join(problems))

    server_env = config.server_env(env)
    host = urlsplit(public_url).hostname or ""
    hosts = [
        h.strip() for h in server_env.get("VOBIZ_ALLOWED_URL_HOSTS", "").split(",") if h.strip()
    ]
    if host not in hosts:
        hosts.append(host)  # let the server accept this agent's own answer URL
    server_env["VOBIZ_ALLOWED_URL_HOSTS"] = ",".join(hosts)

    args = {
        "from": frm,
        "to": to,
        "answer_url": f"{public_url}/voice/answer",
        "answer_method": "POST",
        "hangup_url": f"{public_url}/voice/hangup",
        "confirm": True,
        "idempotency_key": f"adk-phone-{uuid.uuid4()}",
    }
    return args, server_env


async def place_call(args: dict, server_env: dict[str, str]) -> str:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command="npx", args=["-y", config.VOBIZ_MCP_PACKAGE], env=server_env
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        result = await session.call_tool("make_call", args)
    return "\n".join(getattr(c, "text", "") for c in result.content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="frm", required=True, help="Your Vobiz number, E.164")
    parser.add_argument("--to", required=True, help="Number to call, E.164")
    parser.add_argument("--yes", action="store_true", help="Really place the call")
    ns = parser.parse_args(argv)

    load_dotenv(Path.cwd() / ".env", override=False)
    try:
        args, server_env = plan_call(ns.frm, ns.to, os.environ)
    except ValueError as err:
        print(f"Not calling: {err}", file=sys.stderr)
        return 2
    shown = {k: v for k, v in args.items() if k != "idempotency_key"}
    print("make_call " + json.dumps(shown))
    if not ns.yes:
        print("Dry run. Add --yes to place this real, billed call.")
        return 0
    print(asyncio.run(place_call(args, server_env)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
