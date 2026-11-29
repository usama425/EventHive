"""Money in and out: payments for bookings and sponsorships, refunds, and online payment through the
Frappe Payments app.

Online payment follows the Payments app's contract, the same one its Web Forms use: the booking asks the
gateway's controller for a checkout URL (``get_payment_url``), and when the buyer has paid, the gateway calls
``on_payment_authorized`` on the booking. That records a submitted Hive Payment, which confirms the booking
and issues the tickets. The amount is taken from the gateway's own Integration Request log, not from the
browser, and the same request is never recorded twice. Without the Payments app nothing here runs: buyers
pay by bank transfer or at the desk and staff record the payment."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from event_hive.utils import calculations as calc
from event_hive.utils import notify
from event_hive.utils.settings import online_payment_gateway

TARGETS = ("Hive Registration", "Hive Sponsorship")
CLOSED = ("Cancelled", "Expired")


def totals(doctype: str, name: str) -> tuple[float, float]:
	"""(received, refunded) in submitted payments."""
	sums = dict(
		frappe.db.sql(
			"""select payment_type, sum(amount) from `tabHive Payment`
			where against_doctype = %s and against = %s and docstatus = 1 group by payment_type""",
			(doctype, name),
		)
	)
	return calc.money(sums.get("Receive")), calc.money(sums.get("Refund"))


def sponsorship_payment_fields(total: float, paid: float, refunded: float, cancelled: bool) -> dict:
	net = calc.money(paid - refunded)
	return {
		"paid_amount": net,
		"outstanding_amount": 0 if cancelled else calc.money(max(0, flt(total) - net)),
		"payment_status": "Paid"
		if flt(total) and net >= flt(total)
		else ("Partly Paid" if net > 0 else "Unpaid"),
	}


def refresh_target(doctype: str, name: str):
	paid, refunded = totals(doctype, name)
	if doctype == "Hive Registration":
		doc = frappe.db.get_value(doctype, name, ["grand_total", "status"], as_dict=True)
		values = {
			"paid_amount": paid,
			"refunded_amount": refunded,
			"outstanding_amount": 0
			if doc.status in CLOSED
			else calc.outstanding(doc.grand_total, paid, refunded),
			"payment_status": calc.payment_status(doc.grand_total, paid, refunded),
		}
	else:
		doc = frappe.db.get_value(doctype, name, ["total", "status"], as_dict=True)
		values = sponsorship_payment_fields(doc.total, paid, refunded, doc.status == "Cancelled")
	frappe.db.set_value(doctype, name, values)


# ---------------------------------------------------------------- Hive Payment


def validate_payment(doc):
	if doc.against_doctype not in TARGETS:
		frappe.throw(_("Payments can only be for bookings and sponsorships."))
	target = frappe.get_doc(doc.against_doctype, doc.against)
	doc.event = target.event
	doc.currency = target.currency
	doc.party_name = target.buyer_name if doc.against_doctype == "Hive Registration" else target.sponsor
	doc.amount = calc.money(doc.amount)
	if doc.amount <= 0:
		frappe.throw(_("The amount must be more than zero."))
	if cint(frappe.get_cached_value("Hive Payment Mode", doc.payment_mode, "requires_reference")) and not (
		doc.reference_no or doc.gateway
	):
		frappe.throw(_("Enter the reference number for {0} payments.").format(doc.payment_mode))
	paid, refunded = totals(doc.against_doctype, doc.against)
	total = flt(target.grand_total if doc.against_doctype == "Hive Registration" else target.total)
	if doc.payment_type == "Receive":
		if doc.flags.from_gateway:
			return
		if target.status in CLOSED:
			frappe.throw(
				_("{0} is {1}: it can't take payments.").format(doc.against, _(target.status).lower())
			)
		owed = calc.outstanding(total, paid, refunded)
		if doc.amount > owed + 0.005:
			frappe.throw(
				_("{0} only owes {1}.").format(
					doc.against, frappe.format(owed, {"fieldtype": "Currency", "options": doc.currency})
				),
				title=_("Too Much"),
			)
	elif doc.amount > calc.money(paid - refunded) + 0.005:
		frappe.throw(_("You can refund at most what was paid: {0}.").format(calc.money(paid - refunded)))


def on_submit(doc):
	refresh_target(doc.against_doctype, doc.against)
	from event_hive.utils import accounting, stats

	accounting.payment_journal_entry(doc)
	if doc.against_doctype == "Hive Registration" and doc.payment_type == "Receive":
		from event_hive.utils import registrations

		registration = frappe.get_doc("Hive Registration", doc.against)
		if registration.status == "Pending Payment" and flt(registration.outstanding_amount) <= 0:
			registrations.confirm(registration)
		elif registration.status in CLOSED:
			late_payment(doc, registration)
	if doc.against_doctype == "Hive Sponsorship":
		stats.refresh_sponsor(frappe.db.get_value("Hive Sponsorship", doc.against, "sponsor"))
	stats.refresh_event(doc.event)


def on_cancel(doc):
	refresh_target(doc.against_doctype, doc.against)
	from event_hive.utils import stats

	stats.refresh_event(doc.event)


def late_payment(payment, registration):
	"""Money arrived for a booking that had already expired: confirm it if its tickets are still free,
	otherwise owe the buyer a refund and tell the team."""
	from event_hive.utils import inventory, registrations

	if registration.status == "Expired":
		event = frappe.get_cached_doc("Hive Event", registration.event)
		try:
			inventory.check_order(
				event, registrations.wanted(registration), "Desk", exclude_registration=registration.name
			)
		except frappe.ValidationError:
			frappe.clear_messages()
			registration.db_set({"status": "Cancelled", "refund_due": payment.amount})
		else:
			registration.update(
				{
					"status": "Pending Payment",
					"hold_until": None,
					"cancelled_on": None,
					"cancellation_reason": None,
				}
			)
			registration.flags.ignore_permissions = True
			registration.flags.keep_prices = True
			registration.save()
			refresh_target("Hive Registration", registration.name)
			registration.reload()
			if flt(registration.outstanding_amount) <= 0:
				registrations.confirm(registration)
			return
	draft_refund(registration, payment.amount)
	notify.notify(
		notify.users_with_role("Hive Finance", "Hive Manager"),
		_("Payment {0} arrived for {1}, which is {2}: refund it").format(
			payment.name, registration.name, _(registration.status).lower()
		),
		doctype="Hive Payment",
		name=payment.name,
	)


def default_mode(mode_type: str | None = None) -> str | None:
	filters = {"is_active": 1}
	if mode_type:
		filters["mode_type"] = mode_type
	return frappe.db.get_value("Hive Payment Mode", filters, "name", order_by="sort_order asc")


def record_payment(
	target,
	amount: float,
	payment_mode: str,
	reference: str | None = None,
	payment_type: str = "Receive",
	gateway: str | None = None,
	integration_request: str | None = None,
	from_gateway: bool = False,
	remarks: str | None = None,
):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Payment",
			"payment_type": payment_type,
			"against_doctype": target.doctype,
			"against": target.name,
			"payment_date": nowdate(),
			"amount": amount,
			"payment_mode": payment_mode,
			"reference_no": reference,
			"gateway": gateway,
			"integration_request": integration_request,
			"received_by": frappe.session.user if frappe.session.user != "Guest" else None,
			"remarks": remarks,
		}
	)
	doc.flags.ignore_permissions = True
	doc.flags.from_gateway = from_gateway
	doc.insert()
	doc.submit()
	return doc


def draft_refund(registration, amount: float):
	"""A draft refund for the finance team: they pay the money back, then submit it."""
	last_mode = frappe.db.get_value(
		"Hive Payment",
		{
			"against_doctype": "Hive Registration",
			"against": registration.name,
			"payment_type": "Receive",
			"docstatus": 1,
		},
		"payment_mode",
		order_by="creation desc",
	)
	refund = frappe.get_doc(
		{
			"doctype": "Hive Payment",
			"payment_type": "Refund",
			"against_doctype": "Hive Registration",
			"against": registration.name,
			"payment_date": nowdate(),
			"amount": calc.money(amount),
			"payment_mode": last_mode or default_mode(),
			"remarks": _("Refund for cancelled booking {0}").format(registration.name),
		}
	)
	refund.flags.ignore_permissions = True
	refund.insert()
	notify.notify(
		notify.users_with_role("Hive Finance"),
		_("Refund {0} of {1} is waiting: booking {2} was cancelled").format(
			refund.name,
			frappe.format(refund.amount, {"fieldtype": "Currency", "options": refund.currency}),
			registration.name,
		),
		doctype="Hive Payment",
		name=refund.name,
	)
	return refund


# ---------------------------------------------------------------- online payment (Frappe Payments app)


def checkout_url(registration) -> str:
	"""Where to send the buyer to pay the booking online."""
	from event_hive.utils.registrations import booking_url

	gateway = online_payment_gateway()
	if not gateway:
		frappe.throw(
			_("Online payment is not available. Please pay by bank transfer or contact the organiser.")
		)
	if registration.status != "Pending Payment" or flt(registration.outstanding_amount) <= 0:
		frappe.throw(_("Booking {0} has nothing to pay.").format(registration.name))
	from payments.utils import get_payment_gateway_controller

	controller = get_payment_gateway_controller(gateway)
	if hasattr(controller, "validate_transaction_currency"):
		controller.validate_transaction_currency(registration.currency)
	if registration.payment_gateway != gateway or registration.payment_method != "Online":
		registration.db_set({"payment_gateway": gateway, "payment_method": "Online"})
	title = _("Booking {0}").format(registration.name)
	return controller.get_payment_url(
		amount=flt(registration.outstanding_amount, 2),
		title=title,
		description=_("{0} ticket(s) for {1}").format(registration.total_tickets, registration.event_name),
		reference_doctype="Hive Registration",
		reference_docname=registration.name,
		payer_email=registration.buyer_email,
		payer_name=registration.buyer_name,
		order_id=registration.name,
		currency=registration.currency,
		payment_gateway=gateway,
		redirect_to=booking_url(registration),
	)


def _completed_request(registration: str):
	rows = frappe.get_all(
		"Integration Request",
		filters={
			"reference_doctype": "Hive Registration",
			"reference_docname": registration,
			"status": ("in", ("Completed", "Authorized")),
		},
		fields=["name", "data", "integration_request_service"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def gateway_authorized(registration, status: str) -> str | None:
	"""Called by the payment gateway (through Hive Registration.on_payment_authorized) once the buyer has
	paid. Returns where the buyer goes next: their booking page."""
	from event_hive.utils.registrations import booking_url

	if status not in ("Completed", "Authorized"):
		return None
	request = _completed_request(registration.name)
	if request and frappe.db.exists("Hive Payment", {"integration_request": request.name, "docstatus": 1}):
		return booking_url(registration)
	amount = 0.0
	if request:
		try:
			amount = flt(json.loads(request.data or "{}").get("amount"))
		except (TypeError, ValueError):
			amount = 0.0
	amount = calc.money(amount or registration.outstanding_amount)
	if amount <= 0:
		return booking_url(registration)
	gateway = registration.payment_gateway or online_payment_gateway()
	record_payment(
		registration,
		amount,
		default_mode("Online") or default_mode(),
		reference=request.name if request else None,
		gateway=gateway or (request.integration_request_service if request else None),
		integration_request=request.name if request else None,
		from_gateway=True,
		remarks=_("Paid online"),
	)
	return booking_url(registration)
