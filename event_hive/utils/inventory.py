"""Ticket stock: how many of each ticket type are sold, held and left.

Sold = valid tickets. Held = tickets in orders waiting for payment or approval (until their hold runs out)
plus tickets offered to people on the waitlist (until the offer runs out). Nothing is kept as a running
counter that could drift: every decision counts again from those records.

Two buyers must never get the last ticket. Everything that changes an event's stock first locks the
event's row (``lock_event``), so orders for the same event queue up, and counts with locking reads, which
see what other orders have just committed rather than the transaction's older snapshot."""

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from event_hive.utils import calculations as calc

PENDING = ("Pending Payment", "Pending Approval")
TYPE_FIELDS = [
	"name",
	"ticket_name",
	"ticket_class",
	"price",
	"quantity",
	"visibility",
	"is_active",
	"sales_start",
	"sales_end",
	"min_per_order",
	"max_per_order",
	"requires_approval",
	"includes_workshops",
	"description",
	"sort_order",
	"badge_label",
	"badge_color",
]


def lock_event(event: str):
	frappe.db.sql("select name from `tabHive Event` where name = %s for update", event)


def _locking(lock: bool) -> str:
	# MariaDB reads the latest committed rows with a locking read; Postgres runs Frappe in repeatable read
	# and stops the second of two conflicting orders instead
	return " lock in share mode" if lock and frappe.db.db_type == "mariadb" else ""


def sold_by_type(event: str, lock: bool = False) -> dict:
	return dict(
		frappe.db.sql(
			f"""select ticket_type, count(*) from `tabHive Ticket`
			where event = %s and status = 'Valid' group by ticket_type{_locking(lock)}""",
			event,
		)
	)


def held_by_type(
	event: str, lock: bool = False, exclude_registration: str | None = None, exclude_offer: str | None = None
) -> dict:
	values = {
		"event": event,
		"now": now_datetime(),
		"registration": exclude_registration or "",
		"offer": exclude_offer or "",
	}
	held: dict = {}
	for ticket_type, count in frappe.db.sql(
		f"""select l.ticket_type, count(*)
		from `tabHive Registration Line` l
		inner join `tabHive Registration` r on r.name = l.parent and l.parenttype = 'Hive Registration'
		where r.event = %(event)s and r.status in ('Pending Payment', 'Pending Approval')
			and (r.hold_until is null or r.hold_until > %(now)s) and r.name != %(registration)s
		group by l.ticket_type{_locking(lock)}""",
		values,
	):
		held[ticket_type] = held.get(ticket_type, 0) + cint(count)
	for ticket_type, quantity in frappe.db.sql(
		f"""select ticket_type, sum(quantity) from `tabHive Waitlist Entry`
		where event = %(event)s and status = 'Offered' and offer_expires > %(now)s and name != %(offer)s
		group by ticket_type{_locking(lock)}""",
		values,
	):
		held[ticket_type or ""] = held.get(ticket_type or "", 0) + cint(quantity)
	return held


def stock(
	event: str, lock: bool = False, exclude_registration: str | None = None, exclude_offer: str | None = None
) -> frappe._dict:
	"""The event's ticket types with ``sold``, ``held`` and ``left`` (None = unlimited), and the totals.
	``left`` already takes the event's total capacity into account."""
	if lock:
		lock_event(event)
	capacity = cint(frappe.db.get_value("Hive Event", event, "capacity"))
	types = frappe.get_all(
		"Hive Ticket Type",
		filters={"event": event},
		fields=TYPE_FIELDS,
		order_by="sort_order asc, creation asc",
	)
	sold = sold_by_type(event, lock)
	held = held_by_type(event, lock, exclude_registration, exclude_offer)
	total_sold, total_held = sum(sold.values()), sum(held.values())
	event_left = calc.remaining(capacity, total_sold, total_held)
	for row in types:
		row.sold = cint(sold.get(row.name))
		row.held = cint(held.get(row.name))
		row.own_left = calc.remaining(row.quantity, row.sold, row.held)
		row.left = calc.tightest(row.own_left, event_left)
	return frappe._dict(
		capacity=capacity,
		sold=total_sold,
		held=total_held,
		event_left=event_left,
		types=types,
		by_name={row.name: row for row in types},
	)


