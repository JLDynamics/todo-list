from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_protocol_lists_and_calls_tools(tmp_path: Path) -> None:
    async def exercise_server() -> None:
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "taskflow.server"],
            env={"TASKFLOW_DB_PATH": str(tmp_path / "protocol.db")},
        )

        async with stdio_client(parameters) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert {tool.name for tool in tools.tools} == {
                    "create_task",
                    "list_tasks",
                    "update_task",
                    "delete_task",
                    "create_event",
                    "list_events",
                    "update_event",
                    "delete_event",
                }

                result = await session.call_tool(
                    "create_task",
                    {"title": "Protocol smoke test", "priority": "high"},
                )
                assert result.isError is False
                payload = json.loads(result.content[0].text)
                assert payload["title"] == "Protocol smoke test"

                event_result = await session.call_tool(
                    "create_event",
                    {
                        "title": "Alert protocol test",
                        "starts_at": "2026-07-20T16:00:00Z",
                        "ends_at": "2026-07-20T17:00:00Z",
                        "alert_minutes_before": [15, 60],
                    },
                )
                assert event_result.isError is False
                event = json.loads(event_result.content[0].text)
                assert event["alert_minutes_before"] == [15, 60]

    asyncio.run(exercise_server())
