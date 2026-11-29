"""The event itself: validation and status, publishing, cancelling an event, copying it into next year's
edition, and announcements to its attendees."""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, now_datetime

from event_hive.utils import calculations as calc
from event_hive.utils.settings import default_currency, get_settings


def compute_status(doc) -> str:
	if doc.status == "Cancelled":
		return "Cancelled"
	now = now_datetime()
	if doc.ends_on and get_datetime(doc.ends_on) < now:
		return "Completed"
	if not cint(doc.published):
		return "Draft"
	if doc.starts_on and get_datetime(doc.starts_on) <= now:
		return "Live"
	closes = doc.registration_closes or doc.starts_on
	if cint(doc.sales_paused) or (closes and get_datetime(closes) < now):
		return "Sales Closed"
	return "Published"


def validate_event(doc):
	doc.currency = doc.currency or default_currency()
	if doc.starts_on and doc.ends_on and get_datetime(doc.ends_on) <= get_datetime(doc.starts_on):
		frappe.throw(_("The event must end after it starts."))
	if (
		doc.registration_closes
		and doc.ends_on
		and get_datetime(doc.registration_closes) > get_datetime(doc.ends_on)
	):
		frappe.throw(_("Registration can't close after the event has ended."))
	if (
		doc.registration_opens
		and doc.registration_closes
		and get_datetime(doc.registration_opens) >= get_datetime(doc.registration_closes)
	):
		frappe.throw(_("Registration must open before it closes."))
	if doc.event_format == "Online":
		doc.venue = None
	elif not doc.venue:
		frappe.throw(_("Choose the venue."))
	if doc.is_new():
		settings = get_settings()
		for field, default in (
			("full_refund_days", "default_full_refund_days"),
			("partial_refund_days", "default_partial_refund_days"),
			("partial_refund_percent", "default_partial_refund_percent"),
		):
			if not doc.get(field):
				doc.set(field, settings.get(default))
	taken = set()
	for q in doc.questions:
		if not q.answer_key or q.answer_key in taken:
			q.answer_key = calc.question_key(q.label, taken)
		taken.add(q.answer_key)
		if q.question_type == "Select" and not (q.options or "").strip():
			frappe.throw(_("Question {0}: add the choices, one per line.").format(frappe.bold(q.label)))
	seen = set()
	for row in doc.team:
		if (row.user, row.team_role) in seen:
			frappe.throw(_("{0} is on the team twice as {1}.").format(row.user, row.team_role))
		seen.add((row.user, row.team_role))
	doc.total_budget = calc.money(sum(flt(r.budget_amount) for r in doc.budget_lines))
	if cint(doc.capacity) < 0 or cint(doc.max_tickets_per_order) < 0:
		frappe.throw(_("Capacity and order limits can't be negative."))
	doc.status = compute_status(doc)


def questions_of(event: str, applies_to: str | None = None) -> list[dict]:
	filters = {"parent": event, "parenttype": "Hive Event"}
	if applies_to:
		filters["applies_to"] = applies_to
	return frappe.get_all(
		"Hive Event Question",
		filters=filters,
		fields=[
			"label",
			"question_type",
			"options",
			"reqd",
			"applies_to",
			"answer_key as key",
			"show_on_badge",
		],
		order_by="idx asc",
	)


def refresh_statuses() -> int:
	"""Move events through Published / Sales Closed / Live / Completed as time passes."""
	changed = 0
	for row in frappe.get_all(
		"Hive Event",
		filters={"status": ("not in", ("Cancelled", "Completed"))},
		fields=["name", "status", "published", "sales_paused", "starts_on", "ends_on", "registration_closes"],
	):
		status = compute_status(row)
		if status != row.status:
			frappe.db.set_value("Hive Event", row.name, "status", status, update_modified=False)
			changed += 1
	return changed


# ---------------------------------------------------------------- actions


def set_published(event: str, published: bool):
	doc = frappe.get_doc("Hive Event", event)
	doc.check_permission("write")
	if published and not frappe.db.exists("Hive Ticket Type", {"event": event, "is_active": 1}):
		frappe.throw(_("Add at least one ticket type before publishing the event."))
	doc.published = 1 if published else 0
	doc.save()
	return doc


