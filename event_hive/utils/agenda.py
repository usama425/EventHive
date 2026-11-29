"""The agenda: sessions placed in rooms and time slots, checked for clashes, and the seats attendees book
in workshops.

A room can't hold two sessions at once (that is refused), and a speaker can't be in two places at once
(that is flagged, since a panel moderator sometimes does step out). The Agenda Builder page drags
sessions around through ``schedule``; the event page shows ``public_agenda``."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate

from event_hive.utils import calculations as calc
from event_hive.utils import notify


def event_days(event) -> list:
	ev = frappe.get_cached_doc("Hive Event", event) if isinstance(event, str) else event
	start, end = getdate(ev.starts_on), getdate(ev.ends_on)
	days, current = [], start
	while current <= end and len(days) < 31:
		days.append(current)
		current = add_days(current, 1)
	return days


def speakers_by_session(sessions: list[str]) -> dict:
	out: dict = {}
	if not sessions:
		return out
	for row in frappe.get_all(
		"Hive Session Speaker",
		filters={"parent": ("in", sessions), "parenttype": "Hive Session"},
		fields=["parent", "speaker", "speaker_name", "role", "company"],
		order_by="idx asc",
	):
		out.setdefault(row.parent, []).append(row)
	return out


def _clash_rows(event: str, extra: dict | None = None) -> list[dict]:
	sessions = frappe.get_all(
		"Hive Session",
		filters={"event": event, "status": ("!=", "Cancelled"), "session_date": ("is", "set")},
		fields=["name", "session_date", "start_time", "end_time", "room"],
	)
	speakers = speakers_by_session([s.name for s in sessions])
	rows = []
	for s in sessions:
		if extra and s.name == extra["name"]:
			continue
		rows.append(
			{
				"name": s.name,
				"date": str(s.session_date),
				"start": calc.to_minutes(s.start_time),
				"end": calc.to_minutes(s.end_time),
				"room": s.room,
				"speakers": [sp.speaker for sp in speakers.get(s.name, [])],
			}
		)
	if extra:
		rows.append(extra)
	return rows


def clashes(event: str) -> list[dict]:
	return calc.find_clashes(_clash_rows(event))


# ---------------------------------------------------------------- Hive Session.validate


def validate_session(doc):
	event = frappe.get_cached_doc("Hive Event", doc.event)
	start, end = calc.to_minutes(doc.start_time), calc.to_minutes(doc.end_time)
	if start is not None and end is not None and end <= start:
		frappe.throw(_("A session must end after it starts."))
	doc.duration = (end - start) if start is not None and end is not None else 0
	if doc.session_date and getdate(doc.session_date) not in event_days(event):
		frappe.throw(_("{0} is not a day of the event.").format(frappe.format(doc.session_date, "Date")))
	if doc.room:
		venue = frappe.get_cached_value("Hive Room", doc.room, "venue")
		if event.venue and venue != event.venue:
			frappe.throw(_("Room {0} is not at the event's venue ({1}).").format(doc.room, event.venue))
	if doc.session_date and start is not None and end is not None:
		doc.starts_at = get_datetime(f"{doc.session_date} {calc.minutes_to_time(start)}")
		doc.ends_at = get_datetime(f"{doc.session_date} {calc.minutes_to_time(end)}")
	else:
		doc.starts_at = doc.ends_at = None
	if doc.status != "Cancelled":
		# a room is needed only where the venue has rooms to choose from
		needs_room = event.event_format != "Online" and bool(
			event.venue and frappe.db.exists("Hive Room", {"venue": event.venue, "is_active": 1})
		)
		doc.status = "Scheduled" if doc.starts_at and (doc.room or not needs_room) else "Draft"
	if cint(doc.requires_booking) and not cint(doc.capacity) and doc.room:
		doc.capacity = cint(frappe.get_cached_value("Hive Room", doc.room, "capacity"))
	if doc.status == "Scheduled":
		_check_clashes(doc)


def _check_clashes(doc):
	mine = {
		"name": doc.name or "new",
		"date": str(getdate(doc.session_date)),
		"start": calc.to_minutes(doc.start_time),
		"end": calc.to_minutes(doc.end_time),
		"room": doc.room,
		"speakers": [row.speaker for row in doc.speakers],
	}
	found = [c for c in calc.find_clashes(_clash_rows(doc.event, mine)) if mine["name"] in (c["a"], c["b"])]

	def titles(clash):
		return frappe.db.get_value(
			"Hive Session", clash["b"] if clash["a"] == mine["name"] else clash["a"], "title"
		)

	rooms = [c for c in found if c["kind"] == "room"]
	if rooms:
		frappe.throw(
			_("{0} is already used at this time by {1}.").format(
				frappe.get_cached_value("Hive Room", doc.room, "room_name") or doc.room,
				frappe.bold(titles(rooms[0])),
			),
			title=_("Room Taken"),
		)
	for c in found:
		if c["kind"] == "speaker":
			frappe.msgprint(
				_("{0} also speaks in {1} at this time.").format(
					frappe.get_cached_value("Hive Speaker", c["what"], "full_name"), frappe.bold(titles(c))
				),
				title=_("Speaker Clash"),
				indicator="orange",
			)


# ---------------------------------------------------------------- the Agenda Builder page


def get_agenda(event: str) -> dict:
	ev = frappe.get_cached_doc("Hive Event", event)
	rooms = frappe.get_all(
		"Hive Room",
		filters={"venue": ev.venue, "is_active": 1} if ev.venue else {"name": ("in", [])},
		fields=["name", "room_name", "capacity", "room_type"],
		order_by="sort_order asc, room_name asc",
	)
	sessions = frappe.get_all(
		"Hive Session",
		filters={"event": event, "status": ("!=", "Cancelled")},
		fields=[
			"name",
			"title",
			"session_type",
			"track",
			"level",
			"status",
			"session_date",
			"start_time",
			"end_time",
			"duration",
			"room",
			"requires_booking",
			"capacity",
			"booked",
			"published",
		],
		order_by="starts_at asc, title asc",
	)
	speakers = speakers_by_session([s.name for s in sessions])
	tracks = {t.name: t.color for t in frappe.get_all("Hive Track", fields=["name", "color"])}
	days = []
	for day in event_days(ev):
		mine = [
			{"start": calc.to_minutes(s.start_time), "end": calc.to_minutes(s.end_time)}
			for s in sessions
			if s.session_date and getdate(s.session_date) == day
		]
		start, end = calc.agenda_bounds(mine)
		days.append({"date": str(day), "label": frappe.format(day, "Date"), "start": start, "end": end})
	for s in sessions:
		s.start = calc.to_minutes(s.start_time)
		s.end = calc.to_minutes(s.end_time)
		s.session_date = str(s.session_date) if s.session_date else None
		s.speakers = [
			{"speaker": sp.speaker, "name": sp.speaker_name, "role": sp.role}
			for sp in speakers.get(s.name, [])
		]
		s.color = tracks.get(s.track) or "#64748b"
		s.start_time = s.end_time = None
	return {
		"event": {"name": ev.name, "title": ev.event_name, "venue": ev.venue, "format": ev.event_format},
		"days": days,
		"rooms": rooms,
		"sessions": sessions,
		"tracks": [{"name": k, "color": v} for k, v in tracks.items()],
		"clashes": clashes(event),
	}


def schedule(session: str, session_date: str, start: int, end: int, room: str | None) -> dict:
	"""Place (or move / resize) a session: ``start`` and ``end`` in minutes after midnight."""
	doc = frappe.get_doc("Hive Session", session)
	doc.check_permission("write")
	if doc.status == "Cancelled":
		frappe.throw(_("This session is cancelled."))
	doc.session_date = session_date
	doc.start_time = calc.minutes_to_time(start)
	doc.end_time = calc.minutes_to_time(end)
	doc.room = room or None
	doc.save()
	notify.agenda_changed(doc.event, session=doc.name)
	return {"name": doc.name, "status": doc.status, "clashes": clashes(doc.event)}


def unschedule(session: str) -> dict:
	doc = frappe.get_doc("Hive Session", session)
	doc.check_permission("write")
	doc.session_date = doc.start_time = doc.end_time = doc.room = None
	doc.save()
	notify.agenda_changed(doc.event, session=doc.name)
	return {"name": doc.name, "status": doc.status, "clashes": clashes(doc.event)}


def add_session(
	event: str, title: str, session_type: str, session_date=None, start=None, end=None, room=None, track=None
) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Hive Session",
			"event": event,
			"title": title,
			"session_type": session_type or "Talk",
			"track": track,
			"session_date": session_date,
			"start_time": calc.minutes_to_time(start) if start is not None else None,
			"end_time": calc.minutes_to_time(end) if end is not None else None,
			"room": room,
		}
	)
	doc.insert()
	notify.agenda_changed(event, session=doc.name)
	return doc.name


# ---------------------------------------------------------------- the public agenda


def public_agenda(event: str) -> list:
	"""Published, scheduled sessions by day, for the event page and the attendee's booking page."""
	sessions = frappe.get_all(
		"Hive Session",
		filters={"event": event, "status": "Scheduled", "published": 1},
		fields=[
			"name",
			"title",
			"session_type",
			"track",
			"level",
			"session_date",
			"start_time",
			"end_time",
			"room",
			"description",
			"requires_booking",
			"capacity",
			"booked",
			"slides_url",
			"recording_url",
		],
		order_by="starts_at asc, room asc",
	)
	speakers = speakers_by_session([s.name for s in sessions])
	tracks = {t.name: t.color for t in frappe.get_all("Hive Track", fields=["name", "color"])}
	days: dict = {}
	for s in sessions:
		s.time = f"{calc.minutes_to_time(calc.to_minutes(s.start_time))[:5]} – {calc.minutes_to_time(calc.to_minutes(s.end_time))[:5]}"
		s.room_name = frappe.get_cached_value("Hive Room", s.room, "room_name") if s.room else ""
		s.color = tracks.get(s.track) or "#64748b"
		s.speakers = speakers.get(s.name, [])
		s.seats_left = (
			max(0, cint(s.capacity) - cint(s.booked))
			if cint(s.requires_booking) and cint(s.capacity)
			else None
		)
		days.setdefault(str(s.session_date), []).append(s)
	return [{"date": d, "label": frappe.format(d, "Date"), "sessions": rows} for d, rows in days.items()]


