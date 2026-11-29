# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""How each discount and access code was used: tickets discounted, money given away and sales it brought."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from event_hive.utils.permissions import sees_all_events, team_events


def execute(filters=None):
	filters = frappe._dict(filters or {})
	code_filters = {}
	if filters.event:
		code_filters["event"] = filters.event
	codes = frappe.get_all(
		"Hive Discount Code",
		filters=code_filters,
		fields=[
			"name",
			"code",
			"event",
			"discount_type",
			"percentage",
			"amount",
			"max_uses",
			"valid_until",
			"is_active",
			"min_tickets",
		],
		order_by="code asc",
	)
	allowed = None if sees_all_events() else set(team_events())
	data = []
	for c in codes:
		if allowed is not None and c.event and c.event not in allowed:
			continue
		usage = frappe.db.sql(
			"""select count(distinct r.name) as bookings, sum(case when l.discount > 0 then 1 else 0 end) as tickets,
				sum(l.discount) as given, sum(l.amount) as sales
			from `tabHive Registration` r
			inner join `tabHive Registration Line` l on l.parent = r.name and l.parenttype = 'Hive Registration'
			where r.discount_code = %s and r.status = 'Confirmed'""",
			c.name,
			as_dict=True,
		)[0]
		data.append(
			{
				"code": c.name,
				"event": c.event,
				"discount_type": c.discount_type,
				"value": f"{flt(c.percentage)}%"
				if c.discount_type == "Percentage"
				else (
					frappe.format(c.amount, "Currency")
					if c.discount_type == "Amount per Ticket"
					else _("Unlocks tickets")
				),
				"min_tickets": cint(c.min_tickets),
				"bookings": cint(usage.bookings),
				"tickets": cint(usage.tickets),
				"max_uses": cint(c.max_uses) or None,
				"given": flt(usage.given),
				"sales": flt(usage.sales),
				"valid_until": c.valid_until,
				"is_active": c.is_active,
			}
		)
	columns = [
		{
			"label": _("Code"),
			"fieldname": "code",
			"fieldtype": "Link",
			"options": "Hive Discount Code",
			"width": 130,
		},
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Hive Event",
			"width": 110,
		},
		{"label": _("Kind"), "fieldname": "discount_type", "fieldtype": "Data", "width": 130},
		{"label": _("Discount"), "fieldname": "value", "fieldtype": "Data", "width": 110},
		{"label": _("Least Tickets"), "fieldname": "min_tickets", "fieldtype": "Int", "width": 100},
		{"label": _("Bookings"), "fieldname": "bookings", "fieldtype": "Int", "width": 90},
		{"label": _("Tickets Discounted"), "fieldname": "tickets", "fieldtype": "Int", "width": 130},
		{"label": _("Limit"), "fieldname": "max_uses", "fieldtype": "Int", "width": 80},
		{"label": _("Discount Given"), "fieldname": "given", "fieldtype": "Currency", "width": 120},
		{"label": _("Sales With the Code"), "fieldname": "sales", "fieldtype": "Currency", "width": 140},
		{"label": _("Valid Until"), "fieldname": "valid_until", "fieldtype": "Datetime", "width": 150},
		{"label": _("Active"), "fieldname": "is_active", "fieldtype": "Check", "width": 70},
	]
	return columns, data
