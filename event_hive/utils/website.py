"""What the public pages show: the events list, an event's page (tickets, agenda, speakers, sponsors, venue
map), the checkout, and the booking / ticket page reached from the emails with a secret key."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, now_datetime

from event_hive.utils import agenda, inventory, sponsors
from event_hive.utils.jinja import hive_event, hive_when
from event_hive.utils.registrations import sale_closed_reason
from event_hive.utils.settings import (
	get_settings,
	max_per_order,
	offline_payment_allowed,
	online_payment_gateway,
)

STATE_LABELS = {
	"sold_out": "Sold out",
	"not_yet": "Not on sale yet",
	"ended": "Sale ended",
}


def money(value, currency) -> str:
	return frappe.utils.fmt_money(flt(value), currency=currency)


def ticket_options(event, unlocked: set | None = None, offer=None) -> list[dict]:
	"""The ticket types a visitor can see on the event page, with price and availability."""
	ev = frappe.get_cached_doc("Hive Event", event) if isinstance(event, str) else event
	current = inventory.stock(ev.name, exclude_offer=offer.name if offer else None)
	now = now_datetime()
	rows = []
	for row in current.types:
		state = inventory.sale_state(row, now, "Website", unlocked)
		if state in ("inactive", "organisers_only", "hidden"):
			continue
		if offer and offer.ticket_type and offer.ticket_type != row.name:
			continue
		left = row.left
		show_left = (
			cint(ev.show_remaining)
			and left is not None
			and left > 0
			and left <= (cint(ev.low_stock_threshold) or 20)
		)
		price = flt(row.price) if row.ticket_class == "Paid" else 0
		rows.append(
			{
				"name": row.name,
				"ticket_name": row.ticket_name,
				"description": row.description,
				"price": price,
				"price_label": money(price, ev.currency) if price else _("Free"),
				"state": state,
				"state_label": _(STATE_LABELS[state]) if state else None,
				"left": left if show_left else None,
				"max": min(
					[
						v
						for v in (left, cint(row.max_per_order) or None, offer.quantity if offer else None)
						if v is not None
					]
					or [10]
				),
				"min": cint(row.min_per_order) or 1,
				"requires_approval": cint(row.requires_approval),
				"sales_end": str(row.sales_end) if row.sales_end else None,
				"hidden": row.visibility == "Hidden",
			}
		)
	return rows


def price_from(options: list[dict], currency: str) -> str | None:
	prices = [o["price"] for o in options if not o["state"]]
	if not prices:
		return None
	low = min(prices)
	return _("Free") if not low else _("From {0}").format(money(low, currency))


def map_embed(lat, lon) -> str | None:
	if not lat and not lon:
		return None
	lat, lon = flt(lat), flt(lon)
	d = 0.006
	return (
		"https://www.openstreetmap.org/export/embed.html?bbox="
		f"{lon - d:.6f}%2C{lat - d:.6f}%2C{lon + d:.6f}%2C{lat + d:.6f}&layer=mapnik&marker={lat:.6f}%2C{lon:.6f}"
	)


def event_cards(limit: int | None = None, past: bool = False) -> list:
	now = now_datetime()
	filters = {"published": 1, "status": ("!=", "Draft")}
	filters["ends_on"] = ("<", now) if past else (">=", now)
	events = frappe.get_all(
		"Hive Event",
		filters=filters,
		fields=[
			"name",
			"event_name",
			"event_type",
			"event_format",
			"starts_on",
			"ends_on",
			"venue",
			"route",
			"banner_image",
			"short_description",
			"status",
			"currency",
			"enable_waitlist",
		],
		order_by="starts_on desc" if past else "starts_on asc",
		limit=limit or (6 if past else 50),
	)
	for ev in events:
		ev.when = hive_when(ev.starts_on, ev.ends_on)
		ev.city = frappe.get_cached_value("Hive Venue", ev.venue, "city") if ev.venue else None
		ev.venue_name = ev.venue
		if not past and ev.status != "Cancelled":
			options = ticket_options(ev.name)
			ev.price = price_from(options, ev.currency)
			ev.sold_out = bool(options) and all(o["state"] == "sold_out" for o in options)
		else:
			ev.price, ev.sold_out = None, False
	return events


def event_page(doc, context):
	"""Context for the event's own page (Hive Event is a website generator)."""
	context.no_cache = 1
	context.show_sidebar = False
	settings = get_settings()
	form = frappe.form_dict
	from event_hive.utils.waitlist import valid_offer

	offer = valid_offer(form.get("offer"), form.get("key"), doc.name)
	reason = sale_closed_reason(doc)
	if offer and reason and doc.status not in ("Cancelled", "Completed"):
		reason = None  # an open waitlist offer can still be booked
	options = ticket_options(doc, offer=offer) if not reason or offer else []
	sold_out = bool(options) and all(o["state"] == "sold_out" for o in options) and not offer
	venue = frappe.get_cached_doc("Hive Venue", doc.venue) if doc.venue else None
	context.update(
		{
			"title": doc.event_name,
			"event": doc,
			"info": hive_event(doc.name),
			"tickets": options,
			"closed_reason": reason,
			"sold_out": sold_out,
			"waitlist": sold_out and cint(doc.enable_waitlist),
			"offer": offer,
			"venue": venue,
			"map_url": map_embed(venue.latitude, venue.longitude) if venue else None,
			"agenda": agenda.public_agenda(doc.name) if cint(doc.show_agenda) else [],
			"speakers": agenda.public_speakers(doc.name) if cint(doc.show_speakers) else [],
			"sponsor_tiers": sponsors.sponsor_wall(doc.name) if cint(doc.show_sponsors) else [],
			"has_codes": bool(
				frappe.db.exists("Hive Discount Code", {"event": doc.name, "is_active": 1})
				or frappe.db.exists("Hive Discount Code", {"event": ("is", "not set"), "is_active": 1})
			),
			"max_per_order": max_per_order(doc),
			"cfp_open": cint(doc.accepting_proposals)
			and not (doc.proposal_deadline and get_datetime(doc.proposal_deadline) < now_datetime()),
			"metatags": {
				"title": doc.event_name,
				"description": doc.short_description or hive_when(doc.starts_on, doc.ends_on),
				"image": doc.banner_image,
			},
			"org_name": settings.organisation_name,
		}
	)
	context.page_data = {
		"event": doc.name,
		"tickets": options,
		"max_per_order": max_per_order(doc),
		"currency": doc.currency,
		"offer": {
			"name": offer.name,
			"key": form.get("key"),
			"quantity": offer.quantity,
			"ticket_type": offer.ticket_type,
		}
		if offer
		else None,
		"sold_out_types": [
			{"name": o["name"], "ticket_name": o["ticket_name"]} for o in options if o["state"] == "sold_out"
		],
	}
	return context


