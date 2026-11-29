"""Bookings, from the checkout to the tickets.

A booking (Hive Registration) is created as a Draft and then placed:
- a ticket type that needs approval sends it to Pending Approval (website bookings only);
- a free order is confirmed straight away;
- otherwise it waits for payment (Pending Payment), holding its tickets for a while: minutes when paying
  online, days for a bank transfer, indefinitely when booked by an organiser.
Confirming issues one Hive Ticket per row, each with its own QR code and secret link. A booking that is
not paid in time expires and its tickets go back on sale (and to the waitlist).

Cancelling works out the refund from the event's refund policy and leaves a draft refund payment for the
finance team to complete. A single ticket can also be passed on to someone else, which gives it a new
code, so the old printout stops working at the door."""

import json

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_to_date,
	cint,
	flt,
	get_datetime,
	get_url,
	now_datetime,
	validate_email_address,
)

from event_hive.utils import calculations as calc
from event_hive.utils import inventory, notify
from event_hive.utils.settings import get_settings, max_per_order, setting, tax_rules

PENDING = inventory.PENDING
CLOSED = ("Cancelled", "Expired")


# ---------------------------------------------------------------- links


def booking_url(doc) -> str:
	return get_url(f"/booking?ref={doc.name}&key={doc.access_key}")


def ticket_url(ticket) -> str:
	return get_url(f"/booking?ticket={ticket.name}&key={ticket.access_key}")


# ---------------------------------------------------------------- is the event selling?


def sale_closed_reason(event, channel: str = "Website") -> str | None:
	"""Why tickets cannot be booked for an event right now (translated), or None."""
	now = now_datetime()
	if event.status == "Cancelled":
		return _("This event has been cancelled.")
	if get_datetime(event.ends_on) < now:
		return _("This event has ended.")
	if channel != "Website":
		return None
	if not cint(event.published):
		return _("This event is not open for booking.")
	if cint(event.sales_paused):
		return _("Ticket sales are paused for the moment.")
	if event.registration_opens and get_datetime(event.registration_opens) > now:
		return _("Registration opens on {0}.").format(frappe.format(event.registration_opens, "Datetime"))
	closes = get_datetime(event.registration_closes or event.starts_on)
	if closes < now:
		return _("Registration has closed.")
	return None


# ---------------------------------------------------------------- discount and access codes


def resolve_code(code: str | None, event: str, exclude_registration: str | None = None, lock: bool = False):
	"""A discount / access code as the pricing needs it, or None. Throws when the code cannot be used."""
	from event_hive.hive_events.doctype.hive_discount_code.hive_discount_code import normalize

	if not code:
		return None
	name = normalize(code)
	if not name or not frappe.db.exists("Hive Discount Code", name):
		frappe.throw(
			_("Discount code {0} does not exist.").format(frappe.bold(code)), title=_("Invalid Code")
		)
	if lock:
		frappe.db.sql("select name from `tabHive Discount Code` where name = %s for update", name)
	d = frappe.get_doc("Hive Discount Code", name)
	now = now_datetime()
	if not cint(d.is_active) or (d.event and d.event != event):
		frappe.throw(
			_("Code {0} cannot be used for this event.").format(frappe.bold(d.code)), title=_("Invalid Code")
		)
	if d.valid_from and get_datetime(d.valid_from) > now:
		frappe.throw(_("Code {0} is not valid yet.").format(frappe.bold(d.code)), title=_("Invalid Code"))
	if d.valid_until and get_datetime(d.valid_until) < now:
		frappe.throw(_("Code {0} has expired.").format(frappe.bold(d.code)), title=_("Invalid Code"))
	types = {row.ticket_type for row in d.ticket_types}
	uses_left = None
	if cint(d.max_uses):
		uses_left = max(0, cint(d.max_uses) - code_uses(d.name, exclude_registration))
	return frappe._dict(
		name=d.name,
		code=d.code,
		type=d.discount_type,
		percentage=flt(d.percentage),
		amount=flt(d.amount),
		min_tickets=cint(d.min_tickets) or 1,
		uses_left=uses_left,
		types=types,
		unlocks={t for t in types if frappe.db.get_value("Hive Ticket Type", t, "visibility") == "Hidden"},
	)