def public_speakers(event: str) -> list:
	names = frappe.db.sql_list(
		"""select distinct sp.speaker from `tabHive Session Speaker` sp
		inner join `tabHive Session` s on s.name = sp.parent and sp.parenttype = 'Hive Session'
		where s.event = %s and s.status = 'Scheduled' and s.published = 1""",
		event,
	)
	if not names:
		return []
	return frappe.get_all(
		"Hive Speaker",
		filters={"name": ("in", names), "is_active": 1},
		fields=[
			"name",
			"full_name",
			"designation",
			"company",
			"photo",
			"bio",
			"website",
			"linkedin",
			"social_handle",
		],
		order_by="full_name asc",
	)


# ---------------------------------------------------------------- workshop seats


def book_seat(ticket_name: str, session: str) -> str:
	"""Book a seat in a session with limited seats. When it is full the attendee joins its waitlist and
	moves up when someone cancels. Returns the booking's status."""
	ticket = frappe.get_doc("Hive Ticket", ticket_name)
	info = frappe.db.get_value(
		"Hive Session",
		session,
		[
			"name",
			"event",
			"title",
			"status",
			"requires_booking",
			"capacity",
			"session_date",
			"start_time",
			"end_time",
			"ends_at",
		],
		as_dict=True,
	)
	if not info or info.event != ticket.event or info.status != "Scheduled":
		frappe.throw(_("This session can't be booked."))
	if not cint(info.requires_booking):
		frappe.throw(_("{0} needs no booking: just come along.").format(info.title))
	if ticket.status != "Valid":
		frappe.throw(_("This ticket has been cancelled."))
	if not cint(frappe.db.get_value("Hive Ticket Type", ticket.ticket_type, "includes_workshops")):
		frappe.throw(_("Your ticket does not include workshops."))
	if info.ends_at and get_datetime(info.ends_at) < frappe.utils.now_datetime():
		frappe.throw(_("This session is over."))
	existing = frappe.db.get_value(
		"Hive Session Booking",
		{"session": session, "ticket": ticket.name, "status": ("in", ("Booked", "Waitlisted", "Attended"))},
		"status",
	)
	if existing:
		return existing
	_check_seat_clash(ticket.name, info)
	frappe.db.sql("select name from `tabHive Session` where name = %s for update", session)
	taken = frappe.db.count(
		"Hive Session Booking", {"session": session, "status": ("in", ("Booked", "Attended"))}
	)
	status = "Booked" if not cint(info.capacity) or taken < cint(info.capacity) else "Waitlisted"
	frappe.get_doc(
		{"doctype": "Hive Session Booking", "session": session, "ticket": ticket.name, "status": status}
	).insert(ignore_permissions=True)
	from event_hive.utils import stats

	stats.refresh_session(session)
	return status


