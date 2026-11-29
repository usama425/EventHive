"""Desk endpoints for the forms and the Event Hub, Agenda Builder and Check-in pages. Every call checks the
user's role and that they are on the event's team (see utils/permissions.py)."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from event_hive.utils import (
	agenda,
	cfp,
	checkin,
	dashboard,
	events,
	payments,
	registrations,
	sponsors,
	waitlist,
)
from event_hive.utils.permissions import require_event_access, require_role


def _doc(doctype: str, name: str, ptype: str = "write"):
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


# ---------------------------------------------------------------- events


@frappe.whitelist()
def hub(event: str):
	return dashboard.hub(event)


@frappe.whitelist()
def publish_event(event: str, published: int):
	doc = events.set_published(event, bool(cint(published)))
	return {"published": doc.published, "route": doc.route, "status": doc.status}


@frappe.whitelist()
def cancel_event(event: str, reason: str, refund: str = "Full"):
	require_role("Hive Organizer")
	return {"cancelled_bookings": events.cancel_event(event, reason, "None" if refund == "None" else "Full")}


@frappe.whitelist()
def copy_event(event: str, event_name: str, starts_on: str):
	require_role("Hive Organizer")
	require_event_access(event)
	return events.copy_event(event, event_name, starts_on)


@frappe.whitelist()
def event_stock(event: str):
	require_event_access(event)
	from event_hive.utils import inventory

	return inventory.refresh_counters(event)


@frappe.whitelist()
def process_waitlist(event: str):
	require_role("Hive Organizer")
	require_event_access(event)
	return {"offered": waitlist.process(event)}


@frappe.whitelist()
def send_announcement(name: str):
	doc = _doc("Hive Announcement", name)
	if doc.send_after and frappe.utils.get_datetime(doc.send_after) > frappe.utils.now_datetime():
		doc.db_set("status", "Scheduled")
		return {"status": "Scheduled"}
	return {"status": "Sent", "recipients": events.send_announcement(doc)}


@frappe.whitelist()
def announcement_count(name: str):
	return len(events.announcement_recipients(_doc("Hive Announcement", name, "read")))


# ---------------------------------------------------------------- bookings


@frappe.whitelist()
def place_booking(registration: str, payment_method: str | None = None):
	doc = _doc("Hive Registration", registration)
	registrations.place(doc, "Desk", payment_method or "At the Desk")
	return doc.status


@frappe.whitelist()
def confirm_booking(registration: str):
	require_role("Hive Organizer")
	doc = _doc("Hive Registration", registration)
	registrations.confirm(doc)
	return doc.status


@frappe.whitelist()
def approve_booking(registration: str):
	require_role("Hive Organizer")
	return registrations.approve(_doc("Hive Registration", registration)).status


@frappe.whitelist()
def reject_booking(registration: str, reason: str):
	require_role("Hive Organizer")
	return registrations.reject(_doc("Hive Registration", registration), reason).status


@frappe.whitelist()
def refund_preview(registration: str):
	doc = _doc("Hive Registration", registration, "read")
	percent, amount = registrations.refund_for_buyer(doc)
	return {"percent": percent, "amount": amount, "paid": flt(doc.paid_amount) - flt(doc.refunded_amount)}


@frappe.whitelist()
def cancel_booking(registration: str, reason: str | None = None, refund: str = "Policy"):
	require_role("Hive Organizer", "Hive Finance")
	if refund not in ("Policy", "Full", "None"):
		frappe.throw(_("Choose how much to refund."))
	return registrations.cancel_booking(_doc("Hive Registration", registration), reason, refund=refund).status


@frappe.whitelist()
def take_payment(
	target_doctype: str, target: str, amount: float, payment_mode: str, reference: str | None = None
):
	if target_doctype not in ("Hive Registration", "Hive Sponsorship"):
		frappe.throw(_("Payments are for bookings and sponsorships."))
	require_role("Hive Organizer", "Hive Check-in Staff", "Hive Finance")
	doc = _doc(target_doctype, target, "read")
	require_event_access(doc.event)
	return payments.record_payment(doc, flt(amount), payment_mode, reference).name


@frappe.whitelist()
def resend_confirmation(registration: str):
	from event_hive.utils import emails, notify

	doc = _doc("Hive Registration", registration, "read")
	if not notify.can_send_email():
		frappe.throw(_("Set up an outgoing email account first."))
	if doc.status == "Confirmed":
		emails.booking_confirmed(doc)
	elif doc.status in ("Pending Payment", "Pending Approval"):
		emails.booking_pending(doc)
	else:
		frappe.throw(_("There is nothing to send for a booking that is {0}.").format(_(doc.status).lower()))
	return True


@frappe.whitelist()
def booking_link(registration: str):
	doc = _doc("Hive Registration", registration, "read")
	return registrations.booking_url(doc)


# ---------------------------------------------------------------- tickets


@frappe.whitelist()
def transfer_ticket(
	ticket: str, full_name: str, email: str, company: str | None = None, job_title: str | None = None
):
	_doc("Hive Ticket", ticket)
	return registrations.transfer_ticket(ticket, full_name, email, company, job_title).ticket_code


@frappe.whitelist()
def cancel_ticket(ticket: str, reason: str | None = None, refund: float = 0):
	require_role("Hive Organizer", "Hive Finance")
	_doc("Hive Ticket", ticket)
	registrations.cancel_ticket(ticket, reason, flt(refund))
	return True


@frappe.whitelist()
def resend_ticket(ticket: str):
	from event_hive.utils import emails, notify

	doc = _doc("Hive Ticket", ticket, "read")
	if not doc.attendee_email:
		frappe.throw(_("This ticket has no email address."))
	if not notify.can_send_email():
		frappe.throw(_("Set up an outgoing email account first."))
	emails.ticket_issued(doc.name)
	return True


@frappe.whitelist()
def ticket_link(ticket: str):
	return registrations.ticket_url(_doc("Hive Ticket", ticket, "read"))


@frappe.whitelist()
def book_seat(ticket: str, session: str):
	_doc("Hive Ticket", ticket)
	return agenda.book_seat(ticket, session)


@frappe.whitelist()
def cancel_seat(ticket: str, session: str):
	_doc("Hive Ticket", ticket)
	agenda.cancel_seat(ticket, session)
	return True


# ---------------------------------------------------------------- check-in


@frappe.whitelist()
def checkin_scan(code: str, event: str, gate: str | None = None, session: str | None = None):
	return checkin.scan(code, event, gate, session)


@frappe.whitelist()
def checkin_search(event: str, txt: str):
	return checkin.search(event, txt)


@frappe.whitelist()
def checkin_manual(ticket: str, event: str, gate: str | None = None):
	return checkin.manual(ticket, event, gate)


@frappe.whitelist()
def checkin_undo(log: str):
	return checkin.undo(log)


@frappe.whitelist()
def checkin_stats(event: str, session: str | None = None):
	return checkin.stats(event, session)


@frappe.whitelist()
def checkin_options(event: str):
	"""Ticket types for walk-in sales and today's sessions with booked seats, for the Check-in page."""
	require_event_access(event)
	from event_hive.utils import inventory

	current = inventory.stock(event)
	types = [
		{
			"name": t.name,
			"ticket_name": t.ticket_name,
			"price": flt(t.price) if t.ticket_class == "Paid" else 0,
			"left": t.left,
		}
		for t in current.types
		if cint(t.is_active) and t.ticket_class != "Complimentary"
	]
	sessions = frappe.get_all(
		"Hive Session",
		filters={"event": event, "status": "Scheduled"},
		fields=["name", "title", "session_date", "start_time", "requires_booking"],
		order_by="starts_at asc",
	)
	for s in sessions:
		s.start_time = str(s.start_time)[:5] if s.start_time else ""
	modes = frappe.get_all(
		"Hive Payment Mode",
		filters={"is_active": 1},
		fields=["name", "requires_reference"],
		order_by="sort_order asc",
	)
	return {"types": types, "sessions": sessions, "modes": modes}