def code_uses(code: str, exclude_registration: str | None = None) -> int:
	"""Tickets that got a discount from the code, in bookings that are confirmed or still pending."""
	return cint(
		frappe.db.sql(
			"""select count(*) from `tabHive Registration Line` l
			inner join `tabHive Registration` r on r.name = l.parent and l.parenttype = 'Hive Registration'
			where r.discount_code = %s and r.status in ('Pending Payment', 'Pending Approval', 'Confirmed')
				and l.discount > 0 and r.name != %s""",
			(code, exclude_registration or ""),
		)[0][0]
	)


def refresh_code_usage(code: str | None):
	if code and frappe.db.exists("Hive Discount Code", code):
		frappe.db.set_value("Hive Discount Code", code, "used", code_uses(code), update_modified=False)


# ---------------------------------------------------------------- validation and pricing


def _type_info(name: str) -> frappe._dict:
	return frappe._dict(
		frappe.db.get_value(
			"Hive Ticket Type",
			name,
			["event", "ticket_name", "ticket_class", "price", "requires_approval", "visibility"],
			as_dict=True,
		)
		or {}
	)


def validate_registration(doc):
	event = frappe.get_cached_doc("Hive Event", doc.event)
	doc.currency = event.currency
	doc.buyer_email = (doc.buyer_email or "").strip().lower()
	if doc.buyer_email:
		validate_email_address(doc.buyer_email, throw=True)
	if not doc.lines:
		frappe.throw(_("Add at least one ticket."))
	if doc.is_new():
		doc.access_key = doc.access_key or calc.new_key()
		doc.booked_on = doc.booked_on or now_datetime()
	_guard_lines(doc)
	buyer_only = event.attendee_details == "Buyer Only"
	for row in doc.lines:
		info = _type_info(row.ticket_type)
		if info.event != doc.event:
			frappe.throw(
				_("Row {0}: {1} is a ticket type of another event.").format(row.idx, row.ticket_type)
			)
		row.currency = event.currency
		if buyer_only or not (row.attendee_name or "").strip():
			if buyer_only or not doc.flags.from_website:
				row.attendee_name = row.attendee_name or doc.buyer_name
				row.attendee_email = row.attendee_email or doc.buyer_email
				row.company = row.company or doc.company
		row.attendee_name = (row.attendee_name or "").strip()
		row.attendee_email = (row.attendee_email or "").strip().lower()
		if not row.attendee_name:
			frappe.throw(_("Row {0}: enter the attendee's name.").format(row.idx))
		if row.attendee_email:
			validate_email_address(row.attendee_email, throw=True)
		elif doc.flags.from_website and not buyer_only:
			frappe.throw(_("Enter an email address for {0}.").format(row.attendee_name))
	# prices are fixed when the booking is placed: a later price change does not touch it
	if doc.status == "Draft" and not doc.flags.keep_prices:
		apply_pricing(doc)
	doc.total_tickets = len(doc.lines)
	doc.outstanding_amount = (
		0 if doc.status in CLOSED else calc.outstanding(doc.grand_total, doc.paid_amount, doc.refunded_amount)
	)
	doc.payment_status = calc.payment_status(doc.grand_total, doc.paid_amount, doc.refunded_amount)


def _guard_lines(doc):
	"""Once tickets are issued, rows can't be added, removed or switched to another ticket type."""
	if doc.is_new() or doc.status not in ("Confirmed", *CLOSED):
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	if [(r.name, r.ticket_type) for r in before.lines] != [(r.name, r.ticket_type) for r in doc.lines]:
		frappe.throw(
			_(
				"The tickets of a confirmed booking can't be changed here. Cancel or pass on single tickets instead."
			)
		)


def apply_pricing(doc):
	code = (
		resolve_code(doc.discount_code, doc.event, doc.name if not doc.is_new() else None)
		if doc.discount_code
		else None
	)
	lines = []
	for row in doc.lines:
		info = _type_info(row.ticket_type)
		price = flt(info.price) if info.ticket_class == "Paid" else 0
		eligible = bool(code) and (not code.types or row.ticket_type in code.types)
		lines.append({"price": price, "eligible": eligible})
	tax_rate, inclusive, _label = tax_rules()
	result = calc.price_order(lines, code, tax_rate, inclusive)
	if code and result["note"]:
		kind, value = result["note"]
		message = (
			_("Code {0} needs at least {1} eligible tickets in the order.").format(code.code, value)
			if kind == "min_tickets"
			else _("Code {0} has been used up.").format(code.code)
		)
		if doc.flags.from_website:
			frappe.throw(message, title=_("Discount Not Applied"))
		frappe.msgprint(message, indicator="orange", alert=True)
	for row, priced in zip(doc.lines, result["lines"], strict=True):
		row.price, row.discount, row.amount = priced["price"], priced["discount"], priced["amount"]
	doc.subtotal = result["subtotal"]
	doc.discount_amount = result["discount_amount"]
	doc.tax_amount = result["tax_amount"]
	doc.grand_total = result["grand_total"]