def _check_seat_clash(ticket: str, info):
	start, end = calc.to_minutes(info.start_time), calc.to_minutes(info.end_time)
	for other in frappe.db.sql(
		"""select s.title, s.session_date, s.start_time, s.end_time from `tabHive Session Booking` b
		inner join `tabHive Session` s on s.name = b.session
		where b.ticket = %s and b.status in ('Booked', 'Waitlisted') and s.session_date = %s and s.name != %s""",
		(ticket, info.session_date, info.name),
		as_dict=True,
	):
		if calc.overlaps(start, end, calc.to_minutes(other.start_time), calc.to_minutes(other.end_time)):
			frappe.throw(
				_("You already have a seat in {0} at the same time.").format(frappe.bold(other.title))
			)


def cancel_seat(ticket_name: str, session: str):
	booking = frappe.db.get_value(
		"Hive Session Booking",
		{"session": session, "ticket": ticket_name, "status": ("in", ("Booked", "Waitlisted"))},
		["name", "status"],
		as_dict=True,
	)
	if not booking:
		frappe.throw(_("There is no seat to cancel."))
	frappe.db.sql("select name from `tabHive Session` where name = %s for update", session)
	frappe.db.set_value("Hive Session Booking", booking.name, "status", "Cancelled")
	if booking.status == "Booked":
		first = frappe.get_all(
			"Hive Session Booking",
			filters={"session": session, "status": "Waitlisted"},
			pluck="name",
			order_by="creation asc",
			limit=1,
		)
		if first:
			frappe.db.set_value("Hive Session Booking", first[0], "status", "Booked")
	from event_hive.utils import stats

	stats.refresh_session(session)
