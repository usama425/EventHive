"""Check-in at the door (and at workshop doors).

A scan is the ticket code from the QR code (a USB / Bluetooth scanner types it, or the phone camera reads
it) or typed by hand. The check character in the code catches typos before the database is asked. Every
scan is logged as a Hive Check In, refused ones included, so the organisers can see who tried what. Two
gates scanning the same ticket at the same moment cannot both let it in: the ticket row is locked while
it is checked."""

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from event_hive.utils import calculations as calc
from event_hive.utils import notify
from event_hive.utils.permissions import require_event_access, require_role
from event_hive.utils.settings import get_settings

REASONS = {
	"ok": lambda t: _("Welcome!"),
	"reentry": lambda t: _("Checked in earlier today at {0}: re-entry.").format(_time(t.last_check_in)),
	"cancelled": lambda t: _("This ticket has been cancelled."),
	"not_confirmed": lambda t: _("The booking is not confirmed (unpaid or waiting for approval)."),
	"event_cancelled": lambda t: _("The event has been cancelled."),
	"too_early": lambda t: _("Check-in has not opened yet."),
	"ended": lambda t: _("The event has ended."),
	"wrong_day": lambda t: _("This ticket is not valid today."),
	"already_in": lambda t: _("Already checked in today at {0}.").format(_time(t.last_check_in)),
}


def _time(value) -> str:
	return get_datetime(value).strftime("%H:%M") if value else ""


def find_ticket(code: str):
	"""The ticket a scanned or typed code belongs to: (ticket name or None, reason code)."""
	if not code or not code.strip():
		return None, "empty"
	if code.strip().upper().startswith("TKT-") and frappe.db.exists("Hive Ticket", code.strip()):
		return code.strip(), "ok"
	body = calc.code_body(code)
	if not body or not calc.is_valid_code(body):
		return None, "typo"
	rows = frappe.db.sql(
		"select name from `tabHive Ticket` where ticket_code like %s", (f"%{body[:4]}-{body[4:]}",)
	)
	return (rows[0][0], "ok") if rows else (None, "unknown")


def _log(
	event,
	ticket=None,
	code=None,
	result="Rejected",
	reason=None,
	session=None,
	gate=None,
	method="Scan",
	direction="In",
):
	log = frappe.get_doc(
		{
			"doctype": "Hive Check In",
			"ticket": ticket.name if ticket else None,
			"code": (code or "")[:140],
			"event": event,
			"attendee_name": ticket.attendee_name if ticket else None,
			"ticket_type": ticket.ticket_type if ticket else None,
			"scanned_at": now_datetime(),
			"direction": direction,
			"result": result,
			"reason": reason,
			"session": session,
			"gate": gate,
			"method": method,
			"scanned_by": frappe.session.user,
		}
	)
	log.flags.ignore_permissions = True
	log.insert()
	return log


def _reject(event, code, reason, session=None, gate=None, method="Scan", ticket=None):
	log = _log(event, ticket, code, "Rejected", reason, session, gate, method)
	notify.checked_in(event, result="Rejected")
	payload = {"result": "Rejected", "message": reason, "log": log.name}
	if ticket:
		payload["ticket"] = ticket_card(ticket)
	return payload


def ticket_card(ticket) -> dict:
	"""What the check-in screen shows about a ticket."""
	ticket_type = (
		frappe.get_cached_value(
			"Hive Ticket Type",
			ticket.ticket_type,
			["ticket_name", "badge_label", "badge_color"],
			as_dict=True,
		)
		or frappe._dict()
	)
	event_color = frappe.get_cached_value("Hive Event", ticket.event, "badge_color")
	return {
		"name": ticket.name,
		"code": ticket.ticket_code,
		"attendee_name": ticket.attendee_name,
		"company": ticket.company,
		"job_title": ticket.job_title,
		"ticket_type": ticket_type.ticket_name,
		"badge_label": ticket_type.badge_label or ticket_type.ticket_name,
		"color": ticket_type.badge_color or event_color or "#4f46e5",
		"registration": ticket.registration,
		"badge_printed": cint(ticket.badge_printed),
		"status": ticket.status,
	}


