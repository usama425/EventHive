"""Endpoints for the public pages: ticket options and prices, the checkout, the booking page (pay, cancel,
pass tickets on, download, add to calendar), workshop seats, feedback, the waitlist, talk proposals and
exhibitor lead capture.

Guests reach a booking or a ticket through the secret key in their email link; logged-in users reach
their own. Endpoints that create records are rate limited per IP address."""

import csv
import io
import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, flt, get_datetime, get_url, now_datetime

from event_hive.utils import agenda, cfp, payments, registrations, sponsors, waitlist
from event_hive.utils import calculations as calc
from event_hive.utils.events import questions_of
from event_hive.utils.settings import offline_payment_allowed, online_payment_gateway, tax_rules
from event_hive.utils.website import booking_for, ticket_for
from event_hive.utils.website import ticket_options as _ticket_options


def _event(event: str):
	if not event or not frappe.db.exists("Hive Event", {"name": event, "published": 1}):
		frappe.throw(_("This event is not available."), frappe.DoesNotExistError)
	return frappe.get_cached_doc("Hive Event", event)


def _money(value, currency) -> str:
	return frappe.utils.fmt_money(flt(value), currency=currency)


# ---------------------------------------------------------------- tickets and prices


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=60)
def ticket_options(event: str, code: str | None = None):
	"""Ticket types on sale, including hidden ones a valid access code unlocks."""
	ev = _event(event)
	unlocked, message = set(), None
	if code:
		resolved = registrations.resolve_code(code, ev.name)
		unlocked = resolved.unlocks
		if resolved.type == "Percentage":
			message = _("Code {0}: {1}% off.").format(resolved.code, flt(resolved.percentage))
		elif resolved.type == "Amount per Ticket":
			message = _("Code {0}: {1} off each ticket.").format(
				resolved.code, _money(resolved.amount, ev.currency)
			)
		else:
			message = _("Code {0} applied.").format(resolved.code)
		if resolved.min_tickets > 1:
			message += " " + _("For orders of {0} tickets or more.").format(resolved.min_tickets)
	return {"tickets": _ticket_options(ev, unlocked), "message": message}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=60)
def quote(event: str, ticket_types: str | list, code: str | None = None):
	"""What an order would cost: one entry in ``ticket_types`` per ticket."""
	ev = _event(event)
	types = frappe.parse_json(ticket_types) if isinstance(ticket_types, str) else ticket_types
	resolved = registrations.resolve_code(code, ev.name) if code else None
	lines = []
	for name in types or []:
		info = frappe.db.get_value("Hive Ticket Type", name, ["event", "ticket_class", "price"], as_dict=True)
		if not info or info.event != ev.name:
			frappe.throw(_("Choose tickets of this event."))
		eligible = bool(resolved) and (not resolved.types or name in resolved.types)
		lines.append({"price": flt(info.price) if info.ticket_class == "Paid" else 0, "eligible": eligible})
	rate, inclusive, label = tax_rules()
	result = calc.price_order(lines, resolved, rate, inclusive)
	note = None
	if resolved and result["note"]:
		kind, value = result["note"]
		note = (
			_("Code {0} needs at least {1} eligible tickets.").format(resolved.code, value)
			if kind == "min_tickets"
			else _("Code {0} has been used up.").format(resolved.code)
		)

	def fmt(value):
		return _money(value, ev.currency)

	return {
		"lines": [{**line, "amount_label": fmt(line["amount"])} for line in result["lines"]],
		"subtotal": fmt(result["subtotal"]),
		"discount": fmt(result["discount_amount"]) if result["discount_amount"] else None,
		"tax": fmt(result["tax_amount"]) if result["tax_amount"] else None,
		"tax_label": (label + (" " + _("(included)") if inclusive else "")) if rate else None,
		"total": fmt(result["grand_total"]),
		"total_value": result["grand_total"],
		"note": note,
	}


# ---------------------------------------------------------------- checkout


