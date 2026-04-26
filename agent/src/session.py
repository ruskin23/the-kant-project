"""Postgres-backed implementation of the OpenAI Agents SDK Session protocol.

Stores conversation history in the shared `knowbase` database (tables
`chat_sessions` + `chat_messages` defined in `db/schema.sql`) so all module
state lives in one place. Items are persisted as JSONB; the SDK gives them to
us as plain dicts representing input/output messages.
"""

from __future__ import annotations

import json
from typing import Any

import psycopg
from agents.items import TResponseInputItem
from agents.memory.session import SessionABC
from agents.memory.session_settings import SessionSettings, resolve_session_limit


class PostgresSession(SessionABC):
    """Drop-in replacement for `agents.SQLiteSession` backed by Postgres."""

    def __init__(
        self,
        session_id: str,
        database_url: str,
        *,
        sessions_table: str = "chat_sessions",
        messages_table: str = "chat_messages",
        session_settings: SessionSettings | None = None,
    ) -> None:
        self.session_id = session_id
        self.session_settings = session_settings or SessionSettings()
        self._database_url = database_url
        self._sessions_table = sessions_table
        self._messages_table = messages_table

    async def _connect(self) -> psycopg.AsyncConnection:
        return await psycopg.AsyncConnection.connect(self._database_url)

    async def get_items(self, limit: int | None = None) -> list[TResponseInputItem]:
        session_limit = resolve_session_limit(limit, self.session_settings)
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                if session_limit is None:
                    await cur.execute(
                        f"""
                        SELECT message_data FROM {self._messages_table}
                        WHERE session_id = %s
                        ORDER BY id ASC
                        """,
                        (self.session_id,),
                    )
                    rows = await cur.fetchall()
                else:
                    await cur.execute(
                        f"""
                        SELECT message_data FROM {self._messages_table}
                        WHERE session_id = %s
                        ORDER BY id DESC
                        LIMIT %s
                        """,
                        (self.session_id, session_limit),
                    )
                    rows = list(reversed(await cur.fetchall()))
        items: list[TResponseInputItem] = []
        for (data,) in rows:
            items.append(_decode(data))
        return items

    async def add_items(self, items: list[TResponseInputItem]) -> None:
        if not items:
            return
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    INSERT INTO {self._sessions_table} (session_id)
                    VALUES (%s)
                    ON CONFLICT (session_id) DO NOTHING
                    """,
                    (self.session_id,),
                )
                # executemany would be fine; one statement per item keeps the
                # JSON adaptation predictable.
                for item in items:
                    await cur.execute(
                        f"""
                        INSERT INTO {self._messages_table} (session_id, message_data)
                        VALUES (%s, %s::jsonb)
                        """,
                        (self.session_id, json.dumps(item)),
                    )
                await cur.execute(
                    f"""
                    UPDATE {self._sessions_table}
                    SET updated_at = NOW()
                    WHERE session_id = %s
                    """,
                    (self.session_id,),
                )
            await conn.commit()

    async def pop_item(self) -> TResponseInputItem | None:
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    DELETE FROM {self._messages_table}
                    WHERE id = (
                        SELECT id FROM {self._messages_table}
                        WHERE session_id = %s
                        ORDER BY id DESC
                        LIMIT 1
                    )
                    RETURNING message_data
                    """,
                    (self.session_id,),
                )
                row = await cur.fetchone()
            await conn.commit()
        if not row:
            return None
        return _decode(row[0])

    async def clear_session(self) -> None:
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"DELETE FROM {self._messages_table} WHERE session_id = %s",
                    (self.session_id,),
                )
                await cur.execute(
                    f"DELETE FROM {self._sessions_table} WHERE session_id = %s",
                    (self.session_id,),
                )
            await conn.commit()


def _decode(data: Any) -> TResponseInputItem:
    """psycopg returns JSONB as already-decoded Python objects; tolerate strings too."""
    if isinstance(data, (dict, list)):
        return data  # type: ignore[return-value]
    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8")
    return json.loads(data)
