"""Interactive chat REPL over the indexed knowledge base.

Usage:
    uv run python main.py chat
    uv run python main.py chat --session my-session
    uv run python main.py chat --once "what is a function?"
    uv run python main.py chat --ipc        # JSONL stdin/stdout for the UI
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime

from agents import Runner
from openai.types.responses import ResponseTextDeltaEvent

from src.agent import build_agent
from src.config import Settings, setup_logging
from src.retriever import build_retriever
from src.session import PostgresSession
from src.tools import bind


def _default_session_id() -> str:
    return f"chat-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


async def _stream_turn(agent, user_input: str, session: PostgresSession) -> None:
    result = Runner.run_streamed(agent, input=user_input, session=session)
    async for event in result.stream_events():
        if event.type == "raw_response_event" and isinstance(
            event.data, ResponseTextDeltaEvent
        ):
            print(event.data.delta, end="", flush=True)
        elif event.type == "run_item_stream_event":
            if event.name == "tool_called":
                name = getattr(event.item.raw_item, "name", "?")
                print(f"\n[tool: {name}]", flush=True)
            elif event.name == "tool_output":
                pass
    print()


def _emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


async def _stream_turn_ipc(agent, user_input: str, session: PostgresSession, req_id: str) -> None:
    result = Runner.run_streamed(agent, input=user_input, session=session)
    async for event in result.stream_events():
        if event.type == "raw_response_event" and isinstance(
            event.data, ResponseTextDeltaEvent
        ):
            _emit({"type": "delta", "reqId": req_id, "text": event.data.delta})
        elif event.type == "run_item_stream_event":
            if event.name == "tool_called":
                name = getattr(event.item.raw_item, "name", "?")
                _emit({"type": "tool_call", "reqId": req_id, "name": name})
            elif event.name == "tool_output":
                output = getattr(event.item, "output", None)
                _emit({
                    "type": "tool_output",
                    "reqId": req_id,
                    "output": str(output)[:4000] if output is not None else "",
                })
    _emit({"type": "done", "reqId": req_id})


async def _ipc_loop(agent, settings: Settings) -> None:
    _emit({"type": "ready"})
    sessions: dict[str, PostgresSession] = {}
    loop = asyncio.get_event_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            return
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            _emit({"type": "error", "message": f"bad json: {e}"})
            continue
        if msg.get("type") == "send":
            req_id = msg.get("reqId", "")
            session_id = msg.get("session") or _default_session_id()
            text = msg.get("text", "")
            if not text:
                _emit({"type": "error", "reqId": req_id, "message": "empty text"})
                continue
            session = sessions.get(session_id)
            if session is None:
                session = PostgresSession(session_id, settings.database_url)
                sessions[session_id] = session
            try:
                await _stream_turn_ipc(agent, text, session, req_id)
            except Exception as e:
                _emit({"type": "error", "reqId": req_id, "message": str(e)})
        elif msg.get("type") == "ping":
            _emit({"type": "pong"})
        else:
            _emit({"type": "error", "message": f"unknown request type: {msg.get('type')!r}"})


async def run(args: argparse.Namespace) -> None:
    settings = Settings()

    if not settings.openrouter_api_key:
        print(
            "error: OPENROUTER_API_KEY is not set (put it in agent/.env or export it)",
            file=sys.stderr,
        )
        sys.exit(2)

    print("Loading embedder and resolving live experiment…", file=sys.stderr)
    retriever = await build_retriever(settings.database_url, settings.experiments_dir)
    bind(retriever, settings.database_url, settings.max_k)
    print(
        f"Ready. live experiment: {retriever.experiment_name} | model: {settings.model} (via openrouter)",
        file=sys.stderr,
    )

    agent = build_agent(
        model=settings.model,
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
    )

    if args.ipc:
        await _ipc_loop(agent, settings)
        return

    session = PostgresSession(args.session, settings.database_url)

    if args.once:
        await _stream_turn(agent, args.once, session)
        return

    print("Type your question. Ctrl-D or 'exit' to quit.\n", file=sys.stderr)
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in {"exit", "quit"}:
            break
        print("assistant> ", end="", flush=True)
        try:
            await _stream_turn(agent, line, session)
        except Exception as e:
            print(f"\n[error: {e}]", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agent chat",
        description="Chat with the knowledge base agent.",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="Session id (reuses history across invocations). Defaults to a timestamp.",
    )
    parser.add_argument(
        "--once",
        default=None,
        help="Run a single turn non-interactively and exit.",
    )
    parser.add_argument(
        "--ipc",
        action="store_true",
        help="Run in IPC mode: read JSONL requests from stdin, emit JSONL events on stdout.",
    )
    parser.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args()
    setup_logging(args.log_level)
    if args.session is None:
        args.session = _default_session_id()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
