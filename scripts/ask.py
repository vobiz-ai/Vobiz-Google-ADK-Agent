"""Ask the Vobiz agent one question with the ADK Runner, without the CLI or web UI.

Usage: uv run python scripts/ask.py "What is my Vobiz account balance?"
"""

import asyncio
import sys

from google.adk.runners import InMemoryRunner
from google.genai import types

from vobiz_agent.agent import root_agent


async def ask(question: str) -> str:
    runner = InMemoryRunner(agent=root_agent, app_name="vobiz_agent")
    session = await runner.session_service.create_session(app_name="vobiz_agent", user_id="local")
    answer = ""
    try:
        async for event in runner.run_async(
            user_id="local",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part.from_text(text=question)]),
        ):
            for call in event.get_function_calls():
                print(f"[tool call] {call.name}({call.args or {}})", file=sys.stderr)
            if event.is_final_response() and event.content and event.content.parts:
                answer = "".join(p.text or "" for p in event.content.parts)
    finally:
        await runner.close()
    return answer


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is my Vobiz account balance?"
    print(asyncio.run(ask(q)))
