from __future__ import annotations

from pathlib import Path

from taskflow import server


def test_mcp_tool_functions_use_configured_database(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TASKFLOW_DB_PATH", str(tmp_path / "mcp.db"))
    server.get_service.cache_clear()

    created = server.create_task("Called through MCP tool", priority="low")
    listed = server.list_tasks(status="pending")

    assert listed == [created]
    server.get_service.cache_clear()