def sale_state(row, now=None, channel: str = "Website", unlocked: set | None = None) -> str | None:
	"""Why a ticket type cannot be bought right now (a reason code), or None if it can."""
	now = now or now_datetime()
	if not cint(row.is_active):
		return "inactive"
	if channel == "Website":
		if row.ticket_class == "Complimentary" or row.visibility == "Organisers Only":
			return "organisers_only"
		if row.visibility == "Hidden" and row.name not in (unlocked or set()):
			return "hidden"
	if row.sales_start and get_datetime(row.sales_start) > now:
		return "not_yet"
	if row.sales_end and get_datetime(row.sales_end) < now:
		return "ended"
	if row.left is not None and row.left <= 0:
		return "sold_out"
	return None


def check_order(
	event,
	wanted: dict,
	channel: str = "Website",
	unlocked: set | None = None,
	exclude_registration: str | None = None,
	exclude_offer: str | None = None,
) -> frappe._dict:
	"""Lock the event's stock and check that ``wanted`` ({ticket type: quantity}) can be booked.
	Website orders also respect the sale dates, visibility and per-order limits."""
	from event_hive.utils.settings import max_per_order

	current = stock(event.name, True, exclude_registration, exclude_offer)
	now = now_datetime()
	total = sum(cint(q) for q in wanted.values())
	if channel == "Website" and total > max_per_order(event):
		frappe.throw(_("You can book at most {0} tickets in one order.").format(max_per_order(event)))
	event_room = current.event_left
	for ticket_type, quantity in wanted.items():
		quantity = cint(quantity)
		row = current.by_name.get(ticket_type)
		if not row:
			frappe.throw(_("Ticket type {0} is not sold for this event.").format(ticket_type))
		name = row.ticket_name
		if channel == "Website":
			reason = sale_state(row, now, channel, unlocked)
			if reason in ("inactive", "organisers_only", "hidden"):
				frappe.throw(_("{0} tickets are not available.").format(name))
			if reason == "not_yet":
				frappe.throw(
					_("{0} tickets go on sale on {1}.").format(
						name, frappe.format(row.sales_start, "Datetime")
					)
				)
			if reason == "ended":
				frappe.throw(_("{0} tickets are no longer on sale.").format(name))
			if cint(row.min_per_order) > 1 and quantity < cint(row.min_per_order):
				frappe.throw(
					_("{0} tickets are sold in orders of at least {1}.").format(name, row.min_per_order)
				)
			if cint(row.max_per_order) and quantity > cint(row.max_per_order):
				frappe.throw(
					_("You can book at most {0} {1} tickets in one order.").format(row.max_per_order, name)
				)
		elif not cint(row.is_active):
			frappe.throw(_("{0} tickets are switched off.").format(name))
		if row.own_left is not None and quantity > row.own_left:
			frappe.throw(sold_out_message(name, row.own_left), title=_("Not Enough Tickets"))
		if event_room is not None:
			if quantity > event_room:
				frappe.throw(
					sold_out_message(_("event"), event_room, whole_event=True), title=_("Not Enough Tickets")
				)
			event_room -= quantity
	return current


def sold_out_message(name: str, left: int, whole_event: bool = False) -> str:
	if left <= 0:
		return _("The event is sold out.") if whole_event else _("{0} tickets are sold out.").format(name)
	if whole_event:
		return _("Only {0} tickets are left for the event.").format(left)
	return _("Only {0} {1} tickets are left.").format(left, name)


def refresh_counters(event: str, lock: bool = True):
	"""Write the sold / held figures shown in the ticket type list and on the event (display only)."""
	current = stock(event, lock)
	for row in current.types:
		frappe.db.set_value(
			"Hive Ticket Type", row.name, {"sold": row.sold, "held": row.held}, update_modified=False
		)
	frappe.db.set_value("Hive Event", event, "tickets_sold", current.sold, update_modified=False)
	return current