# ---------------------------------------------------------------- checkout


def checkout_context(form) -> dict:
	from event_hive.utils.events import questions_of
	from event_hive.utils.registrations import resolve_code
	from event_hive.utils.waitlist import valid_offer

	event_name = form.get("event")
	if not event_name or not frappe.db.exists("Hive Event", {"name": event_name, "published": 1}):
		raise frappe.PageDoesNotExistError
	ev = frappe.get_cached_doc("Hive Event", event_name)
	offer = valid_offer(form.get("offer"), form.get("key"), ev.name)
	reason = None if offer else sale_closed_reason(ev)
	unlocked = set()
	code = (form.get("code") or "").strip()
	code_error = None
	if code:
		try:
			unlocked = resolve_code(code, ev.name).unlocks
		except frappe.ValidationError as e:
			code_error = str(e)
			frappe.clear_messages()
			code = ""
	options = {o["name"]: o for o in ticket_options(ev, unlocked, offer)}
	selection = []
	for part in (form.get("t") or "").split(","):
		if ":" in part:
			name, qty = part.split(":", 1)
			if name in options and cint(qty) > 0:
				selection.append({**options[name], "quantity": min(cint(qty), options[name]["max"])})
	settings = get_settings()
	user = frappe.session.user
	buyer = {}
	if user != "Guest":
		buyer = frappe.db.get_value("User", user, ["full_name", "email", "mobile_no"], as_dict=True) or {}
	return {
		"event": ev,
		"info": hive_event(ev.name),
		"closed_reason": reason,
		"selection": selection,
		"code": code,
		"code_error": code_error,
		"offer": offer,
		"buyer": buyer,
		"each_ticket": ev.attendee_details == "Each Ticket",
		"collect_company": cint(ev.collect_company),
		"collect_phone": cint(ev.collect_phone),
		"buyer_questions": questions_of(ev.name, "Buyer"),
		"attendee_questions": questions_of(ev.name, "Each Attendee"),
		"pay_online": bool(online_payment_gateway()),
		"pay_offline": offline_payment_allowed(),
		"offline_instructions": settings.offline_payment_instructions,
		"consent_text": settings.consent_text,
		"terms_url": settings.terms_url,
		"marketing_label": settings.marketing_opt_in_label,
		"currency": ev.currency,
		"max_per_order": max_per_order(ev),
	}