@frappe.whitelist()
def walk_in(
	event: str,
	ticket_type: str,
	attendee_name: str,
	email: str | None = None,
	company: str | None = None,
	payment_mode: str | None = None,
	reference: str | None = None,
	gate: str | None = None,
):
	require_role("Hive Organizer", "Hive Check-in Staff")
	require_event_access(event)
	ticket, _event = registrations.walk_in(
		event, ticket_type, attendee_name, email or None, company, payment_mode, reference
	)
	return checkin.scan(ticket.ticket_code, event, gate, method="Walk-in")


@frappe.whitelist()
def badge_printed(ticket: str):
	require_role("Hive Organizer", "Hive Check-in Staff")
	event = frappe.db.get_value("Hive Ticket", ticket, "event")
	require_event_access(event)
	frappe.db.set_value("Hive Ticket", ticket, "badge_printed", 1, update_modified=False)
	return True


# ---------------------------------------------------------------- agenda


@frappe.whitelist()
def agenda_data(event: str):
	require_event_access(event)
	return agenda.get_agenda(event)


@frappe.whitelist()
def schedule_session(session: str, session_date: str, start: int, end: int, room: str | None = None):
	return agenda.schedule(session, session_date, cint(start), cint(end), room)


@frappe.whitelist()
def move_session(args, field_map):
	"""Drag and drop in the Hive Session calendar: the same checks as the Agenda Builder."""
	from frappe.utils import get_datetime

	args = frappe._dict(frappe.parse_json(args))
	field_map = frappe._dict(frappe.parse_json(field_map))
	start = get_datetime(args.get(field_map.start))
	session = frappe.db.get_value("Hive Session", args.name, ["room", "duration"], as_dict=True)
	end = get_datetime(args.get(field_map.end)) if args.get(field_map.end) else None
	start_minutes = start.hour * 60 + start.minute
	end_minutes = (
		end.hour * 60 + end.minute
		if end and end.date() == start.date()
		else start_minutes + (cint(session.duration) or 30)
	)
	return agenda.schedule(args.name, str(start.date()), start_minutes, end_minutes, session.room)


