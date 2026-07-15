/* Outbound-only Calendar.app automation for TaskFlow. */

function response(payload) {
  return JSON.stringify(Object.assign({ ok: true }, payload || {}));
}

function failure(error) {
  const message = error && error.message ? error.message : String(error);
  return JSON.stringify({ ok: false, error: message });
}

function writableCalendar(calendarApp, calendarName) {
  const calendars = calendarApp.calendars();

  for (let index = 0; index < calendars.length; index += 1) {
    if (calendars[index].name() === calendarName) {
      if (!calendars[index].writable()) {
        throw new Error(`Calendar '${calendarName}' is read-only`);
      }
      return calendars[index];
    }
  }

  throw new Error(
    `Calendar '${calendarName}' was not found. Create it in Calendar.app first.`
  );
}

function eventWithUid(calendar, externalId) {
  const events = calendar.events();

  for (let index = 0; index < events.length; index += 1) {
    if (events[index].uid() === externalId) {
      return events[index];
    }
  }

  throw new Error(`Apple Calendar event '${externalId}' was not found`);
}

function eventWithUrl(calendar, taskflowUrl) {
  const events = calendar.events();

  for (let index = 0; index < events.length; index += 1) {
    if (events[index].url() === taskflowUrl) {
      return events[index];
    }
  }

  return null;
}

function eventForUpdate(calendar, payload) {
  try {
    return eventWithUid(calendar, payload.external_id);
  } catch (error) {
    const event = eventWithUrl(calendar, payload.taskflow_url);
    if (event !== null) {
      return event;
    }
    throw error;
  }
}

function eventProperties(payload) {
  const startsAt = new Date(payload.starts_at);
  const endsAt = new Date(payload.ends_at);

  if (Number.isNaN(startsAt.getTime()) || Number.isNaN(endsAt.getTime())) {
    throw new Error("TaskFlow supplied an invalid event timestamp");
  }

  return {
    summary: payload.title,
    description: payload.description || "",
    location: payload.location || "",
    startDate: startsAt,
    endDate: endsAt,
    alldayEvent: Boolean(payload.all_day),
    url: payload.taskflow_url,
  };
}

function replaceDisplayAlarms(calendarApp, event, alertMinutes) {
  if (!Array.isArray(alertMinutes)) {
    throw new Error("TaskFlow supplied an invalid alert list");
  }

  const existing = event.displayAlarms();
  for (let index = existing.length - 1; index >= 0; index -= 1) {
    calendarApp.delete(existing[index]);
  }

  for (let index = 0; index < alertMinutes.length; index += 1) {
    const alarm = calendarApp.DisplayAlarm({
      triggerInterval: -alertMinutes[index],
    });
    event.displayAlarms.push(alarm);
  }
}

function applyEventProperties(calendarApp, event, payload) {
  const properties = eventProperties(payload);
  event.summary = properties.summary;
  event.description = properties.description;
  event.location = properties.location;
  event.startDate = properties.startDate;
  event.endDate = properties.endDate;
  event.alldayEvent = properties.alldayEvent;
  event.url = properties.url;
  replaceDisplayAlarms(calendarApp, event, payload.alert_minutes_before || []);
}

function run(argv) {
  try {
    if (argv.length < 2) {
      throw new Error("Expected an action and JSON payload");
    }

    const action = argv[0];
    const payload = JSON.parse(argv[1]);
    const calendarApp = Application("Calendar");
    const calendar = writableCalendar(calendarApp, payload.calendar_name);

    if (action === "create") {
      const existing = eventWithUrl(calendar, payload.taskflow_url);
      if (existing !== null) {
        applyEventProperties(calendarApp, existing, payload);
        return response({
          external_id: existing.uid(),
          calendar_name: calendar.name(),
        });
      }
      const event = calendarApp.Event(eventProperties(payload));
      calendar.events.push(event);
      replaceDisplayAlarms(calendarApp, event, payload.alert_minutes_before || []);
      return response({
        external_id: event.uid(),
        calendar_name: calendar.name(),
      });
    }

    if (action === "update") {
      const event = eventForUpdate(calendar, payload);
      applyEventProperties(calendarApp, event, payload);
      return response({
        external_id: event.uid(),
        calendar_name: calendar.name(),
      });
    }

    if (action === "delete") {
      const event = eventForUpdate(calendar, payload);
      calendarApp.delete(event);
      return response({ deleted: true });
    }

    throw new Error(`Unsupported Calendar action '${action}'`);
  } catch (error) {
    return failure(error);
  }
}
