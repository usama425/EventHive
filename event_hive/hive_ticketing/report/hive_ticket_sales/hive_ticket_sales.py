# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Each ticket type: what it may sell, what it sold, held and has left, and what it brought in."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from event_hive.utils import inventory
from event_hive.utils.permissions import event_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	events = frappe.db.sql_list(
		f"""select name from `tabHive Event` e where 1=1 {"and e.name = %(event)s" if filters.event else ""}
		{"and e.status != 'Cancelled'" if not filters.event else ""}{event_condition("e.name")}
		order by e.starts_on desc""",
		filters,
	)
	money = {}
	for row in frappe.db.sql(
		"""select l.ticket_type, sum(l.price) as gross, sum(l.discount) as discount, sum(l.amount) as net
		from `tabHive Registration Line` l
		inner join `tabHive Registration` r on r.name = l.parent and l.parenttype = 'Hive Registration'
		where r.status = 'Confirmed' and r.event in %(events)s group by l.ticket_type""",
		{"events": events or [""]},
		as_dict=True,
	):
		money[row.ticket_type] = row
	data = []
	for event in events:
		title, currency = frappe.db.get_value("Hive Event", event, ["event_name", "currency"])
		for t in inventory.stock(event).types:
			m = money.get(t.name) or frappe._dict()
			data.append(
				{
					"event": event,
					"event_name": title,
					"ticket_type": t.name,
					"ticket_name": t.ticket_name,
					"ticket_class": t.ticket_class,
					"price": flt(t.price),
					"quantity": cint(t.quantity) or None,
					"sold": t.sold,
					"held": t.held,
					"left": t.left,
					"percent_sold": round(100 * t.sold / cint(t.quantity), 1) if cint(t.quantity) else None,
					"gross": flt(m.gross),
					"discount": flt(m.discount),
					"net": flt(m.net),
					"currency": currency,
				}
			)
	return columns(), data, None, chart(data), summary(data)


def columns():
	return [
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Hive Event",
			"width": 110,
		},
		{"label": _("Event Name"), "fieldname": "event_name", "fieldtype": "Data", "width": 200},
		{
			"label": _("Ticket Type"),
			"fieldname": "ticket_type",
			"fieldtype": "Link",
			"options": "Hive Ticket Type",
			"width": 120,
		},
		{"label": _("Ticket"), "fieldname": "ticket_name", "fieldtype": "Data", "width": 140},
		{"label": _("Kind"), "fieldname": "ticket_class", "fieldtype": "Data", "width": 100},
		{
			"label": _("Price"),
			"fieldname": "price",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 100,
		},
		{"label": _("Available"), "fieldname": "quantity", "fieldtype": "Int", "width": 90},
		{"label": _("Sold"), "fieldname": "sold", "fieldtype": "Int", "width": 70},
		{"label": _("Held"), "fieldname": "held", "fieldtype": "Int", "width": 70},
		{"label": _("Left"), "fieldname": "left", "fieldtype": "Int", "width": 70},
		{"label": _("% Sold"), "fieldname": "percent_sold", "fieldtype": "Percent", "width": 80},
		{
			"label": _("Gross"),
			"fieldname": "gross",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("Discounts"),
			"fieldname": "discount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 100,
		},
		{"label": _("Net"), "fieldname": "net", "fieldtype": "Currency", "options": "currency", "width": 110},
		{
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [f"{d['ticket_name']}" for d in data],
			"datasets": [
				{"name": _("Sold"), "values": [d["sold"] for d in data]},
				{"name": _("Held"), "values": [d["held"] for d in data]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#4f46e5", "#f59e0b"],
	}


def summary(data):
	return [
		{"label": _("Tickets Sold"), "value": sum(d["sold"] for d in data), "indicator": "Blue"},
		{"label": _("Held"), "value": sum(d["held"] for d in data), "indicator": "Orange"},
		{
			"label": _("Net Ticket Sales"),
			"value": sum(d["net"] for d in data),
			"datatype": "Currency",
			"currency": data[0]["currency"] if data else None,
			"indicator": "Green",
		},
	]