@frappe.whitelist()
def unschedule_session(session: str):
	return agenda.unschedule(session)


@frappe.whitelist()
def add_session(
	event: str,
	title: str,
	session_type: str = "Talk",
	session_date: str | None = None,
	start: int | None = None,
	end: int | None = None,
	room: str | None = None,
	track: str | None = None,
):
	require_event_access(event)
	return agenda.add_session(event, title, session_type, session_date, start, end, room, track)


# ---------------------------------------------------------------- proposals


@frappe.whitelist()
def review_proposal(proposal: str, score: int, recommendation: str, comments: str | None = None):
	return cfp.add_review(proposal, cint(score), recommendation, comments)


@frappe.whitelist()
def my_review(proposal: str):
	return cfp.my_review(proposal)


@frappe.whitelist()
def proposal_identity(proposal: str):
	return cfp.identity(proposal)


@frappe.whitelist()
def decide_proposal(proposal: str, decision: str, notes: str | None = None):
	doc = cfp.decide(proposal, decision, notes)
	return {"status": doc.status, "session": doc.session, "speaker": doc.speaker}


# ---------------------------------------------------------------- sponsorships


@frappe.whitelist()
def confirm_sponsorship(sponsorship: str):
	require_role("Hive Organizer")
	return sponsors.confirm(_doc("Hive Sponsorship", sponsorship)).status


@frappe.whitelist()
def cancel_sponsorship(sponsorship: str, reason: str | None = None):
	require_role("Hive Organizer")
	return sponsors.cancel(_doc("Hive Sponsorship", sponsorship), reason).status


@frappe.whitelist()
def issue_passes(sponsorship: str):
	require_role("Hive Organizer")
	return sponsors.issue_passes(_doc("Hive Sponsorship", sponsorship))


# ---------------------------------------------------------------- sample data


@frappe.whitelist()
def load_sample_data():
	require_role()
	from event_hive.utils import demo

	return demo.load()
