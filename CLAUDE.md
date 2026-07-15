# TaskFlow guidance for Claude Code

- Use the `taskflow` MCP tools for personal tasks and scheduled events.
- Interpret natural-language dates using the user's local timezone, then send TaskFlow a timezone-aware ISO 8601 timestamp.
- If a requested date or time is genuinely ambiguous, clarify it before creating or changing a record.
- Convert requested event alerts to `alert_minutes_before`. Examples: at event time `0`, 15 minutes `15`, 1 hour `60`, and 1 day `1440`.
- When updating an event, omit `alert_minutes_before` to preserve alerts and pass an empty list only when the user asks to remove every alert.
- Use `update_task` with `status="completed"` to complete a task.
- Confirm with the user before permanently deleting a task or event unless their request is already explicit.
- Apple Reminders and Apple Calendar synchronization are outbound-only. TaskFlow's SQLite records remain the source of truth.
- A TaskFlow task due time becomes its Apple Reminder due time and notification time. A task without a due time has no time-based Reminders alert.
- After a task mutation, inspect `sync_status`. If it is `failed`, clearly report `sync_error` and explain that the TaskFlow task was preserved.
- After an event mutation, inspect `sync_status`. If it is `failed`, clearly report `sync_error` and explain that the local event was preserved.
- Changes made directly in Apple Reminders or Apple Calendar are not imported into TaskFlow.
- Completing a TaskFlow task checks its Apple Reminder. Reopening it unchecks the reminder. TaskFlow's `cancelled` state also appears checked in Reminders because Reminders has no cancelled state.
- Do not store journal entries in TaskFlow. A journal should remain a separate MCP service.
- TaskFlow does not currently sync with Google Calendar.