def _check_answers(questions, answers, who: str | None = None):
	problems = calc.answer_problems(questions, answers or {})
	if problems:
		label, problem = problems[0]
		text = {
			"required": _("Please answer: {0}"),
			"choice": _("Choose one of the options for: {0}"),
			"number": _("Enter a number for: {0}"),
			"date": _("Enter a date for: {0}"),
		}[problem].format(label)
		frappe.throw(f"{who}: {text}" if who else text)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def checkout(data: str | dict):
	data = frappe._dict(frappe.parse_json(data) if isinstance(data, str) else data)
	ev = _event(data.event)
	offer = waitlist.valid_offer(data.get("offer"), data.get("key"), ev.name)
	if data.get("offer") and not offer:
		frappe.throw(_("This waitlist offer has expired."))
	if not cint(data.get("consent")):
		frappe.throw(_("Please accept the terms to book."))
	buyer = frappe._dict(data.get("buyer") or {})
	lines = data.get("lines") or []
	if not lines:
		frappe.throw(_("Choose at least one ticket."))
	if offer:
		if len(lines) > cint(offer.quantity) or any(
			row.get("ticket_type") != offer.ticket_type for row in lines
		):
			frappe.throw(_("Your waitlist offer is for {0} ticket(s) of one kind.").format(offer.quantity))
	_check_answers(questions_of(ev.name, "Buyer"), data.get("answers"))
	attendee_questions = questions_of(ev.name, "Each Attendee")
	for i, row in enumerate(lines, start=1):
		_check_answers(
			attendee_questions, row.get("answers"), row.get("attendee_name") or _("Ticket {0}").format(i)
		)
	code = (data.get("code") or "").strip()
	resolved = registrations.resolve_code(code, ev.name) if code else None
	doc = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": ev.name,
			"source": "Waitlist Offer" if offer else "Website",
			"buyer_name": (buyer.name or "").strip(),
			"buyer_email": (buyer.email or "").strip(),
			"buyer_phone": buyer.phone,
			"company": buyer.company,
			"discount_code": resolved.name if resolved else None,
			"consent_given": 1,
			"marketing_opt_in": cint(data.get("marketing")),
			"answers": json.dumps(data.get("answers") or {}),
			"user": frappe.session.user if frappe.session.user != "Guest" else None,
			"lines": [
				{
					"ticket_type": row.get("ticket_type"),
					"attendee_name": (row.get("attendee_name") or "").strip(),
					"attendee_email": (row.get("attendee_email") or "").strip(),
					"company": row.get("company"),
					"job_title": row.get("job_title"),
					"phone": row.get("phone"),
					"answers": json.dumps(row.get("answers") or {}),
				}
				for row in lines
			],
		}
	)
	if not doc.buyer_name or not doc.buyer_email:
		frappe.throw(_("Enter your name and email address."))
	doc.flags.from_website = True
	doc.flags.ignore_permissions = True
	doc.insert()
	method = None
	if flt(doc.grand_total) > 0:
		method = data.get("payment_method")
		if method == "Online" and not online_payment_gateway():
			method = None
		if method == "Bank Transfer" and not offline_payment_allowed():
			method = None
		method = method or (
			"Online" if online_payment_gateway() else "Bank Transfer" if offline_payment_allowed() else None
		)
		if not method:
			frappe.throw(_("Online booking of paid tickets is not available. Please contact the organiser."))
	registrations.place(doc, "Website", method, resolved.unlocks if resolved else None, offer)
	doc.reload()
	redirect = registrations.booking_url(doc)
	if doc.status == "Pending Payment" and doc.payment_method == "Online" and flt(doc.outstanding_amount) > 0:
		redirect = payments.checkout_url(doc)
	return {"booking": doc.name, "status": doc.status, "redirect": redirect}


# ---------------------------------------------------------------- the booking page


def _booking(ref, key):
	doc = booking_for(ref, key)
	if not doc:
		frappe.throw(_("This booking link is not valid."), frappe.PermissionError)
	return doc


def _ticket(ticket, key):
	"""A ticket opened with its own key or with its booking's key (the buyer manages every ticket)."""
	doc = ticket_for(ticket, key)
	if doc:
		return doc
	registration = frappe.db.get_value("Hive Ticket", ticket, "registration") if ticket else None
	if registration and booking_for(registration, key):
		return frappe.get_doc("Hive Ticket", ticket)
	frappe.throw(_("This ticket link is not valid."), frappe.PermissionError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def pay(ref: str, key: str):
	return {"redirect": payments.checkout_url(_booking(ref, key))}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def cancel_booking(ref: str, key: str, reason: str | None = None):
	doc = registrations.cancel_booking(
		_booking(ref, key), (reason or "").strip()[:500] or None, by_buyer=True
	)
	return {
		"status": doc.status,
		"refund": _money(doc.refund_due, doc.currency) if flt(doc.refund_due) else None,
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def transfer_ticket(
	ticket: str,
	key: str,
	full_name: str,
	email: str,
	company: str | None = None,
	job_title: str | None = None,
):
	doc = _ticket(ticket, key)
	by_buyer = booking_for(doc.registration, key) is not None
	registrations.transfer_ticket(doc.name, full_name, email, company, job_title, by_holder=True)
	if by_buyer:
		booking = frappe.get_doc("Hive Registration", doc.registration)
		return {"redirect": registrations.booking_url(booking)}
	event_route = frappe.db.get_value("Hive Event", doc.event, "route")
	return {"redirect": get_url("/" + event_route) if event_route else get_url("/events")}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=10 * 60)
def book_seat(ticket: str, key: str, session: str):
	return {"status": agenda.book_seat(_ticket(ticket, key).name, session)}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=10 * 60)
