# Apple Calendar one-way prototype

TaskFlow can mirror event creation, updates, deletions, and display alerts into a writable macOS Calendar. It uses Calendar.app's published scripting interface through `/usr/bin/osascript`; it does not read Calendar's private database.

## Setup

1. Open Calendar.app.
2. Create a calendar named `TaskFlow` under iCloud if you want the events on your other Apple devices, or under “On My Mac” for Mac-only events.
3. Confirm `.mcp.json` contains:

   ```json
   "TASKFLOW_APPLE_CALENDAR_ENABLED": "true",
   "TASKFLOW_APPLE_CALENDAR_NAME": "TaskFlow"
   ```

4. Restart Claude Code.
5. Ask Claude: “Create a test event tomorrow from 2 PM to 3 PM Calgary time.”
6. Approve the macOS Automation request for Calendar.

## Synchronization rules

- Create: TaskFlow saves locally, creates the Calendar event, then stores Apple's event identifier.
- Update: TaskFlow updates locally first and then updates the matched Calendar event.
- Delete: TaskFlow deletes from Calendar first. The local event is deleted only after Calendar confirms success.
- List: TaskFlow reads its local SQLite database. It does not import Calendar events.
- Alerts: TaskFlow replaces the Calendar event's display alarms with its stored `alert_minutes_before` list whenever it creates or updates that event.

Calendar events carry a `taskflow://event/<local-id>` URL marker. A retry searches for this marker before creating another event, reducing duplicate creation if Calendar succeeded but the first response was interrupted.

## Alerts

Ask Claude naturally:

```text
Schedule a dentist appointment Friday at 2 PM and alert me one day and one hour before.
```

Claude calls `create_event` with:

```json
"alert_minutes_before": [60, 1440]
```

Supported values are whole minutes from `0` through `525600` (one year before). Up to 10 unique alerts may be stored on an event. TaskFlow removes duplicates and sorts the list.

During an event update:

- Omit `alert_minutes_before` to leave alerts unchanged.
- Pass a new list to replace every TaskFlow-managed alert.
- Pass `[]` to remove all TaskFlow-managed alerts.

For an all-day event, alerts remain relative to the event's stored start time. State the desired alert time clearly when asking Claude.

## Failure behavior

| Operation | If Calendar automation fails |
| --- | --- |
| Create | Local event remains with `sync_status="failed"` |
| Update | Local changes remain; Calendar may still have the previous version |
| Delete | Neither copy is deleted, preventing accidental data loss |

The returned event includes `sync_error`. Correct the permission or calendar-name problem, then update the event again to retry synchronization. If its first creation failed, the next update retries creation in Calendar.

## Troubleshooting

### Calendar was not found

Create a writable calendar whose name exactly matches `TASKFLOW_APPLE_CALENDAR_NAME`. The included configuration expects `TaskFlow`.

### Permission denied or automation is not allowed

Open **System Settings → Privacy & Security → Automation**. Enable Calendar for the requesting application shown by macOS, then restart Claude Code.

### Event appears on the Mac but not the iPhone

Make sure the `TaskFlow` calendar was created under iCloud rather than “On My Mac,” and that Calendar synchronization is enabled for the same Apple Account on both devices.

### Calendar event changed directly but TaskFlow still shows the old value

That is expected in the one-way prototype. Make the edit through Claude/TaskFlow, or add two-way EventKit synchronization in a later version.
