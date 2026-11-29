"""The waitlist: when an event or a ticket type is sold out, people can join it from the event page. As soon
as tickets come back (a booking expires or is cancelled, the capacity goes up), the people at the front are
offered them by email, with a link that keeps the tickets aside for them for a while (EventHive Settings).
Someone whose request does not fit what came back is skipped, not blocking the people behind them."""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, get_url, now_datetime, validate_email_address

from event_hive.utils import calculations as calc
from event_hive.utils import inventory
from event_hive.utils.settings import setting


def join(
	event: str, full_name: str, email: str, quantity: int = 1, ticket_type: str | None = None, phone=None
):
	event_doc = frappe.get_cached_doc("Hive Event", event)
	if not cint(event_doc.enable_waitlist) or event_doc.status in ("Cancelled", "Completed"):
		frappe.throw(_("This event has no waitlist."))
	email = (email or "").strip().lower()
	validate_email_address(email, throw=True)
	if not (full_name or "").strip():
		frappe.throw(_("Enter your name."))
	if ticket_type and frappe.db.get_value("Hive Ticket Type", ticket_type, "event") != event:
		frappe.throw(_("Choose a ticket type of this event."))
	existing = frappe.db.get_value(
		"Hive Waitlist Entry",
		{"event": event, "email": email, "status": ("in", ("Waiting", "Offered"))},
		"name",
	)
	if existing:
		return frappe.get_doc("Hive Waitlist Entry", existing)
	doc = frappe.get_doc(
		{
			"doctype": "Hive Waitlist Entry",
			"event": event,
			"full_name": full_name.strip(),
			"email": email,
			"phone": phone,
			"quantity": max(1, min(cint(quantity) or 1, 10)),
			"ticket_type": ticket_type,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def position(entry) -> int:
	return (
		frappe.db.count(
			"Hive Waitlist Entry",
			{"event": entry.event, "status": "Waiting", "creation": ("<", entry.creation)},
		)
		+ 1
	)


def offer_url(entry) -> str:
	event_route = frappe.db.get_value("Hive Event", entry.event, "route")
	return get_url(f"/{event_route}?offer={entry.name}&key={entry.offer_key}#tickets")


def process(event: str) -> list[str]:
	"""Offer whatever is free to the people waiting. Returns the entries that got an offer."""
	event_doc = frappe.get_cached_doc("Hive Event", event)
	if not cint(event_doc.enable_waitlist) or event_doc.status in ("Cancelled", "Completed"):
		return []
	if get_datetime(event_doc.ends_on) < now_datetime():
		return []
	waiting = frappe.get_all(
		"Hive Waitlist Entry",
		filters={"event": event, "status": "Waiting"},
		fields=["name", "quantity", "ticket_type"],
		order_by="creation asc",
	)
	if not waiting:
		return []
	current = inventory.stock(event, lock=True)
	now = now_datetime()
	type_left = {}
	for row in current.types:
		if inventory.sale_state(row, now, "Website") in (None, "sold_out"):
			type_left[row.name] = row.left
	offers = calc.pick_offers(waiting, type_left, current.event_left)
	hours = cint(setting("waitlist_offer_hours", 24)) or 24
	from event_hive.utils import emails

	for name, ticket_type in offers:
		entry = frappe.get_doc("Hive Waitlist Entry", name)
		entry.update(
			{
				"status": "Offered",
				"ticket_type": ticket_type,
				"offered_on": now,
				"offer_expires": add_to_date(now, hours=hours),
				"offer_key": calc.new_key(),
			}
		)
		entry.flags.ignore_permissions = True
		entry.save()
		emails.waitlist_offer(entry)
	if offers:
		inventory.refresh_counters(event)
	return [name for name, _type in offers]


def process_later(event: str):
	"""Run the waitlist once the current transaction has committed (so the freed tickets count)."""
	if frappe.flags.in_hive_demo or frappe.flags.in_test:
		return
	from frappe.utils.background_jobs import is_job_enqueued

	job_id = f"hive-waitlist-{event}"
	if is_job_enqueued(job_id):
		return
	frappe.enqueue(
		"event_hive.utils.waitlist.process_job",
		event_name=event,
		queue="short",
		enqueue_after_commit=True,
		job_id=job_id,
	)


def process_job(event_name: str):
	"""The background job. frappe.enqueue keeps the argument name ``event`` for itself."""
	process(event_name)


def valid_offer(name: str | None, key: str | None, event: str):
	"""The open offer a checkout link carries, or None."""
	if not name or not key:
		return None
	entry = frappe.db.get_value(
		"Hive Waitlist Entry",
		name,
		[
			"name",
			"event",
			"status",
			"offer_key",
			"offer_expires",
			"quantity",
			"ticket_type",
			"full_name",
			"email",
		],
		as_dict=True,
	)
	if not entry or entry.event != event or entry.offer_key != key:
		return None
	if entry.status != "Offered" or get_datetime(entry.offer_expires) < now_datetime():
		return None
	return entry


def expire_offers():
	events = set()
	for entry in frappe.get_all(
		"Hive Waitlist Entry",
		filters={"status": "Offered", "offer_expires": ("<", now_datetime())},
		fields=["name", "event"],
	):
		frappe.db.set_value("Hive Waitlist Entry", entry.name, "status", "Expired")
		events.add(entry.event)
	for event in events:
		process(event)
		inventory.refresh_counters(event)
	return len(events)


def withdraw(name: str):
	frappe.db.set_value("Hive Waitlist Entry", name, "status", "Withdrawn")