def cancel_seat(ticket: str, key: str, session: str):
	agenda.cancel_seat(_ticket(ticket, key).name, session)
	return {"status": "Cancelled"}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def submit_feedback(ticket: str, key: str, data: str | dict):
	from event_hive.utils import stats

	doc = _ticket(ticket, key)
	data = frappe._dict(frappe.parse_json(data) if isinstance(data, str) else data)
	if doc.status != "Valid":
		frappe.throw(_("This ticket has been cancelled."))
	if frappe.db.exists("Hive Feedback", {"ticket": doc.name}):
		frappe.throw(_("Thank you, we already have your feedback."))
	overall, recommend = cint(data.get("overall")), data.get("recommend")
	if not 1 <= overall <= 5:
		frappe.throw(_("Rate the event from 1 to 5 stars."))
	if recommend in (None, "") or not 0 <= cint(recommend) <= 10:
		frappe.throw(_("Say how likely you are to recommend the event, from 0 to 10."))
	sessions = set(frappe.get_all("Hive Session", filters={"event": doc.event}, pluck="name"))
	ratings = [
		{
			"session": r.get("session"),
			"rating": cint(r.get("rating")),
			"comment": (r.get("comment") or "")[:140],
		}
		for r in data.get("sessions") or []
		if r.get("session") in sessions and 1 <= cint(r.get("rating")) <= 5
	]
	frappe.get_doc(
		{
			"doctype": "Hive Feedback",
			"event": doc.event,
			"ticket": doc.name,
			"attendee_name": doc.attendee_name,
			"overall_rating": overall,
			"recommend_score": cint(recommend),
			"liked": (data.get("liked") or "")[:2000],
			"improve": (data.get("improve") or "")[:2000],
			"submitted_on": now_datetime(),
			"session_ratings": ratings,
		}
	).insert(ignore_permissions=True)
	frappe.db.set_value("Hive Ticket", doc.name, "feedback_given", 1, update_modified=False)
	stats.refresh_event(doc.event)
	for row in ratings:
		stats.refresh_session(row["session"])
	return {"ok": True}


def _pdf_response(doctype: str, name: str, print_format: str, file_name: str):
	frappe.local.flags.ignore_print_permissions = True
	try:
		pdf = frappe.get_print(doctype, name, print_format, as_pdf=True, no_letterhead=1)
	finally:
		frappe.local.flags.ignore_print_permissions = False
	frappe.local.response.filename = file_name
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "pdf"


@frappe.whitelist(allow_guest=True)
def download_tickets(ref: str | None = None, ticket: str | None = None, key: str | None = None):
	if ticket:
		doc = _ticket(ticket, key)
		if doc.status != "Valid":
			frappe.throw(_("This ticket has been cancelled."))
		return _pdf_response("Hive Ticket", doc.name, "EventHive Ticket", f"{doc.ticket_code}.pdf")
	doc = _booking(ref, key)
	if doc.status != "Confirmed":
		frappe.throw(_("The tickets are issued once the booking is confirmed."))
	return _pdf_response("Hive Registration", doc.name, "EventHive Booking Confirmation", f"{doc.name}.pdf")


@frappe.whitelist(allow_guest=True)
def download_certificate(ticket: str, key: str):
	doc = _ticket(ticket, key)
	ends_on = frappe.db.get_value("Hive Event", doc.event, "ends_on")
	if doc.status != "Valid" or not cint(doc.checked_in) or get_datetime(ends_on) > now_datetime():
		frappe.throw(_("Certificates are for attendees who checked in, once the event is over."))
	return _pdf_response(
		"Hive Ticket", doc.name, "EventHive Certificate", f"{doc.ticket_code}-certificate.pdf"
	)


