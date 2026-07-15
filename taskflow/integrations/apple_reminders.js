/* Outbound-only Reminders.app automation for TaskFlow. */

function response(payload) {
  return JSON.stringify(Object.assign({ ok: true }, payload || {}));
}

function failure(error) {
  const message = error && error.message ? error.message : String(error);
  return JSON.stringify({ ok: false, error: message });
}

function targetList(remindersApp, listName) {
  const lists = remindersApp.lists();

  for (let index = 0; index < lists.length; index += 1) {
    if (lists[index].name() === listName) {
      return lists[index];
    }
  }

  throw new Error(
    `Reminders list '${listName}' was not found. Create it in Reminders.app first.`
  );
}

function reminderWithId(list, externalId) {
  const reminders = list.reminders();

  for (let index = 0; index < reminders.length; index += 1) {
    if (reminders[index].id() === externalId) {
      return reminders[index];
    }
  }

  throw new Error(`Apple Reminder '${externalId}' was not found`);
}

function reminderWithMarker(list, marker) {
  const reminders = list.reminders();

  for (let index = 0; index < reminders.length; index += 1) {
    const body = reminders[index].body();
    if (typeof body === "string" && body.includes(marker)) {
      return reminders[index];
    }
  }

  return null;
}

function reminderForUpdate(list, payload) {
  try {
    return reminderWithId(list, payload.external_id);
  } catch (error) {
    const reminder = reminderWithMarker(list, payload.taskflow_marker);
    if (reminder !== null) {
      return reminder;
    }
    throw error;
  }
}

function reminderBody(payload) {
  if (payload.description) {
    return `${payload.description}\n\n${payload.taskflow_marker}`;
  }
  return payload.taskflow_marker;
}

function priorityValue(priority) {
  if (priority === "high") return 1;
  if (priority === "medium") return 5;
  if (priority === "low") return 9;
  throw new Error(`Unsupported TaskFlow priority '${priority}'`);
}

function dueDate(payload) {
  if (payload.due_at === null || payload.due_at === undefined) {
    return null;
  }
  const due = new Date(payload.due_at);
  if (Number.isNaN(due.getTime())) {
    throw new Error("TaskFlow supplied an invalid due date");
  }
  return due;
}

function applyReminderProperties(reminder, payload) {
  const due = dueDate(payload);
  reminder.name = payload.title;
  reminder.body = reminderBody(payload);
  reminder.priority = priorityValue(payload.priority);
  reminder.completed = Boolean(payload.completed);
  reminder.dueDate = due;
  reminder.remindMeDate = due;
}

function run(argv) {
  try {
    if (argv.length < 2) {
      throw new Error("Expected an action and JSON payload");
    }

    const action = argv[0];
    const payload = JSON.parse(argv[1]);
    const remindersApp = Application("Reminders");
    const list = targetList(remindersApp, payload.list_name);

    if (action === "create") {
      const existing = reminderWithMarker(list, payload.taskflow_marker);
      if (existing !== null) {
        applyReminderProperties(existing, payload);
        return response({
          external_id: existing.id(),
          list_name: list.name(),
        });
      }

      const reminder = remindersApp.Reminder({
        name: payload.title,
        body: reminderBody(payload),
        priority: priorityValue(payload.priority),
        completed: Boolean(payload.completed),
      });
      list.reminders.push(reminder);
      applyReminderProperties(reminder, payload);
      return response({
        external_id: reminder.id(),
        list_name: list.name(),
      });
    }

    if (action === "update") {
      const reminder = reminderForUpdate(list, payload);
      applyReminderProperties(reminder, payload);
      return response({
        external_id: reminder.id(),
        list_name: list.name(),
      });
    }

    if (action === "delete") {
      const reminder = reminderForUpdate(list, payload);
      remindersApp.delete(reminder);
      return response({ deleted: true });
    }

    throw new Error(`Unsupported Reminders action '${action}'`);
  } catch (error) {
    return failure(error);
  }
}

