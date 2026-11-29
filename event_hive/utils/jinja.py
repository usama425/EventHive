"""Helpers for print formats, emails and web pages (registered as Jinja methods in hooks.py)."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, get_url, money_in_words

from event_hive.utils import calculations as calc
from event_hive.utils import qr
from event_hive.utils.settings import get_settings, organiser_name


def hive_org(event=None) -> dict:
	settings = get_settings()
	event_doc = frappe.get_cached_doc("Hive Event", event) if isinstance(event, str) and event else event
	return frappe._dict(
		name=organiser_name(event_doc),
		logo=settings.logo,
		email=(event_doc.contact_email if event_doc else None) or settings.email,
		phone=settings.phone,
		website=settings.website,
		address=settings.address,
	)


def hive_time(value) -> str:
	minutes = calc.to_minutes(value)
	if minutes is None:
		return ""
	return f"{minutes // 60:02d}:{minutes % 60:02d}"


def hive_when(starts, ends=None) -> str:
	"""'Fri 20 Nov 2026, 09:00 - 17:30', '20 - 22 Nov 2026' or '30 Nov - 2 Dec 2026'."""
	if not starts:
		return ""
	start = get_datetime(starts)
	end = get_datetime(ends) if ends else None

	def day(d, year=True):
		return f"{d.day} {d.strftime('%b')}" + (f" {d.year}" if year else "")

	if not end or end.date() == start.date():
		text = f"{start.strftime('%a')} {day(start)}, {start.strftime('%H:%M')}"
		return text + (f" – {end.strftime('%H:%M')}" if end else "")
	if (start.year, start.month) == (end.year, end.month):
		return f"{start.day} – {day(end)}"
	if start.year == end.year:
		return f"{day(start, False)} – {day(end)}"
	return f"{day(start)} – {day(end)}"


def hive_qr(text: str, scale: int = 5) -> str:
	return qr.data_uri(text, scale)


def hive_money_words(amount, currency=None) -> str:
	return money_in_words(flt(amount), currency)


def hive_event(event: str) -> frappe._dict:
	"""What an email, ticket or certificate says about the event."""
	ev = frappe.get_cached_doc("Hive Event", event)
	venue = frappe.get_cached_doc("Hive Venue", ev.venue) if ev.venue else None
	return frappe._dict(
		name=ev.name,
		title=ev.event_name,
		when=hive_when(ev.starts_on, ev.ends_on),
		starts_on=ev.starts_on,
		ends_on=ev.ends_on,
		format=ev.event_format,
		online=ev.event_format != "In Person",
		online_platform=ev.online_platform,
		venue=venue.venue_name if venue else None,
		address=(venue.address or "") if venue else "",
		city=venue.city if venue else None,
		directions=venue.directions if venue else None,
		page=get_url("/" + ev.route) if ev.route and cint(ev.published) else None,
		badge_color=ev.badge_color or "#4f46e5",
		banner=ev.banner_image,
	)


def hive_ticket_type(ticket_type: str) -> frappe._dict:
	row = frappe.get_cached_value(
		"Hive Ticket Type", ticket_type, ["ticket_name", "badge_label", "badge_color", "event"], as_dict=True
	)
	if not row:
		return frappe._dict(ticket_name=ticket_type, badge_label=ticket_type, color="#4f46e5")
	color = row.badge_color or frappe.get_cached_value("Hive Event", row.event, "badge_color") or "#4f46e5"
	return frappe._dict(
		ticket_name=row.ticket_name, badge_label=row.badge_label or row.ticket_name, color=color
	)


def hive_booking_tickets(registration: str) -> list:
	"""The valid tickets of a booking, with what a ticket page needs."""
	rows = frappe.get_all(
		"Hive Ticket",
		filters={"registration": registration, "status": "Valid"},
		fields=[
			"name",
			"ticket_code",
			"attendee_name",
			"attendee_email",
			"company",
			"job_title",
			"ticket_type",
			"price",
		],
		order_by="creation asc",
	)
	for row in rows:
		row.type = hive_ticket_type(row.ticket_type)
		row.qr = qr.data_uri(row.ticket_code, 5)
	return rows


def hive_badge(ticket) -> frappe._dict:
	from event_hive.utils.checkin import badge_answers

	doc = frappe.get_doc("Hive Ticket", ticket) if isinstance(ticket, str) else ticket
	settings = get_settings()
	return frappe._dict(
		name=doc.attendee_name,
		company=doc.company if cint(settings.show_company_on_badge) else None,
		job_title=doc.job_title if cint(settings.show_company_on_badge) else None,
		type=hive_ticket_type(doc.ticket_type),
		answers=badge_answers(doc),
		qr=qr.data_uri(doc.ticket_code, 4),
		size=settings.badge_size or "A6",
	)


def hive_agenda(event: str, published_only: bool = False) -> list:
	"""Scheduled sessions by day, then time, for the run sheet."""
	filters = {"event": event, "status": "Scheduled"}
	if published_only:
		filters["published"] = 1
	sessions = frappe.get_all(
		"Hive Session",
		filters=filters,
		fields=[
			"name",
			"title",
			"session_type",
			"track",
			"room",
			"session_date",
			"start_time",
			"end_time",
			"requires_booking",
			"booked",
			"capacity",
		],
		order_by="session_date asc, start_time asc, room asc",
	)
	days = {}
	for s in sessions:
		s.time = f"{hive_time(s.start_time)} – {hive_time(s.end_time)}"
		s.room_name = frappe.get_cached_value("Hive Room", s.room, "room_name") if s.room else ""
		s.speakers = ", ".join(
			frappe.get_all(
				"Hive Session Speaker",
				filters={"parent": s.name, "parenttype": "Hive Session"},
				pluck="speaker_name",
				order_by="idx asc",
			)
		)
		days.setdefault(s.session_date, []).append(s)
	return [frappe._dict(date=d, label=frappe.format(d, "Date"), sessions=rows) for d, rows in days.items()]


def hive_certificate(ticket) -> frappe._dict:
	doc = frappe.get_doc("Hive Ticket", ticket) if isinstance(ticket, str) else ticket
	ev = frappe.get_cached_doc("Hive Event", doc.event)
	return frappe._dict(
		attendee=doc.attendee_name,
		event=ev.event_name,
		when=hive_when(ev.starts_on, ev.ends_on),
		hours=flt(ev.certificate_hours),
		signatory=ev.certificate_signatory,
		signatory_title=ev.certificate_signatory_title,
		organiser=organiser_name(ev),
		attended=cint(doc.checked_in),
		code=doc.ticket_code,
		verify=get_url(f"/booking?verify={doc.ticket_code}"),
	)


def hive_payment_terms() -> str:
	return get_settings().offline_payment_instructions or _(
		"Please pay by bank transfer, quoting the invoice number."
	)


def hive_event_cards(limit=None, past=False) -> list:
	"""Published events as cards, for the events page and the Upcoming Events web block."""
	from event_hive.utils.website import event_cards

	return event_cards(limit, past)