@frappe.whitelist(allow_guest=True)
def calendar(
	event: str | None = None, ref: str | None = None, ticket: str | None = None, key: str | None = None
):
	"""An .ics file: the event, plus the workshops a ticket has seats in."""
	from frappe.utils import get_system_timezone

	from event_hive.utils.jinja import hive_event

	sessions = []
	if ticket:
		doc = _ticket(ticket, key)
		event = doc.event
		sessions = frappe.db.sql(
			"""select s.name, s.title, s.starts_at, s.ends_at, s.room from `tabHive Session Booking` b
			inner join `tabHive Session` s on s.name = b.session
			where b.ticket = %s and b.status in ('Booked', 'Attended') and s.status = 'Scheduled'""",
			doc.name,
			as_dict=True,
		)
	elif ref:
		event = _booking(ref, key).event
	ev = _event(event) if not (ticket or ref) else frappe.get_cached_doc("Hive Event", event)
	info = hive_event(ev.name)
	location = (
		", ".join(filter(None, [info.venue, (info.address or "").replace("\n", ", "), info.city]))
		or info.online_platform
	)
	host = frappe.local.site
	items = [
		{
			"uid": f"{ev.name}@{host}",
			"start": get_datetime(ev.starts_on),
			"end": get_datetime(ev.ends_on),
			"summary": ev.event_name,
			"description": ev.short_description or "",
			"location": location,
			"url": info.page,
		}
	]
	for s in sessions:
		items.append(
			{
				"uid": f"{s.name}@{host}",
				"start": get_datetime(s.starts_at),
				"end": get_datetime(s.ends_at),
				"summary": f"{s.title} ({ev.event_name})",
				"location": frappe.get_cached_value("Hive Room", s.room, "room_name") if s.room else location,
			}
		)
	frappe.local.response.filename = f"{frappe.scrub(ev.event_name)}.ics"
	frappe.local.response.filecontent = calc.ics_calendar(
		items, get_system_timezone(), now_datetime(), ev.event_name
	)
	frappe.local.response.type = "download"


# ---------------------------------------------------------------- waitlist and proposals


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=10 * 60)
def join_waitlist(
	event: str,
	full_name: str,
	email: str,
	quantity: int = 1,
	ticket_type: str | None = None,
	phone: str | None = None,
):
	_event(event)
	entry = waitlist.join(event, full_name, email, cint(quantity), ticket_type or None, phone)
	return {"position": waitlist.position(entry), "status": entry.status}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=10 * 60)
def submit_proposal(event: str, data: str | dict):
	_event(event)
	data = frappe.parse_json(data) if isinstance(data, str) else data
	return {"proposal": cfp.submit(event, data).name}


@frappe.whitelist(methods=["POST"])
def withdraw_proposal(proposal: str):
	cfp.withdraw(proposal, frappe.db.get_value("User", frappe.session.user, "email") or frappe.session.user)
	return {"status": "Withdrawn"}


# ---------------------------------------------------------------- exhibitors


@frappe.whitelist(methods=["POST"])
def exhibitor_scan(sponsor: str, event: str, code: str, rating: str = "Warm", notes: str | None = None):
	return sponsors.capture_lead(sponsor, event, code, rating, notes)


@frappe.whitelist(methods=["POST"])
def exhibitor_update(
	lead: str, rating: str | None = None, notes: str | None = None, follow_up: int | None = None
):
	return sponsors.update_lead(lead, rating, notes, follow_up)


@frappe.whitelist()
def exhibitor_leads(sponsor: str, event: str):
	return sponsors.leads_of(sponsor, event)


@frappe.whitelist()
def exhibitor_export(sponsor: str, event: str):
	rows = sponsors.leads_of(sponsor, event)
	out = io.StringIO()
	writer = csv.writer(out)
	writer.writerow(
		[
			_("Name"),
			_("Email"),
			_("Company"),
			_("Job Title"),
			_("Interest"),
			_("Follow Up"),
			_("Notes"),
			_("Scanned On"),
		]
	)
	for r in rows:
		writer.writerow(
			[
				r.attendee_name,
				r.attendee_email,
				r.company,
				r.job_title,
				r.rating,
				"Yes" if r.follow_up else "",
				r.notes or "",
				r.scanned_on,
			]
		)
	frappe.local.response.filename = f"leads-{frappe.scrub(sponsor)}-{event}.csv"
	frappe.local.response.filecontent = out.getvalue()
	frappe.local.response.type = "download"
