"""Emails to buyers, attendees, speakers and sponsors (templates in templates/emails).

Emails with a PDF attached (tickets, certificates, invoices) are built in a background job after the
transaction commits, so a checkout or a payment callback never waits for a PDF. Nothing is sent without a
default outgoing email account, and walk-in bookings without an email address are skipped."""

import frappe
from frappe import _
from frappe.utils import get_url

from event_hive.utils import notify
from event_hive.utils.jinja import hive_event, hive_org
from event_hive.utils.settings import get_settings, online_payment_gateway


def _clean(*addresses) -> list[str]:
	return [a for a in addresses if a and not a.endswith(".invalid")]


def _reply_to(event: str) -> str | None:
	return frappe.get_cached_value("Hive Event", event, "contact_email") or get_settings().email


def _later(method: str, **kwargs):
	if frappe.flags.in_hive_demo or not notify.can_send_email():
		return
	if frappe.flags.in_test:
		frappe.get_attr(f"event_hive.utils.emails.{method}")(**kwargs)
		return
	frappe.enqueue(f"event_hive.utils.emails.{method}", queue="short", enqueue_after_commit=True, **kwargs)


def _pdf(doctype: str, name: str, print_format: str, file_name: str):
	try:
		return frappe.attach_print(
			doctype, name, file_name=file_name, print_format=print_format, print_letterhead=False
		)
	except Exception:
		frappe.log_error(title=f"EventHive: PDF of {doctype} {name} for an email failed")
		return None


def _send(recipients, subject, template, args, reference, event, attachments=None):
	args = {"org": hive_org(event), "event": hive_event(event), **args}
	return notify.send_email(
		_clean(*recipients),
		subject,
		template,
		args,
		reference=reference,
		attachments=[a for a in attachments or [] if a],
		reply_to=_reply_to(event),
	)


# ---------------------------------------------------------------- bookings


def booking_pending(doc, approved: bool = False):
	"""Waiting for approval, waiting for a bank transfer, or approved and waiting for payment."""
	from event_hive.utils.registrations import booking_url

	kind = "approved" if approved else ("approval" if doc.status == "Pending Approval" else "payment")
	subject = {
		"approval": _("We have your booking request for {0}"),
		"payment": _("Complete your booking for {0}"),
		"approved": _("Your booking for {0} is approved"),
	}[kind].format(doc.event_name)
	_send(
		[doc.buyer_email],
		subject,
		"hive_booking_pending",
		{
			"doc": doc,
			"kind": kind,
			"link": booking_url(doc),
			"instructions": get_settings().offline_payment_instructions,
			"pay_online": bool(online_payment_gateway()),
		},
		("Hive Registration", doc.name),
		doc.event,
	)


def booking_confirmed(doc):
	_later("send_booking_confirmed", registration=doc.name)


def send_booking_confirmed(registration: str):
	from event_hive.utils.registrations import booking_url, ticket_url

	doc = frappe.get_doc("Hive Registration", registration)
	tickets = frappe.get_all(
		"Hive Ticket",
		filters={"registration": doc.name, "status": "Valid"},
		fields=["name", "attendee_name", "attendee_email", "ticket_code", "access_key", "ticket_type"],
		order_by="creation asc",
	)
	pdf = _pdf("Hive Registration", doc.name, "EventHive Booking Confirmation", f"{doc.name} tickets")
	_send(
		[doc.buyer_email],
		_("Your tickets for {0}").format(doc.event_name),
		"hive_booking_confirmed",
		{"doc": doc, "tickets": tickets, "link": booking_url(doc), "for_attendee": False},
		("Hive Registration", doc.name),
		doc.event,
		[pdf],
	)
	# everyone else in the booking gets their own ticket and link
	for ticket in tickets:
		if ticket.attendee_email and ticket.attendee_email != doc.buyer_email:
			ticket_issued(ticket.name, ticket_url(ticket))


def ticket_issued(ticket: str, link: str | None = None):
	from event_hive.utils.registrations import ticket_url

	doc = frappe.get_doc("Hive Ticket", ticket)
	_send(
		[doc.attendee_email],
		_("Your ticket for {0}").format(frappe.get_cached_value("Hive Event", doc.event, "event_name")),
		"hive_booking_confirmed",
		{"doc": doc, "tickets": [doc], "link": link or ticket_url(doc), "for_attendee": True},
		("Hive Ticket", doc.name),
		doc.event,
		[_pdf("Hive Ticket", doc.name, "EventHive Ticket", f"{doc.ticket_code} ticket")],
	)


def booking_closed(doc, kind: str):
	"""kind: rejected, expired or cancelled."""
	subject = {
		"rejected": _("Your booking request for {0}"),
		"expired": _("Your reservation for {0} has expired"),
		"cancelled": _("Your booking for {0} is cancelled"),
	}[kind].format(doc.event_name)
	_send(
		[doc.buyer_email],
		subject,
		"hive_booking_closed",
		{"doc": doc, "kind": kind, "event_page": frappe.get_cached_value("Hive Event", doc.event, "route")},
		("Hive Registration", doc.name),
		doc.event,
	)


def ticket_transferred(ticket, previous):
	"""The new holder gets the ticket (with its new code); the previous holder is told it was passed on."""
	_later("ticket_issued", ticket=ticket.name)
	_send(
		[previous.email],
		_("Your ticket for {0} has been passed on").format(
			frappe.get_cached_value("Hive Event", ticket.event, "event_name")
		),
		"hive_ticket_transferred",
		{"ticket": ticket, "previous": previous},
		("Hive Ticket", ticket.name),
		ticket.event,
	)