def cancel_event(event: str, reason: str, refund: str = "Full") -> int:
	"""Cancel the event and every booking, with refunds (Full or None) waiting for the finance team."""
	from event_hive.utils import registrations

	doc = frappe.get_doc("Hive Event", event)
	doc.check_permission("write")
	if doc.status == "Cancelled":
		frappe.throw(_("The event is already cancelled."))
	doc.status = "Cancelled"
	doc.sales_paused = 1
	doc.flags.ignore_permissions = True
	doc.save()
	count = 0
	for name in frappe.get_all(
		"Hive Registration",
		filters={"event": event, "status": ("in", ("Confirmed", "Pending Payment", "Pending Approval"))},
		pluck="name",
	):
		registrations.cancel_booking(
			frappe.get_doc("Hive Registration", name),
			_("The event was cancelled: {0}").format(reason),
			refund=refund,
		)
		count += 1
	for name in frappe.get_all(
		"Hive Session", filters={"event": event, "status": ("!=", "Cancelled")}, pluck="name"
	):
		frappe.db.set_value("Hive Session", name, "status", "Cancelled")
	for name in frappe.get_all(
		"Hive Waitlist Entry",
		filters={"event": event, "status": ("in", ("Waiting", "Offered"))},
		pluck="name",
	):
		frappe.db.set_value("Hive Waitlist Entry", name, "status", "Withdrawn")
	doc.add_comment("Comment", _("Event cancelled: {0}").format(reason))
	return count


def copy_event(event: str, event_name: str, starts_on: str) -> str:
	"""Next year's edition: the event with its ticket types, questions, team, budget, sponsorship packages
	and booths, every date moved by the same amount. Sessions, bookings and sponsors are not copied."""
	source = frappe.get_doc("Hive Event", event)
	shift = get_datetime(starts_on) - get_datetime(source.starts_on)

	def moved(value):
		return get_datetime(value) + shift if value else None

	new = frappe.copy_doc(source)
	new.update(
		{
			"event_name": event_name,
			"starts_on": moved(source.starts_on),
			"ends_on": moved(source.ends_on),
			"registration_opens": moved(source.registration_opens),
			"registration_closes": moved(source.registration_closes),
			"proposal_deadline": moved(source.proposal_deadline),
			"status": "Draft",
			"published": 0,
			"route": None,
			"sales_paused": 0,
		}
	)
	for field in (
		"tickets_sold",
		"checked_in_count",
		"ticket_revenue",
		"sponsorship_revenue",
		"average_rating",
		"nps",
		"feedback_requested_on",
	):
		new.set(field, 0 if field != "feedback_requested_on" else None)
	new.insert()
	type_map = {}
	for ticket_type in frappe.get_all("Hive Ticket Type", filters={"event": event}, pluck="name"):
		old = frappe.get_doc("Hive Ticket Type", ticket_type)
		copy = frappe.copy_doc(old)
		copy.update(
			{
				"event": new.name,
				"sold": 0,
				"held": 0,
				"sales_start": moved(old.sales_start),
				"sales_end": moved(old.sales_end),
			}
		)
		for day in copy.valid_days:
			day.event_date = (get_datetime(day.event_date) + shift).date()
		copy.insert()
		type_map[old.name] = copy.name
	for package in frappe.get_all("Hive Sponsorship Package", filters={"event": event}, pluck="name"):
		copy = frappe.copy_doc(frappe.get_doc("Hive Sponsorship Package", package))
		copy.event = new.name
		copy.pass_ticket_type = type_map.get(copy.pass_ticket_type)
		copy.insert()
	for booth in frappe.get_all("Hive Booth", filters={"event": event}, pluck="name"):
		copy = frappe.copy_doc(frappe.get_doc("Hive Booth", booth))
		copy.update({"event": new.name, "status": "Available", "sponsorship": None, "sponsor": None})
		copy.insert()
	return new.name