# ---------------------------------------------------------------- booking and ticket pages


def booking_for(ref: str | None, key: str | None):
	"""The booking a link opens: with its secret key, or for the logged-in buyer."""
	if not ref or not frappe.db.exists("Hive Registration", ref):
		return None
	doc = frappe.get_doc("Hive Registration", ref)
	if key and key == doc.access_key:
		return doc
	user = frappe.session.user
	if user != "Guest" and user in (doc.user, doc.buyer_email):
		return doc
	return None


def ticket_for(ticket: str | None, key: str | None):
	if not ticket or not frappe.db.exists("Hive Ticket", ticket):
		return None
	doc = frappe.get_doc("Hive Ticket", ticket)
	if key and key == doc.access_key:
		return doc
	user = frappe.session.user
	if user != "Guest":
		if user == doc.attendee_email or (
			doc.attendee and frappe.db.get_value("Hive Attendee", doc.attendee, "user") == user
		):
			return doc
		booking = frappe.db.get_value(
			"Hive Registration", doc.registration, ["user", "buyer_email"], as_dict=True
		)
		if booking and user in (booking.user, booking.buyer_email):
			return doc
	return None


def booking_context(form) -> dict:
	from event_hive.utils import qr
	from event_hive.utils.registrations import refund_for_buyer

	if form.get("verify"):
		return verify_context(form.get("verify"))
	if form.get("ticket"):
		ticket = ticket_for(form.get("ticket"), form.get("key"))
		if not ticket:
			raise frappe.PermissionError(
				_("This ticket link is not valid any more. It may have been passed on to someone else.")
			)
		return ticket_context(ticket)
	doc = booking_for(form.get("ref"), form.get("key"))
	if not doc:
		raise frappe.PermissionError(_("This booking link is not valid."))
	ev = frappe.get_cached_doc("Hive Event", doc.event)
	tickets = frappe.get_all(
		"Hive Ticket",
		filters={"registration": doc.name},
		fields=[
			"name",
			"ticket_code",
			"attendee_name",
			"attendee_email",
			"company",
			"job_title",
			"ticket_type",
			"status",
			"checked_in",
			"access_key",
		],
		order_by="creation asc",
	)
	for t in tickets:
		t.type_name = frappe.get_cached_value("Hive Ticket Type", t.ticket_type, "ticket_name")
		t.qr = qr.svg(t.ticket_code) if t.status == "Valid" and doc.status == "Confirmed" else None
	percent, refund = refund_for_buyer(doc) if doc.status == "Confirmed" else (0, 0)
	settings = get_settings()
	started = get_datetime(ev.starts_on) <= now_datetime()
	return {
		"mode": "booking",
		"doc": doc,
		"key": doc.access_key,
		"event": ev,
		"info": hive_event(ev.name),
		"tickets": tickets,
		"pay_online": doc.status == "Pending Payment"
		and flt(doc.outstanding_amount) > 0
		and bool(online_payment_gateway()),
		"instructions": settings.offline_payment_instructions,
		"can_cancel": doc.status in ("Confirmed", "Pending Payment", "Pending Approval")
		and cint(ev.allow_cancellation)
		and not started
		and not any(t.checked_in for t in tickets),
		"refund_percent": percent,
		"refund_amount": refund,
		"can_transfer": cint(settings.allow_ticket_transfer) and doc.status == "Confirmed" and not started,
		"online_url": ev.online_url if doc.status == "Confirmed" and ev.event_format != "In Person" else None,
		"currency": doc.currency,
	}