def scan(
	code: str, event: str, gate: str | None = None, session: str | None = None, method: str = "Scan"
) -> dict:
	require_role("Hive Organizer", "Hive Check-in Staff")
	require_event_access(event)
	name, why = find_ticket(code)
	if not name:
		message = {
			"empty": _("Nothing was scanned."),
			"typo": _("That is not a valid ticket code. Check it for a typo."),
			"unknown": _("No ticket has this code."),
		}[why]
		return _reject(event, code, message, session, gate, method)
	# lock the ticket so two gates can't admit it at the same moment
	frappe.db.sql("select name from `tabHive Ticket` where name = %s for update", name)
	ticket = frappe.get_doc("Hive Ticket", name)
	if ticket.event != event:
		other = frappe.db.get_value("Hive Event", ticket.event, "event_name")
		return _reject(
			event,
			code,
			_("This ticket is for another event: {0}.").format(other),
			session,
			gate,
			method,
			ticket,
		)
	if session:
		return _session_scan(ticket, session, code, gate, method)

	event_doc = frappe.get_cached_doc("Hive Event", event)
	settings = get_settings()
	opens_at, ends_at = calc.checkin_window(
		get_datetime(event_doc.starts_on),
		get_datetime(event_doc.ends_on),
		cint(settings.checkin_opens_minutes),
	)
	valid_days = [
		get_datetime(d).date()
		for d in frappe.get_all(
			"Hive Ticket Type Day",
			filters={"parent": ticket.ticket_type, "parenttype": "Hive Ticket Type"},
			pluck="event_date",
		)
	]
	result, reason = calc.checkin_decision(
		ticket_status=ticket.status,
		booking_status=frappe.db.get_value("Hive Registration", ticket.registration, "status"),
		event_status=event_doc.status,
		now=now_datetime(),
		opens_at=opens_at,
		ends_at=ends_at,
		valid_days=valid_days,
		last_admitted=get_datetime(ticket.last_check_in) if ticket.last_check_in else None,
		allow_reentry=bool(cint(settings.allow_reentry)),
	)
	message = REASONS[reason](ticket)
	if reason == "too_early":
		message = _("Check-in opens at {0}.").format(frappe.format(opens_at, "Datetime"))
	if reason == "wrong_day":
		message = _("This ticket is valid on {0}.").format(
			", ".join(frappe.format(d, "Date") for d in valid_days)
		)
	if result == "Rejected":
		return _reject(event, code, message, None, gate, method, ticket)

	now = now_datetime()
	values = {"last_check_in": now, "check_ins": cint(ticket.check_ins) + 1}
	if not ticket.checked_in:
		values.update({"checked_in": 1, "first_check_in": now})
	frappe.db.set_value("Hive Ticket", ticket.name, values, update_modified=False)
	ticket.update(values)
	log = _log(event, ticket, code, result, None if result == "Admitted" else message, None, gate, method)
	if result == "Admitted":
		refresh_event_count(event)
		if ticket.attendee:
			from event_hive.utils import stats

			stats.refresh_attendee(ticket.attendee)
	notify.checked_in(event, result=result, attendee=ticket.attendee_name)
	return {
		"result": result,
		"message": message,
		"ticket": ticket_card(ticket),
		"log": log.name,
		"print_badge": bool(cint(settings.get("print_badge_on_check_in"))) and not cint(ticket.badge_printed),
		"badge_answers": badge_answers(ticket),
	}


def _session_scan(ticket, session: str, code: str, gate, method) -> dict:
	"""At a workshop door: the ticket must be valid and, for sessions with booked seats, have a seat."""
	info = frappe.db.get_value(
		"Hive Session", session, ["event", "title", "requires_booking", "status"], as_dict=True
	)
	if not info or info.event != ticket.event:
		frappe.throw(_("Choose a session of this event."))
	if ticket.status != "Valid":
		return _reject(
			ticket.event, code, _("This ticket has been cancelled."), session, gate, method, ticket
		)
	booking = frappe.db.get_value(
		"Hive Session Booking",
		{"session": session, "ticket": ticket.name, "status": ("in", ("Booked", "Attended"))},
		["name", "status"],
		as_dict=True,
	)
	if cint(info.requires_booking) and not booking:
		return _reject(
			ticket.event, code, _("No seat booked for {0}.").format(info.title), session, gate, method, ticket
		)
	result = "Re-entry" if booking and booking.status == "Attended" else "Admitted"
	if booking and booking.status == "Booked":
		frappe.db.set_value(
			"Hive Session Booking", booking.name, {"status": "Attended", "checked_in_on": now_datetime()}
		)
	log = _log(ticket.event, ticket, code, result, None, session, gate, method)
	from event_hive.utils import stats

	stats.refresh_session(session)
	notify.checked_in(ticket.event, result=result, session=session)
	return {
		"result": result,
		"message": _("Welcome to {0}!").format(info.title)
		if result == "Admitted"
		else _("Already in this session."),
		"ticket": ticket_card(ticket),
		"log": log.name,
	}


def badge_answers(ticket) -> list[dict]:
	"""Answers to the registration questions marked 'Print on the Badge' (e.g. pronouns)."""
	from event_hive.utils.registrations import answers_of

	answers = answers_of(ticket.answers)
	rows = frappe.get_all(
		"Hive Event Question",
		filters={"parent": ticket.event, "parenttype": "Hive Event", "show_on_badge": 1},
		fields=["label", "answer_key"],
		order_by="idx asc",
	)
	return [
		{"label": r.label, "value": answers.get(r.answer_key)}
		for r in rows
		if answers.get(r.answer_key) not in (None, "")
	]