def waitlist_offer(entry):
	from event_hive.utils.waitlist import offer_url

	_send(
		[entry.email],
		_("Tickets are available for {0}").format(
			frappe.get_cached_value("Hive Event", entry.event, "event_name")
		),
		"hive_waitlist_offer",
		{
			"entry": entry,
			"link": offer_url(entry),
			"ticket_name": frappe.get_cached_value("Hive Ticket Type", entry.ticket_type, "ticket_name")
			if entry.ticket_type
			else None,
		},
		("Hive Waitlist Entry", entry.name),
		entry.event,
	)


# ---------------------------------------------------------------- before and after the event


def event_reminder(ticket, days: int):
	from event_hive.utils.registrations import ticket_url

	event = frappe.get_cached_doc("Hive Event", ticket.event)
	_send(
		[ticket.attendee_email],
		_("{0} is tomorrow").format(event.event_name)
		if days == 1
		else _("{0} is in {1} days").format(event.event_name, days),
		"hive_event_reminder",
		{
			"ticket": ticket,
			"days": days,
			"link": ticket_url(ticket),
			"online_url": event.online_url if event.event_format != "In Person" else None,
			"bookings": frappe.get_all(
				"Hive Session Booking",
				filters={"ticket": ticket.name, "status": "Booked"},
				fields=["session"],
			),
		},
		("Hive Ticket", ticket.name),
		ticket.event,
	)


def feedback_request(ticket):
	from event_hive.utils.registrations import ticket_url

	_send(
		[ticket.attendee_email],
		_("How was {0}?").format(frappe.get_cached_value("Hive Event", ticket.event, "event_name")),
		"hive_feedback_request",
		{"ticket": ticket, "link": ticket_url(ticket) + "#feedback"},
		("Hive Ticket", ticket.name),
		ticket.event,
	)


def certificate(ticket: str):
	_later("send_certificate", ticket=ticket)


def send_certificate(ticket: str):
	from event_hive.utils.registrations import ticket_url

	doc = frappe.get_doc("Hive Ticket", ticket)
	sent = _send(
		[doc.attendee_email],
		_("Your certificate of attendance: {0}").format(
			frappe.get_cached_value("Hive Event", doc.event, "event_name")
		),
		"hive_certificate",
		{"ticket": doc, "link": ticket_url(doc)},
		("Hive Ticket", doc.name),
		doc.event,
		[_pdf("Hive Ticket", doc.name, "EventHive Certificate", f"{doc.ticket_code} certificate")],
	)
	if sent:
		frappe.db.set_value("Hive Ticket", doc.name, "certificate_sent", 1, update_modified=False)


def announcement(recipient: dict, subject: str, message: str, doc):
	return _send(
		[recipient["email"]],
		subject,
		"hive_announcement",
		{"message": message, "recipient": recipient},
		("Hive Announcement", doc.name),
		doc.event,
	)


# ---------------------------------------------------------------- speakers and sponsors


def proposal_received(proposal):
	_send(
		[proposal.speaker_email],
		_("We received your proposal: {0}").format(proposal.title),
		"hive_proposal",
		{
			"proposal": proposal,
			"kind": "received",
			"link": get_url("/call-for-papers?event=" + proposal.event),
		},
		("Hive Talk Proposal", proposal.name),
		proposal.event,
	)


def proposal_decision(proposal):
	subject = {
		"Accepted": _("Your talk has been accepted: {0}"),
		"Waitlisted": _("Your proposal is on our reserve list: {0}"),
		"Rejected": _("About your proposal: {0}"),
	}.get(proposal.status)
	if not subject:
		return
	_send(
		[proposal.speaker_email],
		subject.format(proposal.title),
		"hive_proposal",
		{
			"proposal": proposal,
			"kind": proposal.status,
			"link": get_url("/call-for-papers?event=" + proposal.event),
		},
		("Hive Talk Proposal", proposal.name),
		proposal.event,
	)


def sponsorship_confirmed(sponsorship):
	_later("send_sponsorship_confirmed", sponsorship=sponsorship.name)


def send_sponsorship_confirmed(sponsorship: str):
	from event_hive.utils.registrations import booking_url

	doc = frappe.get_doc("Hive Sponsorship", sponsorship)
	pass_booking = frappe.db.get_value(
		"Hive Ticket", {"sponsorship": doc.name, "status": "Valid"}, "registration"
	)
	passes = (
		frappe.db.get_value("Hive Registration", pass_booking, ["name", "access_key"], as_dict=True)
		if pass_booking
		else None
	)
	_send(
		[doc.contact_email],
		_("Welcome aboard: your {0} sponsorship of {1}").format(
			frappe.get_cached_value("Hive Sponsorship Package", doc.package, "package_name"),
			frappe.get_cached_value("Hive Event", doc.event, "event_name"),
		),
		"hive_sponsorship",
		{
			"doc": doc,
			"passes_link": booking_url(passes) if passes else None,
			"exhibitor_link": get_url("/exhibitor"),
			"has_staff": bool(frappe.get_cached_doc("Hive Sponsor", doc.sponsor).users),
		},
		("Hive Sponsorship", doc.name),
		doc.event,
		[_pdf("Hive Sponsorship", doc.name, "EventHive Sponsorship Invoice", f"{doc.name} invoice")],
	)