def wanted(doc) -> dict:
	counts: dict = {}
	for row in doc.lines:
		counts[row.ticket_type] = counts.get(row.ticket_type, 0) + 1
	return counts


def answers_of(value) -> dict:
	if not value:
		return {}
	if isinstance(value, dict):
		return value
	try:
		parsed = json.loads(value)
	except (TypeError, ValueError):
		return {}
	return parsed if isinstance(parsed, dict) else {}


# ---------------------------------------------------------------- placing an order


def place(
	doc, channel: str = "Desk", payment_method: str | None = None, unlocked: set | None = None, offer=None
):
	"""Move a new (Draft) booking on: confirm it, hold it for payment or wait for an organiser's approval."""
	if doc.status != "Draft":
		frappe.throw(_("Booking {0} has already been placed.").format(doc.name))
	event = frappe.get_cached_doc("Hive Event", doc.event)
	# "Import" brings in bookings made elsewhere (or for past events): no sale dates apply
	reason = None if channel == "Import" else sale_closed_reason(event, channel)
	if reason:
		frappe.throw(reason)
	inventory.check_order(event, wanted(doc), channel, unlocked, doc.name, offer.name if offer else None)
	if doc.discount_code:
		resolve_code(doc.discount_code, doc.event, doc.name, lock=True)

	needs_approval = channel == "Website" and any(
		cint(_type_info(row.ticket_type).requires_approval) for row in doc.lines
	)
	doc.payment_method = (
		payment_method or doc.payment_method or ("At the Desk" if channel == "Desk" else None)
	)
	if needs_approval:
		doc.status = "Pending Approval"
		doc.hold_until = None
	elif flt(doc.grand_total) <= 0:
		doc.status = "Pending Payment"  # confirm() moves it on and issues the tickets
	else:
		doc.status = "Pending Payment"
		doc.hold_until = hold_until(doc.payment_method)
	doc.flags.ignore_permissions = True
	doc.save()
	if offer:
		frappe.db.set_value(
			"Hive Waitlist Entry",
			offer.name,
			{"status": "Booked", "registration": doc.name},
			update_modified=False,
		)
	refresh_code_usage(doc.discount_code)

	if doc.status == "Pending Approval":
		notify_team(
			doc, _("Booking {0} for {1} is waiting for your approval").format(doc.name, event.event_name)
		)
		from event_hive.utils import emails

		emails.booking_pending(doc)
	elif flt(doc.grand_total) <= 0:
		confirm(doc)
	else:
		inventory.refresh_counters(doc.event)
		if doc.payment_method == "Bank Transfer":
			from event_hive.utils import emails

			emails.booking_pending(doc)
	return doc


def hold_until(payment_method: str | None):
	if payment_method == "Online":
		return add_to_date(now_datetime(), minutes=cint(setting("hold_minutes", 20)) or 20)
	if payment_method == "Bank Transfer":
		return add_days(now_datetime(), cint(setting("offline_payment_days", 3)) or 3)
	return None


def confirm(doc, send_email: bool = True):
	"""Confirm a booking and issue its tickets. Re-checks the stock if the booking was not holding them."""
	if doc.status == "Confirmed":
		return doc
	if doc.status == "Cancelled":
		frappe.throw(_("Booking {0} is cancelled.").format(doc.name))
	event = frappe.get_cached_doc("Hive Event", doc.event)
	holding = doc.status in PENDING and (not doc.hold_until or get_datetime(doc.hold_until) > now_datetime())
	if holding:
		inventory.lock_event(doc.event)
	else:
		if event.status == "Cancelled":
			frappe.throw(_("The event has been cancelled."))
		inventory.check_order(event, wanted(doc), "Desk", exclude_registration=doc.name)
	doc.status = "Confirmed"
	doc.hold_until = None
	issue_tickets(doc, event)
	doc.flags.ignore_permissions = True
	doc.flags.keep_prices = True
	doc.save()
	inventory.refresh_counters(doc.event)
	refresh_code_usage(doc.discount_code)
	from event_hive.utils import stats
	from event_hive.utils.permissions import grant_role

	for email in {doc.user, doc.buyer_email, *(row.attendee_email for row in doc.lines)}:
		grant_role(email, "Hive Attendee")
	stats.refresh_event(doc.event)
	notify.sale_made(doc.event, registration=doc.name, tickets=len(doc.lines), amount=flt(doc.grand_total))
	notify_team(
		doc,
		_("{0} booked {1} ticket(s) for {2}").format(doc.buyer_name, len(doc.lines), event.event_name),
		only_notify=True,
	)
	if send_email:
		from event_hive.utils import emails

		emails.booking_confirmed(doc)
	return doc