def refresh_event_count(event: str):
	count = frappe.db.count("Hive Ticket", {"event": event, "status": "Valid", "checked_in": 1})
	frappe.db.set_value("Hive Event", event, "checked_in_count", count, update_modified=False)


def search(event: str, txt: str) -> list[dict]:
	require_role("Hive Organizer", "Hive Check-in Staff")
	require_event_access(event)
	txt = (txt or "").strip()
	if len(txt) < 2:
		return []
	like = f"%{txt}%"
	return frappe.db.sql(
		"""select t.name, t.ticket_code, t.attendee_name, t.attendee_email, t.company, t.status, t.checked_in,
			t.last_check_in, tt.ticket_name as ticket_type, t.registration
		from `tabHive Ticket` t left join `tabHive Ticket Type` tt on tt.name = t.ticket_type
		where t.event = %(event)s and (t.attendee_name like %(like)s or t.attendee_email like %(like)s
			or t.company like %(like)s or t.ticket_code like %(like)s or t.registration like %(like)s)
		order by t.status desc, t.attendee_name limit 12""",
		{"event": event, "like": like},
		as_dict=True,
	)


def manual(ticket: str, event: str, gate: str | None = None) -> dict:
	code = frappe.db.get_value("Hive Ticket", ticket, "ticket_code")
	return scan(code or ticket, event, gate, method="Manual")


def undo(log_name: str) -> dict:
	"""Take back a check-in made by mistake (the wrong person's ticket was scanned)."""
	require_role("Hive Organizer", "Hive Check-in Staff")
	log = frappe.get_doc("Hive Check In", log_name)
	require_event_access(log.event)
	if log.result == "Rejected" or not log.ticket:
		frappe.throw(_("Only check-ins that let someone in can be taken back."))
	frappe.delete_doc("Hive Check In", log.name, ignore_permissions=True)
	if log.session:
		frappe.db.set_value(
			"Hive Session Booking",
			{"session": log.session, "ticket": log.ticket, "status": "Attended"},
			{"status": "Booked", "checked_in_on": None},
		)
		from event_hive.utils import stats

		stats.refresh_session(log.session)
	else:
		admitted = frappe.get_all(
			"Hive Check In",
			filters={
				"ticket": log.ticket,
				"result": ("in", ("Admitted", "Re-entry")),
				"session": ("is", "not set"),
			},
			fields=["scanned_at"],
			order_by="scanned_at asc",
		)
		frappe.db.set_value(
			"Hive Ticket",
			log.ticket,
			{
				"checked_in": 1 if admitted else 0,
				"first_check_in": admitted[0].scanned_at if admitted else None,
				"last_check_in": admitted[-1].scanned_at if admitted else None,
				"check_ins": len(admitted),
			},
			update_modified=False,
		)
		refresh_event_count(log.event)
	notify.checked_in(log.event, result="Undone")
	return {"ok": True}


def stats(event: str, session: str | None = None) -> dict:
	require_role("Hive Organizer", "Hive Check-in Staff")
	require_event_access(event)
	expected = frappe.db.count("Hive Ticket", {"event": event, "status": "Valid"})
	inside = frappe.db.count("Hive Ticket", {"event": event, "status": "Valid", "checked_in": 1})
	by_type = frappe.db.sql(
		"""select tt.ticket_name as ticket_type, count(*) as expected, sum(t.checked_in) as checked_in
		from `tabHive Ticket` t left join `tabHive Ticket Type` tt on tt.name = t.ticket_type
		where t.event = %s and t.status = 'Valid' group by t.ticket_type order by tt.sort_order""",
		event,
		as_dict=True,
	)
	recent_filters = {"event": event}
	if session:
		recent_filters["session"] = session
	recent = frappe.get_all(
		"Hive Check In",
		filters=recent_filters,
		fields=["name", "attendee_name", "ticket", "result", "reason", "scanned_at", "gate", "session"],
		order_by="scanned_at desc",
		limit=12,
	)
	last_15 = frappe.db.count(
		"Hive Check In",
		{
			"event": event,
			"result": "Admitted",
			"scanned_at": (">", frappe.utils.add_to_date(now_datetime(), minutes=-15)),
		},
	)
	out = {
		"expected": expected,
		"checked_in": inside,
		"by_type": by_type,
		"recent": recent,
		"last_15_min": last_15,
	}
	if session:
		info = frappe.db.get_value(
			"Hive Session", session, ["title", "booked", "checked_in", "capacity"], as_dict=True
		)
		out["session"] = info
	return out