def ticket_context(ticket) -> dict:
	from event_hive.utils import qr

	ev = frappe.get_cached_doc("Hive Event", ticket.event)
	booking_status = frappe.db.get_value("Hive Registration", ticket.registration, "status")
	valid = ticket.status == "Valid" and booking_status == "Confirmed"
	now = now_datetime()
	ended = get_datetime(ev.ends_on) < now
	bookings = {
		b.session: b.status
		for b in frappe.get_all(
			"Hive Session Booking",
			filters={"ticket": ticket.name, "status": ("in", ("Booked", "Waitlisted", "Attended"))},
			fields=["session", "status"],
		)
	}
	days = agenda.public_agenda(ev.name)
	includes_workshops = cint(
		frappe.get_cached_value("Hive Ticket Type", ticket.ticket_type, "includes_workshops")
	)
	for day in days:
		for s in day["sessions"]:
			s.my_status = bookings.get(s.name)
			s.bookable = valid and includes_workshops and cint(s.requires_booking) and not ended
	feedback = frappe.db.get_value("Hive Feedback", {"ticket": ticket.name}, "name")
	return {
		"mode": "ticket",
		"ticket": ticket,
		"key": ticket.access_key,
		"event": ev,
		"info": hive_event(ev.name),
		"valid": valid,
		"qr": qr.svg(ticket.ticket_code) if valid else None,
		"type_name": frappe.get_cached_value("Hive Ticket Type", ticket.ticket_type, "ticket_name"),
		"agenda": days,
		"ended": ended,
		"feedback_open": valid and getdate(ev.starts_on) <= getdate(now) and not feedback,
		"feedback_done": bool(feedback),
		"certificate": valid and ended and cint(ticket.checked_in),
		"can_transfer": cint(get_settings().allow_ticket_transfer)
		and valid
		and not cint(ticket.checked_in)
		and not ended,
		"online_url": ev.online_url if valid and ev.event_format != "In Person" else None,
	}


def verify_context(code: str) -> dict:
	from event_hive.utils.checkin import find_ticket

	name, _why = find_ticket(code)
	ticket = (
		frappe.db.get_value(
			"Hive Ticket", name, ["attendee_name", "event", "checked_in", "status"], as_dict=True
		)
		if name
		else None
	)
	result = None
	if ticket and ticket.status == "Valid":
		ev = frappe.get_cached_doc("Hive Event", ticket.event)
		result = {
			"attendee": ticket.attendee_name,
			"event": ev.event_name,
			"when": hive_when(ev.starts_on, ev.ends_on),
			"attended": cint(ticket.checked_in) and get_datetime(ev.ends_on) < now_datetime(),
		}
	return {"mode": "verify", "code": code, "result": result}


def my_tickets(user: str) -> dict:
	email = frappe.db.get_value("User", user, "email") or user
	bookings = frappe.get_all(
		"Hive Registration",
		filters={"status": ("!=", "Draft")},
		or_filters={"user": user, "buyer_email": email},
		fields=[
			"name",
			"event",
			"event_name",
			"status",
			"total_tickets",
			"grand_total",
			"currency",
			"booked_on",
			"access_key",
			"payment_status",
		],
		order_by="booked_on desc",
	)
	attendee = frappe.db.get_value("Hive Attendee", {"email": email}, "name")
	or_filters = {"attendee_email": email}
	if attendee:
		or_filters["attendee"] = attendee
	tickets = frappe.get_all(
		"Hive Ticket",
		filters={"status": "Valid"},
		or_filters=or_filters,
		fields=[
			"name",
			"event",
			"ticket_code",
			"attendee_name",
			"ticket_type",
			"checked_in",
			"access_key",
			"registration",
		],
		order_by="creation desc",
	)
	now = now_datetime()
	events = {}
	for row in bookings + tickets:
		if row.event not in events:
			ev = frappe.get_cached_doc("Hive Event", row.event)
			events[row.event] = {
				"when": hive_when(ev.starts_on, ev.ends_on),
				"past": get_datetime(ev.ends_on) < now,
				"title": ev.event_name,
				"route": ev.route if cint(ev.published) else None,
			}
	for t in tickets:
		t.type_name = frappe.get_cached_value("Hive Ticket Type", t.ticket_type, "ticket_name")
	return {"bookings": bookings, "tickets": tickets, "events": events}
