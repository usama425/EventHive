"""Test data: a venue with rooms, events with ticket types, people with logins, bookings and payments, all
made through the same engine functions as the desk and the website, so the tests never depend on real
records."""

import frappe
from frappe.utils import add_days, add_to_date, get_datetime, now_datetime, nowdate

from event_hive.utils import cfp, payments, registrations

DOMAIN = "hivetest.example"
VENUE = "Hive Test Venue"
CACHED = (
	"EventHive Settings",
	"Hive Event",
	"Hive Venue",
	"Hive Room",
	"Hive Ticket Type",
	"Hive Payment Mode",
	"Hive Sponsorship Package",
	"Hive Sponsor",
	"Hive Speaker",
	"Hive Track",
)
SETTINGS = {
	"hold_minutes": 20,
	"max_tickets_per_order": 10,
	"tax_rate": 0,
	"prices_include_tax": 0,
	"allow_offline_payment": 1,
	"offline_payment_days": 3,
	"enable_online_payment": 0,
	"ticket_prefix": "EH",
	"allow_ticket_transfer": 1,
	"transfer_cutoff_hours": 24,
	"refund_fee": 0,
	"default_full_refund_days": 14,
	"default_partial_refund_days": 3,
	"default_partial_refund_percent": 50,
	"allow_reentry": 1,
	"checkin_opens_minutes": 120,
	"blind_review": 1,
	"min_reviews": 2,
	"waitlist_offer_hours": 24,
}


def reset_caches():
	"""Tests roll back, and naming series hand out the same names again: forget every cached document."""
	# Frappe 14's clear_document_cache needs a document name, so drop the whole cache instead
	frappe.local.document_cache = {}
	frappe.cache().delete_value("document_cache")


def setup():
	from event_hive.install import create_masters, create_roles, setup_settings

	create_roles()
	create_masters()
	setup_settings()
	settings()


def settings(**values):
	for key, value in {**SETTINGS, **values}.items():
		frappe.db.set_single_value("EventHive Settings", key, value)
	reset_caches()


def user(first: str, roles=(), website: bool = False) -> str:
	email = f"{first.lower()}@{DOMAIN}"
	if not frappe.db.exists("User", email):
		doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": "Tester",
				"send_welcome_email": 0,
				"user_type": "Website User" if website else "System User",
				"roles": [{"role": role} for role in roles],
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()
	return email


def rooms() -> dict:
	if not frappe.db.exists("Hive Venue", VENUE):
		frappe.get_doc(
			{"doctype": "Hive Venue", "venue_name": VENUE, "city": "Testville", "capacity": 500}
		).insert(ignore_permissions=True)
	out = {}
	for order, (name, seats) in enumerate((("Hall", 300), ("Room A", 60), ("Lab", 2)), start=1):
		key = f"{name} ({VENUE})"
		if not frappe.db.exists("Hive Room", key):
			frappe.get_doc(
				{
					"doctype": "Hive Room",
					"venue": VENUE,
					"room_name": name,
					"capacity": seats,
					"sort_order": order,
				}
			).insert(ignore_permissions=True)
		out[name] = key
	return out


def event(days_ahead: float = 30, days: int = 1, capacity: int = 0, team=(), **values):
	"""An in-person event at the test venue, from 09:00 on the first day to 17:00 on the last."""
	rooms()
	if isinstance(days_ahead, int | float) and days_ahead == int(days_ahead):
		starts = get_datetime(f"{add_days(nowdate(), int(days_ahead))} 09:00:00")
	else:
		starts = add_to_date(now_datetime(), hours=days_ahead * 24)
	ends = values.pop("ends_on", None) or get_datetime(f"{add_days(starts.date(), days - 1)} 17:00:00")
	if ends <= starts:
		ends = add_to_date(starts, hours=8)
	doc = frappe.get_doc(
		{
			"doctype": "Hive Event",
			"event_name": values.pop("event_name", f"Test Event {frappe.generate_hash(length=6)}"),
			"event_format": "In Person",
			"venue": VENUE,
			"starts_on": starts,
			"ends_on": ends,
			"currency": "USD",
			"capacity": capacity,
			"published": values.pop("published", 1),
			"team": [{"user": u, "team_role": role} for u, role in team],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def ticket_type(
	event_name: str,
	name: str = "Standard",
	price: float = 100,
	quantity: int = 0,
	kind: str = "Paid",
	**values,
) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Hive Ticket Type",
			"event": event_name,
			"ticket_name": name,
			"ticket_class": kind,
			"price": price if kind == "Paid" else 0,
			"quantity": quantity,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def booking(
	event_name: str,
	ticket_types,
	buyer: str = "Bea",
	channel: str = "Desk",
	method: str | None = "At the Desk",
	code: str | None = None,
	place: bool = True,
	unlocked=None,
	offer=None,
	**values,
):
	email = f"{buyer.lower()}@{DOMAIN}"
	doc = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": event_name,
			"source": "Website" if channel == "Website" else "Desk",
			"buyer_name": f"{buyer} Buyer",
			"buyer_email": email,
			"discount_code": code,
			"consent_given": 1,
			"lines": [
				{
					"ticket_type": tt,
					"attendee_name": f"{buyer} Guest {i + 1}",
					"attendee_email": f"{buyer.lower()}.{i + 1}@{DOMAIN}",
				}
				for i, tt in enumerate(ticket_types)
			],
			**values,
		}
	)
	doc.flags.ignore_permissions = True
	doc.flags.from_website = channel == "Website"
	doc.insert()
	if place:
		registrations.place(doc, channel, method, unlocked, offer)
		doc.reload()
	return doc


def pay(doc, amount: float | None = None, mode: str = "Cash"):
	payment = payments.record_payment(
		doc,
		amount if amount is not None else doc.outstanding_amount,
		mode,
		None if mode == "Cash" else "TEST-REF",
	)
	doc.reload()
	return payment


def confirmed(event_name: str, ticket_types, **kwargs):
	doc = booking(event_name, ticket_types, **kwargs)
	if doc.status == "Pending Payment":
		pay(doc)
	return frappe.get_doc("Hive Registration", doc.name)


def tickets_of(registration: str) -> list:
	return frappe.get_all(
		"Hive Ticket",
		filters={"registration": registration},
		fields=["name", "ticket_code", "status", "attendee_name", "checked_in"],
		order_by="creation asc",
	)


def speaker(name: str) -> str:
	return cfp.get_or_create_speaker(
		name, f"{name.split(maxsplit=1)[0].lower()}.speaker@{DOMAIN}", "Speakco", "Engineer"
	)


def session(
	event_name: str,
	title: str,
	day: int = 0,
	start: str = "10:00",
	end: str = "11:00",
	room: str | None = None,
	speakers=(),
	**values,
):
	ev = frappe.get_doc("Hive Event", event_name)
	doc = frappe.get_doc(
		{
			"doctype": "Hive Session",
			"event": event_name,
			"title": title,
			"session_type": values.pop("session_type", "Talk"),
			"session_date": add_days(get_datetime(ev.starts_on).date(), day),
			"start_time": f"{start}:00",
			"end_time": f"{end}:00",
			"room": room or rooms()["Hall"],
			"speakers": [{"speaker": s} for s in speakers],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def sponsor(name: str) -> str:
	if not frappe.db.exists("Hive Sponsor", name):
		frappe.get_doc(
			{
				"doctype": "Hive Sponsor",
				"sponsor_name": name,
				"contact_name": "Cara Contact",
				"contact_email": f"cara@{DOMAIN}",
			}
		).insert(ignore_permissions=True)
	return name