# ---------------------------------------------------------------- announcements


def announcement_recipients(doc) -> list[dict]:
	"""People an announcement goes to: email, name and their personal link."""
	from event_hive.utils.registrations import ticket_url

	people: dict = {}
	audience = doc.audience
	if audience in ("Confirmed Attendees", "One Ticket Type", "Checked-in Attendees", "Not Checked In"):
		filters = {"event": doc.event, "status": "Valid", "attendee_email": ("is", "set")}
		if audience == "One Ticket Type":
			filters["ticket_type"] = doc.ticket_type
		elif audience == "Checked-in Attendees":
			filters["checked_in"] = 1
		elif audience == "Not Checked In":
			filters["checked_in"] = 0
		for t in frappe.get_all(
			"Hive Ticket", filters=filters, fields=["name", "attendee_name", "attendee_email", "access_key"]
		):
			people.setdefault(
				t.attendee_email, {"email": t.attendee_email, "name": t.attendee_name, "link": ticket_url(t)}
			)
	elif audience == "Speakers":
		for s in frappe.db.sql(
			"""select distinct sp.full_name, sp.email from `tabHive Speaker` sp
			inner join `tabHive Session Speaker` ss on ss.speaker = sp.name and ss.parenttype = 'Hive Session'
			inner join `tabHive Session` s on s.name = ss.parent
			where s.event = %s and s.status != 'Cancelled' and ifnull(sp.email, '') != ''""",
			doc.event,
			as_dict=True,
		):
			people.setdefault(s.email, {"email": s.email, "name": s.full_name, "link": None})
	elif audience == "Sponsors":
		for s in frappe.get_all(
			"Hive Sponsorship",
			filters={"event": doc.event, "status": "Confirmed", "contact_email": ("is", "set")},
			fields=["contact_email", "contact_name", "sponsor"],
		):
			people.setdefault(
				s.contact_email, {"email": s.contact_email, "name": s.contact_name or s.sponsor, "link": None}
			)
	elif audience == "Waitlist":
		for w in frappe.get_all(
			"Hive Waitlist Entry",
			filters={"event": doc.event, "status": "Waiting"},
			fields=["email", "full_name"],
		):
			people.setdefault(w.email, {"email": w.email, "name": w.full_name, "link": None})
	return [p for p in people.values() if not p["email"].endswith(".invalid")]


def send_announcement(doc) -> int:
	from event_hive.utils import emails

	if doc.status == "Sent":
		frappe.throw(_("This announcement has already been sent."))
	event_name = frappe.get_cached_value("Hive Event", doc.event, "event_name")
	sent = 0
	for person in announcement_recipients(doc):
		message = (
			(doc.message or "")
			.replace("{{ attendee_name }}", frappe.utils.escape_html(person["name"] or ""))
			.replace("{{ event_name }}", frappe.utils.escape_html(event_name))
			.replace("{{ booking_link }}", person["link"] or "")
		)
		if emails.announcement(person, doc.subject, message, doc):
			sent += 1
	frappe.db.set_value(
		"Hive Announcement", doc.name, {"status": "Sent", "sent_on": now_datetime(), "recipients": sent}
	)
	return sent


def due_announcements() -> int:
	count = 0
	for name in frappe.get_all(
		"Hive Announcement",
		filters={"status": "Scheduled", "send_after": ("<=", now_datetime())},
		pluck="name",
	):
		send_announcement(frappe.get_doc("Hive Announcement", name))
		count += 1
	return count


def feedback_due() -> list[str]:
	"""Completed events whose feedback emails are due and not sent yet."""
	settings = get_settings()
	if not cint(settings.send_feedback_request):
		return []
	cutoff = add_to_date(now_datetime(), hours=-cint(settings.feedback_delay_hours))
	return frappe.get_all(
		"Hive Event",
		filters={
			"status": "Completed",
			"ends_on": ("between", (add_to_date(now_datetime(), days=-7), cutoff)),
			"feedback_requested_on": ("is", "not set"),
		},
		pluck="name",
	)
