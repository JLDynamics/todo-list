# Apple Reminders one-way prototype

TaskFlow can mirror task creation, updates, completion, reopening, and deletion into a macOS Reminders list. It uses Reminders.app's published scripting interface through `/usr/bin/osascript`; it does not read Apple's private Reminders database.

## Setup

1. Open Reminders.app.
2. Create a list named `TaskFlow` under iCloud if you want tasks on your other Apple devices, or under “On My Mac” for Mac-only tasks.
3. Confirm `.mcp.json` contains:

   ```json
   "TASKFLOW_APPLE_REMINDERS_ENABLED": "true",
   "TASKFLOW_APPLE_REMINDERS_LIST_NAME": "TaskFlow"
   ```

4. Restart Claude Code.
5. Ask Claude: “Create a high-priority test task due tomorrow at 4 PM Calgary time.”
6. Approve the macOS Automation request for Reminders.

## Synchronization rules

- Create: TaskFlow saves the task locally, creates the reminder, then stores Apple's reminder identifier.
- Update: TaskFlow updates locally first and then updates the matched reminder.
- Complete or reopen: TaskFlow checks or unchecks the reminder.
- Cancel: Apple Reminders has no cancelled state, so a cancelled TaskFlow task appears checked.
- Delete: TaskFlow deletes from Reminders first. The local task is deleted only after Reminders confirms success.
- List: TaskFlow reads its local SQLite database. It does not import reminders.

Only new tasks created while the adapter is enabled are synchronized. Existing TaskFlow tasks keep `provider="local"` and remain local.

TaskFlow adds a visible `[TaskFlow task <id>]` line to the reminder notes. A retry can locate that marker before creating a reminder, reducing duplicates if Reminders succeeded but the first response was interrupted.

## Field mapping

| TaskFlow | Apple Reminders |
| --- | --- |
| `title` | Name |
| `description` | Notes, followed by the TaskFlow marker |
| `due_at` | Due date and reminder/notification date |
| `priority="high"` | High priority |
| `priority="medium"` | Medium priority |
| `priority="low"` | Low priority |
| `status="completed"` | Checked |
| `status="pending"` or `in_progress` | Unchecked |
| `status="cancelled"` | Checked |

## Alerts and notifications

Ask Claude naturally:

```text
Remind me to submit my expenses tomorrow at 4 PM.
```

Claude supplies that time as `due_at`. TaskFlow sets both the due time and the alert time on the Apple Reminder. Reminders.app is responsible for delivering the notification on your Mac, iPhone, or other synced Apple device.

If notifications do not appear, open **System Settings → Notifications → Reminders** and enable notifications. Also check Focus modes and confirm that the reminder has a date and time.

## Failure behavior

| Operation | If Reminders automation fails |
| --- | --- |
| Create | Local task remains with `sync_status="failed"` |
| Update | Local changes remain; Reminders may still have the previous version |
| Delete | Neither copy is deleted, preventing accidental data loss |

The returned task includes `sync_error`. Correct the permission or list-name problem, then update the task again to retry synchronization. If its first creation failed, the next update retries creation in Reminders.

## Troubleshooting

### Reminders list was not found

Create a list whose name exactly matches `TASKFLOW_APPLE_REMINDERS_LIST_NAME`. The included configuration expects `TaskFlow`.

### Permission denied or automation is not allowed

Open **System Settings → Privacy & Security → Automation**. Enable Reminders for the requesting application shown by macOS, then restart Claude Code.

### Reminder appears on the Mac but not the iPhone

Make sure the `TaskFlow` list was created under iCloud rather than “On My Mac,” and that Reminders synchronization is enabled for the same Apple Account on both devices.

### Reminder changed directly but TaskFlow still shows the old value

That is expected in the one-way prototype. Make the edit through Claude/TaskFlow, or add two-way EventKit synchronization in a later version.