def notify_team(doc, subject: str, only_notify: bool = False):
	users = notify.event_team(doc.event, ("Organizer",), only_notify=only_notify)
	if not only_notify:
		users += notify.users_with_role("Hive Manager") if not users else []
	notify.notify(users, subject, doctype="Hive Registration", name=doc.name)


# ---------------------------------------------------------------- tickets


def get_or_create_attendee(
	name: str, email: str | None, company=None, job_title=None, phone=None
) -> str | None:
	if not email:
		return None
	email = email.strip().lower()
	existing = frappe.db.get_value("Hive Attendee", {"email": email}, "name")
	if existing:
		updates = {}
		for field, value in (("company", company), ("job_title", job_title), ("phone", phone)):
			if value and not frappe.db.get_value("Hive Attendee", existing, field):
				updates[field] = value
		if updates:
			frappe.db.set_value("Hive Attendee", existing, updates)
		return existing
	user = email if frappe.db.exists("User", email) else None
	doc = frappe.get_doc(
		{
			"doctype": "Hive Attendee",
			"full_name": name,
			"email": email,
			"company": company,
			"job_title": job_title,
			"phone": phone,
			"user": user,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def new_ticket_code() -> str:
	prefix = setting("ticket_prefix", "EH")
	for _attempt in range(20):
		body = calc.new_code_body()
		code = calc.format_code(prefix, body)
		if not frappe.db.sql(
			"select name from `tabHive Ticket` where ticket_code like %s limit 1", (f"%{code[-9:]}",)
		):
			return code
	frappe.throw(_("Could not create a unique ticket code. Please try again."))


def issue_tickets(doc, event=None):
	event = event or frappe.get_cached_doc("Hive Event", doc.event)
	for row in doc.lines:
		if row.ticket:
			continue
		attendee = get_or_create_attendee(
			row.attendee_name, row.attendee_email, row.company, row.job_title, row.phone
		)
		ticket = frappe.get_doc(
			{
				"doctype": "Hive Ticket",
				"ticket_code": new_ticket_code(),
				"access_key": calc.new_key(),
				"event": doc.event,
				"ticket_type": row.ticket_type,
				"registration": doc.name,
				"attendee": attendee,
				"attendee_name": row.attendee_name,
				"attendee_email": row.attendee_email,
				"company": row.company,
				"job_title": row.job_title,
				"price": row.amount,
				"currency": event.currency,
				"answers": row.answers,
				"sponsorship": doc.flags.sponsorship,
				"speaker": doc.flags.speaker,
			}
		)
		ticket.flags.ignore_permissions = True
		ticket.insert()
		row.ticket = ticket.name
		if attendee:
			from event_hive.utils import stats

			stats.refresh_attendee(attendee)


def tickets_of(registration: str, valid_only: bool = False) -> list:
	filters = {"registration": registration}
	if valid_only:
		filters["status"] = "Valid"
	return frappe.get_all(
		"Hive Ticket",
		filters=filters,
		fields=[
			"name",
			"ticket_code",
			"attendee_name",
			"attendee_email",
			"ticket_type",
			"status",
			"checked_in",
			"access_key",
		],
		order_by="creation asc",
	)


# ---------------------------------------------------------------- approval


def approve(doc):
	if doc.status != "Pending Approval":
		frappe.throw(_("Only bookings waiting for approval can be approved."))
	doc.approved_by = frappe.session.user
	doc.approved_on = now_datetime()
	if flt(doc.grand_total) <= 0:
		doc.flags.ignore_permissions = True
		doc.save()
		return confirm(doc)
	doc.status = "Pending Payment"
	doc.hold_until = hold_until(doc.payment_method if doc.payment_method != "Online" else "Bank Transfer")
	doc.flags.ignore_permissions = True
	doc.save()
	from event_hive.utils import emails

	emails.booking_pending(doc, approved=True)
	return doc


def reject(doc, reason: str):
	if doc.status != "Pending Approval":
		frappe.throw(_("Only bookings waiting for approval can be turned down."))
	return close_booking(doc, "Cancelled", reason or _("Not approved"), refund=0, email="rejected")


# ---------------------------------------------------------------- expiry, cancellation, refunds


def expire(doc):
	"""An unpaid booking whose hold has run out: its tickets go back on sale."""
	if doc.status != "Pending Payment" or flt(doc.paid_amount) > 0:
		return doc
	return close_booking(doc, "Expired", _("Not paid in time"), refund=0, email="expired")


def refund_for_buyer(doc) -> tuple[float, float]:
	"""(percent, amount) the buyer gets back if they cancel now, under the event's policy."""
	event = frappe.get_cached_doc("Hive Event", doc.event)
	percent, _tier = calc.refund_percent(
		get_datetime(event.starts_on),
		now_datetime(),
		cint(event.full_refund_days),
		cint(event.partial_refund_days),
		flt(event.partial_refund_percent),
	)
	paid_net = flt(doc.paid_amount) - flt(doc.refunded_amount)
	tickets = len([t for t in tickets_of(doc.name) if t.status == "Valid"]) or len(doc.lines)
	return percent, calc.refund_amount(paid_net, percent, flt(setting("refund_fee", 0)), tickets)


def cancel_booking(doc, reason: str | None = None, by_buyer: bool = False, refund: str = "Policy"):
	"""Cancel a booking. ``refund``: Policy (the event's refund policy), Full or None."""
	if doc.status in CLOSED:
		frappe.throw(_("Booking {0} is already {1}.").format(doc.name, _(doc.status).lower()))
	event = frappe.get_cached_doc("Hive Event", doc.event)
	if by_buyer:
		if not cint(event.allow_cancellation):
			frappe.throw(
				_("Bookings for this event can't be cancelled online. Please contact the organiser.")
			)
		if get_datetime(event.starts_on) <= now_datetime():
			frappe.throw(_("The event has started, so the booking can't be cancelled any more."))
		if any(t.checked_in for t in tickets_of(doc.name)):
			frappe.throw(_("A ticket of this booking has been used, so it can't be cancelled online."))
	paid_net = flt(doc.paid_amount) - flt(doc.refunded_amount)
	if refund == "Full":
		amount = calc.money(paid_net)
	elif refund == "None":
		amount = 0
	else:
		amount = refund_for_buyer(doc)[1]
	return close_booking(
		doc, "Cancelled", reason or (_("Cancelled by the buyer") if by_buyer else None), amount, "cancelled"
	)


def close_booking(doc, status: str, reason: str | None, refund: float, email: str | None):
	inventory.lock_event(doc.event)
	for ticket in tickets_of(doc.name, valid_only=True):
		_cancel_ticket_record(ticket.name)
	doc.status = status
	doc.hold_until = None
	doc.cancelled_on = now_datetime()
	doc.cancellation_reason = reason
	doc.refund_due = calc.money(refund)
	doc.flags.ignore_permissions = True
	doc.flags.keep_prices = True
	doc.save()
	if refund and refund > 0:
		from event_hive.utils import payments

		payments.draft_refund(doc, refund)
	inventory.refresh_counters(doc.event)
	refresh_code_usage(doc.discount_code)
	from event_hive.utils import stats, waitlist

	stats.refresh_event(doc.event)
	waitlist.process_later(doc.event)
	if email:
		from event_hive.utils import emails

		emails.booking_closed(doc, email)
	return doc


def _cancel_ticket_record(ticket: str):
	frappe.db.set_value("Hive Ticket", ticket, "status", "Cancelled")
	for booking in frappe.get_all(
		"Hive Session Booking",
		filters={"ticket": ticket, "status": ("in", ("Booked", "Waitlisted"))},
		pluck="name",
	):
		frappe.db.set_value("Hive Session Booking", booking, "status", "Cancelled")
	attendee = frappe.db.get_value("Hive Ticket", ticket, "attendee")
	if attendee:
		from event_hive.utils import stats

		stats.refresh_attendee(attendee)


def cancel_ticket(ticket_name: str, reason: str | None = None, refund: float = 0):
	"""Cancel one ticket of a booking (the rest stay valid). An organiser decides on any refund."""
	ticket = frappe.get_doc("Hive Ticket", ticket_name)
	if ticket.status != "Valid":
		frappe.throw(_("Ticket {0} is already cancelled.").format(ticket.ticket_code))
	inventory.lock_event(ticket.event)
	_cancel_ticket_record(ticket.name)
	ticket.add_comment("Comment", _("Cancelled: {0}").format(reason or _("no reason given")))
	registration = frappe.get_doc("Hive Registration", ticket.registration)
	if not tickets_of(registration.name, valid_only=True):
		registration.status = "Cancelled"
		registration.cancelled_on = now_datetime()
		registration.cancellation_reason = reason
		registration.flags.ignore_permissions = True
		registration.flags.keep_prices = True
		registration.save()
	if flt(refund) > 0:
		from event_hive.utils import payments

		payments.draft_refund(registration, refund)
	inventory.refresh_counters(ticket.event)
	from event_hive.utils import stats, waitlist

	stats.refresh_event(ticket.event)
	waitlist.process_later(ticket.event)


# ---------------------------------------------------------------- passing a ticket on


def transfer_ticket(ticket_name: str, name: str, email: str, company=None, job_title=None, by_holder=False):
	ticket = frappe.get_doc("Hive Ticket", ticket_name)
	event = frappe.get_cached_doc("Hive Event", ticket.event)
	name, email = (name or "").strip(), (email or "").strip().lower()
	if not name or not email:
		frappe.throw(_("Enter the new attendee's name and email."))
	validate_email_address(email, throw=True)
	if ticket.status != "Valid":
		frappe.throw(_("Only valid tickets can be passed on."))
	if ticket.checked_in:
		frappe.throw(_("This ticket has already been used at the event."))
	if by_holder:
		settings = get_settings()
		if not cint(settings.allow_ticket_transfer):
			frappe.throw(_("Tickets can't be passed on. Please contact the organiser."))
		cutoff = add_to_date(get_datetime(event.starts_on), hours=-cint(settings.transfer_cutoff_hours))
		if now_datetime() > cutoff:
			frappe.throw(
				_("Tickets can no longer be passed on for this event. Please contact the organiser.")
			)
	previous = frappe._dict(name=ticket.attendee_name, email=ticket.attendee_email, url=ticket_url(ticket))
	ticket.transferred_from = f"{ticket.attendee_name} <{ticket.attendee_email or '-'}>"
	ticket.transfers = cint(ticket.transfers) + 1
	ticket.attendee_name, ticket.attendee_email = name, email
	ticket.company, ticket.job_title = company, job_title
	ticket.attendee = get_or_create_attendee(name, email, company, job_title)
	ticket.ticket_code = new_ticket_code()
	ticket.access_key = calc.new_key()
	ticket.badge_printed = 0
	ticket.flags.ignore_permissions = True
	ticket.save()
	frappe.db.set_value(
		"Hive Registration Line",
		{"parent": ticket.registration, "ticket": ticket.name},
		{"attendee_name": name, "attendee_email": email, "company": company, "job_title": job_title},
	)
	from event_hive.utils import emails

	emails.ticket_transferred(ticket, previous)
	return ticket


# ---------------------------------------------------------------- at the door


def walk_in(
	event_name: str,
	ticket_type: str,
	attendee_name: str,
	email=None,
	company=None,
	payment_mode=None,
	reference=None,
):
	"""Sell a ticket at the door: book, take the payment and confirm in one go."""
	event = frappe.get_cached_doc("Hive Event", event_name)
	doc = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": event_name,
			"source": "Desk",
			"buyer_name": attendee_name,
			"buyer_email": email or f"walk-in-{frappe.generate_hash(length=8)}@example.invalid",
			"company": company,
			"payment_method": "At the Desk",
			"lines": [
				{
					"ticket_type": ticket_type,
					"attendee_name": attendee_name,
					"attendee_email": email,
					"company": company,
				}
			],
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	place(doc, "Desk", "At the Desk")
	doc.reload()
	if doc.status == "Pending Payment" and flt(doc.outstanding_amount) > 0:
		if not payment_mode:
			frappe.throw(_("Choose how the ticket was paid."))
		from event_hive.utils import payments

		payments.record_payment(doc, doc.outstanding_amount, payment_mode, reference)
		doc.reload()
	if doc.status != "Confirmed":
		confirm(doc, send_email=bool(email))
	return frappe.get_doc("Hive Ticket", doc.lines[0].ticket), event
